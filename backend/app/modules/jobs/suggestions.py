"""A starter list of companies whose public job boards are known to work.

Each entry was checked against the provider's public API on 2026-12-28 (the
board existed and listed at least 3 open jobs, and the board's own company
name matched). Companies move providers or close boards over time; adding one
runs a first sync, which reports a missing board, so a stale entry is never
silently saved. Edit this list freely.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from app.integrations.job_boards.base import JobProvider
from app.modules.jobs.models import JobSource


class BoardGroup(StrEnum):
    INDIA = "INDIA"  # Based in India, or with large teams there.
    AI = "AI"  # AI labs and AI-first companies.
    GLOBAL = "GLOBAL"  # Other startups and multinationals.


@dataclass(frozen=True, slots=True)
class SuggestedBoard:
    provider: JobProvider
    board_token: str
    company_name: str
    group: BoardGroup


def _board(provider: JobProvider, token: str, name: str, group: BoardGroup) -> SuggestedBoard:
    return SuggestedBoard(provider, token, name, group)


SUGGESTED_BOARDS: Final[tuple[SuggestedBoard, ...]] = (
    # India
    _board(JobProvider.ASHBY, "atlan", "Atlan", BoardGroup.INDIA),
    _board(JobProvider.SMARTRECRUITERS, "bluestone", "BlueStone", BoardGroup.INDIA),
    _board(JobProvider.ASHBY, "bounce", "Bounce", BoardGroup.INDIA),
    _board(JobProvider.LEVER, "cred", "CRED", BoardGroup.INDIA),
    _board(JobProvider.GREENHOUSE, "druva", "Druva", BoardGroup.INDIA),
    _board(JobProvider.LEVER, "fi", "Fi Money", BoardGroup.INDIA),
    _board(JobProvider.SMARTRECRUITERS, "freshworks", "Freshworks", BoardGroup.INDIA),
    _board(JobProvider.GREENHOUSE, "groww", "Groww", BoardGroup.INDIA),
    _board(JobProvider.GREENHOUSE, "highradius", "HighRadius", BoardGroup.INDIA),
    _board(JobProvider.LEVER, "meesho", "Meesho", BoardGroup.INDIA),
    _board(JobProvider.LEVER, "mindtickle", "Mindtickle", BoardGroup.INDIA),
    _board(JobProvider.GREENHOUSE, "observeai", "Observe.AI", BoardGroup.INDIA),
    _board(JobProvider.LEVER, "paytm", "Paytm", BoardGroup.INDIA),
    _board(JobProvider.ASHBY, "plane", "Plane", BoardGroup.INDIA),
    _board(JobProvider.GREENHOUSE, "rubrik", "Rubrik", BoardGroup.INDIA),
    _board(JobProvider.ASHBY, "sarvam", "Sarvam AI", BoardGroup.INDIA),
    _board(JobProvider.ASHBY, "scaler", "Scaler", BoardGroup.INDIA),
    _board(JobProvider.GREENHOUSE, "sigmoid", "Sigmoid", BoardGroup.INDIA),
    _board(JobProvider.GREENHOUSE, "slice", "Slice", BoardGroup.INDIA),
    _board(JobProvider.SMARTRECRUITERS, "swiggy", "Swiggy", BoardGroup.INDIA),
    _board(JobProvider.SMARTRECRUITERS, "unacademy", "Unacademy", BoardGroup.INDIA),
    _board(JobProvider.LEVER, "vogo", "Vogo", BoardGroup.INDIA),
    _board(JobProvider.LEVER, "zeta", "Zeta", BoardGroup.INDIA),
    # AI
    _board(JobProvider.GREENHOUSE, "anthropic", "Anthropic", BoardGroup.AI),
    _board(JobProvider.GREENHOUSE, "assemblyai", "AssemblyAI", BoardGroup.AI),
    _board(JobProvider.ASHBY, "cerebras", "Cerebras", BoardGroup.AI),
    _board(JobProvider.ASHBY, "cognition", "Cognition", BoardGroup.AI),
    _board(JobProvider.ASHBY, "cohere", "Cohere", BoardGroup.AI),
    _board(JobProvider.GREENHOUSE, "coreweave", "CoreWeave", BoardGroup.AI),
    _board(JobProvider.ASHBY, "crusoe", "Crusoe", BoardGroup.AI),
    _board(JobProvider.ASHBY, "decagon", "Decagon", BoardGroup.AI),
    _board(JobProvider.ASHBY, "deepgram", "Deepgram", BoardGroup.AI),
    _board(JobProvider.ASHBY, "elevenlabs", "ElevenLabs", BoardGroup.AI),
    _board(JobProvider.ASHBY, "fireworks", "Fireworks AI", BoardGroup.AI),
    _board(JobProvider.ASHBY, "harvey", "Harvey", BoardGroup.AI),
    _board(JobProvider.WORKABLE, "huggingface", "Hugging Face", BoardGroup.AI),
    _board(JobProvider.ASHBY, "lambda", "Lambda", BoardGroup.AI),
    _board(JobProvider.ASHBY, "langchain", "LangChain", BoardGroup.AI),
    _board(JobProvider.ASHBY, "llamaindex", "LlamaIndex", BoardGroup.AI),
    _board(JobProvider.ASHBY, "modal", "Modal", BoardGroup.AI),
    _board(JobProvider.ASHBY, "openai", "OpenAI", BoardGroup.AI),
    _board(JobProvider.ASHBY, "perplexity", "Perplexity", BoardGroup.AI),
    _board(JobProvider.ASHBY, "pinecone", "Pinecone", BoardGroup.AI),
    _board(JobProvider.ASHBY, "runway", "Runway", BoardGroup.AI),
    _board(JobProvider.GREENHOUSE, "scaleai", "Scale AI", BoardGroup.AI),
    _board(JobProvider.ASHBY, "sierra", "Sierra", BoardGroup.AI),
    _board(JobProvider.ASHBY, "synthesia", "Synthesia", BoardGroup.AI),
    _board(JobProvider.GREENHOUSE, "togetherai", "Together AI", BoardGroup.AI),
    _board(JobProvider.ASHBY, "writer", "Writer", BoardGroup.AI),
    # Global
    _board(JobProvider.ASHBY, "1password", "1Password", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "adyen", "Adyen", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "affirm", "Affirm", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "agoda", "Agoda", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "airbnb", "Airbnb", BoardGroup.GLOBAL),
    _board(JobProvider.ASHBY, "airbyte", "Airbyte", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "airtable", "Airtable", BoardGroup.GLOBAL),
    _board(JobProvider.ASHBY, "amplitude", "Amplitude", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "asana", "Asana", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "bitwarden", "Bitwarden", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "block", "Block", BoardGroup.GLOBAL),
    _board(JobProvider.SMARTRECRUITERS, "boschgroup", "Bosch", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "braze", "Braze", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "brex", "Brex", BoardGroup.GLOBAL),
    _board(JobProvider.RECRUITEE, "bunq", "bunq", BoardGroup.GLOBAL),
    _board(JobProvider.SMARTRECRUITERS, "canva", "Canva", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "carta", "Carta", BoardGroup.GLOBAL),
    _board(JobProvider.RECRUITEE, "channable", "Channable", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "chime", "Chime", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "cloudflare", "Cloudflare", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "cockroachlabs", "Cockroach Labs", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "coinbase", "Coinbase", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "contentful", "Contentful", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "cultureamp", "Culture Amp", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "databricks", "Databricks", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "datadog", "Datadog", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "deliveroo", "Deliveroo", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "discord", "Discord", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "dropbox", "Dropbox", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "duolingo", "Duolingo", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "elastic", "Elastic", BoardGroup.GLOBAL),
    _board(JobProvider.SMARTRECRUITERS, "endava", "Endava", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "epicgames", "Epic Games", BoardGroup.GLOBAL),
    _board(JobProvider.SMARTRECRUITERS, "experian", "Experian", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "fastly", "Fastly", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "figma", "Figma", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "fivetran", "Fivetran", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "gitlab", "GitLab", BoardGroup.GLOBAL),
    _board(JobProvider.SMARTRECRUITERS, "grab", "Grab", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "grafanalabs", "Grafana Labs", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "gusto", "Gusto", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "honeycomb", "Honeycomb", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "instacart", "Instacart", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "intercom", "Intercom", BoardGroup.GLOBAL),
    _board(JobProvider.ASHBY, "iterable", "Iterable", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "lattice", "Lattice", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "launchdarkly", "LaunchDarkly", BoardGroup.GLOBAL),
    _board(JobProvider.ASHBY, "linear", "Linear", BoardGroup.GLOBAL),
    _board(JobProvider.LEVER, "linkedin", "LinkedIn", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "lyft", "Lyft", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "mercury", "Mercury", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "mixpanel", "Mixpanel", BoardGroup.GLOBAL),
    _board(JobProvider.ASHBY, "mollie", "Mollie", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "mongodb", "MongoDB", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "monzo", "Monzo", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "n26", "N26", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "neo4j", "Neo4j", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "newrelic", "New Relic", BoardGroup.GLOBAL),
    _board(JobProvider.ASHBY, "notion", "Notion", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "okta", "Okta", BoardGroup.GLOBAL),
    _board(JobProvider.LEVER, "outreach", "Outreach", BoardGroup.GLOBAL),
    _board(JobProvider.ASHBY, "oyster", "Oyster", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "pagerduty", "PagerDuty", BoardGroup.GLOBAL),
    _board(JobProvider.LEVER, "palantir", "Palantir", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "peloton", "Peloton", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "pinterest", "Pinterest", BoardGroup.GLOBAL),
    _board(JobProvider.ASHBY, "plaid", "Plaid", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "planetscale", "PlanetScale", BoardGroup.GLOBAL),
    _board(JobProvider.ASHBY, "posthog", "PostHog", BoardGroup.GLOBAL),
    _board(JobProvider.ASHBY, "prefect", "Prefect", BoardGroup.GLOBAL),
    _board(JobProvider.ASHBY, "railway", "Railway", BoardGroup.GLOBAL),
    _board(JobProvider.ASHBY, "ramp", "Ramp", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "reddit", "Reddit", BoardGroup.GLOBAL),
    _board(JobProvider.ASHBY, "redis", "Redis", BoardGroup.GLOBAL),
    _board(JobProvider.ASHBY, "render", "Render", BoardGroup.GLOBAL),
    _board(JobProvider.ASHBY, "replit", "Replit", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "riotgames", "Riot Games", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "robinhood", "Robinhood", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "roblox", "Roblox", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "samsara", "Samsara", BoardGroup.GLOBAL),
    _board(JobProvider.ASHBY, "sanity", "Sanity", BoardGroup.GLOBAL),
    _board(JobProvider.ASHBY, "sentry", "Sentry", BoardGroup.GLOBAL),
    _board(JobProvider.ASHBY, "snowflake", "Snowflake", BoardGroup.GLOBAL),
    _board(JobProvider.ASHBY, "snyk", "Snyk", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "stripe", "Stripe", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "sumologic", "Sumo Logic", BoardGroup.GLOBAL),
    _board(JobProvider.ASHBY, "supabase", "Supabase", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "tailscale", "Tailscale", BoardGroup.GLOBAL),
    _board(JobProvider.ASHBY, "temporal", "Temporal", BoardGroup.GLOBAL),
    _board(JobProvider.ASHBY, "thoughtworks", "Thoughtworks", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "toast", "Toast", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "tripadvisor", "Tripadvisor", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "trivago", "trivago", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "twilio", "Twilio", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "valtech", "Valtech", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "vercel", "Vercel", BoardGroup.GLOBAL),
    _board(JobProvider.ASHBY, "webflow", "Webflow", BoardGroup.GLOBAL),
    _board(JobProvider.SMARTRECRUITERS, "wise", "Wise", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "wolt", "Wolt", BoardGroup.GLOBAL),
    _board(JobProvider.ASHBY, "workos", "WorkOS", BoardGroup.GLOBAL),
    _board(JobProvider.ASHBY, "xero", "Xero", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "yugabyte", "Yugabyte", BoardGroup.GLOBAL),
    _board(JobProvider.GREENHOUSE, "zscaler", "Zscaler", BoardGroup.GLOBAL),
)


def suggestions_not_added(existing: list[JobSource]) -> list[SuggestedBoard]:
    """The starter boards an admin has not added yet, in list order."""
    added = {(source.provider, source.board_token) for source in existing}
    return [board for board in SUGGESTED_BOARDS if (board.provider, board.board_token) not in added]
