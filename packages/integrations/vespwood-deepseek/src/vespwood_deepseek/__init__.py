import json
import os
from typing import Any

from openai import AsyncOpenAI, RateLimitError as OpenAIRateLimitError

from vespwood_generator import (
    message_converter,
    Message,
    Text,
    Thinking,
    ToolCall,
    Generator,
    Schema,
    Tool,
    RateLimitError,
    MaxTokenLimitError,
    StopGeneration
)
from vespwood_deepseek.schema_validator import SchemaValidationError, schema_errors


DEEPSEEK_BASE_URL = "https://api.deepseek.com"
# Chat prefix completion (used to continue a truncated response) is only served by the beta endpoint
DEEPSEEK_BETA_BASE_URL = "https://api.deepseek.com/beta"

# How many times a response is requested before giving up on one that matches the schema
SCHEMA_ATTEMPTS = 3


@message_converter
def _deepseek_chat_completion_msg_converter(message: Message) -> list[dict[str, Any]]:
    blocks = message.content or []
    text = [block.text for block in blocks if isinstance(block, Text)]

    if message.role != "assistant":
        return [{"role": message.role, "content": "\n\n".join(text)}]

    # DeepSeek expects one assistant message per turn, carrying its reasoning, its text and
    # all of its tool calls, immediately followed by the tool results.
    # The text is joined without a separator so a response that was continued stays intact.
    msg: dict[str, Any] = {"role": "assistant", "content": "".join(text)}

    # When the request has tools, DeepSeek wants the reasoning_content of every earlier turn back
    # (400 otherwise). Without tools it is ignored. So it is always sent, empty if the turn has none.
    reasoning = [summary for block in blocks if isinstance(block, Thinking) for summary in block.summary]
    msg["reasoning_content"] = "\n".join(reasoning)

    toolcalls: list[ToolCall] = [block for block in blocks if isinstance(block, ToolCall)]
    if toolcalls:
        msg["tool_calls"] = [{
            "id": tool.id,
            "type": "function",
            "function": {
                "name": tool.name,
                "arguments": json.dumps(tool.arguments)
            }
        } for tool in toolcalls]

    msgs = [msg]
    for tool in toolcalls:
        msgs.append({
            "role": "tool",
            "tool_call_id": tool.id,
            "content": json.dumps(tool.result)
        })
    return msgs


def _schema_instruction(schema: Schema) -> str:
    instruction = "Respond only with JSON that conforms to the JSON schema below. Do not add any other text or wrap it in a code block."
    if schema.description:
        instruction += f"\n{schema.description}"
    return f"{instruction}\nJSON schema:\n{json.dumps(schema.schema)}"


def _correction_request(errors: list[str]) -> str:
    problems = "\n".join(f"- {error}" for error in errors)
    return f"That response does not conform to the JSON schema:\n{problems}\nRespond again with only the corrected JSON."


def _arrange(prompts: list[dict[str, Any]], schema: Schema | None) -> list[dict[str, Any]]:
    # DeepSeek only promises that the system prompt at the very start takes effect (deepseek-v4-pro
    # is "leading-only"), and its reasoning models have rejected successive user messages.
    # So there is one system message up front, system messages that come later (e.g. validator
    # feedback) are sent as user messages, and neighbouring user messages are merged.
    system = []
    while prompts and prompts[0]["role"] == "system":
        system.append(prompts.pop(0)["content"])
    if schema:
        # DeepSeek has no json_schema response format. JSON Output only guarantees a valid JSON object,
        # so the schema is spelled out in the system prompt (which JSON Output requires anyway).
        system.append(_schema_instruction(schema))

    arranged = [{"role": "system", "content": "\n\n".join(system)}] if system else []
    for prompt in prompts:
        if prompt["role"] == "system":
            prompt["role"] = "user"
        if prompt["role"] == "user" and arranged and arranged[-1]["role"] == "user":
            arranged[-1]["content"] += "\n\n" + prompt["content"]
        else:
            arranged.append(prompt)
    return arranged


