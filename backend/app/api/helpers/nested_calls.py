"""Tool calls made inside `run_code`, shown in the web chat as calls of their own.

Code mode records a snippet's calls only inside its `run_code` result, so the
UI would otherwise see one opaque "Ran code". Each nested call goes to the UI
as a data part shaped like an AI SDK tool part and keyed by the call's id: once
when it starts, and again when it settles, which the AI SDK applies in place.
A reload rebuilds the same parts from the `tool_calls` and `tool_returns` code
mode keeps in the `run_code` result's metadata.
"""

import json
from dataclasses import dataclass
from typing import Any, Literal

from pydantic_ai import CustomEvent, RunContext, ToolDefinition, ToolReturn
from pydantic_ai.capabilities import Hooks, ValidatedToolArgs, WrapToolExecuteHandler
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.ui.vercel_ai.response_types import DataChunk
from pydantic_ai_harness.code_mode import RunCodeCallPart
from pydantic_core import to_jsonable_python

NESTED_CALL_PART = "data-nested-call"

State = Literal["input-available", "output-available", "output-error"]


def nested_call(
    *,
    parent: str,
    call_id: str,
    tool_name: str,
    tool_input: Any,
    state: State,
    output: Any = None,
    error_text: str | None = None,
) -> dict[str, Any]:
    """The data of a nested call's part: an AI SDK tool part plus its `run_code`."""
    data: dict[str, Any] = {
        "parent": parent,
        "toolCallId": call_id,
        "toolName": tool_name,
        "state": state,
        "input": tool_input,
    }
    if state == "output-available":
        data["output"] = to_jsonable_python(output, fallback=str)
    elif state == "output-error":
        data["errorText"] = error_text or "The call failed."
    return data


@dataclass(kw_only=True)
class NestedCallUpdate(CustomEvent):
    call: dict[str, Any]

    def to_payload(self) -> DataChunk:
        # A chunk payload goes to the client as-is, so it can carry the id
        # that lets the settled call replace the running one.
        return DataChunk(
            type=NESTED_CALL_PART, id=self.call["toolCallId"], data=self.call
        )


def show_nested_calls() -> Hooks[Any]:
    """Hooks for one run that stream each call a `run_code` snippet makes as it
    starts and settles.

    `Hooks` rather than a capability of our own: this is application code, and
    only application hooks may emit `CustomEvent`s for the UI.
    """
    # `run_code` calls in flight; their nested calls' ids are `{parent}__{n}`.
    running: set[str] = set()

    async def tool_execute(
        ctx: RunContext[Any],
        *,
        call: ToolCallPart,
        tool_def: ToolDefinition,
        args: ValidatedToolArgs,
        handler: WrapToolExecuteHandler,
    ) -> Any:
        if isinstance(call, RunCodeCallPart):
            running.add(call.tool_call_id)
            try:
                return await handler(args)
            finally:
                running.discard(call.tool_call_id)

        parent = call.tool_call_id.rpartition("__")[0]
        if parent not in running:
            return await handler(args)

        def update(state: State, **settled: Any) -> NestedCallUpdate:
            return NestedCallUpdate(
                call=nested_call(
                    parent=parent,
                    call_id=call.tool_call_id,
                    tool_name=call.tool_name,
                    tool_input=call.args_as_dict(),
                    state=state,
                    **settled,
                )
            )

        await ctx.emit(update("input-available"))
        try:
            result = await handler(args)
        except Exception as exc:
            message = exc.message if isinstance(exc, ModelRetry) else str(exc)
            await ctx.emit(update("output-error", error_text=message))
            raise
        output = result.return_value if isinstance(result, ToolReturn) else result
        await ctx.emit(update("output-available", output=output))
        return result

    return Hooks(tool_execute=tool_execute)


def call_number(call_id: str) -> int:
    """A nested call's place in its snippet: the order the calls started in."""
    number = call_id.rpartition("__")[2]
    return int(number) if number.isdigit() else 0


def stored_nested_calls(
    messages: list[ModelMessage],
) -> dict[str, list[dict[str, Any]]]:
    """The nested calls of each `run_code` in stored history, by its call id.

    Stored history comes back from JSON, so code mode's records are plain dicts.
    """
    found: dict[str, list[dict[str, Any]]] = {}
    for message in messages:
        if not isinstance(message, ModelRequest):
            continue
        for part in message.parts:
            metadata = part.metadata if isinstance(part, ToolReturnPart) else None
            if not isinstance(metadata, dict) or not metadata.get("code_mode"):
                continue
            calls: dict[str, dict[str, Any]] = metadata.get("tool_calls") or {}
            returns: dict[str, dict[str, Any]] = metadata.get("tool_returns") or {}
            nested = []
            for call_id in sorted(calls, key=call_number):
                stored_call = calls[call_id]
                args = stored_call.get("args") or {}
                returned = returns.get(call_id)
                succeeded = (
                    returned is not None and returned.get("outcome") == "success"
                )
                nested.append(
                    nested_call(
                        parent=part.tool_call_id,
                        call_id=call_id,
                        tool_name=stored_call["tool_name"],
                        tool_input=json.loads(args) if isinstance(args, str) else args,
                        state="output-available" if succeeded else "output-error",
                        output=returned.get("content") if returned else None,
                        error_text=str(returned["content"]) if returned else None,
                    )
                )
            found[part.tool_call_id] = nested
    return found


def with_nested_calls(
    messages: list[dict[str, Any]], nested: dict[str, list[dict[str, Any]]]
) -> list[dict[str, Any]]:
    """Put each `run_code`'s nested calls right after it, as the stream did."""
    for message in messages:
        parts: list[dict[str, Any]] = []
        for part in message["parts"]:
            parts.append(part)
            for call in nested.get(part.get("toolCallId", ""), []):
                parts.append(
                    {"type": NESTED_CALL_PART, "id": call["toolCallId"], "data": call}
                )
        message["parts"] = parts
    return messages
