"""Privacy agent logic: pull out the few non-identifying facts the audit needs, then redact personal data.

Runs entirely locally with regular expressions, so no personal data reaches an LLM.
"""
import re

WORD_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12,
}

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"(?:\+?1[\s.-]?)?\(?\b\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}\b")
SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
STREET = re.compile(
    r"\b\d{1,6}\s+(?:[A-Z][a-zA-Z]+\s+){1,3}"
    r"(?:Street|St|Avenue|Ave|Road|Rd|Court|Ct|Drive|Dr|Lane|Ln|Boulevard|Blvd|Way|Place|Pl|Circle|Cir|Terrace|Ter)\b\.?"
)
# Name immediately followed by ("Landlord") / ("Tenant") etc.
ROLE_NAME = re.compile(
    r"([A-Z][\w.&'-]*(?:\s+[A-Z][\w.&'-]*){0,5})\s*\(\s*[\"“](Landlord|Tenant|Owner|Lessor|Lessee|Manager|Property Manager|Resident|Residents|Renter|Renters|Occupant|Tenants|Landlords|Agent)[\"”]\s*\)"
)
MONEY = re.compile(r"\$\s?([\d,]+(?:\.\d{1,2})?)")


def _money(s: str) -> float:
    return float(s.replace(",", ""))


def extract_facts(text: str) -> dict:
    facts: dict = {}
    if re.search(r"\bSan Jos[eé]\b", text, re.I):
        facts["city"] = "San Jose"
        facts["in_san_jose"] = True
    else:
        m = re.search(r",\s*([A-Z][a-zA-Z ]+),\s*(?:CA|California)\b", text)
        if m:
            facts["city"] = m.group(1).strip()
            facts["in_san_jose"] = False

    m = re.search(r"rent\s+(?:of|is|in the amount of|shall be)\s*\$\s?([\d,]+(?:\.\d{1,2})?)", text, re.I) or re.search(
        r"monthly rent[^$\n]{0,40}\$\s?([\d,]+(?:\.\d{1,2})?)", text, re.I
    )
    if m:
        facts["monthly_rent"] = _money(m.group(1))

    m = re.search(r"\b(\d{1,3}|" + "|".join(WORD_NUMBERS) + r")[- ]unit\b", text, re.I)
    if m:
        raw = m.group(1).lower()
        facts["units"] = int(raw) if raw.isdigit() else WORD_NUMBERS[raw]

    m = re.search(r"\bbuilt in (\d{4})\b", text, re.I)
    if m:
        facts["year_built"] = int(m.group(1))
    return facts


STOP_WORDS = {"owner", "property", "premises", "community", "landlord", "tenant", "tenants", "resident", "residents",
              "lessor", "lessee", "agent", "manager", "unit", "lease", "agreement", "corporation", "california", "parties",
              "party", "the", "this", "renter", "occupant", "management", "inc", "llc", "date", "phone", "email", "number"}
NAME = r"[A-Z][a-zA-Z'’-]+(?:[ \t]*\n?[ \t]*[A-Z][a-zA-Z'’-]+){1,4}"
ROLE_PAREN = re.compile(r"\((?:[^()\"“]{0,60})[\"“](Landlord|Tenant|Owner|Lessor|Lessee|Resident|Residents|Renter|Renters|Tenants|Occupant)[\"”]\)")
LABEL_LINE = re.compile(r"(?:Resident|Tenant|Renter|Occupant|Print Name)\s*:\s*\n?\s*(" + NAME + r")\s*(?=\n\s*(?:Phone|Email|Date)|\s*$)", re.M)
NAME_BEFORE_EMAIL = re.compile(r"(" + NAME + r")\s*\(\s*[\w.+-]+@[\w-]+(?:\.[\w-]+)+\s*\)")
IP = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")


def _clean(name: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"^(?:between|and|by|with|to|of)\s+", "", name.strip(), flags=re.I)).strip()


def _plausible(name: str) -> bool:
    words = name.split()
    return 1 <= len(words) <= 6 and not all(w.lower().strip(".,") in STOP_WORDS for w in words) \
        and not (len(words) == 1 and words[0].lower() in STOP_WORDS)


def _people_names(text: str) -> dict[str, str]:
    names: dict[str, str] = {}
    for m in ROLE_NAME.finditer(text):  # Name ("Tenant")
        n = _clean(m.group(1))
        if _plausible(n):
            names[n] = f"[{m.group(2).upper()}]"
    for m in ROLE_PAREN.finditer(text):  # Name, Name and Name (collectively "Resident")
        role = m.group(1).upper().rstrip("S")
        before = text[max(0, m.start() - 400):m.start()]
        items = re.split(r",\s*|\s+and\s+", before.replace("\n", " "))
        for item in reversed([i.strip() for i in items if i.strip()]):
            if re.fullmatch(r"[A-Z][a-zA-Z'’-]+(?:\s+[A-Z][a-zA-Z'’-]+){1,4}", item) and _plausible(item):
                names.setdefault(item, f"[{role}]")
            else:
                break
    for m in LABEL_LINE.finditer(text):  # Resident: <name> on its own line
        n = _clean(m.group(1))
        if _plausible(n):
            names.setdefault(n, "[RESIDENT]")
    for m in NAME_BEFORE_EMAIL.finditer(text):  # signing logs: Name (email)
        n = _clean(m.group(1))
        if _plausible(n) and not re.search(r"\b(Sent|Viewed|Signed|by)\b", n):
            names.setdefault(n, "[NAME]")
        elif re.match(r"(?:Viewed|Signed|Sent)\s+by\s+", n or ""):
            n2 = re.sub(r"^(?:Viewed|Signed|Sent)\s+by\s+", "", n)
            if _plausible(n2):
                names.setdefault(n2, "[NAME]")
    return names


def redact(text: str) -> tuple[str, dict, dict]:
    """Return (redacted_text, facts, counts)."""
    facts = extract_facts(text)
    counts = {"names": 0, "emails": 0, "phones": 0, "addresses": 0, "ssn": 0, "ip_addresses": 0}
    names = _people_names(text)

    out = text
    for name, label in sorted(names.items(), key=lambda kv: -len(kv[0])):
        pattern = r"\s+".join(re.escape(w) for w in name.split())  # also catches names split across lines
        out, n = re.subn(pattern, label, out)
        counts["names"] += n
    out, counts["ssn"] = SSN.subn("[SSN]", out)
    out, counts["emails"] = EMAIL.subn("[EMAIL]", out)
    out, counts["ip_addresses"] = IP.subn("[IP]", out)
    out, counts["phones"] = PHONE.subn("[PHONE]", out)
    out, counts["addresses"] = STREET.subn("[ADDRESS]", out)
    return out, facts, counts
