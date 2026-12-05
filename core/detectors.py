"""Risk agent logic: deterministic detectors, one per rule.

Every finding quotes the exact sentence it is based on, so the critic can verify it word for word.
"""
import re
from typing import Optional

from core.clauses import sentences
from core.rules import ab1482_applies, aro_applies, applicability_note, just_cause_applies, load_rules

MONEY = re.compile(r"\$\s?([\d,]+(?:\.\d{1,2})?)")
PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s?(?:%|percent)", re.I)
MONTHS = re.compile(r"\b(two|three|four|2|3|4)\s+months?['’]?\s+rent", re.I)
WORDS = {"two": 2, "three": 3, "four": 4}


def _money(s: str) -> float:
    return float(s.replace(",", ""))


def _make(rule_id: str, clause: dict, quote: str, risk: str, confidence: float, note: str = "") -> dict:
    r = load_rules()[rule_id]
    return {
        "id": f"{rule_id}-c{clause['no']}",
        "clause_no": clause["no"],
        "clause_heading": clause["heading"],
        "quote": quote,
        "rule_id": rule_id,
        "title": r["title"],
        "risk": risk,
        "plain_english": r["plain_english"],
        "why": r["why"],
        "jurisdiction": r["jurisdiction"],
        "law": r["law"],
        "source_url": r["source_url"],
        "last_checked": r["last_checked"],
        "confidence": round(confidence, 2),
        "origin": "rule-engine",
        "applies_note": note,
    }


def _has(s: str, *patterns: str) -> bool:
    return all(re.search(p, s, re.I) for p in patterns)


def detect_deposit(clause, s, facts) -> Optional[dict]:
    if not re.search(r"\bdeposit\b", s, re.I) or re.search(r"deduct", s, re.I):
        return None
    rent = facts.get("monthly_rent")
    months = MONTHS.search(s)
    amount = MONEY.search(s)
    over = False
    if months:
        n = WORDS.get(months.group(1).lower()) or int(months.group(1))
        over = n >= 2
    if amount and rent:
        over = over or _money(amount.group(1)) > rent + 0.01
    if over:
        return _make("R1", clause, s, "high", 0.93,
                     "A narrow small-landlord exception allows up to two months; ask the landlord to confirm in writing.")
    return None


def detect_rent_increase(clause, s, facts) -> Optional[dict]:
    if not _has(s, r"increase|raise|adjust", r"\brent\b"):
        return None
    pct_m = PERCENT.search(s)
    pct = float(pct_m.group(1)) if pct_m else None
    frequent = re.search(r"at any time|quarterly|every (?:three|six|3|6) months|more than once", s, re.I)
    if pct is None and not frequent:
        return None
    aro = aro_applies(facts)
    if aro is True and ((pct and pct > 5) or frequent):
        return _make("R2", clause, s, "high", 0.92)
    if aro is None and facts.get("in_san_jose") and ((pct and pct > 5) or frequent):
        return _make("R2", clause, s, "medium", 0.62, applicability_note(load_rules()["R2"]))
    ab = ab1482_applies(facts)
    if pct and pct > 10 and ab is not False:
        return _make("R3", clause, s, "high", 0.9 if ab else 0.65, "" if ab else applicability_note(load_rules()["R3"]))
    if pct and pct > 5 and ab is not False:
        return _make("R3", clause, s, "medium", 0.6,
                     "Compare with the current regional cap (5% + CPI, max 10%). " + applicability_note(load_rules()["R3"]))
    return None


def detect_banned_fees(clause, s, facts) -> Optional[dict]:
    if not re.search(r"\b(fee|charge|surcharge)\b", s, re.I) or re.search(r"late (?:fee|charge)", s, re.I):
        return None
    bounced = re.search(r"dishonou?red|\bnsf\b|non-?sufficient|insufficient funds|returned|bounced|reversed|chargeback", s, re.I)
    check_fee = re.search(r"\b(?:paid|pay|paying|payment|payments|made|remit\w*)\b[^.]{0,30}\b(?:by|with|via)\s+(?:a\s+)?(?:personal\s+)?checks?\b"
                          r"|\bcheck (?:payment|processing) fee", s, re.I)
    notice_fee = re.search(r"\b(?:fee|charge)\b[^.]{0,25}\b(?:for|per)\s+(?:each|every|any|a|the)?\s*notices?\b"
                           r"|\b(?:fee|charge)\b[^.]{0,40}\beach notice\b"
                           r"|\bnotice (?:fee|charge)"
                           r"|\b(?:serv(?:e|ed|es|ing)|post(?:ed|ing)?|deliver(?:ed|ing|y)?)\b[^.]{0,40}\bnotices?\b[^.]{0,40}"
                           r"\b(?:fee|charge)\b", s, re.I)
    if (check_fee and not bounced) or notice_fee:
        return _make("R4", clause, s, "high", 0.94)
    return None


def detect_deposit_deductions(clause, s, facts) -> Optional[dict]:
    nonref = re.search(r"non-?refundable", s, re.I) and re.search(r"clean|deposit|carpet|paint", s, re.I)
    automatic = re.search(r"deduct", s, re.I) and re.search(
        r"regardless|automatic|in all cases|whether or not|carpet replacement|repaint", s, re.I)
    if nonref or automatic:
        return _make("R5", clause, s, "high", 0.9)
    return None


def detect_entry(clause, s, facts) -> Optional[dict]:
    entering = re.search(r"\b(?:enter(?!\s+into)|entry|access)\b[^.]{0,60}\b(?:premises|unit|apartment|home|dwelling|residence|house)\b"
                         r"|\b(?:premises|unit|apartment|home|dwelling)\b[^.]{0,30}\b(?:enter(?!\s+into)|entry|access)\b", s, re.I)
    loose = re.search(r"at any time|without (?:prior |advance )?notice|any time|without (?:advance )?warning|whenever", s, re.I)
    if entering and loose and not re.search(r"\b(?:1954|24 hours|twenty-four|reasonable (?:written )?notice)\b", s, re.I):
        return _make("R6", clause, s, "high", 0.93)
    return None


