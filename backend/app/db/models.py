import uuid
from datetime import date, datetime
from enum import StrEnum

from paradedb.sqlalchemy import indexing
from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    column,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.ext.mutable import MutableDict, MutableList
from sqlalchemy.orm import DeclarativeBase, Mapped, declarative_mixin, mapped_column
from sqlalchemy.sql import func

from db.types import NptDateTime
from utils.timezone import now_nepal


class Base(DeclarativeBase):
    pass


@declarative_mixin
class PrimaryTimestamped(Base):
    __abstract__ = True

    created_at: Mapped[datetime] = mapped_column(
        NptDateTime(),
        default=now_nepal,
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        NptDateTime(),
        default=now_nepal,
        onupdate=func.now(),
        nullable=False,
    )
    meta: Mapped[dict | None] = mapped_column(
        MutableDict.as_mutable(JSONB), nullable=True
    )


@declarative_mixin
class PrimaryUUIDTimestamped(PrimaryTimestamped):
    __abstract__ = True
    id: Mapped[uuid.UUID] = mapped_column(UUID, primary_key=True, default=uuid.uuid4)


class Transaction(PrimaryUUIDTimestamped):
    __tablename__ = "transactions"

    amount: Mapped[float] = mapped_column(Float, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_expense: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    date: Mapped[datetime] = mapped_column(NptDateTime(), nullable=False)

    category: Mapped[str | None] = mapped_column(
        String(50), nullable=True, comment="Category of the transaction"
    )
    tags: Mapped[list[str]] = mapped_column(
        MutableList.as_mutable(ARRAY(Text)),
        nullable=False,
        default=list,
        server_default="{}",
        comment="Tag slugs; validated against tags.slug before write",
    )

    __table_args__ = (
        Index("ix_transactions_date", "date"),
        Index("ix_transactions_is_expense", "is_expense"),
        Index("ix_transactions_category", "category"),
        Index("ix_transactions_tags", "tags", postgresql_using="gin"),
        Index(
            "ix_transactions_bm25",
            indexing.ParadeDBField(column("id")),
            indexing.ParadeDBField(column("title")),
            indexing.ParadeDBField(column("description")),
            postgresql_using="bm25",
            postgresql_with={"key_field": "id"},
        ),
    )


class TagStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class Tag(PrimaryUUIDTimestamped):
    """A label applied to transactions. A "pot" is a tag with `is_pot` set,
    optionally carrying a spending limit."""

    __tablename__ = "tags"

    slug: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        unique=True,
        comment="Immutable identifier stored in transactions.tags",
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="When to apply this tag; rendered into the agent's instructions",
    )

    is_pot: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=TagStatus.ACTIVE
    )

    # Both only meaningful when `is_pot`; enforced in the service layer.
    exclude_from_monthly: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    limit_amount: Mapped[float | None] = mapped_column(
        Float, nullable=True, comment="Null means the pot tracks spend with no limit"
    )

    __table_args__ = (Index("ix_tags_status", "status"),)


class MonthlyBudget(PrimaryTimestamped):
    """An override of the standard budget, for one month. Most months have no
    row and follow `DEFAULT_MONTHLY_LIMITS` in `schema.budget`."""

    __tablename__ = "monthly_budgets"

    month: Mapped[date] = mapped_column(
        Date, primary_key=True, comment="Always the 1st of the month, NPT"
    )
    limits: Mapped[dict] = mapped_column(
        MutableDict.as_mutable(JSONB),
        nullable=False,
        default=dict,
        server_default="{}",
        comment="Per-category limits keyed by ExpenseCategory value",
    )
    # Its own column, not a reserved key inside `limits` that could collide
    # with a category name.
    overall_limit: Mapped[float | None] = mapped_column(Float, nullable=True)


class Person(PrimaryUUIDTimestamped):
    """Someone Watson knows about."""

    __tablename__ = "people"

    nickname: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        unique=True,
        comment="How the user refers to them; the handle tools resolve",
    )
    full_name: Mapped[str | None] = mapped_column(
        String(200), nullable=True, comment="Formal name, for emails and invoices"
    )


class LedgerEntry(PrimaryUUIDTimestamped):
    """One money event between you and a person.

    `amount` is signed: positive means they owe you, negative means you owe
    them. A repayment is just an entry with the opposite sign, so a balance is
    `SUM(amount)` and there is no settled/unsettled state to keep in step.

    Lending is not spending, so these rows do not imply a transaction. A split
    bill does: `transaction_id` then points at the expense that recorded *your*
    share, and the full bill is that amount plus the entries linked to it.
    """

    __tablename__ = "ledger_entries"

    person_id: Mapped[uuid.UUID] = mapped_column(
        UUID,
        ForeignKey("people.id", ondelete="RESTRICT"),
        nullable=False,
    )
    amount: Mapped[float] = mapped_column(
        Float, nullable=False, comment="Signed: + they owe you, - you owe them"
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    date: Mapped[datetime] = mapped_column(NptDateTime(), nullable=False)

    transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID,
        ForeignKey("transactions.id", ondelete="SET NULL"),
        nullable=True,
        comment="The expense this entry was split out of, when there was one",
    )

    __table_args__ = (Index("ix_ledger_entries_person_id_date", "person_id", "date"),)


class ReminderStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    CANCELLED = "cancelled"


class Reminder(PrimaryUUIDTimestamped):
    __tablename__ = "reminders"

    message: Mapped[str] = mapped_column(Text, nullable=False)
    due_at: Mapped[datetime] = mapped_column(NptDateTime(), nullable=False)
    recurrence: Mapped[str | None] = mapped_column(String(20), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=ReminderStatus.PENDING
    )

    __table_args__ = (Index("ix_reminders_status_due_at", "status", "due_at"),)


class DiscordConversation(PrimaryTimestamped):
    __tablename__ = "discord_conversations"

    conversation_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    messages: Mapped[list] = mapped_column(
        MutableList.as_mutable(JSONB), nullable=False, default=list
    )
    message_ids: Mapped[list] = mapped_column(
        MutableList.as_mutable(JSONB), nullable=False, default=list
    )
    __table_args__ = (
        Index(
            "ix_discord_conversations_message_ids",
            "message_ids",
            postgresql_using="gin",
        ),
    )


class Conversation(PrimaryUUIDTimestamped):
    """A chat thread; `messages` is the pydantic-ai history, the source of truth."""

    __tablename__ = "conversations"

    title: Mapped[str | None] = mapped_column(String, nullable=True)
    channel: Mapped[str] = mapped_column(
        String, nullable=False, default="web", server_default="web"
    )
    messages: Mapped[list] = mapped_column(
        MutableList.as_mutable(JSONB), nullable=False, default=list
    )
    __table_args__ = (Index("ix_conversations_updated_at", "updated_at"),)


# class Budget(PrimaryUUIDTimestamped):
#     __tablename__ = "budgets"

#     name: Mapped[str] = mapped_column(String(255), nullable=False)
#     description: Mapped[str] = mapped_column(Text, nullable=True)

#     start_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
#     end_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)

#     budget_config: Mapped[dict] = mapped_column(
#         MutableDict.as_mutable(JSONB), nullable=True
#     )
