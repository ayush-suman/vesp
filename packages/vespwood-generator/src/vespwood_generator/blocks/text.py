from __future__ import annotations
from typing import Any

from vespwood_generator.blocks.block import Block


class Text(Block):
    __slots__ = "_text"
    def __init__(self, text: str, *, static: bool = False):
        self._text = text
        self._static = static

    @property
    def text(self) -> str:
        return self._text    

    def copy(self) -> Text:
        return Text(self.text, static=self.static)

    def __eq__(self, value: Text):
        return isinstance(value, Text) and str(self.text) == str(value.text)

    def __repr__(self):
        return self.text

    def __str__(self):
        return self.text