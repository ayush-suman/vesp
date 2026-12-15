from __future__ import annotations
from typing import Self
import uuid

from vespwood._utils import format_map
from vespwood._format_object import FormatKeys
from vespwood.tag import Tag
from vespwood.types.hooks import HooksList
from vespwood.types.params import Params
from vespwood.types.saves import Saves
from vespwood.types.schema import SchemaInfo
from vespwood.types.tools import ToolsList
from vespwood.types.validators import ValidatorsList
from vespwood_generator.blocks import Block, Image, File, ToolCall
from vespwood_generator.blocks.text import Text
from vespwood_generator.structured import Structured
from vespwood_generator.message import Message
from vespwood_generator.types.role import Role


class PromptUnit(Message):
    __slots__ = "_id", "_tag", "_params", "_schema", "_tools", "_hooks", "_validators", "_saves"
    
    def __init__(
        self, 
        id: uuid.UUID,
        *,
        role: Role, 
        content: str | Block | list[str | Block] | Structured | None = None, 
        params: Params | None = None, 
        schema: SchemaInfo | None = None, 
        tools: ToolsList | None = None,
        hooks: HooksList | None = None,
        validators: ValidatorsList | None = None,
        saves: Saves | None = None,
        tag: str | None = None,
        static: bool = False
    ):
        self._id: uuid.UUID = id
        self._params: Params | None = params
        self._schema: SchemaInfo | None = schema
        self._tools: ToolsList | None = tools
        self._hooks: HooksList | None = hooks
        self._validators: ValidatorsList | None = validators
        self._saves: Saves | None = saves
        self._tag: Tag | None = Tag(tag) if tag else None 
        super().__init__(role, content, static)


    @classmethod
    def load_from_dict(cls, id: uuid.UUID, data: dict):
        def convert(content: str | dict) -> str | dict:
            if isinstance(content, str):
                return content.strip()
            elif isinstance(content, dict):
                if "text" in content:
                    return Text(content["text"], static=content.get("static", False))
                if "image" in content:
                    return Image(**content["image"], static=content.get("static", False))
                elif "file" in content:
                    return File(**content["file"], static=content.get("static", False))
                elif "structured" in content:
                    return content["structured"]  
                elif "tool" in content:
                    return ToolCall(**content["tool"], static=content.get("static", False))
        
        role = None
        content = None
        
        roles = ["user", "system", "assistant"]
        for r in roles:
            if r in data:
                content = data.get(r)
                if content:
                    if isinstance(content, list):
                        content = list(map(convert, content))
                    else:
                        content = [convert(content)]
                role = r
                break

        params = data.get("params")
        schema = data.get("schema")
        print(data.get("tools"))
        tools = data.get("tools")
        hooks = data.get("hooks")
        validators = data.get("validators")
        saves = data.get("saves")
        tag = data.get("tag")
        prompt = cls(
            id,
            role=role,
            content=content, 
            params=params, 
            schema=schema, 
            tools=tools, 
            hooks=hooks, 
            validators=validators, 
            saves=saves,
            tag=tag
        )
        return prompt

    
    def update_content(self, content: str | Block | list[str | Block] | Structured | None):
        if content is None:
            self._content = None
        if isinstance(content, str):
            content = Text(content)
        if isinstance(content, (Text, ToolCall, Image, File)):
            if isinstance(content, str):
                content = Text(content)
            self._content = [content]
        elif isinstance(content, Structured):
            self._content = content
        elif isinstance(content, list):
            self._content = [Text(c) if isinstance(c, str) else c for c in content]
        

    def indexed(self, idx) -> Self:
        indexed_msg = super().indexed(idx)
        self = PromptUnit(
            indexed_msg._id, 
            role=indexed_msg._role, 
            content=indexed_msg._content, 
            params=self._params, 
            schema=self._schema, 
            tools=self._tools, 
            hooks=self._hooks, 
            validators=self._validators, 
            saves=self._saves, 
            tag=self._tag
        )
        if self.is_tagged:
            self._tag = self._tag.indexed(idx)
        return self

    def copy(self):
        prompt = PromptUnit(
            self._id,
            role=self._role, 
            content=self._content.copy() if self._content else None, 
            params=self._params.copy() if self._params else None,
            schema=self._schema.copy() if isinstance(self._schema, dict) else self._schema,
            tools=self._tools.copy() if self._tools else None,
            hooks=self._hooks.copy() if self._hooks else None,
            validators=self._validators.copy() if self._validators else None,
            saves=self._saves.copy() if self._saves else None,
            tag=self._tag.copy() if self._tag else None
        )
        return prompt

    
    def __copy__(self):
        return self.copy()

    
    def hydrate(self, format_keys: FormatKeys) -> PromptUnit:
        prompt = self.copy()
        prompt_mapping = format_keys.get_params(self._params or [])
        if prompt._content: 
            content = []
            for block in prompt._content:
                if isinstance(block, str):
                    block = format_map(block, prompt_mapping)
                content.append(block)
            prompt._content = content
        if prompt._hooks:
            hooks = []
            for hook in prompt._hooks:
                if isinstance(hook, str):
                    hooks.append(format_map(hook, prompt_mapping))
                else:
                    _hook = { "name": format_map(hook["name"], prompt_mapping) }
                    if "args" in hook:
                        _hook["args"] = {}
                        for k, v in hook["args"].items():
                            _k = format_map(k, prompt_mapping)
                            _v = format_map(v, prompt_mapping) if isinstance(v, str) else v
                            _hook["args"][_k] = _v
                    if "structure" in hook:
                        if isinstance(hook["structure"], str):
                            _hook["structure"] = format_map(hook["structure"], prompt_mapping)
                        else:
                            _hook["structure"] = hook["structure"]
                    _hook.update({k: v for k, v in hook.items() if k not in ("name, args", "structure")})
                    hooks.append(_hook)
            prompt._hooks = hooks
        if prompt._tools:
            tools = []
            for tool in prompt._tools:
                if isinstance(tool, str):
                    tools.append(format_map(tool, prompt_mapping))
                else: 
                    _tool = { "name": format_map(tool["name"], prompt_mapping) }
                    if "args" in tool:
                        _tool["args"] = {}
                        for k, v in tool["args"].items():
                            _k = format_map(k, prompt_mapping)
                            _v = format_map(v, prompt_mapping) if isinstance(v, str) else v
                            _tool["args"][_k] = _v
                    if "structure" in tool:
                        if isinstance(tool["structure"], str):
                            _tool["structure"] = format_map(tool["structure"], prompt_mapping)
                        else:
                            _tool["structure"] = tool["structure"]
                    _tool.update({k: v for k, v in tool.items() if k not in ("name, args", "structure")})
                    tools.append(_tool)
            prompt._tools = tools
                        
        if prompt._saves:
            prompt._saves = { format_map(key, prompt_mapping): format_map(to, prompt_mapping) for key, to in prompt._saves.items() }
        return prompt


    @property
    def id(self):
        return self._id.hex

    @property
    def params(self):
        return self._params

    @property
    def schema(self):
        return self._schema
    
    @property
    def hooks(self):
        return self._hooks
    
    @property
    def tools(self):
        return self._tools
    
    @property
    def validators(self):
        return self._validators

    @property
    def saves(self):
        return self._saves

    @property
    def is_tagged(self) -> bool:
        return self._tag
    
    @property
    def tag(self) -> Tag | None:
        return self._tag