AMENITY = r"recreation|fitness|\bgym\b|pool|\bspa\b|sauna|amenit|activities|facilit|charging station|\bevcs\b|clubhouse"


def detect_waiver(clause, s, facts) -> Optional[dict]:
    if re.search(r"waive the right of landlord|landlord'?s (?:failure|right)|cannot be waived|to the extent (?:permitted|allowed) by law"
                 r"|greatest extent allowed by law", s, re.I) and not re.search(r"negligen", s, re.I):
        return None
    shield = re.search(r"\bwaives?\b|\breleases?\b|covenants? not to sue|not (?:be )?(?:liable|responsible)|hold(?:s)? harmless"
                       r"|indemnif|absolve|exempt", s, re.I)
    if not shield:
        return None
    negligence = re.search(r"negligen", s, re.I) and not re.search(r"except[^.]{0,100}negligen", s, re.I)
    injury_waiver = re.search(r"\bwaives?\b|\breleases?\b|covenants? not to sue|right to sue", s, re.I) and \
        re.search(r"injur|illness|death|bodily|personal injury", s, re.I)
    rights_waiver = re.search(r"\bwaives?\b[^.]{0,40}\brights?\b[^.]{0,60}\b(?:notice|deposit|jury|trial|sue|remed|habitab|court)", s, re.I)
    if not (negligence or injury_waiver or rights_waiver):
        return None
    amenity = re.search(AMENITY, s, re.I) or re.search(AMENITY, clause["text"][:600], re.I)
    if amenity:  # courts have allowed narrow waivers for optional amenities (Lewis v. Superior Court, 2011)
        return _make("R7", clause, s, "medium", 0.62,
                     "This waiver is tied to an optional amenity; California courts have enforced some amenity waivers, "
                     "so this one may be valid.")
    if negligence:
        return _make("R7", clause, s, "high", 0.9)
    return _make("R7", clause, s, "medium", 0.74)


def detect_auto_renewal(clause, s, facts) -> Optional[dict]:
    if re.search(r"automatic(?:ally)?\s+(?:renew|extend)|auto-?renew|renew(?:s|ed)? automatically", s, re.I):
        return _make("R8", clause, s, "medium", 0.85,
                     "Check whether this clause is in bold and near the signature line; if not, it may be voidable.")
    return None


def detect_no_cause_termination(clause, s, facts) -> Optional[dict]:
    if re.search(r"parking|garage|storage|carport|amenit|service|addendum", clause["text"][:800], re.I):
        return None
    right = re.search(r"\b(?:landlord|owner|lessor|management)\b[^.]{0,40}\b(?:may|can|shall have the right to|reserves the right to|is entitled to)\b"
                      r"[^.]{0,20}\b(?:terminat\w*|end|cancel)\b", s, re.I)
    no_cause = re.search(r"for any reason|without cause|for no reason|any or no reason|at (?:its|landlord'?s|owner'?s) (?:sole )?(?:discretion|option)"
                         r"|in (?:its|landlord'?s) sole discretion", s, re.I)
    if right and no_cause:
        jc = just_cause_applies(facts)
        if jc is True:
            return _make("R9", clause, s, "high", 0.88)
        if jc is None:
            return _make("R9", clause, s, "medium", 0.64, applicability_note(load_rules()["R9"]))
    return None


def detect_late_fee(clause, s, facts) -> Optional[dict]:
    if not re.search(r"late (?:fee|charge)", s, re.I):
        return None
    rent = facts.get("monthly_rent")
    amounts = [_money(a) for a in MONEY.findall(s)]
    daily = re.search(r"each (?:additional )?day|per day|daily", s, re.I)
    big = bool(rent and amounts and amounts[0] > 0.05 * rent)
    if daily or big:
        note = "Daily fees that keep growing are especially likely to be challenged." if daily else ""
        return _make("R10", clause, s, "medium", 0.78, note)
    return None


DETECTORS = [
    detect_deposit, detect_rent_increase, detect_banned_fees, detect_deposit_deductions,
    detect_entry, detect_waiver, detect_auto_renewal, detect_no_cause_termination, detect_late_fee,
]


def _mostly_caps(s: str) -> bool:
    letters = [c for c in s if c.isalpha()]
    return bool(letters) and sum(c.isupper() for c in letters) / len(letters) > 0.7


def run_detectors(clauses: list[dict], facts: dict) -> list[dict]:
    findings: dict[str, dict] = {}
    full = " ".join(c["text"] for c in clauses)
    for clause in clauses:
        if clause["no"] == 0:  # preamble: parties and contacts, nothing to audit
            continue
        for s in sentences(clause["text"]):
            for det in DETECTORS:
                f = det(clause, s, facts)
                if f and (f["id"] not in findings or f["confidence"] > findings[f["id"]]["confidence"]):
                    findings[f["id"]] = f
    # Auto-renewal written in capitals AND repeated before the signatures probably meets Civil Code 1945.5's format rule.
    caps_notices = len(re.findall(r"AUTOMATICALLY RENEW", full))
    for f in findings.values():
        if f["rule_id"] == "R8" and _mostly_caps(f["quote"]) and caps_notices >= 2:
            f["confidence"] = 0.55
            f["applies_note"] = ("This clause is in capital letters and the lease repeats the renewal notice before the "
                                 "signatures, so it may meet the formatting rule. Check that it is also in bold.")
    return list(findings.values())
