"""Messages exchanged between LeaseShield agents (uAgents Models)."""
from typing import Optional

from uagents import Model


class LeaseFacts(Model):
    city: Optional[str] = None
    in_san_jose: Optional[bool] = None
    year_built: Optional[int] = None
    units: Optional[int] = None
    monthly_rent: Optional[float] = None


class Clause(Model):
    no: int
    heading: str
    text: str


class Finding(Model):
    id: str
    clause_no: int
    clause_heading: str
    quote: str
    rule_id: str
    title: str
    risk: str  # high | medium | low
    plain_english: str
    why: str
    jurisdiction: str
    law: str
    source_url: str
    last_checked: str
    confidence: float
    origin: str = "rule-engine"  # rule-engine | llm
    applies_note: str = ""
    critic_passed: bool = False
    critic_notes: str = ""


class RuleStatus(Model):
    rule_id: str
    title: str
    status: str  # flagged | clear | needs-info
    note: str = ""


# ---- Privacy agent
class RedactRequest(Model):
    text: str


class RedactResponse(Model):
    text: str
    facts: LeaseFacts
    redaction_counts: dict[str, int]


# ---- Clause agent
class ClauseRequest(Model):
    text: str


class ClauseResponse(Model):
    clauses: list[Clause]


# ---- Risk agent
class RiskRequest(Model):
    clauses: list[Clause]
    facts: LeaseFacts


class RiskResponse(Model):
    findings: list[Finding]


# ---- Critic agent
class CriticRequest(Model):
    lease_text: str
    findings: list[Finding]
    facts: LeaseFacts


class CriticResponse(Model):
    approved: list[Finding]
    needs_review: list[Finding]
    rejected: list[Finding]
    coverage: list[RuleStatus]


# ---- Negotiation agent
class NegotiationRequest(Model):
    findings: list[Finding]
    tone: str  # friendly | firm | data | minimal
    facts: LeaseFacts


class NegotiationResponse(Model):
    letter: str
