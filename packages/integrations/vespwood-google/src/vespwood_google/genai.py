import base64
from typing import Any

from google.genai import Client, errors, types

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


# Finish reasons that mean Gemini withheld the response because of what it contains
REFUSAL_FINISH_REASONS = ("SAFETY", "RECITATION", "LANGUAGE", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "MODEL_ARMOR", "ESCALATION")

ENUM_TYPES = {str: "string", bool: "boolean", int: "integer", float: "number"}


def _with_enum_types(schema: Any) -> Any:
    # Gemini can reject an enum that doesn't state its type ("enum: only allowed for STRING type"),
    # which is how Schematic writes Literal and Enum. Returns a copy with the types filled in.
    if isinstance(schema, list):
        return [_with_enum_types(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    schema = {key: _with_enum_types(value) for key, value in schema.items()}
    if isinstance(schema.get("enum"), list) and "type" not in schema:
        kinds = {type(value) for value in schema["enum"]}
        if len(kinds) == 1 and (kind := kinds.pop()) in ENUM_TYPES:
            schema["type"] = ENUM_TYPES[kind]
    return schema


@message_converter
def _google_genai_msg_converter(message: Message) -> list[types.Content]:
    blocks = message.content or []
    parts: list[types.Part] = []

    # Gemini attaches a thought signature to the part that follows the thoughts and wants it back
    # on that same part. A Thinking block therefore holds the signature of the block after it.
    signature: bytes | None = None
    for block in blocks:
        if isinstance(block, Thinking):
            for summary in block.summary:
                parts.append(types.Part(text=summary, thought=True))
            if block.signature:
                signature = base64.b64decode(block.signature)
            continue

        if isinstance(block, Text):
            part = types.Part(text=block.text)
        elif isinstance(block, ToolCall):
            part = types.Part(function_call=types.FunctionCall(id=block.id, name=block.name, args=block.arguments))
        else:
            continue
        part.thought_signature, signature = signature, None
        parts.append(part)

    if signature:
        # A streamed text response ends with its signature on an empty text part
        parts.append(types.Part(text="", thought_signature=signature))

    contents = []
    if parts:
        # "system" is resolved in __prompt__, Gemini itself only knows "user" and "model"
        contents.append(types.Content(role="model" if message.role == "assistant" else message.role, parts=parts))

    toolcalls: list[ToolCall] = [block for block in blocks if isinstance(block, ToolCall)]
    if toolcalls:
        # All results of a turn go in one user turn, in the order the calls were made
        contents.append(types.Content(role="user", parts=[
            types.Part(function_response=types.FunctionResponse(
                id=tool.id,
                name=tool.name,
                response=tool.result if isinstance(tool.result, dict) else {"result": tool.result}
            )) for tool in toolcalls
        ]))
    return contents


def _blocks_from_parts(parts: list[types.Part]) -> list[Text | Thinking | ToolCall]:
    content = []
    summary: list[str] = []   # streamed pieces of the thought summary
    text: list[str] = []      # streamed pieces of the answer

    def flush_text():
        if any(text):
            content.append(Text("".join(text)))
        text.clear()

    def flush_thinking(signature: str | None = None):
        if summary or signature:
            content.append(Thinking(signature, summary=["".join(summary)] if summary else []))
            summary.clear()

    for part in parts:
        # Kept as base64 text so that Thinking blocks stay JSON serializable
        signature = base64.b64encode(part.thought_signature).decode() if part.thought_signature else None
        if part.thought:
            flush_text()
            summary.append(part.text or "")
            if signature:
                flush_thinking(signature)
        elif part.function_call:
            flush_text()
            flush_thinking(signature)
            call = part.function_call
            content.append(ToolCall(id=call.id, name=call.name, arguments=call.args or {}))
        elif part.text is not None:
            if signature:
                # A part that carries a signature is never merged with its neighbours
                flush_text()
                flush_thinking(signature)
                if part.text:
                    content.append(Text(part.text))
            else:
                flush_thinking()
                text.append(part.text)

    flush_text()
    flush_thinking()
    return content


class GoogleGenAIGenerator(Generator):


    def __init__(self,
        api_key: str | None = None,
        model: str | dict[str, str] = "gemini-3.8-flash",
        timeout: int = 300,
        max_output_tokens: int | None = None,
        thinking_level: str | None = None,
        *args,
        project: str | None = None,
        location: str | None = None,
        **kwds
    ):
        # HttpOptions takes its timeout in milliseconds
        http_options = types.HttpOptions(timeout=timeout * 1000)
        if project:
            self._client = Client(vertexai=True, project=project, location=location, http_options=http_options)
        else:
            # Without api_key the SDK reads GEMINI_API_KEY or GOOGLE_API_KEY from the environment
            self._client = Client(api_key=api_key, http_options=http_options)
        self.model_name = model
        self.max_output_tokens = max_output_tokens
        # "low" | "medium" | "high" (what is accepted depends on the model). Left unset, the model's default is used.
        self.thinking_level = thinking_level
        self._model = self._client.aio


    async def __prompt__(self, messages: list[Message], schema: Schema | None = None, tools: list[Tool] | None = None) -> Message:
        contents = _google_genai_msg_converter(messages)

        # Gemini takes the system prompt separately from the conversation. System messages
        # that come later (e.g. validator feedback) are sent as user turns.
        system_instruction = []
        while contents and contents[0].role == "system":
            system_instruction.extend(contents.pop(0).parts)
        for content in contents:
            if content.role == "system":
                content.role = "user"

        # A trailing model turn is a response that was cut off (see MaxTokenLimitError below),
        # sent back for the model to continue. What is left of it is only a fragment of the
        # JSON, so it can't be constrained to the schema.
        continuing = bool(contents) and contents[-1].role == "model"
        json_output = bool(schema) and not continuing

        google_tools = None
        if tools:
            google_tools = [types.Tool(function_declarations=[
                types.FunctionDeclaration(
                    name=tool.name,
                    description=tool.description,
                    # A tool without arguments is declared without parameters (Gemini can reject an object with no properties)
                    parameters_json_schema=_with_enum_types(tool.schema) if tool.schema.get("properties") else None
                ) for tool in tools
            ])]

        parts: list[types.Part] = []
        finish_reason = None
        finish_message = None
        try:
            async for chunk in await self._model.models.generate_content_stream(
                model=self.model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction or None,
                    tools=google_tools,
                    response_mime_type="application/json" if json_output else None,
                    response_json_schema=_with_enum_types(schema.schema) if json_output else None,
                    max_output_tokens=self.max_output_tokens,
                    thinking_config=types.ThinkingConfig(include_thoughts=True, thinking_level=self.thinking_level),
                    # Tool calls are handed back to the caller, the SDK must not run anything itself
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True)
                )
            ):
                # Refusal (the prompt itself was blocked)
                feedback = chunk.prompt_feedback
                if feedback and feedback.block_reason:
                    reason = feedback.block_reason_message or getattr(feedback.block_reason, "name", feedback.block_reason)
                    raise StopGeneration(f"Google model {self.model_name} refused to respond to this request: {reason}")

                if not chunk.candidates:
                    continue
                candidate = chunk.candidates[0]
                if candidate.content and candidate.content.parts:
                    parts.extend(candidate.content.parts)
                if candidate.finish_reason:
                    finish_reason = getattr(candidate.finish_reason, "name", candidate.finish_reason)
                    finish_message = candidate.finish_message

        except errors.APIError as e:
            if e.code == 429:
                raise RateLimitError()
            raise

        # Refusal
        if finish_reason in REFUSAL_FINISH_REASONS:
            raise StopGeneration(f"Google model {self.model_name} refused to respond to this request: {finish_message or finish_reason}")

        content = _blocks_from_parts(parts)

        # Unfinished Response
        # (CONTINUATION is normally followed up by the SDK itself and only surfaces when it can't)
        if finish_reason in ("MAX_TOKENS", "CONTINUATION"):
            # Tool calls are left out because a turn with tool calls can't be continued.
            # The model issues them again when the response is continued.
            raise MaxTokenLimitError(Message("assistant", [block for block in content if not isinstance(block, ToolCall)]))

        if finish_reason != "STOP":
            detail = f": {finish_message}" if finish_message else ""
            raise RuntimeError(f"Google model {self.model_name} stopped before finishing its response (finish_reason: {finish_reason}){detail}")

        return Message("assistant", content)