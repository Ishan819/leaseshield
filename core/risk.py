"""Risk agent logic: rule engine first, then an optional ASI:One pass to catch wording the patterns miss."""
import json

from core import llm
from core.detectors import _make, run_detectors
from core.rules import load_rules

RISK_SYSTEM = """You review a California residential lease for clauses that break one of the listed rules.
Only use rule IDs from the list. For each problem, copy the offending sentence EXACTLY, character for character,
from the clause text (no paraphrasing). Skip anything already listed under already_found.
Reply with a JSON array only: [{"clause_no": 4, "quote": "...", "rule_id": "R1", "risk": "high|medium"}]
Reply [] if nothing new."""


async def analyze(clauses: list[dict], facts: dict) -> list[dict]:
    findings = run_detectors(clauses, facts)
    if not llm.enabled() or sum(len(c["text"]) for c in clauses) > 30000:
        return findings  # very long leases: rule engine only (keeps ASI:One calls fast and cheap)

    rules = load_rules()
    payload = {
        "rules": [{"id": r["id"], "title": r["title"], "summary": r["plain_english"]} for r in rules.values()],
        "facts": facts,
        "already_found": [{"clause_no": f["clause_no"], "rule_id": f["rule_id"]} for f in findings],
        "clauses": [{"clause_no": c["no"], "heading": c["heading"], "text": c["text"]} for c in clauses if c["no"] != 0],
    }
    data = llm.parse_json(await llm.chat(RISK_SYSTEM, json.dumps(payload, ensure_ascii=False), max_tokens=1200))
    if not isinstance(data, list):
        return findings

    by_no = {c["no"]: c for c in clauses}
    have = {(f["rule_id"], f["clause_no"]) for f in findings}
    for item in data:
        try:
            rid, no, quote = str(item["rule_id"]), int(item["clause_no"]), str(item["quote"]).strip()
        except (KeyError, TypeError, ValueError):
            continue
        if rid not in rules or no not in by_no or (rid, no) in have or not quote:
            continue
        risk = item.get("risk") if item.get("risk") in {"high", "medium", "low"} else rules[rid]["default_risk"]
        f = _make(rid, by_no[no], quote, risk, 0.72)  # LLM-only findings start lower; critic decides
        f["origin"] = "llm"
        findings.append(f)
        have.add((rid, no))
    return findings
