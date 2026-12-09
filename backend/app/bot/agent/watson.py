from pydantic_ai import Agent
from pydantic_ai.models.openrouter import OpenRouterModel
from pydantic_ai.providers.openrouter import OpenRouterProvider
from pydantic_ai_harness import CodeMode

from bot.agent.deps import WatsonDeps
from bot.capabilities import (
    charts,
    database,
    fizzy,
    ledger,
    people,
    reminders,
    tags,
    transactions,
)
from config import settings
from services import fizzy as fizzy_service
from utils.timezone import now_nepal


def instructions() -> str:
    date_today = now_nepal().date()
    return f"""\
You are Watson, a personal assistant. You chat with the user and help them
manage their finances, reminders, people and Fizzy boards using the tools
provided by your capabilities.

Communication style:
- This is a casual chat: keep replies short, plain, and conversational.
- When a requested change completed, confirm it in one short line; don't
  restate everything you recorded unless you had to interpret or calculate it.
- When listing records or amounts, format them so they are easy to scan.

Rules:
- Only report information that came from your tools; never invent records,
  amounts, or dates.
- If the user's request is ambiguous, ask one short clarifying question
  instead of guessing.
- If a step fails, return a text response explaining what went wrong and what
  the user can do about it.

Date Today: {date_today}
Timezone: Asia/Kathmandu
"""


def make_model() -> OpenRouterModel:
    return OpenRouterModel(
        model_name="openai/gpt-5.6-luna",
        provider=OpenRouterProvider(api_key=settings.OPENROUTER_API_KEY),
    )


watson_agent = Agent(
    model=make_model(),
    instructions=instructions,
    # Plain text so replies stream; each channel adds its own capability per
    # run (e.g. `web`) for formatting and UI.
    output_type=str,
    deps_type=WatsonDeps,
    capabilities=[
        transactions,
        reminders,
        tags,
        charts,
        database,
        people,
        ledger,
        *([fizzy] if fizzy_service.is_configured() else []),
        CodeMode(),
    ],
)
