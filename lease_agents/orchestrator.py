"""LeaseShield orchestrator: the only user-facing agent (Chat Protocol + Payment Protocol).

Conversation flow:
  idle -> (lease pasted / 'demo') -> awaiting_facts -> audit -> awaiting_payment -> awaiting_selection -> done
"""
import asyncio
import json
import re
import time
from datetime import datetime, timezone
from uuid import uuid4

from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement, ChatMessage, MetadataContent, TextContent, chat_protocol_spec,
)
from uagents_core.contrib.protocols.payment import (
    CancelPayment, CommitPayment, CompletePayment, Funds, RejectPayment, RequestPayment, payment_protocol_spec,
)

import config
from core import cards, llm, report
from core.negotiate import TONES
from models import (
    ClauseRequest, ClauseResponse, CriticRequest, CriticResponse, Finding, LeaseFacts, NegotiationRequest,
    NegotiationResponse, RedactRequest, RedactResponse, RiskRequest, RiskResponse,
)

STATE_TTL_SECONDS = 2 * 60 * 60
DEMO_LEASE = (config.ROOT / "sample_leases" / "san_jose_demo_lease.txt").read_text()
WORD_NUMBERS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "eight": 8, "ten": 10, "twelve": 12}
TONE_CODES = {"a": "friendly", "b": "firm", "c": "data", "d": "minimal"}


# ---------------------------------------------------------------- helpers
def make_chat(text: str, card: tuple[str, dict] | None = None) -> ChatMessage:
    """A chat message, optionally carrying an ASI:One Interactive Card."""
    content = [TextContent(text=text)]
    if card and config.CARDS_ENABLED:
        content.append(MetadataContent(metadata=cards.metadata(*card)))
    return ChatMessage(timestamp=datetime.now(timezone.utc), msg_id=uuid4(), content=content)


def extract_text(msg: ChatMessage) -> str:
    return " ".join(c.text for c in msg.content if isinstance(c, TextContent) and c.text).strip()


def _key(sender: str) -> str:
    return f"leaseshield:{sender}"


def load_state(ctx: Context, sender: str) -> dict:
    raw = ctx.storage.get(_key(sender))
    try:
        state = json.loads(raw) if isinstance(raw, str) else (raw or {})
    except json.JSONDecodeError:
        state = {}
    if not state or time.time() > float(state.get("expires_at", 0)):
        return {"stage": "idle"}
    return state


def save_state(ctx: Context, sender: str, state: dict) -> None:
    state["expires_at"] = time.time() + STATE_TTL_SECONDS
    ctx.storage.set(_key(sender), json.dumps(state))


def clear_state(ctx: Context, sender: str) -> None:
    ctx.storage.set(_key(sender), "{}")


def looks_like_lease(text: str) -> bool:
    hits = len(re.findall(r"\b(lease|landlord|tenant|rent|premises|security deposit|term)\b", text, re.I))
    return len(text) > 250 and hits >= 3


def parse_facts_reply(text: str, facts: dict) -> dict:
    t = " " + text.lower() + " "
    m = re.search(r"rent\D{0,10}\$?\s?([\d,]{3,7})", t)
    if m:
        facts["monthly_rent"] = float(m.group(1).replace(",", ""))
        t = t.replace(m.group(0), " ")
    # City: check negatives first ("not in San Jose", "outside", "Sunnyvale").
    if re.search(r"\b(not in|isn'?t in|outside( of)?|not inside)\s+(the\s+)?(city of\s+)?san jos[eé]|^\s*no\b(?!\s+(idea|clue))|\bnope\b", t):
        facts["in_san_jose"] = False
        m2 = re.search(r"\bin\s+([a-z][a-z ]{2,20}?)(?:[.,;]|\s+built|\s+with|$)", t.split("san jos")[-1])
        facts["city"] = m2.group(1).strip().title() if m2 else None
    elif re.search(r"^\s*(yes|y|yeah|yep|yup|correct|sure)\b|\bsan jos[eé]\b|\binside\b", t):
        facts["in_san_jose"] = True
        facts["city"] = "San Jose"
    m = re.search(r"\b(1[89]\d{2}|20\d{2})s?\b", t)
    if m:
        facts["year_built"] = int(m.group(1))
        t = t.replace(m.group(0), " ")
    m = re.search(r"\b(\d{1,3})\s*(?:units?|apartments?|apts?|homes?|doors?)\b", t) or re.search(r"\b(\d{1,3})\b", t) \
        or re.search(r"\b(" + "|".join(WORD_NUMBERS) + r")\b", t)
    if m:
        raw = m.group(1)
        n = int(raw) if raw.isdigit() else WORD_NUMBERS[raw]
        if 1 <= n <= 999:
            facts["units"] = n
    return facts


