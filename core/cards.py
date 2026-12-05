"""ASI:One Interactive Cards.

A card rides inside a normal Chat Protocol message as a MetadataContent block. When the user submits it,
ASI:One sends the result back as a chat message: a JSON string (direct @mention) or a prose sentence (via the
ASI:One planner). Every card has a typed fallback, so the agent works the same if a card doesn't render.
"""
import json
import re

import config
from core.negotiate import TONES


def metadata(kind: str, payload: dict) -> dict[str, str]:
    """All values must be strings, and card_payload must be JSON text."""
    return {
        "card_protocol_version": "1",
        "requires_card_interaction": "true",
        "card_kind": kind,
        "card_payload": json.dumps(payload),
        "preferred_drawer_width_px": "560",
    }


def _price() -> str:
    return f"${config.PRICE_USD_CENTS / 100:.2f}"


# ---------------------------------------------------------------- cards
def intro_card() -> tuple[str, dict]:
    price = f"2 issues free · full audit {_price()}" if config.PAYMENT_MODE != "off" else "Free"
    return "review", {
        "title": "LeaseShield · California lease audit",
        "summary_rows": [
            {"label": "Covers", "value": "California law + San José city rules"},
            {"label": "Checks", "value": "10 tenant-law rules, each with a source link"},
            {"label": "Privacy", "value": "Names, emails, phones and addresses removed first"},
            {"label": "Price", "value": price},
        ],
        "approve_cta": {"label": "Try a sample lease", "selection": {"action": "demo"}, "primary": True},
        "reject_cta": {"label": "I'll paste my own lease", "selection": {"action": "paste_own"}},
    }


def facts_card(facts: dict) -> tuple[str, dict]:
    return "form", {
        "title": "3 quick questions so the right laws apply",
        "fields": [
            {"name": "in_san_jose", "kind": "select", "label": "Is the unit inside San José city limits?",
             "required": True, "options": [
                 {"value": "yes", "label": "Yes, San José"},
                 {"value": "no", "label": "No, another California city"},
                 {"value": "unknown", "label": "Not sure"},
             ]},
            {"name": "city", "kind": "text", "label": "City (only if not San José)"},
            {"name": "year_built", "kind": "number", "label": "Year the building was built (blank if unknown)"},
            {"name": "units", "kind": "number", "label": "Number of units in the building (blank if unknown)"},
            {"name": "monthly_rent", "kind": "number",
             "label": "Monthly rent in $" + (" (detected, change if wrong)" if facts.get("monthly_rent") else " (optional)")},
        ],
        "submit_cta": {"label": "Run my audit", "selection": {"action": "lease_facts"}},
    }


def unlock_card(audit: dict) -> tuple[str, dict]:
    total = len(audit["approved"]) + len(audit["needs_review"])
    return "review", {
        "title": f"Unlock the full audit · {_price()}",
        "summary_rows": [
            {"label": "Issues found", "value": f"{total} (2 shown free)"},
            {"label": "You get", "value": "Every finding with quote, law and source link"},
            {"label": "Plus", "value": "Coverage report + negotiation email to your landlord"},
            {"label": "Payment", "value": f"{_price()} one time, secure Stripe checkout"},
        ],
        "approve_cta": {"label": f"Unlock for {_price()}", "selection": {"action": "unlock"}, "primary": True},
        "reject_cta": {"label": "Not now", "selection": {"action": "not_now"}},
    }


def email_card(audit: dict) -> tuple[str, dict]:
    n = len(audit["approved"]) + len(audit["needs_review"])
    return "form", {
        "title": "Write my email to the landlord",
        "fields": [
            {"name": "issues", "kind": "text",
             "label": f"Issue numbers from the table, e.g. 1, 3, 5 (blank = all {n})"},
            {"name": "tone", "kind": "select", "label": "Tone of the email", "required": True, "options": [
                {"value": "friendly", "label": "A · Friendly"},
                {"value": "firm", "label": "B · Firm but professional"},
                {"value": "data", "label": "C · Data-driven (quotes and laws)"},
                {"value": "minimal", "label": "D · Minimal change request"},
            ]},
        ],
        "submit_cta": {"label": "Draft my email", "selection": {"action": "draft_email"}},
    }


# ---------------------------------------------------------------- reading card replies
def parse_reply(text: str) -> dict | None:
    """Return the submitted card as a dict if the message is card JSON, else None."""
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except (json.JSONDecodeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    if isinstance(data.get("selection"), dict):  # tolerate a wrapped shape
        data = {**data, **data["selection"]}
    return data if "action" in data else None


def _truthy(v) -> bool:
    return v is True or str(v).strip().lower() in {"true", "on", "yes", "1", "checked"}


def _num(v, lo: float, hi: float) -> float | None:
    try:
        n = float(str(v).replace(",", "").replace("$", "").strip())
    except (TypeError, ValueError):
        return None
    return n if lo <= n <= hi else None


def facts_from_card(card: dict, facts: dict) -> dict:
    facts = dict(facts)
    answer = str(card.get("in_san_jose", "")).lower()
    if answer == "yes":
        facts.update(in_san_jose=True, city="San Jose")
    elif answer == "no":
        city = str(card.get("city") or "").strip()
        facts.update(in_san_jose=False, city=city.title() if city and not re.search(r"san jos", city, re.I) else None)
    year = _num(card.get("year_built"), 1800, 2030)
    if year:
        facts["year_built"] = int(year)
    units = _num(card.get("units"), 1, 9999)
    if units:
        facts["units"] = int(units)
    rent = _num(card.get("monthly_rent"), 100, 100000)
    if rent:
        facts["monthly_rent"] = rent
    return facts


def selection_from_card(card: dict, n: int) -> tuple[list[int], str | None]:
    typed = {int(x) for x in re.findall(r"\d{1,2}", str(card.get("issues") or "")) if 1 <= int(x) <= n}
    ticked = {i for i in range(1, n + 1) if _truthy(card.get(f"issue_{i}"))}
    nums = sorted(typed | ticked) or list(range(1, n + 1))
    tone = str(card.get("tone") or "").lower()
    return nums, (tone if tone in TONES else None)
