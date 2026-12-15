from __future__ import annotations
import asyncio
import inspect

from typing import Any, Callable
from functools import partial
import uuid
from vespwood._utils import get_arg
from vespwood.errors.missing_structure_error import MissingStructureError
from vespwood.errors.missing_hook_error import MissingHookError
from vespwood.errors.missing_schema_error import MissingSchemaError
from vespwood.errors.missing_tool_error import MissingToolError
from vespwood.errors.missing_validator_error import MissingValidatorError
from vespwood.executors.executor import Executor
from vespwood.interceptor import Interceptor
from vespwood.prompt_hook import PromptHook
from vespwood.prompt_structure.prompt_structure import PromptStructure
from vespwood.tools.hook_tool import HookTool
from vespwood.prompt_structure.prompt_unit import PromptUnit
from vespwood.tools.prompt_tool import PromptTool
from vespwood.validator import Validator
from vespwood_generator import (
    Message,
    File, Image, ToolCall,
    Role,
    Block,
    Schema, Tool
)
from vespwood.tag import Tag
from vespwood.hook import Hook

from vespwood.types import (
    Saves
)
from vespwood_generator.structured import Structured
from vespwood_generator.errors.stop_generation import StopGeneration
from vespwood_generator.generator import Generator

class _Prompt(Message):
    __slots__ = "_id", "_tag", "_schema", "_tools", "_hooks", "_validators", "_saves", "_hooks_args", "_tools_args", "_validators_args", "_errors"
    def __init__(self, 
        id: uuid.UUID,
        *,
        role: Role, 
        content: Block | list[Block] | Structured | None = None, 
        schema: Schema | None = None, 
        tools: list[Tool] = [],
        hooks: list[Hook] = [],
        validators: list[Validator] = [],
        saves: Saves | None = None,
        tag: str | None = None
    ):
        self._id: uuid.UUID = id
        self._schema: Schema | None = schema
        self._tools: list[Tool] = tools
        self._hooks: list[Hook] = hooks
        self._validators: list[Validator] = validators
        self._saves: Saves | None = saves
        self._tag: Tag = Tag(tag)
        self._hooks_args = {}
        self._tools_args = {}
        self._validators_args = {}
        self._errors = []
        super().__init__(role, content)

    @staticmethod
    def from_prompt_unit(
        prompt_unit: PromptUnit, 
        *, 
        executor: Executor,
        schemas: list[Schema] = [], 
        tools: list[Tool] = [], 
        hooks: list[Hook] = [], 
        validators: list[Validator] = [],
        structures: list[PromptStructure] = [],
        
    ) -> _Prompt:
        schemas_map: dict[str, Schema] = { s.name: s for s in schemas }
        tools_map: dict[str, Tool] = { t.name: t for t in tools }
        hooks_map: dict[str, Hook] = { h.name: h for h in hooks }
        validators_map: dict[str, Validator] = { v.name: v for v in validators}
        structures_map = { s.name: s for s in structures }
        
        _schema: Schema | None = None
        if prompt_unit.schema:
            if isinstance(prompt_unit.schema, str):
                _schema = schemas_map[prompt_unit.schema]
                if _schema is None:
                    raise MissingSchemaError(prompt_unit.schema)
            else:
                try:
                    _schema = Schema.from_json_schema(
                        prompt_unit.schema["name"], 
                        prompt_unit.schema.get("json_schema"), 
                        description=prompt_unit.schema.get("description"), 
                        schemas=schemas
                    )
                except KeyError as e:
                    raise MissingSchemaError(*e.args)

        _tools: list[Tool] = []
        _tools_args = {}
        if prompt_unit.tools:
            _missing_tools = [] 
            for tool in prompt_unit.tools or []:
                _tool: Tool | None = None
                if isinstance(tool, str):
                    _tool = tools_map.get(tool)
                    if _tool is None:
                        _missing_tools.append(tool)
                        continue
                elif isinstance(tool, dict):
                    if "structure" in tool:
                        structure = None
                        if isinstance(tool["structure"], str):
                            structure = structures_map.get(tool["structure"])
                            if structure is None:
                                raise MissingStructureError(tool["structure"])
                        else:
                            structure = PromptStructure.load_from_dict(uuid.uuid5(uuid.UUID(prompt_unit.id), "tool" + tool["name"]), tool["structure"])
                        _tool = PromptTool(
                            structure=structure,
                            executor=executor,
                            output=tool["output"],
                            name=tool["name"], 
                            description=tool.get("description"), 
                            schema=Schema.from_json_schema(
                                name=tool["schema"]["name"],
                                description=tool["schema"].get("description"),
                                json_schema=tool["schema"]["json_schema"],
                                schemas=schemas
                            )
                        )
                    else:
                        _tool = tools_map.get(tool["name"])
                        if _tool is None:
                            _missing_tools.append(tool["name"])
                            continue
                        _tool = _tool.copy_with(
                            description=tool.get("description"), 
                            schema=Schema.from_json_schema(
                                name=tool["schema"]["name"],
                                description=tool["schema"].get("description"),
                                json_schema=tool["schema"]["json_schema"],
                                schemas=schemas
                            ) if "schema" in tool else None)
                    if "args" in tool:
                        _tools_args[tool["name"]] = tool["args"]
                _tools.append(_tool)
            if _missing_tools:
                raise MissingToolError(*_missing_tools)

        _hooks: list[Hook] = []
        _hooks_args = {}
        if prompt_unit.hooks:
            _missing_hooks = []
            for hook in prompt_unit.hooks:
                _hook: Hook | None = None
                if isinstance(hook, str):
                    _hook = hooks_map.get(hook)
                    if _hook is None:
                        _missing_hooks.append(hook)
                        continue
                elif isinstance(hook, dict):
                    if "structure" in hook:
                        structure = None
                        if isinstance(hook["structure"], str):
                            structure = structures.get(hook["structure"]) 
                            if structure is None:
                                raise MissingStructureError(hook["structure"])
                        else:
                            structure = PromptStructure.load_from_dict(uuid.uuid5(uuid.UUID(prompt_unit.id), "hook" + hook["name"]), hook["structure"])
                        _hook = PromptHook(
                            structure=structure,
                            executor=executor,
                            output=hook["output"],
                            name=hook["name"], 
                            description=hook.get("description"), 
                            schema=Schema.from_json_schema(
                                name=hook["schema"]["name"],
                                description=hook["schema"].get("description"),
                                json_schema=hook["schema"]["json_schema"],
                                schemas=schemas
                            )
                        )
                    else:
                        _hook = hooks_map.get(hook["name"])
                        if _hook is None:
                            _missing_hooks.append(hook["name"])
                            continue
                    if "args" in hook:
                        _hooks_args[hook["name"]] = hook["args"]
                _hooks.append(_hook)
            if _missing_hooks:
                raise MissingHookError(*_missing_hooks)

        _validators: list[Validator] = []
        _validators_args = {}
        if prompt_unit.validators:
            _missing_validators = []
            for validator in prompt_unit.validators:
                _validator = None
                if isinstance(validator, str):
                    _validator = validators_map.get(validator)
                    if _validator is None:
                        _missing_validators.append(validator)
                        continue
                elif isinstance(validator, dict):
                    _validator = validators_map.get(validator["name"])
                    if _validator is None:
                        _missing_validators.append(validator["name"])
                        continue
                    if "args" in validator:
                        _validators_args[validator["name"]] = validator["args"]
                _validators.append(_validator)
            if _missing_validators:
                raise MissingValidatorError(*_missing_validators)
        
        self = _Prompt(
            uuid.UUID(prompt_unit.id), 
            role=prompt_unit.role, 
            content=prompt_unit.content, 
            schema=_schema, 
            tools=_tools, 
            hooks=_hooks, 
            validators=_validators, 
            saves=prompt_unit.saves, 
            tag=prompt_unit.tag
        )
        self._hooks_args = _hooks_args
        self._tools_args = _tools_args
        return self
    

    def copy(self) -> _Prompt:
        print("Copying prompt", self._tools)
        return _Prompt(
            self._id,
            role=self._role, 
            content=self._content.copy() if self._content else None, 
            params=self._params.copy() if self._params else None,
            schema=self._schema.copy() if isinstance(self._schema, dict) else self._schema,
            tools=self._tools.copy() if self._tools else None,
            hooks=self._hooks.copy() if self._hooks else None,
            validators=self._validators.copy() if self._validators else None,
            saves=self._saves.copy() if self._saves else None,
            tag=self._tag.copy() if self._tag else None,

        )
    
    def __copy__(self) -> _Prompt:
        return self.copy()


    @property
    def id(self) -> str:
        return self._id.hex

    @property
    def schema(self) -> Schema | None:
        return self._schema
    
    @property
    def hooks(self) -> list[Hook]:
        return self._hooks
    
    @property
    def tools(self) -> list[Tool]:
        return self._tools
    
    @property
    def validators(self) -> list[Validator]:
        return self._validators

    @property
    def saves(self):
        return self._saves

    @property
    def tag(self):
        return self._tag
    
    @property
    def is_tagged(self) -> bool:
        return self._tag

    @property
    def errors(self) -> list[Exception]:
        return self._errors

    @property
    def stop_generation(self) -> bool:
        return any(isinstance(e, StopGeneration) for e in self._errors)
    

    async def _invoke_hooks(self, generator_factory: Callable[[], Generator], args: dict[str, Any], interceptors: list[Interceptor] = []) -> dict[str, Any]:
        new_args = {}
        for hook in self.hooks:
            if isinstance(hook, PromptHook) and not hook.has_executor:
                hook = partial(hook, generator_factory, interceptors)
            hook_args = self._hooks_args.get(hook.name, {})
            constructed_args = {}
            for k, v in hook_args.items():
                constructed_args[k] = v.get("value") if isinstance(v, dict) else args.get(v)
            combined_args = args | constructed_args
            hook = hook.suppliment(**combined_args)
            returned_args = await hook(self)
            if returned_args: 
                new_args.update(returned_args)
                args.update(returned_args)
        return new_args


    async def _invoke_tools(self, generator_factory: Callable[[], Generator], args: dict[str, Any], interceptors: list[Interceptor] = []) -> dict[str, Any]:
        new_args = {}
        tasks = []
        print(self._tools)
        _tool_map = { t.name: t for t in self._tools }
        print(_tool_map)
        for block in self.content:
            if isinstance(block, ToolCall) and block.result is None:
                # TODO: Decide whether to store tools as list or dict
                tool = _tool_map.get(block.name)
                if tool is None:
                    raise MissingToolError(block.name)
                tool_args = self._tools_args.get(tool.name, {})
                constructed_args = {}
                for k, v in tool_args.items():
                    constructed_args[k] = v.get("value") if isinstance(v, dict) else args.get(v)
                combined_args = block.arguments | constructed_args
                # Calling Hook Part
                if isinstance(tool, HookTool):
                    merged_args = args | combined_args
                    hook = tool.hook.suppliment(**merged_args)
                    returned_args = await hook(self)
                    if returned_args:
                        new_args.update(returned_args)
                        args.update(returned_args)
                elif isinstance(tool, PromptTool):
                    tool = partial(tool, generator_factory, interceptors)
                # Tool Call
                try:
                    result = tool(**combined_args)
                    if result and inspect.isawaitable(result):
                        task = asyncio.create_task(result)
                        task.add_done_callback(lambda t, b=block: b.add_result(t.result()))
                        tasks.append(task)
                    else:
                        block.add_result(result)
                except Exception as e:
                    self._errors.append(e)
        await asyncio.gather(*tasks)
        return new_args

    @property
    def _saved_args(self) -> dict[str, Any]:
        new_args = {}
        if self.schema:
            payload = self.schema.load(self.content)
            if self._saves:
                for key in self._saves:
                    new_args.update({self._saves[key]: get_arg(payload, key)})
        if self.is_tagged:
            if isinstance(self.content, Structured):
                print("Adding ", self.content, "for tag", self.tag)
                new_args.update({ self.tag: self.content })
            else:
                content = [block.json if isinstance(block, ToolCall) else block for block in self.content]
                new_args.update({ self.tag: content })
        return new_args

    async def _validate_against(self, response: Message, args: dict[str, Any]) -> tuple[Message, Callable[[Message, Message], Message], Validator] | None:
        for validator in self._validators:
            combined_args = args | self._validators_args.get(validator.name, {})
            validator = validator.suppliment(**combined_args)
            result = await validator(response)
            if result:
                message, merge_func = result
                return message, merge_func, validator

    async def load_message(self, response: Message, args: dict[str, Any]) -> tuple[Message, Callable[[Message, Message], Message], Validator] | None:
        error = await self._validate_against(response, args)
        if error: return error
        self._content = response.content

    async def invoke(self, generator_factory: Callable[[], Generator], args: dict[str, Any], interceptors: list[Interceptor] = []) -> dict[str, Any]:
        new_args = await self._invoke_tools(generator_factory, args, interceptors=interceptors)
        new_args.update(self._saved_args)
        new_args.update(await self._invoke_hooks(generator_factory, args | new_args, interceptors=interceptors))
        return new_args

    
