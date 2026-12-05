"""Rule set loading and 'which laws apply' logic."""
import json
from datetime import date
from functools import lru_cache
from typing import Optional

import config


@lru_cache(maxsize=1)
def load_rules() -> dict[str, dict]:
    data = json.loads((config.ROOT / "rules.json").read_text())
    return {r["id"]: r for r in data["rules"]}


def aro_applies(f: dict) -> Optional[bool]:
    """San Jose Apartment Rent Ordinance: San Jose, 3+ units, built/occupied before Sept 7, 1979."""
    if f.get("in_san_jose") is False:
        return False
    if f.get("units") is not None and f["units"] < 3:
        return False
    if f.get("year_built") is not None and f["year_built"] > 1979:
        return False
    if f.get("in_san_jose") and f.get("units") and f.get("year_built") and f["year_built"] < 1979:
        return True
    return None  # unknown (or built in 1979: depends on exact date)


def ab1482_applies(f: dict) -> Optional[bool]:
    """Statewide rent cap: not for units under stricter local rent control, not for buildings < 15 years old.
    (Simplified: single-family homes/condos not owned by a corporation can also be exempt with notice.)"""
    if aro_applies(f) is True:
        return False
    if f.get("year_built") is None:
        return None
    return f["year_built"] <= date.today().year - 15


def just_cause_applies(f: dict) -> Optional[bool]:
    if aro_applies(f) is True or ab1482_applies(f) is True:
        return True
    if f.get("in_san_jose") and f.get("units") and f["units"] >= 3:
        return True  # San Jose Tenant Protection Ordinance covers many 3+ unit buildings
    if f.get("year_built") is None:
        return None
    return False


def applies(rule: dict, f: dict) -> Optional[bool]:
    cond = rule.get("applies_if", "always")
    if cond == "aro":
        return aro_applies(f)
    if cond == "ab1482":
        return ab1482_applies(f)
    if cond == "just_cause":
        return just_cause_applies(f)
    return True


def applicability_note(rule: dict) -> str:
    cond = rule.get("applies_if", "always")
    return {
        "aro": "Applies only if the building is in San Jose, has 3+ units and was built before Sept 7, 1979.",
        "ab1482": "Applies to most rentals over 15 years old; some single-family homes and condos are exempt.",
        "just_cause": "Applies to tenancies covered by state just-cause rules or San Jose's Tenant Protection Ordinance.",
    }.get(cond, "")
