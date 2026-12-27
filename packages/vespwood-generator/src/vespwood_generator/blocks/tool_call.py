from __future__ import annotations
import copy
import json
from typing import Any

from vespwood_generator.blocks.block import Block


class ToolCall(Block):
    __slots__ = "_id", "_name", "_arguments", "_result"

    @property
    def id(self) -> str:
        return self._id or f"id_{hash(self)}"
    
    @property
    def name(self) -> str:
        return self._name
    
    @property
    def arguments(self) -> dict[str, Any]:
        return self._arguments
    
    @property
    def result(self) -> Any:
        return self._result

    def __init__(self, *, id: str | None = None, name: str, arguments: dict[str, Any], result: Any = None, static: bool = False):
        self._id = id
        self._name = name
        self._arguments = arguments
        self._result = result
        super().__init__(static)

    def add_result(self, result: Any):
        if self.result:
           raise ValueError("Result already set for tool", self._name) 
        self._result = result

    def copy(self) -> ToolCall:
        return ToolCall(
            id=self.id,
            name=self.name,
            arguments=self._arguments.copy(),
            result=copy(self.result) if self.result is not None else None,
            static=self.static
        )

    def __repr__(self):
        return f"Tool: {self.name}({self.arguments}) -> {self.result}"

    def __str__(self):
        return f"Tool: {self.name}({self.arguments}) -> {self.result}"