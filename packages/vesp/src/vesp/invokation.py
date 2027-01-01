from __future__ import annotations
from abc import abstractmethod
import asyncio
import inspect
from typing import Any, Awaitable, Callable, Literal, TypeVar, Generic, TypedDict, Self
import uuid
from vesp._utils.invoke_funcs import invoke_funcs
from vesp.errors import InvalidStateError
from vespwood.run import Run, RunRestoreData, RunState


_O = TypeVar("_O")
_N = TypeVar("_N")

class OutputRestoreData(TypedDict):
    run: RunRestoreData
    state: Literal["RUN", "POST_RUN", "OUTPUT", "ERROR"]
    output: Any | None = None
    error: Exception | None = None

class InvokationRestoreData(TypedDict):
    id: str
    args: tuple[Any]
    kwargs: dict[str, Any]
    outputs: list[OutputRestoreData]
    state: Literal["FERTILE", "STERILE"]


class Invokation(Awaitable[list[_O | None]], Generic[_O]):
    def __init__(self, args: tuple, kwargs: dict[str, Any]):
        self._id: str = uuid.uuid4().hex
        self._runs: list[Run] = []
        self._outputs: list[asyncio.Future[_O]] = []
        self._args = args
        self._kwargs = kwargs
        self._future: asyncio.Future = asyncio.get_event_loop().create_future()
        
        self._completion_promised: bool = False

        self._on_output_promise_callbacks: list[Callable[[Awaitable[_O]], None]] = []
        self._on_output_callbacks: list[Callable[[_O], None]] = []
        self._on_complete_promise_callbacks: list[Callable[[], None]] = []
        self._on_complete_callbacks: list[Callable[[list[_O]], None]] = []

        self._combined_future: asyncio.Future[list[_O]] = asyncio.Future()


    @classmethod
    def from_restore_data(cls, restore_data: InvokationRestoreData) -> Self:
        self = cls(restore_data["args"], restore_data["kwargs"])
        self._id = restore_data["id"]
        for output_data in restore_data["outputs"]:
            if output_data["state"] == "OUTPUT":
                output_future = asyncio.get_event_loop().create_future()
                self._outputs.append(output_future)
                output_future.set_result(output_data["output"])
            elif output_data["state"] == "ERROR":
                output_future = asyncio.get_event_loop().create_future()
                self._outputs.append(output_future)
                output_future.set_result(output_data["error"])
        if restore_data["state"] == "COMPLETED":
            self.promise_complete()
        return self


    @property
    def id(self) -> str:
        return self._id

    @property
    def runs(self) -> list[Run]:
        return self._runs


    @property
    def args(self) -> tuple[Any]:
        return self._args


    @property
    def kwargs(self) -> dict[str, Any]:
        return self._kwargs


    @abstractmethod
    def post_run_callback(self, post_run_args: dict[str, Any]) -> _O | Awaitable[_O]:
        ...


    def promise_output(self, run: Run):
        if self._completion_promised and len(self._runs) >= len(self._outputs):
            raise InvalidStateError("Can not promise new output once completion promised")
        self._runs.append(run)
        if run.state != RunState.COMPLETED or run.state != RunState.ERROR:
            output_future = asyncio.get_event_loop().create_future()
            self._outputs.append(output_future)
            
            async def on_run_complete(args: dict[str, Any] | None):
                if args is None: output_future.set_result(None)
                try:
                    result = self.post_run_callback(args)
                    if inspect.isawaitable(result):
                        result = await result
                    output_future.set_result(result)
                    await invoke_funcs(self._on_output_callbacks, result, run)
                except Exception as e:
                    output_future.set_exception(e)
            run.add_on_complete_callback(lambda: on_run_complete(run.stashed_args))

            async def on_run_error(e):
                output_future.set_exception(e)
            run.add_on_error_callback(on_run_error)
            asyncio.create_task(invoke_funcs(self._on_output_promise_callbacks, output_future))


    def promise_complete(self):
        if self._completion_promised:
            raise InvalidStateError("Completion already promised")
        self._completion_promised = True
        async def schedule_callback():
            try:
                outputs = await asyncio.gather(*self._outputs)
                await invoke_funcs(self._on_complete_callbacks, outputs)
                self._combined_future.set_result(outputs)
            except Exception as e:
                self._combined_future.set_exception(e)
        asyncio.create_task(schedule_callback())


    def pause(self) -> bool:
        result = False
        for run in self._runs:
            result |= run.pause()
        return result


    def cancel(self) -> bool:
        result = False
        for run in self._runs:
            result |= run.cancel()
        return result


    def resume(self) -> bool:
        for run in self._runs:
            if run.paused(): run.resume()

        
    def add_on_complete_promise_callback(self, callback: Callable[[], None]):
        self._on_complete_promise_callbacks.append(callback)


    def add_on_complete_callback(self, callback: Callable[[list[_O]], None]):
        self._on_complete_callbacks.append(callback)


    def add_on_output_promise_callback(self, callback: Callable[[Awaitable[_O], None]]):
        self._on_output_promise_callbacks.append(callback)


    def add_on_output_callback(self, callback: Callable[[_O, Run], None]):
        self._on_output_callbacks.append(callback)


    def __await__(self):
        return self._combined_future.__await__()


