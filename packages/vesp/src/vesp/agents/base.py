from __future__ import annotations
from abc import abstractmethod
from typing import ParamSpec, TypeVar, Generic
from vesp.invokation import Invokation


I = ParamSpec("I")
O = TypeVar("O")
C = TypeVar("C")
class BaseAgent(Generic[I, O]):
    @abstractmethod
    def __call__(self, *args: I.args, **kwds: I.kwargs) -> Invokation[O]:
        ...