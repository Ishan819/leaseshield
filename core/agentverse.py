"""Register a specialist agent on Agentverse at startup, using an Agentverse API key.

This does what clicking "Connect -> Mailbox" in the Agent Inspector does, so all five specialists get their own
Agentverse profile pages without five manual clicks. The orchestrator is connected the normal way (Inspector).
"""
from uagents import Agent
from uagents.mailbox import AgentverseConnectRequest, register_in_agentverse
from uagents_core.registration import AgentProfile, RegistrationRequest

import config

README_DIR = config.ROOT / "agent_readmes"


async def register_specialist(agent: Agent, key: str, title: str, description: str, logger) -> None:
    if not (config.AGENTVERSE_API_KEY and config.SUBAGENTS_MAILBOX):
        return
    readme_file = README_DIR / f"{key}.md"
    readme = readme_file.read_text() if readme_file.exists() else description
    details = RegistrationRequest(
        address=agent.address,
        name=title[:32],
        profile=AgentProfile(description=description[:300], readme=readme, avatar_url=config.AGENT_AVATAR_URL),
        endpoints=agent._endpoints,  # the Agentverse mailbox endpoint
        protocols=list(agent.protocols.keys()),
        metadata=agent.metadata,
    )
    try:
        resp = await register_in_agentverse(
            request=AgentverseConnectRequest(user_token=config.AGENTVERSE_API_KEY, agent_type="mailbox"),
            identity=agent._identity,
            prefix=agent._prefix,
            agentverse=agent._agentverse,
            agent_details=details,
        )
        if resp.success:
            logger.info(f"registered on Agentverse as '{title}'")
        else:
            logger.warning(f"Agentverse registration failed: {resp.detail}")
    except Exception as exc:  # never stop the audit pipeline because of a profile page
        logger.warning(f"Agentverse registration error: {exc}")
