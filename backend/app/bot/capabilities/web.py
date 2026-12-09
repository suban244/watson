import asyncio
import uuid
from typing import Any

import vl_convert as vlc
from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai import ModelRetry
from pydantic_ai.capabilities import Capability

from db.session import async_session_maker
from schema.display import ChartDisplay, StatCard, StatsDisplay, TransactionsDisplay
from schema.transaction import TransactionRead
from services import transactions as transaction_service

web = Capability(
    id="web",
    description="The web chat the user is talking to you through.",
    instructions="""\
Web chat:
- You are talking to the user through Watson's own web chat. Replies render
  as GitHub-flavored markdown and stream in as you write them.
- Use markdown where it helps scanning: a table for several records with the
  same fields, a bullet list for a handful of items, **bold** for the one
  number that answers the question. Plain sentences for everything else; no
  headings in a normal reply.
- Write amounts as `NPR 1,250`, and dates the way a person would ("Mon 8 Dec",
  "yesterday"), never ISO timestamps.

Components:
- The chat can also show components: `show_stats` (headline numbers),
  `show_chart` (a chart) and `show_transactions` (a list of transactions).
- Call them from `run_code`, in the same snippet that fetched the data, and
  pass the data straight through: you never need to read the rows or retype a
  number. Several components can go in one snippet; they appear in the order
  you call them, before the text of your reply.
- Reach for one when it reads better than a sentence: a trend or a breakdown
  is a chart, a month's summary is stats, "show me my food expenses" is a
  transaction list. A single number or a yes/no answer stays a sentence.
- A component already shows what it holds, so don't repeat its numbers or rows
  in your reply: add a line of what it means, at most.
- Check the data in the snippet before showing it: when a query comes back
  empty, show nothing and say so in a sentence, rather than drawing an empty
  chart or a row of zeros.
- Use `show_chart` here rather than `plot_chart`, which sends a static image.
""",
)


class ShowStatsParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cards: list[StatCard] = Field(
        min_length=1,
        max_length=4,
        description="The numbers, most important first.",
    )


@web.tool_plain
async def show_stats(params: ShowStatsParams) -> StatsDisplay:
    """Show a row of headline numbers in the chat.

    For the two to four numbers that answer the question at a glance, e.g. a
    month's spend, its biggest category and the change on the month before.
    """
    return StatsDisplay(cards=params.cards)


class ShowChartParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    spec: dict[str, Any] = Field(
        description="A Vega-Lite v5 spec with the rows inline under `data.values`."
    )


@web.tool_plain
async def show_chart(params: ShowChartParams) -> ChartDisplay:
    """Draw an interactive chart in the chat.

    Rules for the spec:
    - Put the rows from your query straight into `data.values`; a `url` is
      refused. Aggregate in SQL first and keep to roughly a dozen bars, folding
      the tail into "other".
    - `bar` to compare categories (sorted), `line` for change over time,
      `point` for scatter, and a layered `rule` for an average or a budget line.
    - Amounts are NPR: title the value axis so the unit shows. Leave out
      `width`, colours and fonts; the chat fits the chart to its column and
      styles it.
    """
    data = params.spec.get("data")
    if isinstance(data, dict) and "url" in data:
        raise ModelRetry("Put the rows inline in data.values, not a url.")
    try:
        # Compiling catches a broken spec here, where the model can still fix it.
        await asyncio.to_thread(vlc.vegalite_to_vega, params.spec)
    except Exception as exc:
        raise ModelRetry(f"The spec doesn't compile: {exc}") from exc
    return ChartDisplay(spec=params.spec)


class ShowTransactionsParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ids: list[str] = Field(
        min_length=1,
        max_length=50,
        description="Ids of the transactions to list, e.g. the `id` column of a "
        "`query_database` result.",
    )
    title: str | None = Field(
        default=None, description="A short caption, e.g. 'Food this week'."
    )


@web.tool_plain
async def show_transactions(params: ShowTransactionsParams) -> TransactionsDisplay:
    """List transactions in the chat, newest first, as they are stored.

    The rows are read fresh from the database, so pass ids rather than copying
    titles or amounts.
    """
    try:
        ids = [uuid.UUID(value) for value in params.ids]
    except ValueError as exc:
        raise ModelRetry(
            "Every id must be a transaction id (a UUID), e.g. from "
            "`select id from transactions ...`."
        ) from exc
    async with async_session_maker() as session:
        rows = await transaction_service.get_transactions(session, ids)
        transactions = [TransactionRead.model_validate(row) for row in rows]
    if not transactions:
        raise ModelRetry("None of those ids is a transaction.")
    return TransactionsDisplay(title=params.title, transactions=transactions)
