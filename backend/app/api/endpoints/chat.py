import asyncio
import base64
import mimetypes
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import logfire
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import ValidationError
from pydantic_ai import AgentRunResult, RunContext
from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.exceptions import RunCancelled, UserError
from pydantic_ai.ui.vercel_ai import VercelAIAdapter
from pydantic_ai.ui.vercel_ai.request_types import SubmitMessage
from pydantic_ai.ui.vercel_ai.response_types import BaseChunk, DataChunk, FileChunk

from api.helpers.nested_calls import show_nested_calls
from bot.agent.deps import WatsonDeps
from bot.agent.titler import generate_title
from bot.agent.watson import watson_agent
from bot.capabilities import web
from db.session import async_session_maker
from schema.conversation import SteerAccepted, SteerRequest
from services import conversations as conversation_service

# The major version of the `ai` package the frontend's @ai-sdk/svelte uses.
UI_SDK_VERSION = 7

router = APIRouter()


@dataclass
class RunControl(AbstractCapability[Any]):
    """Keeps a run's context so requests from outside can stop or steer it."""

    ctx: RunContext[Any] | None = None

    async def before_run(self, ctx: RunContext[Any]) -> None:
        self.ctx = ctx

    def stop(self) -> bool:
        """First-party cancellation: the run ends with `RunCancelled` and keeps
        everything written so far, which `on_cancel` then saves."""
        if self.ctx is None:
            return False
        self.ctx.cancel()
        return True

    def steer(self, text: str) -> str | None:
        """Queue a user message into the running reply; its enqueue id, or None.

        `asap` delivers it before the next model request (after the tool call in
        flight), or, if the model was about to finish, redirects the run into one
        more request. The stream reports the delivery as a
        `data-enqueued-messages` part with this id.
        """
        if self.ctx is None:
            return None
        try:
            return self.ctx.enqueue(text, priority="asap")
        except UserError:
            # The agent run has ended (the stream may still be saving and
            # titling), so there's nothing left to read the message.
            return None


@dataclass
class ChatRun:
    """An agent run that outlives the request that started it.

    The run streams into `chunks` from a task of its own, and the response
    reads them off. A client that disconnects cancels its response, not the
    run, which finishes and saves the turn as usual.
    """

    control: RunControl
    # None marks the end of the run.
    chunks: asyncio.Queue[BaseChunk | None] = field(default_factory=asyncio.Queue)
    # Held so the task isn't garbage-collected mid-run.
    task: asyncio.Task[None] | None = None

    async def follow(self) -> AsyncIterator[BaseChunk]:
        while (chunk := await self.chunks.get()) is not None:
            yield chunk


# The API runs as one process (the Discord bot lives in it too), so the runs in
# flight can be tracked in memory.
active_runs: dict[uuid.UUID, ChatRun] = {}


def log_failure(task: asyncio.Task[None]) -> None:
    if not task.cancelled() and (exc := task.exception()) is not None:
        logfire.error("Chat run failed", _exc_info=exc)


@router.post("/{conversation_id}/stop/", status_code=204)
async def stop_chat(conversation_id: uuid.UUID) -> None:
    """Stop the reply being written in a conversation, keeping what's done."""
    run = active_runs.get(conversation_id)
    if run is None or not run.control.stop():
        raise HTTPException(status_code=404, detail="Nothing is running in this chat.")


@router.post("/{conversation_id}/steer/", response_model=SteerAccepted)
async def steer_chat(conversation_id: uuid.UUID, body: SteerRequest) -> SteerAccepted:
    """Add a message to the reply being written, for Watson to take into account."""
    run = active_runs.get(conversation_id)
    enqueue_id = run.control.steer(body.text) if run else None
    if enqueue_id is None:
        raise HTTPException(status_code=404, detail="Nothing is running in this chat.")
    return SteerAccepted(id=enqueue_id)


@router.post("/")
async def chat(request: Request) -> Response:
    """Run Watson on the newest message of a web conversation, streaming the reply
    in the Vercel AI data-stream protocol."""
    try:
        run_input = VercelAIAdapter.build_run_input(await request.body())
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not isinstance(run_input, SubmitMessage):
        raise HTTPException(status_code=400, detail="Only new messages are supported.")
    try:
        conversation_id = uuid.UUID(run_input.id)
    except ValueError as exc:
        raise HTTPException(
            status_code=400, detail="The chat id must be a UUID."
        ) from exc
    if not run_input.messages or run_input.messages[-1].role != "user":
        raise HTTPException(
            status_code=400, detail="The last message must be the user's."
        )

    async with async_session_maker() as session:
        conversation = await conversation_service.get_conversation(
            session, conversation_id
        )
    history = conversation_service.load_history(conversation)
    needs_title = conversation is None or conversation.title is None

    adapter = VercelAIAdapter(
        agent=watson_agent,
        run_input=run_input,
        accept=request.headers.get("accept"),
        sdk_version=UI_SDK_VERSION,
        # The stored history is the conversation; the adapter takes only the
        # client's new turn from the request.
        manage_message_history="server",
    )
    deps = WatsonDeps()

    # Runs inside the stream, after the request's own DB session is gone.
    async def on_complete(result: AgentRunResult[str]) -> AsyncIterator[BaseChunk]:
        messages = result.all_messages()
        async with async_session_maker() as session:
            await conversation_service.save_history(session, conversation_id, messages)

        for attachment in deps.attachments:
            media_type = mimetypes.guess_type(attachment.filename)[0] or "image/png"
            encoded = base64.b64encode(attachment.content).decode()
            yield FileChunk(
                url=f"data:{media_type};base64,{encoded}", media_type=media_type
            )

        if needs_title and (title := await generate_title(messages, result.output)):
            async with async_session_maker() as session:
                await conversation_service.set_title(session, conversation_id, title)
            yield DataChunk(
                type="data-conversation-title", data={"title": title}, transient=True
            )

    async def on_cancel(cancelled: RunCancelled) -> None:
        async with async_session_maker() as session:
            await conversation_service.save_history(
                session, conversation_id, cancelled.all_messages()
            )

    # No await between this check and registering the run, so two requests
    # can't both pass it. Two runs on one history would overwrite each other's save.
    if conversation_id in active_runs:
        raise HTTPException(
            status_code=409,
            detail="Watson is still finishing the last reply in this chat. "
            "Try again in a moment.",
        )

    run = ChatRun(control=RunControl())
    stream = adapter.run_stream(
        message_history=history,
        deps=deps,
        capabilities=[web, show_nested_calls(), run.control],
        on_complete=on_complete,
        on_cancel=on_cancel,
    )

    async def drive() -> None:
        try:
            # Save the user's message up front, so a reload mid-reply finds the
            # chat (even a brand-new one) and a failed run doesn't lose it. The
            # finished turn replaces this; pydantic-ai merges a leftover
            # unanswered message into the next one. (The web UI never resends a
            # message under its old id, so the adapter's cut for one never applies.)
            async with async_session_maker() as session:
                await conversation_service.save_history(
                    session,
                    conversation_id,
                    [*history, *adapter.sanitize_messages(adapter.messages)],
                )
            async for chunk in stream:
                run.chunks.put_nowait(chunk)
        finally:
            run.chunks.put_nowait(None)
            del active_runs[conversation_id]

    run.task = asyncio.create_task(drive(), name=f"chat-run-{conversation_id}")
    run.task.add_done_callback(log_failure)
    active_runs[conversation_id] = run

    return adapter.streaming_response(run.follow())
