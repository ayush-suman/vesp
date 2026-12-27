from abc import abstractmethod
import asyncio
from enum import Enum
from typing import Any, Awaitable, Callable, Generic, Literal, Self, TypeVar, TypedDict
import uuid
from vespwood.errors import InvalidStateError
from vespwood._utils import invoke_funcs
from copy import deepcopy

class RunRestoreData(TypedDict):
    id: str
    args: dict[str, Any]
    extras: dict[str, Any]
    state: Literal["RUNNING", "PAUSING", "PAUSED", "RESUMING", "ERROR", "RESTARTING", "CANCELLING", "CANCELLED", "COMPLETED"]
    error: Exception | None = None


class RunState(Enum):
    READY = 0
    RUNNING = 1
    PAUSING = 2
    PAUSED = 3
    RESUMING = 4
    ERROR = 5
    RESTARTING = 6
    CANCELLING = 7
    CANCELLED = 8
    COMPLETED = 9
    


class Run(Awaitable[dict[str, Any] | None]):
    def __init__(self, args: dict[str, Any], *, extras: dict[str, Any] = {}):
        self._id = uuid.uuid7().hex
        self._on_response_callbacks: list[Callable[[dict[str, Any]], None | Awaitable[None]]] = []
        self._on_restart_callbacks: list[Callable[[dict[str, Any]], None | Awaitable[None]]] = []
        self._on_pause_callbacks: list[Callable[[dict[str, Any], dict[str, Any]], None | Awaitable[None]]] = []
        self._on_resume_callbacks: list[Callable[[dict[str, Any], dict[str, Any]], None | Awaitable[None]]] = []
        self._on_cancel_callbacks: list[Callable[[dict[str, Any], dict[str, Any]], None | Awaitable[None]]] = []
        self._on_retry_callbacks: list[Callable[[dict[str, Any], dict[str, Any]], None | Awaitable[None]]] = []
        self._on_error_callbacks: list[Callable[[Exception, dict[str, Any], dict[str, Any]], None | Awaitable[None]]] = []
        self._on_complete_callbacks: list[Callable[[dict[str, Any]], None]] = []
        self._state: RunState = RunState.READY
        self._lock: asyncio.Lock = asyncio.Lock()
        self._initial_args = deepcopy(args)
        self._stashed_args = args
        self._stashed_extras = extras
        self._future: asyncio.Future[dict[str, Any] | None] = asyncio.get_event_loop().create_future()
        self._task = asyncio.create_task(self.__run__())


    @classmethod
    def from_restore_data(cls, restore_data: RunRestoreData) -> Self:
        instance = cls.__new__(cls)
        instance._id = restore_data["id"]
        instance._on_response_callbacks = []
        instance._on_restart_callbacks = []
        instance._on_pause_callbacks = []
        instance._on_resume_callbacks = []
        instance._on_cancel_callbacks = []
        instance._on_retry_callbacks = []
        instance._on_error_callbacks= []
        instance._on_complete_callbacks = []
        def get_state(state: Literal["RUNNING", "PAUSING", "PAUSED", "RESUMING", "ERROR", "RESTARTING", "CANCELLING", "CANCELLED", "COMPLETED"]):
            if state == "RUNNING": return RunState.RUNNING
            if state == "PAUSING": return RunState.PAUSING
            if state == "PAUSED": return RunState.PAUSED
            if state == "ERROR": return RunState.ERROR
            if state == "RESUMING": return RunState.RESUMING
            if state == "RESTARTING": return RunState.RESTARTING
            if state == "CANCELLING": return RunState.CANCELLING
            if state == "CANCELLED": return RunState.CANCELLED
            if state == "COMPLETED": return RunState.COMPLETED
        instance._state = get_state(restore_data["state"])
        instance._lock = asyncio.Lock()
        instance._initial_args = deepcopy(restore_data["args"])
        instance._stashed_args = restore_data["args"]
        instance._stashed_extras = restore_data["extras"]
        instance._future = asyncio.get_event_loop().create_future()
        instance._task = None
        if instance._state == RunState.RUNNING:
            instance._task = asyncio.create_task(instance.__run__())
        elif instance._state == RunState.RESUMING:
            instance.resume()
        elif instance._state == RunState.RESTARTING:
            instance.restart()
        elif instance._state == RunState.CANCELLING or instance._state == RunState.CANCELLED:
            instance.cancel()
        elif instance._state == RunState.PAUSING or instance._state == RunState.PAUSED:
            instance.pause()
        elif instance._state == RunState.COMPLETED:
            instance._future.set_result(restore_data["args"])
        elif instance._state == RunState.ERROR:
            instance._future.set_exception(restore_data["error"])


    @property
    def stashed_data(self) -> tuple[dict[str, Any], dict[str, Any]]:
        return self._stashed_args, self._stashed_extras


    async def __run__(self):
        try:
            self._state = RunState.RUNNING
            async for args, extras in self.run(self._stashed_args, extras=self._stashed_extras):
                self._stashed_args = args
                self._stashed_extras = extras
                await invoke_funcs(self._on_response_callbacks, self._stashed_args, self._stashed_extras)
            await invoke_funcs(self._on_complete_callbacks, self._stashed_args)
            self._future.set_result(self._stashed_args)
            print("run complete. invoking on complete callbacks")
        except asyncio.CancelledError as e:
            pass
        except Exception as e:
            print("Error", e)
            self._future.set_exception(e)
            await invoke_funcs(self._on_error_callbacks, e, self._stashed_args, self._stashed_extras)
            self._state = RunState.ERROR

    
    @abstractmethod
    def run(self, args: dict[str, Any], *, extras: dict[str, Any] = {}): ...


    @property
    def state(self) -> RunState:
        return self._state


    @staticmethod
    def _invoke_callbacks(callbacks: list[Callable], *args: tuple[Any]):
        asyncio.create_task(invoke_funcs(callbacks, *args))


    def pause(self) -> bool: 
        if self._state == RunState.CANCELLED: return False
        if self._state == RunState.PAUSED: return False
        if self._state == RunState.COMPLETED or self._state == RunState.ERROR: return False
        async def _pause():
            if self._state == RunState.PAUSED: return True
            self._state = RunState.PAUSING
            async with self._lock:
                if self._task is not None and not self._task.cancelled() and not self._task.done():
                    await self._task.cancel()
            self._state = RunState.PAUSED
            await invoke_funcs(self._on_pause_callbacks, self._stashed_args, self._stashed_extras)
        asyncio.create_task(_pause())
        return True


    def cancel(self) -> bool:
        if self._state == RunState.CANCELLED: return False
        if self._state == RunState.COMPLETED or self._state == RunState.ERROR: return False
        async def _cancel():
            async with self._lock:
                if self._state == RunState.CANCELLED: return
                self._state = RunState.CANCELLING
                self._future.set_result(None)
                if self._task is not None and not self._task.cancelled() and not self._task.done():
                    await self._task.cancel()
                self._state = RunState.CANCELLED
                await invoke_funcs(self._on_cancel_callbacks, self._stashed_args, self._stashed_extras)
        asyncio.create_task(_cancel())
        return True


    def resume(self): 
        async def _resume():
            if self._state == RunState.CANCELLED or self._state == RunState.COMPLETED:
                raise InvalidStateError("Cancelled or completed run can not be resumed")
            if self._state == RunState.ERROR:
                raise InvalidStateError("Run stopped with error. Can not resume.")
            if self._state == RunState.RUNNING: return
            self._state = RunState.RESUMING
            async with self._lock:
                self._task = asyncio.create_task(self.__run__())
                Run._invoke_callbacks(self._on_resume_callbacks, self._stashed_args, self._stashed_extras) 
        asyncio.create_task(_resume())


    def retry(self):
        if self._state != RunState.ERROR:
            raise InvalidStateError("Only run with error can be retried")
        async def _retry():
            async with self._lock:
                self._future = asyncio.get_event_loop().create_future()
                self._task = asyncio.create_task(self.__run__())
                Run._invoke_callbacks(self._on_retry_callbacks, self._stashed_args, self._stashed_extras)
        asyncio.create_task(_retry())


    def restart(self):
        self._state = RunState.RESTARTING
        async def _restart():
            async with self._lock:
                self._future = asyncio.get_event_loop().create_future()
                self._stashed_extras = {}
                self._stashed_args = deepcopy(self._initial_args)
                self._task = asyncio.create_task(self.__run__())
                Run._invoke_callbacks(self._on_restart_callbacks, self._stashed_args)
        asyncio.create_task(_restart())

    def add_on_response_callback(self, on_response_callback: Callable[[dict[str, Any]], None | Awaitable[None]]):
        self._on_response_callbacks.append(on_response_callback)

    def add_on_restart_callback(self, on_restart_callback: Callable[[dict[str, Any]], None | Awaitable[None]]): 
        self._on_restart_callbacks.append(on_restart_callback)


    def add_on_pause_callback(self, on_pause_callback: Callable[[dict[str, Any], dict[str, Any]], None | Awaitable[None]]):
        self._on_pause_callbacks.append(on_pause_callback)


    def add_on_resume_callback(self, on_resume_callback: Callable[[dict[str, Any], dict[str, Any]], None | Awaitable[None]]):
        self._on_resume_callbacks.append(on_resume_callback)


    def add_on_cancel_callback(self, on_cancel_callback: Callable[[dict[str, Any], dict[str, Any]], None | Awaitable[None]]):
        self._on_cancel_callbacks.append(on_cancel_callback)


    def add_on_error_callback(self, on_error_callback: Callable[[Exception, dict[str, Any], dict[str, Any]], None | Awaitable[None]]):
        self._on_error_callbacks.append(on_error_callback)


    def add_on_retry_callback(self, on_retry_callback: Callable[[dict[str, Any], dict[str, Any]], None | Awaitable[None]]):
        self._on_retry_callbacks.append(on_retry_callback)


    def add_on_complete_callback(self, on_complete_callback: Callable[[dict[str, Any]], None | Awaitable[None]]): 
        self._on_complete_callbacks.append(on_complete_callback)


    def __await__(self):
        return self._future.__await__()


    def paused(self) -> bool:
        return self._state == RunState.PAUSED


    def cancelled(self) -> bool:
        return self._state == RunState.CANCELLED

    
    def done(self) -> bool: 
        return self._state == RunState.COMPLETED or self._state == RunState.ERROR

    
    def result(self) -> dict[str, Any]:
        return self._future.result()

    
    def exception(self) -> BaseException | None:
        return self._future.exception()
