import base64
import mimetypes
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import ValidationError
from pydantic_ai import AgentRunResult, RunContext
from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.exceptions import RunCancelled
from pydantic_ai.ui.vercel_ai import VercelAIAdapter
from pydantic_ai.ui.vercel_ai.request_types import SubmitMessage
from pydantic_ai.ui.vercel_ai.response_types import BaseChunk, DataChunk, FileChunk

from bot.agent.deps import WatsonDeps
from bot.agent.titler import generate_title
from bot.agent.watson import watson_agent
from bot.capabilities import web
from db.session import async_session_maker
from services import conversations as conversation_service

# The major version of the `ai` package the frontend's @ai-sdk/svelte uses.
UI_SDK_VERSION = 7

router = APIRouter()


@dataclass
class _StopHandle(AbstractCapability[Any]):
    """Keeps a run's context so a stop request can cancel it from outside.

    `ctx.cancel()` is first-party cancellation: the run ends with `RunCancelled`
    and keeps everything written so far, unlike the client dropping the
    connection, which kills the run before anything is saved.
    """

    ctx: RunContext[Any] | None = None

    async def before_run(self, ctx: RunContext[Any]) -> None:
        self.ctx = ctx

    def stop(self) -> bool:
        if self.ctx is None:
            return False
        self.ctx.cancel()
        return True


# The API runs as one process (the Discord bot lives in it too), so the runs in
# flight can be tracked in memory.
_active_runs: dict[uuid.UUID, _StopHandle] = {}


@router.post("/{conversation_id}/stop/", status_code=204)
async def stop_chat(conversation_id: uuid.UUID) -> None:
    """Stop the reply being written in a conversation, keeping what's done."""
    handle = _active_runs.get(conversation_id)
    if handle is None or not handle.stop():
        raise HTTPException(status_code=404, detail="Nothing is running in this chat.")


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

    # The server holds the history: only the newest message is taken from the client.
    run_input.messages = run_input.messages[-1:]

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

    handle = _StopHandle()
    _active_runs[conversation_id] = handle
    stream = adapter.run_stream(
        message_history=history,
        deps=deps,
        capabilities=[web, handle],
        on_complete=on_complete,
        on_cancel=on_cancel,
    )

    async def tracked() -> AsyncIterator[BaseChunk]:
        try:
            async for chunk in stream:
                yield chunk
        finally:
            # A newer run in the same chat may have replaced this one.
            if _active_runs.get(conversation_id) is handle:
                del _active_runs[conversation_id]

    return adapter.streaming_response(tracked())
