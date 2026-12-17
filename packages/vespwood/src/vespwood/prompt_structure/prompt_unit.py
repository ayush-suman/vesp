from __future__ import annotations
from enum import Enum
from typing import Any, Self, overload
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
from vespwood_generator.blocks import Block, Text, Image, File, ToolCall, Thinking
from vespwood_generator.message import Message
from vespwood_generator.types.role import Role

class AwaitedType(Enum):
    REQUIRE_TOOL_RESULT = 1
    REQUIRE_CONTENT = 2


@overload
def block_from_dict(content: str, *, static: bool = False) -> Text: ...
@overload
def block_from_dict(content: dict, *, static: bool = False) -> Block: ...
def block_from_dict(content: str | dict, *, static: bool = False) -> Text | Block:
    if isinstance(content, str):
        return Text(content.strip(), static=static)
    elif isinstance(content, dict):
        if "text" in content:
            return Text(content["text"], static=content.get("static", static))
        if "image" in content:
            return Image(**content["image"], static=content.get("static", static))
        elif "file" in content:
            return File(**content["file"], static=content.get("static", static))
        elif "tool" in content:
            return ToolCall(**content["tool"], static=content.get("static", static))
        elif "thinking" in content:
            return Thinking(**content["thinking"], static=content.get("static", static))


def block_to_dict(block: Block) -> dict[str, Any]:
    if isinstance(block, Text): return { "text": block.text, "static": block.static }
    elif isinstance(block, ToolCall): return { "tool": { "id": block.id, "name": block.name, "arguments": block.arguments, "result": block.result }, "static": block.static }
    elif isinstance(block, Thinking): return { "thinking": { "id": block.id, "summary": block.summary, "signature": block.signature }, "static": block.static }
    elif isinstance(block, File): return { "file": { "id": block.id, "filename": block.filename, "url": block.url, "data": block.data }, "static": block.static }
    elif isinstance(block, Image): return { "image": { "id": block.id, "url": block.url, "data": block.data }, "static": block.static }


class PromptUnit:
    __slots__ = "_id", "_role", "_content", "_tag", "_params", "_schema", "_tools", "_hooks", "_validators", "_saves", "_static"
    
    def __init__(
        self, 
        id: uuid.UUID,
        *,
        role: Role, 
        content: Block | list[Block] | None = None, 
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
        self._role: Role = role
        if content is not None:
            self._content: list[Block] = content if isinstance(content, list) else [content]
        else: 
            self._content = None
        self._schema: SchemaInfo | None = schema
        self._params: Params | None = params
        self._schema: SchemaInfo | None = schema
        self._tools: ToolsList | None = tools
        self._hooks: HooksList | None = hooks
        self._validators: ValidatorsList | None = validators
        self._saves: Saves | None = saves
        self._tag: Tag | None = Tag(tag) if tag else None 
        self._static = static

    @staticmethod
    def load_from_dict(id: uuid.UUID, data: dict):
        role = None
        content = None
        
        roles = ["user", "system", "assistant"]
        for r in roles:
            if r in data:
                content = data.get(r)
                if content:
                    if isinstance(content, list):
                        content = list(map(block_from_dict, content))
                    else:
                        content = block_from_dict(content)
                role = r
                break

        return PromptUnit(
            id,
            role=role,
            content=content, 
            params=data.get("params"), 
            schema=data.get("schema"), 
            tools=data.get("tools"), 
            hooks=data.get("hooks"), 
            validators=data.get("validators"), 
            saves=data.get("saves"),
            tag=data.get("tag"),
            static=data.get("static", False)
        )
        
    def add_from_dict(self, content: list[str | dict ] | None):
        if content is None:
            self._content = None
        content = [block_from_dict(c) for c in content]
        self._content = content
        if self.static: 
            for c in self._content: c.mark_static()


    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "role": self._role,
            "content": [block_to_dict(block) for block in self._content] if self._content else None
        }
        

    def indexed(self, idx) -> Self:
    
        self = PromptUnit(
            uuid.uuid5(self._id, str(idx)), 
            role=self._role, 
            content=[block.copy() for block in self._content] if self._content else None, 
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
        if prompt.content: 
            content = []
            for block in prompt.content:
                if isinstance(block, Text):
                    block = Text(format_map(block.text, prompt_mapping), static=block.static)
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

    def as_message(self) -> Message:
        return Message(self._role, self._content, static=self._static)


    @property
    def id(self):
        return self._id.hex

    @property
    def role(self) -> Role:
        return self._role

    @property
    def content(self) -> list[Block] | None:
        return self._content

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

    @property
    def static(self) -> bool:
        return self._static

    @property
    def is_awaited(self) -> bool:
        if self._content is None or len(self._content) == 0:
            print("Content is None or empty")
            return True
        if any([(isinstance(block, ToolCall) and block.result is None) for block in self._content]):
            print("Tool Call Result pending")
            return True
        return False

    @property
    def awaited_type(self) -> AwaitedType | None:
        if self._content is None or len(self._content) == 0:
            return AwaitedType.REQUIRE_CONTENT
        if any([(isinstance(block, ToolCall) and block.result is None) for block in self._content]):
            return AwaitedType.REQUIRE_TOOL_RESULT
        return None