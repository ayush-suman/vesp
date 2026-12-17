from typing import Self


class Block:
    __slots__ = "_static"

    _static: bool

    def __init__(self, static: bool = False):
        self._static = static

    @property
    def static(self) -> bool:
        return self._static

    def mark_static(self):
        self._static = True

    def copy(self) -> Self:
        raise NotImplementedError()
