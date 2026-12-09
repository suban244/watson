from pydantic_ai.capabilities import Capability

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
""",
)
