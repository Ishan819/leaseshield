"""End-to-end test of the ASI:One Interactive Card flow: every step is answered by submitting a card
(JSON, as ASI:One sends it for a direct @mention), plus one prose reply (as the ASI:One planner sends it).

    python -m tests.cards_test
"""
import asyncio
import glob
import json
import os
from datetime import datetime, timezone
from uuid import uuid4

os.environ.update(ORCHESTRATOR_MAILBOX="false", SUBAGENTS_MAILBOX="false", PAYMENT_MODE="test", AGENT_PORT="8097",
                  ASI_ONE_API_KEY="", AGENTVERSE_API_KEY="", CARDS_ENABLED="true")

from uagents import Agent, Bureau, Context, Protocol  # noqa: E402
from uagents_core.contrib.protocols.chat import (  # noqa: E402
    ChatAcknowledgement, ChatMessage, MetadataContent, TextContent,
)
from uagents_core.contrib.protocols.payment import CommitPayment, RequestPayment  # noqa: E402

for _f in glob.glob("agent*_data.json"):
    os.remove(_f)

from run import build_all  # noqa: E402

J = json.dumps
SCRIPT = [
    ("hi", "CARD review: LeaseShield"),
    ("@leaseshield-sj " + J({"action": "demo"}), "CARD form: 3 quick questions"),
    (J({"in_san_jose": "yes", "year_built": "1972", "units": 4, "monthly_rent": "", "action": "lease_facts"}),
     "CARD review: Unlock the full audit"),
    (J({"action": "not_now"}), "No problem"),
    (J({"action": "unlock"}), "PAYMENT REQUEST"),
    ("__PAY__", "CARD form: Write my email"),
    (J({"issues": "1, 3", "tone": "firm", "action": "draft_email"}), "Firm"),
    ("The user selected issue_2 and issue_4 with a friendly tone and clicked Draft my email", "Friendly"),
    (J({"action": "lease_facts"}), "earlier step"),
]

transcript: list[str] = []
received = asyncio.Event()
last_request: dict = {}


def chat(text: str) -> ChatMessage:
    return ChatMessage(timestamp=datetime.now(timezone.utc), msg_id=uuid4(), content=[TextContent(text=text)])


def main():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    orchestrator, specialists = build_all()
    user = Agent(name="card-user", seed="leaseshield-card-test-user", publish_agent_details=False)
    proto = Protocol(name="CardUser")

    @proto.on_message(ChatMessage)
    async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
        await ctx.send(sender, ChatAcknowledgement(timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
        for c in msg.content:
            if isinstance(c, TextContent):
                transcript.append("AGENT: " + c.text)
            elif isinstance(c, MetadataContent):
                md = c.metadata
                assert md["card_protocol_version"] == "1" and isinstance(md["card_payload"], str)
                payload = json.loads(md["card_payload"])
                transcript.append(f"CARD {md['card_kind']}: {payload['title']}")
        received.set()

    @proto.on_message(ChatAcknowledgement)
    async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
        pass

    @proto.on_message(RequestPayment)
    async def on_req(ctx: Context, sender: str, msg: RequestPayment):
        transcript.append(f"PAYMENT REQUEST: {msg.accepted_funds[0].amount} USD")
        last_request["msg"] = msg

    user.include(proto)

    async def wait_for(marker: str, start: int, timeout: float = 60) -> bool:
        end = loop.time() + timeout
        while loop.time() < end:
            if any(marker in t for t in transcript[start:]):
                return True
            received.clear()
            try:
                await asyncio.wait_for(received.wait(), timeout=1)
            except asyncio.TimeoutError:
                pass
        return False

    @user.on_event("startup")
    async def run_script(ctx: Context):
        async def go():
            await asyncio.sleep(6)
            ok_all = True
            for text, marker in SCRIPT:
                start = len(transcript)
                if text == "__PAY__":
                    req: RequestPayment = last_request["msg"]
                    transcript.append("USER: [pays]")
                    await ctx.send(orchestrator.address, CommitPayment(
                        funds=req.accepted_funds[0], recipient=req.recipient, transaction_id="test_cs_1",
                        reference=req.reference))
                else:
                    transcript.append("USER: " + text)
                    await ctx.send(orchestrator.address, chat(text))
                ok = await wait_for(marker, start)
                await asyncio.sleep(1.2)
                ok_all &= ok
                print(f"--- {text[:60]!r}: {'OK' if ok else 'MISSING ' + marker}")
            with open("tests/cards_transcript.md", "w") as fh:
                fh.write("\n\n".join(transcript))
            print("\nRESULT:", "PASS" if ok_all else "FAIL")
            os._exit(0 if ok_all else 1)

        loop.create_task(go())

    bureau = Bureau(port=8097, loop=loop)
    for a in [orchestrator, *specialists.values(), user]:
        bureau.add(a)
    bureau.run()


if __name__ == "__main__":
    main()
