"""Negotiation agent logic: a landlord email in the renter's chosen tone."""
import json

from core import llm
from core.rules import load_rules

TONES = {
    "friendly": "Friendly",
    "firm": "Firm but professional",
    "data": "Data-driven",
    "minimal": "Minimal-change",
}

OPENERS = {
    "friendly": "Thank you for sending over the lease. I'm excited about the unit and would love to move forward. "
                "Before signing, I noticed a few terms I'd like to talk through so we're both on the same page:",
    "firm": "Thank you for the lease. Before I sign, the following terms need to be revised, because they appear "
            "to conflict with California and San Jose tenant law:",
    "data": "Thank you for the lease. I reviewed it against current California and San Jose rental law. "
            "Below are the specific clauses, the relevant law and the change I am requesting:",
    "minimal": "Thanks for the lease. I'm ready to sign with a few small edits:",
}

CLOSERS = {
    "friendly": "I'm happy to hop on a quick call if that's easier. Thanks so much, and I look forward to hearing from you!",
    "firm": "Please send a revised lease reflecting these changes. I'm ready to sign once they are made.",
    "data": "I've included the sources so they're easy to check. Please let me know if you'd like to discuss any of these points.",
    "minimal": "If these edits work for you, please send the updated version and I'll sign right away.",
}


def template_letter(findings: list[dict], tone: str) -> str:
    rules = load_rules()
    lines = ["Subject: Requested changes to the lease before signing", "", "Hi [Landlord name],", "", OPENERS[tone], ""]
    for i, f in enumerate(findings, 1):
        ask = rules[f["rule_id"]]["ask"]
        if tone == "minimal":
            lines.append(f"{i}. Clause {f['clause_no']} ({f['clause_heading']}): please {ask}.")
        elif tone == "data":
            lines.append(f"{i}. Clause {f['clause_no']} ({f['clause_heading']}). The lease says: \"{f['quote']}\"\n"
                         f"   Law: {f['law']} ({f['source_url']})\n   Requested change: please {ask}.")
        else:
            lines.append(f"{i}. Clause {f['clause_no']} ({f['clause_heading']}): {f['title']}. Could we {ask}?"
                         if tone == "friendly" else
                         f"{i}. Clause {f['clause_no']} ({f['clause_heading']}): please {ask}"
                         + ("." if f["law"].split(" (")[0].replace("Cal. ", "") in ask else f" ({f['law']})."))
    lines += ["", CLOSERS[tone], "", "Best regards,", "[Your name]"]
    return "\n".join(lines)


LETTER_SYSTEM = """You write short, polite emails from a renter to a landlord asking for lease changes before signing.
Rules:
- Use the requested tone.
- Include EVERY requested change, each starting with its clause number exactly as given (e.g. "Clause 4").
- Mention each law exactly as given; never invent laws, amounts, deadlines or threats.
- Keep placeholders [Landlord name] and [Your name]. Under 280 words. Plain text, start with a Subject line."""


async def write_letter(findings: list[dict], tone: str) -> str:
    tone = tone if tone in TONES else "firm"
    fallback = template_letter(findings, tone)
    if not llm.enabled():
        return fallback
    rules = load_rules()
    payload = {
        "tone": TONES[tone],
        "changes": [{"clause": f"Clause {f['clause_no']} ({f['clause_heading']})", "issue": f["title"],
                     "law": f["law"], "requested_change": rules[f["rule_id"]]["ask"]} for f in findings],
    }
    reply = await llm.chat(LETTER_SYSTEM, json.dumps(payload), max_tokens=700, temperature=0.4)
    # Guardrail: the LLM letter must mention every clause, otherwise use the template.
    if reply and all(f"Clause {f['clause_no']}" in reply for f in findings):
        return reply
    return fallback
