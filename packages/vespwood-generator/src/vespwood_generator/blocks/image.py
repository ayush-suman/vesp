from __future__ import annotations
from typing import Any, overload

from vespwood_generator.blocks.block import Block


class Image(Block):
    __slots__ = "_id", "_url", "_data"

    @overload
    def __init__(self, id: str | None = None, *, url: str, static: bool = False): ...
    @overload
    def __init__(self, id: str | None = None, *, data: str, static: bool = False): ...
    @overload
    def __init__(self, id: str | None = None, *, path: str, static: bool = False): ...    
    def __init__(self, id: str | None = None, *, url: str | None = None, path: str | None = None, data: str | bytes | None = None, static: bool = False):
        self._id = id
        self._url = url
        self._data = data
        if path:
            self._data = open(path, "rb").read()
        super().__init__(static)

    @property
    def id(self) -> str:
        return self._id

    @property
    def data(self) -> str:
        return self._data

    @property
    def url(self) -> str:
        return self._url

    def copy(self) -> Image:
        return Image(id=self._id, url=self._url, data=self._data, static=self.static)

    def __repr__(self):
        return f"Image: {self.id}"

    def __str__(self):
        return f"File: {self.filename}"
    