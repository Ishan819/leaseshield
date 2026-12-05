"""Natural-language + out-of-state end-to-end test: a fake ASI:One user chats with LeaseShield through the real agents,
including the payment protocol (PAYMENT_MODE=test accepts transaction ids starting with test_).

    python -m tests.local_chat_test
No internet, Agentverse or API keys needed.
"""
import asyncio
import os
import sys
from datetime import datetime, timezone
from uuid import uuid4

os.environ.update(ORCHESTRATOR_MAILBOX="false", SUBAGENTS_MAILBOX="false", PAYMENT_MODE="test", AGENT_PORT="8097")
if "--with-llm" not in sys.argv:
    os.environ["ASI_ONE_API_KEY"] = ""

from uagents import Agent, Bureau, Context, Protocol  # noqa: E402
from uagents_core.contrib.protocols.chat import ChatAcknowledgement, ChatMessage, TextContent  # noqa: E402
from uagents_core.contrib.protocols.payment import (  # noqa: E402
    CancelPayment, CommitPayment, CompletePayment, Funds, RequestPayment,
)

import glob  # noqa: E402
for _f in glob.glob('agent*_data.json'):  # start every test with a clean slate
    os.remove(_f)

from run import build_all  # noqa: E402

WILLOW = open("sample_leases/willow_grove_lease.txt").read()
TEXAS = ("RESIDENTIAL LEASE\nThis lease is between Lone Star Rentals LLC (\"Landlord\") and Sam Lee (\"Tenant\").\n"
         "1. PREMISES. 12 Main Street, Austin, TX 78701.\n2. RENT. Tenant shall pay monthly rent of $1,800.00.\n"
         "3. SECURITY DEPOSIT. Tenant shall pay a security deposit of $3,600.00.\n4. LAW. This lease is governed by the laws of Texas.")
SCRIPT_NL = [
    ("@agent1qexample " + TEXAS, "looks like it's from"),
    ("@agent1qexample " + WILLOW, "3 quick questions"),
    ("@agent1qexample what do you mean by units?", "reply in one line"),
    ("@agent1qexample Yes it's in San Jose, built in 1968, and there are 6 units", "Type pay to unlock"),
    ("@agent1qexample ok let's unlock it", "PAYMENT REQUEST"),
    ("__PAY__", "Let's write your email"),
    ("@agent1qexample what does issue 3 mean?", "To draft your email"),
    ("@agent1qexample the entry and late fee ones, keep it polite please", "Your negotiation email (Friendly)"),
]
SCRIPT_ORIG = [
    ("hi", "I'm LeaseShield"),
    ("@agent1qexample demo", "3 quick questions"),
    ("@agent1qexample yes, 1972, 4", "Type pay to unlock"),
    ("@agent1qexample pay", "PAYMENT REQUEST"),          # preview + RequestPayment
    ("__PAY__", "Let's write your email"),        # CommitPayment -> full report -> selection prompt
    ("1, 2, 5 B", "Your negotiation email"),
    ("all C", "Your negotiation email"),
]

SCRIPT = SCRIPT_NL

transcript: list[str] = []
received = asyncio.Event()
last_request: dict = {}


def chat(text: str) -> ChatMessage:
    return ChatMessage(timestamp=datetime.now(timezone.utc), msg_id=uuid4(), content=[TextContent(text=text)])


def main():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    orchestrator, specialists = build_all()
    user = Agent(name="test-user", seed="leaseshield-local-test-user", publish_agent_details=False)
    proto = Protocol(name="TestUser")

    @proto.on_message(ChatMessage)
    async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
        await ctx.send(sender, ChatAcknowledgement(timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
        text = " ".join(c.text for c in msg.content if isinstance(c, TextContent))
        transcript.append("AGENT: " + text)
        received.set()

    @proto.on_message(ChatAcknowledgement)
    async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
        pass

    @proto.on_message(RequestPayment)
    async def on_req(ctx: Context, sender: str, msg: RequestPayment):
        transcript.append(f"PAYMENT REQUEST: {msg.accepted_funds[0].amount} {msg.accepted_funds[0].currency} "
                          f"via {msg.accepted_funds[0].payment_method}: {msg.description}")
        last_request["msg"] = msg

    @proto.on_message(CompletePayment)
    async def on_complete(ctx: Context, sender: str, msg: CompletePayment):
        transcript.append(f"PAYMENT COMPLETE: {msg.transaction_id}")

    @proto.on_message(CancelPayment)
    async def on_cancel(ctx: Context, sender: str, msg: CancelPayment):
        transcript.append(f"PAYMENT CANCELLED: {msg.reason}")

    user.include(proto)

    async def wait_for(marker: str, timeout: float = 60):
        end = loop.time() + timeout
        while loop.time() < end:
            if any(marker in t for t in transcript):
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
                    transcript.append("USER: [pays with test card]")
                    await ctx.send(orchestrator.address, CommitPayment(
                        funds=req.accepted_funds[0], recipient=req.recipient, transaction_id="test_cs_123",
                        reference=req.reference))
                else:
                    transcript.append("USER: " + text)
                    await ctx.send(orchestrator.address, chat(text))
                ok = await wait_for(marker)
                if ok:
                    await asyncio.sleep(0.5)  # let trailing messages arrive
                ok_all &= ok
                print(f"--- step {text!r}: {'OK' if ok else 'MISSING ' + marker}")
                del start
            with open("tests/transcript.md", "w") as fh:
                fh.write("\n\n".join(transcript))
            print("\nRESULT:", "PASS" if ok_all else "FAIL", "| transcript written to tests/transcript.md")
            os._exit(0 if ok_all else 1)

        loop.create_task(go())

    bureau = Bureau(port=8097, loop=loop)
    for a in [orchestrator, *specialists.values(), user]:
        bureau.add(a)
    bureau.run()


if __name__ == "__main__":
    main()
