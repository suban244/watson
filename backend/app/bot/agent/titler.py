from collections.abc import Sequence

import logfire
from pydantic_ai import Agent
from pydantic_ai.exceptions import AgentRunError
from pydantic_ai.messages import ModelMessage, ModelRequest, UserPromptPart

from bot.agent.watson import make_model

title_agent = Agent(
    model=make_model(),
    output_type=str,
    instructions="""\
Write a title for a chat between a user and their personal finance assistant,
from its first exchange.

- 3 to 6 words, sentence case, no quotes, no trailing punctuation.
- Name the topic, not the action: "Groceries spend this month", not
  "User asks about groceries".
- Never put the answer in it: no amounts, results or dates from the reply.
  "Who owes me money" -> "Outstanding debts", not "Raship owes NPR 750".
- Reply with the title only.
""",
)


def _first_user_text(messages: Sequence[ModelMessage]) -> str | None:
    for message in messages:
        if not isinstance(message, ModelRequest):
            continue
        for part in message.parts:
            if isinstance(part, UserPromptPart):
                if isinstance(part.content, str):
                    return part.content
                return " ".join(c for c in part.content if isinstance(c, str)) or None
    return None


async def generate_title(messages: Sequence[ModelMessage], reply: str) -> str | None:
    """A short title for a conversation, or None if one couldn't be made."""
    user_text = _first_user_text(messages)
    if not user_text:
        return None
    try:
        # No max_tokens: on a reasoning model it would also cap the thinking.
        result = await title_agent.run(
            f"User: {user_text[:1000]}\n\nAssistant: {reply[:1000]}"
        )
    except AgentRunError:
        logfire.exception("Couldn't title the conversation")
        return None
    title = result.output.strip().strip("\"'").rstrip(".").strip()
    return title[:80] or None
