import json
import os

from openai import NOT_GIVEN, AsyncOpenAI, RateLimitError as OpenAIRateLimitError
from vespwood_generator import (
    message_converter,
    Message, 
    Structured,
    ToolCall, 
    Thinking,
    Generator, 
    Schema, 
    Tool, 
    RateLimitError, 

)


@message_converter
def _openai_response_msg_converter(prompt: Message):
    msgs = []
    if isinstance(prompt.content, Structured):
        return {
            "role": "developer" if prompt.role == "system" else prompt.role,
            "content": [{"type": t, "text": json.dumps(prompt.content)}]
        }
    else:
        for block in prompt.content:
            if isinstance(block, str):
                t = "output_text" if prompt.role == "assistant" else "input_text"
                content = { "type": t, "text": block }
                if len(msgs) == 0 or "content" not in msgs[-1]: 
                    msgs.append({
                        "role": "developer" if prompt.role == "system" else prompt.role, 
                        "content": [content]
                    })
                else:
                    msgs[-1]["content"].append(content)
            elif isinstance(block, Thinking):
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
        content = []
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
        
        output_format = NOT_GIVEN
        if schema:
            output_format = {
                "type": "json_schema", 
                "name": schema.name,
                "schema": schema.schema,
            }
            if schema.description:
                output_format["description"] = schema.description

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
                text={"format": output_format},
                store=False
            ) as m:
                response = await m.get_final_response()
                
                # Unfinished Response
                # if response.stop_reason == "max_tokens" or response.stop_reason == "model_context_window_exceeded":
                #     print("Output token limit exceeded. Continuing generation...")
                #     raise MaxTokenLimitError(assistant_response)
                
                # Tool Call
                r = Message("assistant")
                for message in response.output:
                    if message.type == "message":
                        if schema:
                            text = message.model_dump()["content"][0]["text"]
                            return Message("assistant", Structured(text))
                        else:
                            for block in message.content:
                                if block.type == "output_text":
                                    r.append(block.text)
                    elif message.type == "function_call":
                        r.append(ToolCall(id=message.id, name= message.name, arguments=json.loads(message.arguments)))
                    elif message.type == "reasoning":
                        r.append(Thinking(message.encrypted_content, message.id, [part.text for part in message.summary]))
                        ...

                return r
        
        except OpenAIRateLimitError:
            raise RateLimitError()