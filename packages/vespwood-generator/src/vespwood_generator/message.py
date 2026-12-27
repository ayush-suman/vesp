from __future__ import annotations
from enum import Enum
import json
from typing import Any, TypeVar, Generic
import uuid
from vespwood_generator.blocks import Block, ToolCall
from vespwood_generator.blocks.text import Text
from vespwood_generator.schematic.schema import Schema
from vespwood_generator.schematic.tool import Tool
from vespwood_generator.types import Role



T = TypeVar("T")
class Message:
    __slots__ = "_role", "_content", "_structured", "_static"

    def __init__(self, 
        role: Role, 
        content: Block | list[Block] | None = None,
        *,
        static: bool = False
    ):
        self._role = role
        if isinstance(content, Block): content = [content]
        self._content = content
        self._static = static
        if self._static: 
            for c in self._content: c.mark_static()
        self._structured = None

    def load_structured(self) -> None:
        self._structured = json.loads(
            "".join(
                [block.text for block in self._content if isinstance(block, Text)]
            )
        )
        
    @property
    def role(self) -> Role:
        return self._role

    @property
    def content(self) -> list[Block] | None:
        return self._content

    @property
    def structured(self) -> Any | None:
        return self._structured

    @property
    def static(self) -> bool:
        return self._static

    def update_content_from(self, message: Message):
        self._content = message.content
        self._structured = message.structured
        if self._static: 
            for c in self._content: c.mark_static()


    def copy(self) -> Message:
        return Message(self._role, self._content.copy(), self._static)


    def get_tool_calls(self, tool: str | Tool) -> list[Block]:
        if isinstance(tool, str):
            return [block for block in self.content if isinstance(block, ToolCall) and block.name == tool]
        return [block for block in self.content if block.name == tool.name]


    def __repr__(self):
        return f"{self.role}: {self.content}"

    def __str__(self):
        return f"{self.role}: {self.content}"