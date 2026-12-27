from __future__ import annotations

from vespwood_generator.blocks.block import Block


class Thinking(Block):
    def __init__(self, signature: str, id: str | None = None, summary: list[str] | str = [], *, static: bool = False):
        self._id = id
        self._summary = summary if isinstance(summary, list) else [summary]
        self._signature = signature
        self._static = static
        
    @property
    def static(self) -> bool:
        return self._static

    @property
    def id(self) -> str | None:
        return self._id

    @property
    def summary(self) -> list[str]:
        return self._summary

    @property
    def signature(self) -> str:
        return self._signature

    def copy(self) -> Thinking:
        return Thinking(self._signature, self._id, self._summary, static=self.static)

    def __repr__(self):
        return f"Thinking: {self.summary}"

    def __str__(self):
        return f"Thinking: {self.summary}"