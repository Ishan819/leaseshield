"""Fast checks for the audit logic (no agents, no network).

    python -m tests.test_core      (or: pytest tests/test_core.py)
"""
import asyncio
import os

os.environ["ASI_ONE_API_KEY"] = ""  # rule engine only, deterministic

from core.clauses import split_clauses  # noqa: E402
from core.critic import quote_in_lease, review  # noqa: E402
from core.detectors import run_detectors  # noqa: E402
from core.negotiate import template_letter  # noqa: E402
from core.redact import redact  # noqa: E402
from core.report import full_report, preview  # noqa: E402
from core.rules import aro_applies  # noqa: E402

DEMO = open("sample_leases/san_jose_demo_lease.txt").read()

CLEAN = """RESIDENTIAL LEASE
This lease is between Sam Lee ("Landlord") and Pat Kim ("Tenant").
1. RENT. Tenant shall pay monthly rent of $2,500.00 on the first of each month.
2. SECURITY DEPOSIT. Tenant shall pay a security deposit of $2,500.00.
3. ENTRY. Landlord may enter with at least 24 hours' written notice, except in emergencies.
4. LATE FEE. A late fee of $50 applies if rent is more than 5 days late.
5. UTILITIES. Tenant pays electricity; Landlord pays water.
"""


def audit(text, **extra):
    red, facts, _ = redact(text)
    facts.update(extra)
    clauses = split_clauses(red)
    return red, facts, asyncio.run(review(red, run_detectors(clauses, facts), facts))


def test_redaction_removes_personal_data():
    red, facts, counts = redact(DEMO)
    for secret in ["Maria Gonzalez", "Valley Crest Properties LLC", "maria.g.2027@gmail.com", "(408) 555-0142",
                   "1458 Alameda Court"]:
        assert secret not in red, secret
    assert facts["monthly_rent"] == 3000.0 and facts["in_san_jose"] and facts["units"] == 4
    assert counts["emails"] == 2 and counts["phones"] == 2


def test_demo_lease_finds_all_planted_issues():
    _, _, result = audit(DEMO, year_built=1972)
    rules = sorted(f["rule_id"] for f in result["approved"])
    assert rules == sorted(["R1", "R2", "R4", "R4", "R5", "R6", "R7", "R8", "R9", "R10"]), rules
    assert not result["rejected"]


def test_clean_lease_has_no_findings():
    _, _, result = audit(CLEAN, in_san_jose=True, year_built=1990, units=10)
    assert result["approved"] == [] and result["needs_review"] == [], result


def test_unknown_building_moves_rent_rule_to_review():
    _, _, result = audit(DEMO)  # year built unknown
    assert any(f["rule_id"] == "R2" for f in result["needs_review"])
    assert not any(f["rule_id"] == "R2" for f in result["approved"])


def test_newer_building_uses_state_cap_not_san_jose_cap():
    _, facts, result = audit(DEMO, year_built=1995)
    assert aro_applies(facts) is False
    every = result["approved"] + result["needs_review"]
    assert not any(f["rule_id"] == "R2" for f in every)
    assert any(f["rule_id"] == "R3" for f in every)


def test_critic_rejects_invented_quotes():
    red, facts, _ = audit(DEMO, year_built=1972)
    findings = run_detectors(split_clauses(red), facts)
    fake = dict(findings[0], id="fake", quote="Tenant shall pay a $999 fee for breathing loudly in the hallway.")
    result = asyncio.run(review(red, [fake], facts))
    assert result["rejected"] and "not found" in result["rejected"][0]["critic_notes"]
    assert quote_in_lease(findings[0]["quote"], red)


def test_santa_clara_lease_wording_and_privacy():
    raw = open("sample_leases/santa_clara_lease.txt").read()
    red, facts, result = audit(raw, year_built=1985)
    assert "Priya Raman" not in red and "Bayview Residential Group LLC" not in red
    assert facts["in_san_jose"] is False
    rules = sorted(f["rule_id"] for f in result["approved"])
    assert rules == sorted(["R1", "R3", "R4", "R5", "R6", "R7", "R8", "R9", "R10"]), rules  # state cap, not San Jose's


def test_willow_lease_legal_deposit_not_flagged():
    _, _, result = audit(open("sample_leases/willow_grove_lease.txt").read(), year_built=1968)
    rules = [f["rule_id"] for f in result["approved"]]
    assert "R1" not in rules and len(rules) == 8, rules


REALISTIC = """LEASE AGREEMENT - CALIFORNIA
This Lease Agreement is entered into by Acme Management Corporation (hereinafter "Landlord"), as agent for the owner of the Property, Jordan Alexis Rivera, Sam Taylor Brooks, Priya Natarajan (singularly and collectively "Resident").
Resident:
 Jordan Alexis
Rivera
Phone Number:
 (408) 555-0101
1. RENT. Resident shall pay monthly base rent of $3,000.00. Payment may also be made by personal check mailed to PO BOX 1.
2. NSF CHARGE. Resident agrees to pay a charge of $25 for the first dishonored check and $35 for any subsequent dishonored check.
3. SERVICE CHARGE. The monthly service charge is subject to change upon thirty (30) days' written notice.
4. SIGNING. Landlord may refuse to enter into this Lease and may refuse to allow Resident to occupy the Premises at any time prior to signing.
5. ACCESS. Landlord may enter the Premises for any reasonable business purpose at reasonable times as provided in Civ. Code 1954.
6. INDEMNITY. Resident agrees to hold harmless the Released Parties, except for claims arising out of the gross negligence of the Released Parties.
7. PARKING. Landlord may terminate this Parking Agreement for any reason or no reason upon ten days' written notice. Parking Space is not part of the Premises.
8. PESTS. Resident releases and waives any right to sue Landlord for claims resulting in any physical injury or illness from pests.
Viewed by Sam Taylor Brooks (sam.brooks@example.com) IP: 52.3.29.254
"""


def test_realistic_lease_no_false_alarms_and_full_redaction():
    red, facts, result = audit(REALISTIC, year_built=2009)
    for secret in ["Jordan Alexis", "Rivera", "Sam Taylor Brooks", "Priya Natarajan", "52.3.29.254", "sam.brooks@example.com"]:
        assert secret not in red, secret
    assert "Property" in red and "Premises" in red  # no over-redaction of normal words
    rules = [(f["rule_id"], f["clause_no"]) for f in result["approved"] + result["needs_review"]]
    assert rules == [("R7", 8)], rules  # only the real issue: waiver of injury claims


def test_lease_pasted_as_one_line_keeps_clause_numbers():
    one_line = " ".join(DEMO.split())  # chat boxes often drop line breaks
    _, _, result = audit(one_line, year_built=1972)
    got = sorted((f["rule_id"], f["clause_no"]) for f in result["approved"])
    assert got == sorted([("R1", 4), ("R4", 5), ("R10", 6), ("R4", 7), ("R2", 8), ("R6", 10), ("R5", 11), ("R7", 12),
                          ("R8", 13), ("R9", 14)]), got


def test_messages_render():
    _, _, result = audit(DEMO, year_built=1972)
    pv = preview(result)
    assert pv.count("**What the law says:**") == 2 and "locked" in pv
    titles = [line.split("**")[1] for line in pv.splitlines() if line.startswith(("**1.", "**2."))]
    assert len(titles) == 2 and titles[0] != titles[1], titles  # preview shows two different laws
    assert "Coverage" in full_report(result)
    letter = template_letter(result["approved"][:3], "firm")
    assert "Clause" in letter and "[Your name]" in letter


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
        print("PASS", t.__name__)
    print(f"\nAll {len(tests)} tests passed.")
