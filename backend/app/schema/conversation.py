"""Conversation schemas."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from schema.types import StrUUID


class ConversationRead(BaseModel):
    id: StrUUID
    title: str | None
    channel: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ConversationDetail(ConversationRead):
    """`messages` are Vercel AI SDK UI messages, ready for the chat client."""

    messages: list[dict[str, Any]]


class ConversationUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=120)


class SteerRequest(BaseModel):
    text: str = Field(min_length=1, max_length=8000)


class SteerAccepted(BaseModel):
    """`id` matches the `data-enqueued-messages` part the stream sends on delivery."""

    id: str
