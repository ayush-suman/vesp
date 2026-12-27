from __future__ import annotations
from pathlib import Path
from typing import Any, overload

from vespwood_generator.blocks.block import Block

class File(Block):
    __slots__ = "_id", "_url", "_filename", "_data"

    @overload
    def __init__(self, id: str | None = None, *, filename: str, url: str, static: bool = False): ...
    @overload
    def __init__(self, id: str | None = None, *, filename: str, data: str, static: bool = False): ...
    @overload
    def __init__(self, id: str | None = None, *, filename: str, path: str, static: bool = False): ...  
    def __init__(self, id: str | None = None, *, filename: str, url: str | None = None, path: str | None = None, data: str | bytes | None = None, static: bool = False):
        self._id = id
        self._filename = filename
        self._url = url
        self._data = data
        if path:
            self._filename = Path(path).name
            self._data = open(path, "rb").read()
        super().__init__(static)

    @property
    def id(self) -> str:
        return self._id

    @property
    def filename(self) -> str:
        return self._filename

    @property
    def data(self) -> str:
        return self._data

    @property
    def url(self) -> str:
        return self._url

    def copy(self) -> File:
        return File(id=self._id, filename=self._filename, url=self._url, data=self._data, static=self.static)

    def __repr__(self):
        return f"File: {self.filename}"

    def __str__(self):
        return f"File: {self.filename}"