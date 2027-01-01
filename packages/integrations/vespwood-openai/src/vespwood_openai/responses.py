import json
import os

from openai import NOT_GIVEN, AsyncOpenAI, RateLimitError as OpenAIRateLimitError
from vespwood_generator import (
    message_converter,
    Text,
    Message,
    ToolCall,
    Thinking,
    Generator,
    Schema,
    Tool,
    RateLimitError,
    MaxTokenLimitError,
    StopGeneration
)



@message_converter
def _openai_response_msg_converter(prompt: Message):
    msgs = []
    for block in prompt.content:
        if isinstance(block, Text):
            t = "output_text" if prompt.role == "assistant" else "input_text"
            content = { "type": t, "text": block.text }
            if len(msgs) == 0 or "content" not in msgs[-1]:
                msgs.append({
                    "role": "developer" if prompt.role == "system" else prompt.role,
                    "content": [content]
                })
            else:
                msgs[-1]["content"].append(content)
        elif isinstance(block, Thinking):
            # Nothing is stored on OpenAI's side (store=False), so a reasoning item can only be sent back
            # with its encrypted content. Thinking without it (e.g. from another vendor) is left out.
            if block.id and block.signature:
                msgs.append({
                    "type": "reasoning",
                    "id": block.id,
                    "summary": [{"type": "summary_text", "text": text} for text in block.summary],
                    "encrypted_content": block.signature
                })
        elif isinstance(block, ToolCall):
            msgs.append({"call_id": block.id, "type": "function_call", "name": block.name, "arguments": json.dumps(block.arguments)})

    if any(isinstance(block, ToolCall) for block in prompt.content):
        toolcalls: list[ToolCall] = list(filter(lambda b: isinstance(b, ToolCall), prompt.content))
        for tool in toolcalls:
            msgs.append({
                "type": "function_call_output",
                "call_id": tool.id,
                "output": json.dumps(tool.result)
            })
    return msgs


class OpenAIResponsesGenerator(Generator):
    def __init__(self,
        api_key: str = os.getenv("OPENAI_API_KEY"),
        model: str | dict[str, str] = "gpt-5.1",
        timeout: int = 300,
        *args,
        **kwds
    ):
        self.model_name = model
        self._model = AsyncOpenAI(api_key=api_key, timeout=timeout)


    async def __prompt__(self, messages: list[Message], schema: Schema | None = None, tools: list[Tool] | None = None) -> Message:
        prompts = _openai_response_msg_converter(messages)

        text = NOT_GIVEN
        if schema:
            output_format = {
                "type": "json_schema",
                "name": schema.name,
                "schema": schema.schema,
                # The schema is only guaranteed to be followed in strict mode
                "strict": True
            }
            if schema.description:
                output_format["description"] = schema.description
            text = {"format": output_format}

        openai_tools = NOT_GIVEN
        if tools:
            openai_tools = [{
                "type": "function",
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.schema
                } for tool in tools
            ]

        try:
            async with self._model.responses.stream(
                model=self.model_name,
                input=prompts,
                tools=openai_tools,
                text=text,
                # Needed with store=False: reasoning comes back encrypted so it can be sent again on the next request
                include=["reasoning.encrypted_content"],
                store=False
            ) as m:
                # get_final_response() raises when a response ends incomplete or failed, so the last event is read here
                response = None
                async for event in m:
                    if event.type in ("response.completed", "response.incomplete", "response.failed"):
                        response = event.response

                if response is None:
                    raise RuntimeError(f"OpenAI model {self.model_name} ended its stream without a response")

                # Failed Response
                if response.status == "failed":
                    if response.error and response.error.code == "rate_limit_exceeded":
                        raise RateLimitError()
                    raise RuntimeError(f"OpenAI model {self.model_name} failed to respond: {response.error.message if response.error else 'no error given'}")

                content = []
                for message in response.output:
                    if message.type == "message":
                        # Notes the model writes before its answer would end up in front of the JSON
                        if schema and getattr(message, "phase", None) == "commentary":
                            continue
                        for block in message.content:
                            # Refusal
                            if block.type == "refusal":
                                raise StopGeneration(block.refusal)
                            if block.type == "output_text":
                                content.append(Text(block.text))
                    # Tool Call (in a response that was cut off, the arguments can be incomplete)
                    elif message.type == "function_call" and response.status == "completed":
                        content.append(ToolCall(id=message.call_id, name=message.name, arguments=json.loads(message.arguments)))
                    elif message.type == "reasoning":
                        content.append(Thinking(message.encrypted_content, message.id, [part.text for part in message.summary]))

                # Unfinished Response
                if response.status == "incomplete":
                    reason = response.incomplete_details.reason if response.incomplete_details else None
                    if reason == "content_filter":
                        raise StopGeneration(f"OpenAI model {self.model_name} refused to respond to this request")
                    if reason == "max_output_tokens":
                        raise MaxTokenLimitError(Message("assistant", content))
                    raise RuntimeError(f"OpenAI model {self.model_name} stopped before finishing its response ({reason})")

                return Message("assistant", content)

        except OpenAIRateLimitError:
            raise RateLimitError()