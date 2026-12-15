from __future__ import annotations
from pathlib import Path

class File:
    __slots__ = "_id", "_url", "_filename", "_data"

    _id: str | None
    _url: str | None
    _data: str | bytes | None

    def __init__(self, id: str | None = None, filename: str | None = None, url: str | None = None, local: str | None = None, data: str | bytes | None = None, *, static: bool = False):
        self._id = id
        self._filename = filename
        self._url = url
        self._data = data
        if local:
            self._filename = Path(local).name
            self._data = open(local, "rb").read()
        self._static = static

    @property
    def static(self) -> bool:
        return self._static

    def copy(self) -> File:
        return File(id=self._id, filename=self._filename, url=self._url, data=self._data)