class DeepSeekChatCompletionGenerator(Generator):


    def __init__(self,
        api_key: str | None = None,
        model: str | dict[str, str] = "deepseek-flash",
        timeout: int = 300,
        max_tokens: int | None = None,
        reasoning_effort: str | None = None,
        *args,
        **kwds
    ):
        api_key = api_key or os.getenv("DEEPSEEK_API_KEY")
        if not api_key:
            # Without a key the OpenAI client falls back to OPENAI_API_KEY, which must not be sent to DeepSeek
            raise ValueError("DeepSeek API key is missing. Pass api_key or set DEEPSEEK_API_KEY.")
        self.model_name = model
        # Left unset, DeepSeek's own default applies (64K while thinking, 8K otherwise)
        self.max_tokens = max_tokens
        # "low" | "high" | "max", or "none" to turn thinking off. Left unset, DeepSeek thinks with "high".
        self.reasoning_effort = reasoning_effort
        self._model: AsyncOpenAI = AsyncOpenAI(api_key=api_key, base_url=DEEPSEEK_BASE_URL, timeout=timeout)
        self._beta_model: AsyncOpenAI = self._model.with_options(base_url=DEEPSEEK_BETA_BASE_URL)


    async def __prompt__(self, messages: list[Message], schema: Schema | None = None, tools: list[Tool] | None = None) -> Message:
        prompts = _arrange(_deepseek_chat_completion_msg_converter(messages), schema)

        # A trailing assistant message is a response that was cut off (see MaxTokenLimitError below).
        # Marking it as a prefix makes DeepSeek continue it instead of starting a new message.
        continuing = bool(prompts) and prompts[-1]["role"] == "assistant"
        if continuing:
            prompts[-1]["prefix"] = True
        client = self._beta_model if continuing else self._model

        params: dict[str, Any] = {
            "model": self.model_name,
            "messages": prompts,
            "stream": True
        }
        if self.max_tokens:
            params["max_tokens"] = self.max_tokens
        if self.reasoning_effort:
            params["reasoning_effort"] = self.reasoning_effort

        # What is left of a cut off response is only a fragment of the JSON,
        # so it can be neither constrained nor checked against the schema.
        structured = bool(schema) and not continuing
        # JSON Output only produces objects
        if structured and schema.schema.get("type") == "object":
            params["response_format"] = {"type": "json_object"}

        if tools:
            params["tools"] = []
            for tool in tools:
                function = {
                    "name": tool.name,
                    "parameters": tool.schema
                }
                if tool.description:
                    function["description"] = tool.description
                params["tools"].append({"type": "function", "function": function})

        try:
            for _ in range(SCHEMA_ATTEMPTS if structured else 1):
                reasoning, text, refusal, finish_reason = "", "", "", None
                toolcalls: dict[int, dict[str, str]] = {}

                async for chunk in await client.chat.completions.create(**params):
                    if not chunk.choices:
                        continue
                    choice = chunk.choices[0]
                    delta = choice.delta
                    # reasoning_content is a DeepSeek extension, so the OpenAI SDK only has it as an extra field
                    reasoning += getattr(delta, "reasoning_content", None) or ""
                    text += delta.content or ""
                    refusal += delta.refusal or ""
                    for tool in delta.tool_calls or []:
                        call = toolcalls.setdefault(tool.index, {"id": "", "name": "", "arguments": ""})
                        call["id"] = tool.id or call["id"]
                        if tool.function:
                            call["name"] += tool.function.name or ""
                            call["arguments"] += tool.function.arguments or ""
                    finish_reason = choice.finish_reason or finish_reason

                # DeepSeek doesn't enforce the schema, so the response is checked here. Only a finished
                # answer can be checked, not a refusal, a cut off response or a turn that calls tools.
                errors = []
                if structured and finish_reason == "stop" and not toolcalls and not refusal:
                    errors = schema_errors(text, schema.schema)
                if not errors:
                    break

                # Ask again, showing DeepSeek its response and what is wrong with it. JSON Output can also
                # come back as nothing but whitespace, which leaves nothing to show: the request is just repeated.
                if text.strip():
                    prompts.append({"role": "assistant", "content": text, "reasoning_content": reasoning})
                    prompts.append({"role": "user", "content": _correction_request(errors)})
            else:
                raise SchemaValidationError(errors, text)

        except OpenAIRateLimitError:
            raise RateLimitError()

        # Refusal
        if refusal or finish_reason == "content_filter":
            raise StopGeneration(refusal or f"DeepSeek model {self.model_name} refused to respond to this request")

        # Server ran out of capacity while generating. Treated like a rate limit so the request is retried.
        if finish_reason == "insufficient_system_resource":
            raise RateLimitError()

        content = []
        if reasoning:
            # DeepSeek reasoning is plain text and has no signature
            content.append(Thinking(None, summary=[reasoning]))
        if text:
            content.append(Text(text))

        # Unfinished Response
        if finish_reason == "length":
            # Tool calls are left out: the last one is cut off, and a message with tool calls can't be continued.
            # The model issues them again when the response is continued.
            raise MaxTokenLimitError(Message("assistant", content))

        if finish_reason not in ("stop", "tool_calls"):
            raise RuntimeError(f"DeepSeek model {self.model_name} stopped before finishing its response (finish_reason: {finish_reason})")

        # Tool Call
        for _, call in sorted(toolcalls.items()):
            content.append(ToolCall(id=call["id"], name=call["name"], arguments=json.loads(call["arguments"] or "{}")))

        return Message("assistant", content)