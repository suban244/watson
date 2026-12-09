import uuid
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic_ai.ui.vercel_ai import VercelAIAdapter

from api.deps import SessionDep
from api.endpoints.chat import UI_SDK_VERSION
from api.helpers.nested_calls import stored_nested_calls, with_nested_calls
from schema.conversation import ConversationDetail, ConversationRead, ConversationUpdate
from services import conversations as conversation_service

router = APIRouter()

VISIBLE_USER_PARTS = {"text", "file"}


def as_turns(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Shape dumped history the way the live stream builds it.

    `dump_messages` makes one assistant message per model response and puts
    run bookkeeping (e.g. tool-availability data after a capability loads) in
    user messages of their own. Live, a whole turn is one assistant message.
    The server keeps its own history, so this only changes what is displayed.
    """
    turns: list[dict[str, Any]] = []
    for message in messages:
        if message["role"] == "user" and not any(
            part["type"] in VISIBLE_USER_PARTS for part in message["parts"]
        ):
            continue
        previous = turns[-1] if turns else None
        if (
            previous is not None
            and message["role"] == "assistant"
            and previous["role"] == "assistant"
        ):
            previous["parts"] = [
                *previous["parts"],
                {"type": "step-start"},
                *message["parts"],
            ]
            continue
        turns.append(message)
    return turns


@router.get("/list/", response_model=list[ConversationRead])
async def list_conversations(session: SessionDep, limit: int = 50):
    return await conversation_service.list_conversations(session, limit=limit)


@router.get("/{conversation_id}/", response_model=ConversationDetail)
async def get_conversation(conversation_id: uuid.UUID, session: SessionDep):
    conversation = await conversation_service.get_conversation(session, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")

    history = conversation_service.load_history(conversation)
    ui_messages = [
        m.model_dump(mode="json", by_alias=True, exclude_none=True)
        for m in VercelAIAdapter.dump_messages(history, sdk_version=UI_SDK_VERSION)
    ]
    return ConversationDetail(
        **ConversationRead.model_validate(conversation).model_dump(),
        messages=as_turns(with_nested_calls(ui_messages, stored_nested_calls(history))),
    )


@router.patch("/{conversation_id}/", response_model=ConversationRead)
async def rename_conversation(
    conversation_id: uuid.UUID, body: ConversationUpdate, session: SessionDep
):
    try:
        conversation = await conversation_service.set_title(
            session, conversation_id, body.title
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conversation


@router.delete("/{conversation_id}/", status_code=204)
async def delete_conversation(conversation_id: uuid.UUID, session: SessionDep):
    if not await conversation_service.delete_conversation(session, conversation_id):
        raise HTTPException(status_code=404, detail="Conversation not found")
