from __future__ import annotations
from abc import abstractmethod
import asyncio
import inspect
from typing import Any, Awaitable, Callable, Concatenate, ParamSpec, TypeVar, Protocol, cast
from vesp.invokation import Invokation, InvokationRestoreData
from vespwood.run import Run, RunRestoreData
from vespwood_generator import suppliment
from functools import partial
from vesp.agents import BaseAgent


P = ParamSpec("P")
O_co = TypeVar("O_co", covariant=True)
class AgentLike(Protocol[P, O_co]):
    def prepare_args(self, past_runs: list[Run] | None, *args: P.args, **kwargs: P.kwargs) -> Any:
        ...

    def handle_responses(self, **kwargs: Any) -> O_co | Awaitable[O_co]: 
        ...



I = ParamSpec("I")
O = TypeVar("O")
C = TypeVar("C")
        
class Agent(BaseAgent[Concatenate[Callable[[dict[str, Any]], Run], I], O]):
    @abstractmethod
    def prepare_args(self, past_runs: list[Run] | None, *args: I.args, **kwargs: I.kwargs): 
        ...

    async def on_invoke(self, invokation_id: str, args: tuple[Any], kwargs: dict[str, Any]):
        ...

    async def on_sterile(self, invokation_id: str): 
        ...

    async def on_run(self, invokation_id: str, run_id: str, args: dict[str, Any]) -> None:
        ...

    async def on_response(self, invokation_id: str, run_id: str, args: dict[str, Any], extras: dict[str, Any]) -> None:
        ...

    async def on_pause(self, invokation_id: str, run_id: str) -> None:
        ...

    async def on_resume(self, invokation_id: str, run_id: str) -> None:
        ...

    async def on_complete(self, invokation_id: str, run_id: str) -> None:
        ...

    async def on_error(self, invokation_id: str, run_id: str, exception: Exception) -> None:
        ...

    async def on_cancel(self, invokation_id: str, run_id: str) -> None:
        ...

    async def on_retry(self, invokation_id: str, run_id: str) -> None:
        ...

    async def on_restart(self, invokation_id: str, run_id: str, args: dict[str, Any]) -> None:
        ...


    def handle_responses(self, **kwargs) -> O:
        return kwargs

    async def on_output(self, invokation_id: str, run_id: str, output: O) -> None:
        ...

    def __call__(self: AgentLike[P, O_co], invokable: Callable[[dict[str, Any]], Run], *args: P.args, **kwargs: P.kwargs) -> Invokation[O_co]:
        agent = cast(Agent[P, O_co], self)

        class AgentInvokation(Invokation[O]):
            def post_run_callback(self, post_run_args):
                handle_responses = suppliment(agent.handle_responses, **post_run_args)
                return handle_responses()


        invokation = AgentInvokation(args, kwargs)

        def on_args(prepared_args: dict[str, Any]):
            run = invokable(prepared_args)
            run.add_on_pause_callback(partial(agent.on_pause, invokation.id, run.id))
            run.add_on_resume_callback(partial(agent.on_resume, invokation.id, run.id))
            run.add_on_error_callback(partial(agent.on_error, invokation.id, run.id))
            run.add_on_cancel_callback(partial(agent.on_cancel, invokation.id, run.id))
            run.add_on_retry_callback(partial(agent.on_retry, invokation.id, run.id))
            run.add_on_restart_callback(partial(agent.on_restart, invokation.id, run.id))
            run.add_on_complete_callback(partial(agent.on_complete, invokation, run.id))
            invokation.promise_output(run)
        
        if inspect.isgeneratorfunction(self.prepare_args): 
            generator = self.prepare_args(None, *args, **kwargs)
            for args in generator:
                on_args(args)
            invokation.promise_complete()

        elif inspect.isasyncgenfunction(self.prepare_args): 
            generator = self.prepare_args(None, *args, **kwargs)
            async def drive():
                async for args in generator:
                    on_args(args)
                invokation.promise_complete()
            asyncio.create_task(drive())

        elif inspect.iscoroutinefunction(self.prepare_args):
            prepare_args_task = asyncio.create_task(self.prepare_args(None, *args, **kwargs))
            def on_prepare_args_done(prepared_args_t: asyncio.Task[dict[str, Any]]):
                prepared_args = prepared_args_t.result()
                if isinstance(prepared_args, dict): 
                    on_args(prepared_args)
                else:
                    for a in prepared_args: 
                        on_args(a)
                invokation.promise_complete()
            prepare_args_task.add_done_callback(on_prepare_args_done)

        else:
            prepared_args = self.prepare_args(None, *args, **kwargs)
            if isinstance(prepared_args, dict): 
                on_args(prepared_args)
            else:
                for a in prepared_args: 
                    on_args(a)
            invokation.promise_complete()

        invokation.add_on_output_callback(lambda o, r: agent.on_output(invokation.id, r.id, o))
        return invokation
        

    def resume(self, resumable: Callable[[RunRestoreData], Run], invokable: Callable[[dict[str, Any]], Run], restore_data: InvokationRestoreData):
        class AgentInvokation(Invokation[O]):
            def post_run_callback(post_run_args):
                handle_responses = suppliment(self.handle_responses, **post_run_args)
                return handle_responses()

        invokation = AgentInvokation.from_restore_data(restore_data)

        for output in restore_data["outputs"]:
            run = resumable(output["run"])
            run.add_on_pause_callback(partial(self.on_pause, invokation.id, run.id))
            run.add_on_resume_callback(partial(self.on_resume, invokation.id, run.id))
            run.add_on_error_callback(partial(self.on_error, invokation.id, run.id))
            run.add_on_cancel_callback(partial(self.on_cancel, invokation.id, run.id))
            run.add_on_retry_callback(partial(self.on_retry, invokation.id, run.id))
            run.add_on_restart_callback(partial(self.on_restart, invokation.id, run.id))
            run.add_on_complete_callback(partial(self.on_complete, invokation, run.id))
            invokation.promise_output(run)

        def on_args(prepared_args: dict[str, Any]):
            run = invokable(prepared_args)
            run.add_on_pause_callback(partial(self.on_pause, invokation.id, run.id))
            run.add_on_resume_callback(partial(self.on_resume, invokation.id, run.id))
            run.add_on_error_callback(partial(self.on_error, invokation.id, run.id))
            run.add_on_cancel_callback(partial(self.on_cancel, invokation.id, run.id))
            run.add_on_retry_callback(partial(self.on_retry, invokation.id, run.id))
            run.add_on_restart_callback(partial(self.on_restart, invokation.id, run.id))
            run.add_on_complete_callback(partial(self.on_complete, invokation, run.id))
            invokation.promise_output(run)
        
        if inspect.isgeneratorfunction(self.prepare_args): 
            generator = self.prepare_args(invokation.runs, *invokation.args, **invokation.kwargs)
            for args in generator:
                on_args(args)
            invokation.promise_complete()

        elif inspect.isasyncgenfunction(self.prepare_args): 
            generator = self.prepare_args(invokation.runs, *invokation.args, **invokation.kwargs)
            async def drive():
                async for args in generator:
                    on_args(args)
                invokation.promise_complete()
            asyncio.create_task(drive())

        elif inspect.iscoroutinefunction(self.prepare_args):
            prepare_args_task = asyncio.create_task(self.prepare_args(invokation.runs, *invokation.args, **invokation.kwargs))
            def on_prepare_args_done(prepared_args_t: asyncio.Task[dict[str, Any]]):
                prepared_args = prepared_args_t.result()
                if isinstance(prepared_args, dict): 
                    on_args(prepared_args)
                else:
                    for a in prepared_args: 
                        on_args(a)
                invokation.promise_complete()
            prepare_args_task.add_done_callback(on_prepare_args_done)

        else:
            prepared_args = self.prepare_args(invokation.runs, *invokation.args, **invokation.kwargs)
            if isinstance(prepared_args, dict): 
                on_args(prepared_args)
            else:
                for a in prepared_args: 
                    on_args(a)
            invokation.promise_complete()

        invokation.add_on_output_callback(lambda o, r: self.on_output(invokation.id, r.id, o))
    

    