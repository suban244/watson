import uuid
from collections.abc import Sequence

from pydantic_ai.messages import ModelMessage, ModelMessagesTypeAdapter
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Conversation
from utils.timezone import now_nepal


async def list_conversations(
    session: AsyncSession, *, channel: str = "web", limit: int = 50
) -> Sequence[Conversation]:
    result = await session.execute(
        select(Conversation)
        .where(Conversation.channel == channel)
        .order_by(Conversation.updated_at.desc())
        .limit(limit)
    )
    return result.scalars().all()


async def get_conversation(
    session: AsyncSession, conversation_id: uuid.UUID
) -> Conversation | None:
    return await session.get(Conversation, conversation_id)


def load_history(conversation: Conversation | None) -> list[ModelMessage]:
    if conversation is None:
        return []
    return ModelMessagesTypeAdapter.validate_python(conversation.messages)


async def save_history(
    session: AsyncSession,
    conversation_id: uuid.UUID,
    messages: Sequence[ModelMessage],
    *,
    channel: str = "web",
) -> None:
    """Replace the stored history, creating the conversation on its first turn."""
    dumped = ModelMessagesTypeAdapter.dump_python(list(messages), mode="json")
    now = now_nepal()
    await session.execute(
        pg_insert(Conversation)
        .values(
            id=conversation_id,
            channel=channel,
            messages=dumped,
            created_at=now,
            updated_at=now,
        )
        .on_conflict_do_update(
            index_elements=[Conversation.id],
            set_={"messages": dumped, "updated_at": now},
        )
    )
    await session.commit()


async def set_title(
    session: AsyncSession, conversation_id: uuid.UUID, title: str
) -> Conversation | None:
    title = title.strip()
    if not title:
        raise ValueError("A conversation title can't be empty.")
    # Renaming shouldn't move a chat to the top of the list, so updated_at is kept.
    result = await session.execute(
        update(Conversation)
        .where(Conversation.id == conversation_id)
        .values(title=title, updated_at=Conversation.updated_at)
        .returning(Conversation)
    )
    await session.commit()
    return result.scalar_one_or_none()


async def delete_conversation(
    session: AsyncSession, conversation_id: uuid.UUID
) -> bool:
    result = await session.execute(
        delete(Conversation).where(Conversation.id == conversation_id)
    )
    await session.commit()
    return result.rowcount > 0