def facts_reply_has_answers(text: str) -> bool:
    return bool(re.search(r"\b(yes|no|yeah|yep|nope|san jos|unknown|not sure|don'?t know|no idea|\d)", text.lower()))


ISSUE_KEYWORDS = {
    "R1": ["deposit"], "R2": ["rent increase", "increase", "raise", "rent cap"], "R3": ["rent increase", "increase", "raise"],
    "R4": ["check fee", "notice fee", "processing fee", "admin fee", "administrative fee", "banned fee", "check", "notice"], "R5": ["cleaning", "deduction", "carpet", "non-refundable"],
    "R6": ["entry", "enter", "access", "privacy"], "R7": ["waiver", "liability", "negligence", "waive"],
    "R8": ["renewal", "renew", "auto-renew"], "R9": ["termination", "terminate", "eviction", "evict", "just cause"],
    "R10": ["late fee", "late"],
}


def parse_selection(text: str, n: int, findings: list[dict] | None = None) -> tuple[list[int], str | None]:
    t = re.sub(r"clause\s*\d+", " ", text.lower())  # "(clause 4)" in a card label is not an issue number
    t = re.sub(r"issue[_ ]?(\d{1,2})", r" \1 ", t)       # "issue_3" from a card reply
    tone = None
    synonyms = (
        ("friendly", ("friendly", "polite", "nice", "warm", "kind", "soft", "gentle")),
        ("firm", ("firm", "strong", "strict", "assertive", "direct", "professional")),
        ("data", ("data", "legal", "cite", "citation", "law", "detailed", "evidence")),
        ("minimal", ("minimal", "short", "brief", "simple", "small", "minor", "quick")),
    )
    for code, words in synonyms:
        if any(re.search(rf"\b{w}", t) for w in words):
            tone = code
            break
    if tone is None:
        letters = re.findall(r"(?:^|[\s,(])([abcd])(?=$|[\s,.)!])", t)
        if letters:
            tone = TONE_CODES[letters[-1]]
    if re.search(r"\b(all|everything|every issue|all of them)\b", t):
        return list(range(1, n + 1)), tone
    nums = {int(x) for x in re.findall(r"\b(\d{1,2})\b", t) if 1 <= int(x) <= n}
    for i, f in enumerate(findings or [], 1):  # "the deposit and entry ones"
        if any(re.search(rf"\b{re.escape(k)}", t) for k in ISSUE_KEYWORDS.get(f["rule_id"], [])):
            nums.add(i)
    return sorted(nums), tone


US_STATES = ["Alabama", "Alaska", "Arizona", "Arkansas", "Colorado", "Connecticut", "Delaware", "Florida", "Georgia",
             "Hawaii", "Idaho", "Illinois", "Indiana", "Iowa", "Kansas", "Kentucky", "Louisiana", "Maine", "Maryland",
             "Massachusetts", "Michigan", "Minnesota", "Mississippi", "Missouri", "Montana", "Nebraska", "Nevada",
             "New Hampshire", "New Jersey", "New Mexico", "New York", "North Carolina", "North Dakota", "Ohio", "Oklahoma",
             "Oregon", "Pennsylvania", "Rhode Island", "South Carolina", "South Dakota", "Tennessee", "Texas", "Utah",
             "Vermont", "Virginia", "Washington", "West Virginia", "Wisconsin", "Wyoming"]
