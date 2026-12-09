"""What the web chat's display tools return: each one is drawn as a component."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from schema.transaction import TransactionRead


class StatCard(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(description="What the number is, e.g. 'Spent this month'.")
    value: str = Field(description="The number, formatted to read, e.g. 'NPR 48,200'.")
    detail: str | None = Field(
        default=None,
        description="One short line of context, e.g. '+8% on November'.",
    )


class StatsDisplay(BaseModel):
    cards: list[StatCard]


class ChartDisplay(BaseModel):
    spec: dict[str, Any]


class TransactionsDisplay(BaseModel):
    title: str | None
    transactions: list[TransactionRead]
