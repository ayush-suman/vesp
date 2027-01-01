from abc import abstractmethod, ABCMeta
import asyncio
from typing import Any
from vespwood_generator.schematic import Schema, Tool
from vespwood_generator.errors import MaxTokenLimitError, RateLimitError
from vespwood_generator.message import Message


class GeneratorClass(ABCMeta):
    def __call__(self, *args, **kwds):
        return super().__call__(*args, **kwds)


class Generator(metaclass=GeneratorClass):
    def __init__(self, *args, **kwargs): 
        ...
        
        
    @abstractmethod
    async def __prompt__(self, 
        messages: list[Message], 
        schema: Schema | None = None,
        tools: list[Tool] | None = None
    ) -> Message: ...


    async def get_response(
        self, 
        messages: list[Message], 
        args: dict[str, Any], 
        schema: Schema | None, 
        tools: list[Tool] | None, 
        continue_on_max_token: bool = True, 
        retry_on_rate_limit: bool = True, 
        retry_with_delay: int = 0
    ) -> Message:
        try:
            response = await self.__prompt__(messages, schema, tools)
            if schema: response.load_structured()
            return response
        except MaxTokenLimitError as e:
            print("Output token limit exceeded.")
            if continue_on_max_token:
                print("Continuing generation...")
                remaining_response: Message = await self.get_response(
                    messages=[*messages, e.response],
                    args=args,
                    tools=tools,
                    schema=schema,
                    continue_on_max_token=continue_on_max_token,
                    retry_on_rate_limit=retry_on_rate_limit,
                    retry_with_delay=retry_with_delay
                )
                response = Message(role=e.response.role, content=e.response.content + remaining_response.content)
                if schema: response.load_structured()
                return response
            raise e
        except RateLimitError as e:
            if retry_on_rate_limit:
                await asyncio.sleep(retry_with_delay)
                response = await self.get_response(
                    messages=messages,
                    args=args,
                    tools=tools,
                    schema=schema,
                    continue_on_max_token=continue_on_max_token,
                    retry_on_rate_limit=retry_on_rate_limit,
                    retry_with_delay=retry_with_delay
                )
                if schema: response.load_structured()
                return response