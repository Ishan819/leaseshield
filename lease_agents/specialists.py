"""The five specialist agents. Each one does a single job and replies to the orchestrator.

They do not speak the chat protocol (only the orchestrator is user-facing), but each publishes its own
protocol manifest so it can be registered and discovered on Agentverse when SUBAGENTS_MAILBOX=true.
"""
from uagents import Agent, Context, Protocol

import config
from core.agentverse import register_specialist
from core.clauses import split_clauses
from core.critic import review
from core.negotiate import write_letter
from core.redact import redact
from core.risk import analyze
from models import (
    Clause, ClauseRequest, ClauseResponse, CriticRequest, CriticResponse, Finding, LeaseFacts,
    NegotiationRequest, NegotiationResponse, RedactRequest, RedactResponse, RiskRequest, RiskResponse, RuleStatus,
)


TITLES = {
    "privacy": "LeaseShield Privacy Agent",
    "clauses": "LeaseShield Clause Agent",
    "risk": "LeaseShield Risk Agent",
    "critic": "LeaseShield Critic Agent",
    "negotiation": "LeaseShield Negotiation Agent",
}


def _agent(name: str, description: str) -> Agent:
    agent = Agent(
        name=f"leaseshield-{name}",
        seed=f"{config.AGENT_SEED}-{name}",
        mailbox=config.SUBAGENTS_MAILBOX,
        publish_agent_details=config.SUBAGENTS_MAILBOX,
        description=description,
        # Only the orchestrator answers the Agentverse inspector on the shared port;
        # with several inspectors on one port, Agentverse can't tell which agent to connect.
        # The specialists register themselves instead (core/agentverse.py, needs AGENTVERSE_API_KEY).
        enable_agent_inspector=False,
    )

    @agent.on_event("startup")
    async def _register(ctx: Context):
        await register_specialist(agent, name, TITLES[name], description, ctx.logger)

    return agent


def _facts(f: LeaseFacts) -> dict:
    return {k: v for k, v in f.dict().items() if v is not None}


def build_privacy_agent() -> Agent:
    agent = _agent("privacy", "Removes names, emails, phone numbers and addresses from leases before analysis.")
    proto = Protocol(name="LeaseShieldPrivacy", version="1.0.0")

    @proto.on_message(RedactRequest, replies={RedactResponse})
    async def handle(ctx: Context, sender: str, msg: RedactRequest):
        text, facts, counts = redact(msg.text)
        ctx.logger.info(f"redacted {counts}")
        await ctx.send(sender, RedactResponse(text=text, facts=LeaseFacts(**facts), redaction_counts=counts))

    agent.include(proto, publish_manifest=config.SUBAGENTS_MAILBOX)
    return agent


def build_clause_agent() -> Agent:
    agent = _agent("clauses", "Splits a residential lease into numbered clauses.")
    proto = Protocol(name="LeaseShieldClauses", version="1.0.0")

    @proto.on_message(ClauseRequest, replies={ClauseResponse})
    async def handle(ctx: Context, sender: str, msg: ClauseRequest):
        clauses = [Clause(**c) for c in split_clauses(msg.text)]
        ctx.logger.info(f"found {len(clauses)} clauses")
        await ctx.send(sender, ClauseResponse(clauses=clauses))

    agent.include(proto, publish_manifest=config.SUBAGENTS_MAILBOX)
    return agent


def build_risk_agent() -> Agent:
    agent = _agent("risk", "Flags California and San Jose lease clauses that may break tenant law, citing the rule.")
    proto = Protocol(name="LeaseShieldRisk", version="1.0.0")

    @proto.on_message(RiskRequest, replies={RiskResponse})
    async def handle(ctx: Context, sender: str, msg: RiskRequest):
        findings = await analyze([c.dict() for c in msg.clauses], _facts(msg.facts))
        ctx.logger.info(f"{len(findings)} candidate findings")
        await ctx.send(sender, RiskResponse(findings=[Finding(**f) for f in findings]))

    agent.include(proto, publish_manifest=config.SUBAGENTS_MAILBOX)
    return agent


def build_critic_agent() -> Agent:
    agent = _agent("critic", "Second-opinion reviewer: verifies every lease finding against the exact text and law.")
    proto = Protocol(name="LeaseShieldCritic", version="1.0.0")

    @proto.on_message(CriticRequest, replies={CriticResponse})
    async def handle(ctx: Context, sender: str, msg: CriticRequest):
        result = await review(msg.lease_text, [f.dict() for f in msg.findings], _facts(msg.facts))
        ctx.logger.info(f"approved={len(result['approved'])} review={len(result['needs_review'])} "
                        f"rejected={len(result['rejected'])}")
        await ctx.send(sender, CriticResponse(
            approved=[Finding(**f) for f in result["approved"]],
            needs_review=[Finding(**f) for f in result["needs_review"]],
            rejected=[Finding(**f) for f in result["rejected"]],
            coverage=[RuleStatus(**c) for c in result["coverage"]],
        ))

    agent.include(proto, publish_manifest=config.SUBAGENTS_MAILBOX)
    return agent


def build_negotiation_agent() -> Agent:
    agent = _agent("negotiation", "Drafts a landlord negotiation email for selected lease issues in a chosen tone.")
    proto = Protocol(name="LeaseShieldNegotiation", version="1.0.0")

    @proto.on_message(NegotiationRequest, replies={NegotiationResponse})
    async def handle(ctx: Context, sender: str, msg: NegotiationRequest):
        letter = await write_letter([f.dict() for f in msg.findings], msg.tone)
        await ctx.send(sender, NegotiationResponse(letter=letter))

    agent.include(proto, publish_manifest=config.SUBAGENTS_MAILBOX)
    return agent
