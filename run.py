"""Start all six LeaseShield agents in one process.

    python run.py

Then open the Agent Inspector link printed for the 'leaseshield' agent, click Connect -> Mailbox,
and chat with it from ASI:One.
"""
import asyncio

from uagents import Bureau

import config
from lease_agents.orchestrator import build_orchestrator
from lease_agents.specialists import (
    build_clause_agent, build_critic_agent, build_negotiation_agent, build_privacy_agent, build_risk_agent,
)


def build_all():
    specialists = {
        "privacy": build_privacy_agent(),
        "clauses": build_clause_agent(),
        "risk": build_risk_agent(),
        "critic": build_critic_agent(),
        "negotiation": build_negotiation_agent(),
    }
    orchestrator = build_orchestrator({name: a.address for name, a in specialists.items()})
    return orchestrator, specialists


def fill_readme_addresses(orchestrator: str, specialists: dict[str, str]) -> None:
    """Put this deployment's agent addresses into README.md (only replaces the {{...}} placeholders)."""
    readme = config.ROOT / "README.md"
    text = readme.read_text()
    filled = text.replace("{{ORCHESTRATOR}}", orchestrator)
    for name, address in specialists.items():
        filled = filled.replace("{{" + name.upper() + "}}", address)
    if filled != text:
        readme.write_text(filled)
        print("README.md: agent addresses filled in. Commit and push it to GitHub.")


def main():
    # Python 3.12+ no longer creates a default event loop for us.
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    orchestrator, specialists = build_all()
    fill_readme_addresses(orchestrator.address, {n: a.address for n, a in specialists.items()})
    print("\n=== LeaseShield agents ===")
    print(f"orchestrator  {orchestrator.address}   <- chat with this one on ASI:One")
    for name, a in specialists.items():
        print(f"{name:<13} {a.address}")
    print("\nConnect the orchestrator (open in Chrome, sign in, click Connect -> Mailbox):")
    print(f"https://agentverse.ai/inspect/?uri=http%3A//127.0.0.1%3A{config.AGENT_PORT}&address={orchestrator.address}\n")
    print(f"payment mode: {config.PAYMENT_MODE} | ASI:One LLM: {'on' if config.ASI_ONE_API_KEY else 'off (rule engine only)'}"
          f" | cards: {'on' if config.CARDS_ENABLED else 'off'}")
    print("specialists on Agentverse: " + ("registering automatically (look for 'registered on Agentverse')"
                                          if config.SUBAGENTS_MAILBOX and config.AGENTVERSE_API_KEY
                                          else "off (add AGENTVERSE_API_KEY to .env to register them)") + "\n")

    bureau = Bureau(port=config.AGENT_PORT, loop=loop)
    bureau.add(orchestrator)
    for a in specialists.values():
        bureau.add(a)
    bureau.run()


if __name__ == "__main__":
    main()