STATE_CODES = ("AL AK AZ AR CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK "
               "OR PA RI SC SD TN TX UT VT VA WA WV WI WY").split()


def other_state(text: str) -> str | None:
    """Return the state name if the lease clearly isn't in California."""
    if re.search(r"\bCalifornia\b|,\s*CA\s+9\d{4}", text):
        return None
    for st in US_STATES:
        if re.search(rf"\b(?:State of {st}|laws of {st}|{st} law|, {st}\b)", text):
            return st
    m = re.search(r",\s*(" + "|".join(STATE_CODES) + r")\s+\d{5}\b", text)
    return m.group(1) if m else None


# ---------------------------------------------------------------- agent
def build_orchestrator(addresses: dict[str, str]) -> Agent:
    kwargs = dict(
        name="leaseshield",
        seed=config.AGENT_SEED,
        mailbox=config.ORCHESTRATOR_MAILBOX,
        publish_agent_details=config.ORCHESTRATOR_MAILBOX,
        readme_path=str(config.ROOT / "AGENT_README.md"),
        description="LeaseShield audits California residential leases (San Jose rules built in): evidence-backed "
                    "red flags with law citations, a second-opinion critic, and a landlord negotiation email.",
    )
    if config.AGENT_HANDLE:
        kwargs["handle"] = config.AGENT_HANDLE
    agent = Agent(**kwargs)

    chat_proto = Protocol(spec=chat_protocol_spec)
    pay_proto = Protocol(spec=payment_protocol_spec, role="seller")

    async def say(ctx: Context, to: str, text: str, card: tuple[str, dict] | None = None):
        await ctx.send(to, make_chat(text, card))

    async def ask(ctx: Context, name: str, msg, resp_type):
        resp, status = await ctx.send_and_receive(addresses[name], msg, response_type=resp_type,
                                                  timeout=config.SUBAGENT_TIMEOUT_SECONDS)
        if resp is None:
            raise RuntimeError(f"{name} agent did not respond: {status.detail}")
        return resp

    # ------------------------------------------------ stage handlers
    async def start_lease(ctx: Context, sender: str, lease_text: str):
        st = other_state(lease_text)
        if st:
            await say(ctx, sender, f"📍 This lease looks like it's from **{st}**. LeaseShield currently covers "
                                   "**California** leases (with San José city rules), so its checks wouldn't be "
                                   "accurate here. Paste a California lease, or type **demo** to see how it works.")
            return
        red: RedactResponse = await ask(ctx, "privacy", RedactRequest(text=lease_text), RedactResponse)
        facts = {k: v for k, v in red.facts.dict().items() if v is not None}
        save_state(ctx, sender, {"stage": "awaiting_facts", "lease": red.text, "facts": facts})
        await say(ctx, sender, report.facts_question(facts, red.redaction_counts), cards.facts_card(facts))

    async def run_audit(ctx: Context, sender: str, state: dict):
        await say(ctx, sender, "🔎 Auditing your lease: clause agent → risk agent → critic agent. This takes 10 to 40 seconds…")
        facts = state["facts"]
        lf = LeaseFacts(**facts)
        clauses: ClauseResponse = await ask(ctx, "clauses", ClauseRequest(text=state["lease"]), ClauseResponse)
        risk: RiskResponse = await ask(ctx, "risk", RiskRequest(clauses=clauses.clauses, facts=lf), RiskResponse)
        critic: CriticResponse = await ask(
            ctx, "critic", CriticRequest(lease_text=state["lease"], findings=risk.findings, facts=lf), CriticResponse)
        audit = {
            "approved": [f.dict() for f in critic.approved],
            "needs_review": [f.dict() for f in critic.needs_review],
            "coverage": [c.dict() for c in critic.coverage],
            "rejected_count": len(critic.rejected),
        }
        state["audit"] = audit
        ctx.logger.info(f"audit done: {len(audit['approved'])} approved, {len(audit['needs_review'])} review, "
                        f"{audit['rejected_count']} rejected")

        nothing = not audit["approved"] and not audit["needs_review"]
        if config.PAYMENT_MODE == "off" or nothing:
            state["stage"] = "done" if nothing else "awaiting_selection"
            save_state(ctx, sender, state)
            await say(ctx, sender, report.applied_facts(facts) + "\n\n" + (report.preview(audit) if nothing else
                      report.full_report(audit) + "\n\n---\n\n" + report.selection_prompt(audit)),
                      None if nothing else cards.email_card(audit))
            return

        state["stage"] = "awaiting_payment"
        save_state(ctx, sender, state)
        # ASI:One shows only the agent's latest message in a turn, so the free preview gets its own turn.
        # The checkout card is sent when the user types "pay".
        price = f"{config.PRICE_USD_CENTS / 100:.2f}"
        await say(ctx, sender, report.applied_facts(facts) + "\n\n" + report.preview(audit)
                  + f"\n\n---\n\n💳 **Type pay to unlock all findings for ${price}**: every issue, a coverage report "
                    "and a ready-to-send negotiation email.", cards.unlock_card(audit))

    async def request_payment(ctx: Context, sender: str, state: dict, intro: str = ""):
        price = f"{config.PRICE_USD_CENTS / 100:.2f}"
        metadata: dict = {"service": "leaseshield_full_audit"}
        if config.PAYMENT_MODE == "stripe":
            pending = state.get("pending_stripe")
            if pending and float(state.get("pending_created", 0)) < time.time() - 25 * 60:
                pending, state["hosted"] = None, None  # Stripe sessions expire after 30 minutes
            if not pending:
                from payments.stripe_payments import create_embedded_checkout_session

                pending = await asyncio.to_thread(
                    create_embedded_checkout_session, user_address=sender, chat_session_id=str(ctx.session),
                    description="Full lease audit + landlord negotiation email")
                state["pending_stripe"] = pending
                state["pending_created"] = time.time()
                save_state(ctx, sender, state)
            metadata["stripe"] = pending
            if not state.get("hosted"):
                try:
                    from payments.stripe_payments import create_hosted_checkout_session

                    state["hosted"] = await asyncio.to_thread(
                        create_hosted_checkout_session, user_address=sender, chat_session_id=str(ctx.session),
                        description="Full lease audit + landlord negotiation email")
                    save_state(ctx, sender, state)
                except Exception as exc:
                    ctx.logger.warning(f"could not create hosted checkout link: {exc}")
        else:  # test mode
            metadata["test_mode"] = "true"

        # The payment card (Fetch Agent Payment Protocol).
        await ctx.send(sender, RequestPayment(
            accepted_funds=[Funds(currency="USD", amount=price, payment_method="stripe")],
            recipient=str(ctx.agent.address),
            deadline_seconds=900,
            reference=str(ctx.session),
            description=f"Pay ${price} to unlock the full lease audit and your negotiation email.",
            metadata=metadata,
        ))
        link = (state.get("hosted") or {}).get("url")
        if link:  # backup in case the card doesn't render
            await asyncio.sleep(1.0)
            await say(ctx, sender, f"💳 Complete the ${price} checkout card above. If you don't see it, "
                                   f"**[pay securely with Stripe here]({link})**, then type **paid**. "
                                   "_Never type card numbers into the chat._")

    async def unlock(ctx: Context, sender: str, state: dict):
        state["stage"] = "awaiting_selection"
        state.pop("pending_stripe", None)
        state.pop("hosted", None)
        save_state(ctx, sender, state)
        await say(ctx, sender, "✅ **Payment received. Thank you!**\n\n" + report.full_report(state["audit"])
                  + "\n\n---\n\n" + report.selection_prompt(state["audit"]), cards.email_card(state["audit"]))

    async def check_paid(state: dict) -> bool:
        if config.PAYMENT_MODE != "stripe":
            return False
        from payments.stripe_payments import verify_checkout_session_paid

        ids = [(state.get("hosted") or {}).get("id"), (state.get("pending_stripe") or {}).get("id")]
        for sid in [i for i in ids if i]:
            try:
                if await asyncio.to_thread(verify_checkout_session_paid, sid):
                    return True
            except Exception as exc:
                print(f"[LeaseShield] could not verify Stripe session {sid}: {exc}")
        return False

    async def write_email(ctx: Context, sender: str, state: dict, text: str = "",
                          picked: tuple[list[int], str | None] | None = None) -> bool:
        audit = state["audit"]
        all_findings = audit["approved"] + audit["needs_review"]
        nums, tone = picked or parse_selection(text, len(all_findings), all_findings)
        if not nums or not tone:
            missing = " and ".join(x for x, ok in (("issue numbers", nums), ("a tone (A/B/C/D)", tone)) if not ok)
            await say(ctx, sender, f"I need {missing}. " + report.selection_prompt(audit), cards.email_card(audit))
            return False
        chosen = [Finding(**all_findings[i - 1]) for i in nums]
        await say(ctx, sender, f"✍️ Drafting a {TONES[tone].lower()} email for issue{'s' if len(nums) != 1 else ''} {', '.join(map(str, nums))}…")
        resp: NegotiationResponse = await ask(
            ctx, "negotiation", NegotiationRequest(findings=chosen, tone=tone, facts=LeaseFacts(**state["facts"])),
            NegotiationResponse)
        state["stage"] = "done"
        save_state(ctx, sender, state)
        await say(ctx, sender, report.letter_message(resp.letter, TONES[tone]))
        return True

    # ------------------------------------------------ chat protocol
    @chat_proto.on_message(ChatMessage)
    async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
        await ctx.send(sender, ChatAcknowledgement(timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
        # ASI:One prefixes messages with "@agent1..." / "@handle" mentions: strip them (not emails).
        text = re.sub(r"(?<!\S)@\S+", " ", extract_text(msg)).strip()
        if not text and any(not isinstance(c, TextContent) and getattr(c, "type", "") == "resource" for c in msg.content):
            await say(ctx, sender, "📎 I can't open attached files yet. Please **copy and paste the lease text** "
                                   "into the chat (any length is fine), or type **demo** to try a sample lease.")
            return
        if not text:
            return
        state = load_state(ctx, sender)
        stage = state.get("stage", "idle")
        low = text.lower().strip()
        ctx.logger.info(f"[chat] stage={stage} text={text[:80]!r}")

        try:
            # ---- ASI:One Interactive Card replies (JSON from a direct @mention; prose is handled further down)
            card = cards.parse_reply(text)
            action = (card or {}).get("action")
            if action == "demo" or re.search(r"\btry (a|the) sample lease\b", low):
                text = low = "demo"
            elif action == "paste_own" or re.search(r"\bpaste my own\b", low):
                await say(ctx, sender, "📋 Great. **Copy the text of your lease and paste it here** (any length is fine). "
                                       "I remove names, emails, phone numbers and addresses before analyzing it.")
                return
            elif action == "lease_facts" and stage == "awaiting_facts":
                state["facts"] = cards.facts_from_card(card, state.get("facts", {}))
                await run_audit(ctx, sender, state)
                return
            elif action == "unlock" and stage == "awaiting_payment":
                await request_payment(ctx, sender, state)
                return
            elif action == "not_now" or (stage == "awaiting_payment" and re.search(r"\bnot now\b", low)):
                await say(ctx, sender, "No problem. Your free preview stays above. Type **pay** whenever you want the "
                                       "full audit, or **reset** to start over.")
                return
            elif action == "draft_email" and stage in {"awaiting_selection", "done"} and state.get("audit"):
                found = state["audit"]["approved"] + state["audit"]["needs_review"]
                await write_email(ctx, sender, state, picked=cards.selection_from_card(card, len(found)))
                return
            elif action:
                hint = {"awaiting_facts": "answer the 3 questions above",
                        "awaiting_payment": "type **pay** to unlock your audit",
                        "awaiting_selection": "pick issues and a tone for your email"}.get(stage, "paste a lease or type **demo**")
                await say(ctx, sender, f"That button is from an earlier step. Next, {hint}. Type **reset** to start over.")
                return

            if re.fullmatch(r"(hi|hello|hey|hiya|yo|help|start|what can you do\??|who are you\??)[!. ]*", low):
                hints = {
                    "awaiting_facts": "You have a lease waiting: answer the 3 questions above (for example **yes, 1972, 4**).",
                    "awaiting_payment": "Your audit is ready: type **pay** for the checkout, or **paid** if you already paid.",
                    "awaiting_selection": "Your full audit is unlocked: reply with issue numbers and a tone (for example **1, 3 B**).",
                    "done": "Want another email? Reply with issue numbers and a tone, or paste a new lease.",
                }
                hint = hints.get(stage)
                await say(ctx, sender, report.intro() + (f"\n\n➡️ {hint} Type **reset** to start fresh." if hint else ""),
                          None if hint else cards.intro_card())
                return
            if low in {"reset", "start over", "new lease", "restart"}:
                clear_state(ctx, sender)
                await say(ctx, sender, "🔄 Cleared. " + report.intro(), cards.intro_card())
                return
            is_demo = len(low) < 60 and bool(re.search(r"\b(demo|sample lease)\b", low))
            if is_demo or (looks_like_lease(text) and stage != "awaiting_facts"):
                clear_state(ctx, sender)
                if is_demo:
                    await say(ctx, sender, "📄 Loading a sample San José lease with a few planted problems…")
                await start_lease(ctx, sender, DEMO_LEASE if is_demo else text)
                return
            if stage == "awaiting_facts":
                if "?" in text and not facts_reply_has_answers(text):
                    answer = await llm.chat(
                        "You are LeaseShield. The user was asked: is the unit inside San Jose city limits, what year "
                        "was the building built, and how many units it has. These decide whether San Jose's rent "
                        "ordinance (3+ units, built before Sept 7, 1979) and state rent caps apply. Answer their "
                        "question in 1-2 sentences.", text, max_tokens=120)
                    await say(ctx, sender, (answer or "These details decide which rent laws apply to your unit.")
                              + "\n\nWhen you're ready, reply in one line, for example: **yes, 1972, 4** "
                                "(or **unknown** for anything you're not sure about).")
                    return
                state["facts"] = parse_facts_reply(text, state.get("facts", {}))
                await run_audit(ctx, sender, state)
                return
            if stage == "awaiting_payment":
                if re.search(r"\b(paid|done|completed|finished)\b", low):
                    if await check_paid(state):
                        await unlock(ctx, sender, state)
                    else:
                        await say(ctx, sender, "I don't see a completed payment yet. Finish the Stripe checkout, "
                                               "then type **paid** again (or **pay** for a new checkout link).")
                    return
                if re.sub(r"[\s-]", "", low).isdigit() and len(re.sub(r"\D", "", low)) >= 12:
                    await say(ctx, sender, "⚠️ Please don't type card numbers into the chat. Use the Stripe checkout "
                                           "card or the payment link above, then type **paid**.")
                    return
                if re.search(r"\b(pay|unlock|buy|checkout|full|yes|yeah|sure|ok|okay|purchase|continue|confirm)\b", low):
                    await request_payment(ctx, sender, state)
                else:
                    await say(ctx, sender, "Your full audit is ready to unlock. Type **pay** to get the checkout, "
                                           "**paid** if you've already paid, or **reset** to start over.")
                return
            if stage in {"awaiting_selection", "done"} and state.get("audit"):
                audit = state["audit"]
                found = audit["approved"] + audit["needs_review"]
                if "?" in text:  # a question about the results, not a selection
                    summary = "; ".join(f"{i}. {f['title']} (clause {f['clause_no']}): {f['plain_english']}"
                                        for i, f in enumerate(found, 1))
                    answer = await llm.chat(
                        "You are LeaseShield. Answer the user's question about their lease audit in 2-4 sentences, "
                        "using only these findings. Give information, not legal advice.\nFindings: " + summary,
                        text, max_tokens=220)
                    m = re.search(r"\b(\d{1,2})\b", low)
                    if not answer and m and 1 <= int(m.group(1)) <= len(found):
                        f = found[int(m.group(1)) - 1]
                        answer = f"**{f['title']}** (clause {f['clause_no']}): {f['plain_english']} {f['why']}"
                    await say(ctx, sender, (answer or "Ask me about any issue by number.")
                              + "\n\nTo draft your email, reply with issue numbers and a tone, for example **1, 3 B**.")
                    return
                nums, tone = parse_selection(text, len(found), found)
                if nums or tone:
                    await write_email(ctx, sender, state, text)
                    return
            # Anything else: short, scoped answer.
            answer = await llm.chat(
                "You are LeaseShield, an agent that audits California residential leases. Answer in 1-3 sentences, "
                "stay on rental/lease topics, give information not legal advice, and finish by inviting the user "
                "to paste their lease or type 'demo'.", text, max_tokens=160)
            await say(ctx, sender, answer or report.intro())
        except Exception as exc:  # never leave the user hanging
            ctx.logger.exception(f"error handling chat: {exc}")
            await say(ctx, sender, "⚠️ Something went wrong on my side. Please try again, or type **reset**.")

    @chat_proto.on_message(ChatAcknowledgement)
    async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
        return

    # ------------------------------------------------ payment protocol (seller)
    @pay_proto.on_message(CommitPayment)
    async def on_commit(ctx: Context, sender: str, msg: CommitPayment):
        state = load_state(ctx, sender)
        if state.get("stage") != "awaiting_payment":
            await ctx.send(sender, CancelPayment(transaction_id=msg.transaction_id, reason="No pending audit to unlock."))
            return
        if msg.funds.payment_method != "stripe" or not msg.transaction_id:
            await ctx.send(sender, CancelPayment(transaction_id=msg.transaction_id, reason="Expected a Stripe payment."))
            return
        if config.PAYMENT_MODE == "test":
            paid = msg.transaction_id.startswith("test_")
        else:
            from payments.stripe_payments import verify_checkout_session_paid

            paid = await asyncio.to_thread(verify_checkout_session_paid, msg.transaction_id)
        if not paid:
            await ctx.send(sender, CancelPayment(transaction_id=msg.transaction_id,
                                                 reason="Payment not completed yet. Please finish checkout."))
            return

        await ctx.send(sender, CompletePayment(transaction_id=msg.transaction_id))
        await unlock(ctx, sender, state)

    @pay_proto.on_message(RejectPayment)
    async def on_reject(ctx: Context, sender: str, msg: RejectPayment):
        state = load_state(ctx, sender)
        state.pop("pending_stripe", None)
        if state.get("stage") == "awaiting_payment":
            save_state(ctx, sender, state)
        await say(ctx, sender, "No problem, payment cancelled. Your free preview stays above. "
                               "Type **pay** if you change your mind, or **reset** to start over.")

    agent.include(chat_proto, publish_manifest=True)
    agent.include(pay_proto, publish_manifest=True)
    return agent
