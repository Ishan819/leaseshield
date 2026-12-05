"""Critic agent logic: the second opinion. A finding is shown only if it survives every check."""
import json
import re

import config
from core import llm
from core.rules import applicability_note, applies, load_rules


def _norm(s: str) -> str:
    s = s.replace("“", '"').replace("”", '"').replace("’", "'").replace("‘", "'")
    return re.sub(r"\s+", " ", s).strip()


def quote_in_lease(quote: str, lease_text: str) -> bool:
    q = _norm(quote)
    return len(q) >= 12 and q in _norm(lease_text)


CRITIC_SYSTEM = """You are a careful reviewer double-checking an automated lease audit for a California renter.
For each finding you get the exact quoted lease text and the rule it is said to break.
Judge ONLY whether the quote actually supports the rule, and whether the stated risk sounds over-confident.
Do not add new legal claims. Reply with a JSON array only, one object per finding:
[{"id": "...", "supported": true|false, "overconfident": true|false, "note": "max 20 words"}]"""


async def llm_second_opinion(findings: list[dict]) -> dict[str, dict]:
    if not findings or not llm.enabled():
        return {}
    payload = [
        {"id": f["id"], "quote": f["quote"], "rule": f["title"], "law": f["law"],
         "rule_summary": f["plain_english"], "risk": f["risk"]}
        for f in findings
    ]
    reply = await llm.chat(CRITIC_SYSTEM, json.dumps(payload, ensure_ascii=False), max_tokens=900)
    data = llm.parse_json(reply)
    if not isinstance(data, list):
        return {}
    return {str(d.get("id")): d for d in data if isinstance(d, dict) and d.get("id")}


async def review(lease_text: str, findings: list[dict], facts: dict) -> dict:
    rules = load_rules()
    approved, needs_review, rejected = [], [], []
    seen: set[tuple] = set()
    candidates = []

    for f in findings:
        notes = []
        rule = rules.get(f["rule_id"])
        # 1. Rule must exist in our cited rule set.
        if not rule:
            f.update(critic_passed=False, critic_notes="Rejected: not linked to a cited rule.")
            rejected.append(f)
            continue
        # 2. Quote must appear word for word in the lease (no invented text).
        if not quote_in_lease(f["quote"], lease_text):
            f.update(critic_passed=False, critic_notes="Rejected: quoted text not found in the lease.")
            rejected.append(f)
            continue
        # 3. No duplicates (same rule, same clause).
        key = (f["rule_id"], f["clause_no"])
        if key in seen:
            continue
        seen.add(key)
        # 4. Does the law apply to this unit?
        ok = applies(rule, facts)
        if ok is False:
            f.update(critic_passed=False, critic_notes="Rejected: this rule does not apply to this unit.")
            rejected.append(f)
            continue
        if ok is None:
            f["confidence"] = min(f["confidence"], 0.65)
            f["applies_note"] = f.get("applies_note") or applicability_note(rule)
            notes.append("Depends on building details we could not confirm.")
        f["critic_notes"] = " ".join(notes)
        candidates.append(f)

    # 5. Independent LLM second opinion (when ASI:One is available).
    opinions = await llm_second_opinion(candidates)
    for f in candidates:
        op = opinions.get(f["id"])
        if op:
            if op.get("supported") is False and f.get("origin") == "llm":
                # Two different model passes disagree, and no rule pattern backs it: drop it.
                f["confidence"] = 0.0
                f["critic_notes"] = "Critic found the quote does not support this rule: " + str(op.get("note", ""))
                rejected.append(f)
                continue
            # Rule-engine findings already passed an exact-quote check and a deterministic legal pattern,
            # so the LLM may lower their confidence a little but can't push them out of "verified".
            floor = config.APPROVE_THRESHOLD if f["confidence"] >= config.APPROVE_THRESHOLD else 0.0
            if op.get("supported") is False:
                f["confidence"] = round(max(floor, f["confidence"] - 0.15), 2)
                f["critic_notes"] = (f["critic_notes"] + " Second reviewer suggested double-checking: "
                                     + str(op.get("note", ""))).strip()
            elif op.get("overconfident"):
                f["confidence"] = round(max(floor, f["confidence"] - 0.10), 2)
                f["critic_notes"] = (f["critic_notes"] + " Reviewer lowered confidence: " + str(op.get("note", ""))).strip()

        if f["confidence"] >= config.APPROVE_THRESHOLD:
            f["critic_passed"] = True
            approved.append(f)
        elif f["confidence"] >= config.REVIEW_THRESHOLD:
            f["critic_passed"] = False
            needs_review.append(f)
        else:
            f["critic_notes"] = (f["critic_notes"] + " Rejected: confidence too low.").strip()
            rejected.append(f)

    order = {"high": 0, "medium": 1, "low": 2}
    approved.sort(key=lambda x: (order.get(x["risk"], 3), -x["confidence"], x["clause_no"]))
    needs_review.sort(key=lambda x: (-x["confidence"], x["clause_no"]))
    return {"approved": approved, "needs_review": needs_review, "rejected": rejected,
            "coverage": coverage(findings, facts)}


def coverage(findings: list[dict], facts: dict) -> list[dict]:
    flagged = {f["rule_id"] for f in findings}
    out = []
    for rid, rule in load_rules().items():
        ok = applies(rule, facts)
        if rid in flagged:
            status, note = "flagged", ""
        elif ok is None:
            status, note = "needs-info", applicability_note(rule)
        elif ok is False:
            status, note = "clear", "Does not apply to this unit."
        else:
            status, note = "clear", ""
        if rid in {"R1", "R3", "R10"} and not facts.get("monthly_rent") and rid not in flagged:
            status, note = "needs-info", "Monthly rent not found in the lease."
        out.append({"rule_id": rid, "title": rule["title"], "status": status, "note": note})
    return out
