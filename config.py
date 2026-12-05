"""Central configuration. Everything is read from environment variables (.env)."""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).parent / ".env")
except ImportError:  # python-dotenv is optional
    pass

ROOT = Path(__file__).parent

# --- ASI:One LLM (OpenAI-compatible). If no key is set, LeaseShield runs on its rule engine only.
ASI_ONE_API_KEY = os.getenv("ASI_ONE_API_KEY", "").strip()
ASI_ONE_BASE_URL = os.getenv("ASI_ONE_BASE_URL", "https://api.asi1.ai/v1")
ASI_ONE_MODEL = os.getenv("ASI_ONE_MODEL", "asi1")
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "40"))

# --- Agents
AGENT_SEED = os.getenv("AGENT_SEED", "leaseshield-CHANGE-ME-to-a-long-random-phrase")
AGENT_PORT = int(os.getenv("AGENT_PORT", "8000"))
AGENT_HANDLE = os.getenv("AGENT_HANDLE", "").strip() or None
# Orchestrator must use the mailbox to be reachable from ASI:One.
ORCHESTRATOR_MAILBOX = os.getenv("ORCHESTRATOR_MAILBOX", "true").lower() == "true"
# Agentverse API key (agentverse.ai -> profile -> API Keys). When set, the 5 specialist agents register
# themselves on Agentverse at startup, so they get their own profile pages. No clicking "Connect" needed.
AGENTVERSE_API_KEY = os.getenv("AGENTVERSE_API_KEY", "").strip()
SUBAGENTS_MAILBOX = os.getenv("SUBAGENTS_MAILBOX", "true" if AGENTVERSE_API_KEY else "false").lower() == "true"
# Public image used as the specialists' Agentverse avatar (e.g. the raw GitHub URL of assets/avatar.png).
AGENT_AVATAR_URL = os.getenv(
    "AGENT_AVATAR_URL", "https://raw.githubusercontent.com/Ishan819/leaseshield/main/assets/avatar.png").strip()

# --- ASI:One Interactive Cards (forms and confirm buttons inside ASI:One). Typed replies always work too.
CARDS_ENABLED = os.getenv("CARDS_ENABLED", "true").lower() == "true"

# --- Payments: "stripe" (real Stripe test/live keys via Fetch payment protocol),
# "test" (payment protocol messages, but transaction ids starting with test_ are accepted: LOCAL TESTING ONLY),
# "off" (no paywall, full audit is free).
PAYMENT_MODE = os.getenv("PAYMENT_MODE", "stripe").lower()
PRICE_USD_CENTS = int(os.getenv("PRICE_USD_CENTS", "900"))  # $9.00
STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY", "").strip()
STRIPE_PUBLISHABLE_KEY = os.getenv("STRIPE_PUBLISHABLE_KEY", "").strip()
STRIPE_CURRENCY = os.getenv("STRIPE_CURRENCY", "usd").lower()
STRIPE_PRODUCT_NAME = os.getenv("STRIPE_PRODUCT_NAME", "LeaseShield full lease audit")
STRIPE_SUCCESS_URL = os.getenv("STRIPE_SUCCESS_URL", "https://asi1.ai")

# --- Audit settings
FREE_PREVIEW_COUNT = int(os.getenv("FREE_PREVIEW_COUNT", "2"))
APPROVE_THRESHOLD = float(os.getenv("APPROVE_THRESHOLD", "0.70"))
REVIEW_THRESHOLD = float(os.getenv("REVIEW_THRESHOLD", "0.50"))
SUBAGENT_TIMEOUT_SECONDS = int(os.getenv("SUBAGENT_TIMEOUT_SECONDS", "90"))

if STRIPE_SECRET_KEY.endswith("..."):  # placeholder copied from .env.example
    STRIPE_SECRET_KEY = STRIPE_PUBLISHABLE_KEY = ""
if PAYMENT_MODE == "stripe" and not (STRIPE_SECRET_KEY and STRIPE_PUBLISHABLE_KEY):
    print("[LeaseShield] PAYMENT_MODE=stripe but Stripe keys are missing; falling back to PAYMENT_MODE=off.")
    PAYMENT_MODE = "off"
