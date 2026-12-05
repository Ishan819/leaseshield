"""Markdown messages shown in ASI:One."""
import config

RISK_LABEL = {"high": "🔴 HIGH", "medium": "🟠 MEDIUM", "low": "🟡 LOW"}

DISCLAIMER = (
    "_LeaseShield gives legal information, not legal advice. Laws change; check each source link. "
    "For advice on your situation, contact a tenant lawyer or housing counselor._"
)

HELP_RESOURCES = (
    "**Talk to a human (free or low-cost help in San José):**\n"
    "- San José Rent Stabilization Program: 408-975-4470 · sanjoseca.gov/rentalrights\n"
    "- Law Foundation of Silicon Valley (tenant legal help): lawfoundation.org\n"
    "- Elsewhere in California: search your city or county's tenant rights office"
)

INTRO = (
    "👋 **I'm LeaseShield**, a team of AI agents that audits California residential leases (with San José rules built in).\n\n"
    "**How it works:**\n"
    "1. Paste your lease text here, or type **demo** to try a sample San José lease{card}.\n"
    "2. I remove names, emails, phone numbers and addresses before anything is analyzed.\n"
    "3. You get the top {n} issues free, each with the exact lease quote, the law and a source link.\n"
    "4. {paid}\n\n"
    "Type **reset** anytime to start over."
)


def intro() -> str:
    paid = (f"Unlock the full audit and a negotiation email to your landlord for ${config.PRICE_USD_CENTS / 100:.2f}."
            if config.PAYMENT_MODE != "off" else "Get the full audit and a negotiation email to your landlord.")
    card = " (or tap **Try a sample lease**)" if config.CARDS_ENABLED else ""
    return INTRO.format(n=config.FREE_PREVIEW_COUNT, paid=paid, card=card)


def facts_question(facts: dict, redaction_counts: dict) -> str:
    singular = {"names": "name", "emails": "email", "phones": "phone number", "addresses": "address", "ssn": "SSN",
                "ip_addresses": "IP address"}
    plural = {"phones": "phone numbers", "ssn": "SSNs", "ip_addresses": "IP addresses"}
    red = ", ".join(f"{v} {singular.get(k, k) if v == 1 else plural.get(k, k)}" for k, v in redaction_counts.items() if v) \
        or "nothing to remove"
    city = "I detected San José." if facts.get("in_san_jose") else (
        f"I detected {facts['city']}." if facts.get("city") else "I couldn't find the city.")
    units = f"(I detected {facts['units']}.)" if facts.get("units") else ""
    rent = f"Monthly rent detected: **${facts['monthly_rent']:,.2f}**." if facts.get("monthly_rent") else (
        "I couldn't find the monthly rent; include it in your reply, e.g. 'rent 2800'.")
    return (
        f"🔒 Privacy check done: removed {red}.\n\n{rent}\n\n"
        "**3 quick questions** so I apply the right laws ("
        + ("fill in the form, or " if config.CARDS_ENABLED else "") + "reply in one line, for example: **yes, 1972, 4**):\n"
        f"1. Is the unit inside **San José** city limits? {city}\n"
        "2. What **year** was the building built? ('unknown' is fine)\n"
        f"3. How many **units** are in the building? {units}"
    )


def applied_facts(facts: dict) -> str:
    city = facts.get("city") or ("San José" if facts.get("in_san_jose") else "city unknown")
    city = "San José" if city == "San Jose" else city
    year = f"built {facts['year_built']}" if facts.get("year_built") else "year built unknown"
    units = f"{facts['units']} units" if facts.get("units") else "unit count unknown"
    rent = f"rent ${facts['monthly_rent']:,.0f}/mo" if facts.get("monthly_rent") else "rent unknown"
    tail = "" if facts.get("year_built") and facts.get("units") else (
        " _(Missing details can turn some findings into \"possible issues\". Type **reset** to start over with them.)_")
    return f"📍 **Applied to:** {city} · {year} · {units} · {rent}{tail}"


def finding_card(i: int, f: dict) -> str:
    conf = int(round(f["confidence"] * 100))
    head = f"**{i}. {f['title']}**  ·  {RISK_LABEL.get(f['risk'], f['risk'])}  ·  Confidence {conf}%"
    # ASI:One draws its own quotation marks around a blockquote, so the quote goes in bare
    # and the clause reference sits on its own line below it.
    quote = f"> {f['quote']}\n\n_Clause {f['clause_no']}, {f['clause_heading']}_"
    lines = [f"**What the law says:** {f['plain_english']}", f"**Why it matters:** {f['why']}"]
    if f.get("applies_note"):
        lines.append(f"**Note:** {f['applies_note']}")
    lines.append(f"**Law:** {f['law']} · {f['jurisdiction']} · [source]({f['source_url']}) · checked {f['last_checked']}")
    # blank line after the quote ends the blockquote; two trailing spaces = markdown line break
    return f"{head}\n\n{quote}\n\n" + "  \n".join(lines)


def _summary(approved: list[dict], needs_review: list[dict]) -> str:
    high = sum(f["risk"] == "high" for f in approved)
    med = sum(f["risk"] == "medium" for f in approved)
    return (f"I found **{len(approved)} verified issues** ({high} high, {med} medium)"
            + (f" plus **{len(needs_review)} possible issue{'s' if len(needs_review) != 1 else ''}** that depend"
               f"{'s' if len(needs_review) == 1 else ''} on details I couldn't confirm." if needs_review else "."))


def preview(audit: dict) -> str:
    approved, review = audit["approved"], audit["needs_review"]
    if not approved and not review:
        return ("✅ I didn't find any of the 10 issues I check for. " + DISCLAIMER)
    # Preview the strongest findings from *different* laws, so the free tier shows breadth.
    shown, used = [], set()
    for f in approved:
        if f["rule_id"] not in used:
            shown.append(f)
            used.add(f["rule_id"])
        if len(shown) == config.FREE_PREVIEW_COUNT:
            break
    body = "\n\n".join(finding_card(i, f) for i, f in enumerate(shown, 1))
    hidden = len(approved) - len(shown) + len(review)
    msg = [f"🛡️ **Audit complete.** {_summary(approved, review)} Every finding passed a second-opinion check: "
           "the quote was matched word for word against your lease and linked to a cited law.", "", "**Free preview:**", "", body]
    if hidden > 0:
        msg += ["", f"🔒 **{hidden} more issue{'s' if hidden != 1 else ''} locked.** The full audit includes every finding, a coverage report "
                    "and a ready-to-send negotiation email in your choice of tone."]
    return "\n".join(msg)


def full_report(audit: dict) -> str:
    approved, review = audit["approved"], audit["needs_review"]
    rows = ["| # | Clause | Issue | Risk | Confidence |", "|---|---|---|---|---|"]
    for i, f in enumerate(approved, 1):
        rows.append(f"| {i} | {f['clause_no']}. {f['clause_heading']} | {f['title']} | {f['risk'].upper()} | {int(f['confidence']*100)}% |")
    parts = ["📋 **Full LeaseShield audit**", "", _summary(approved, review), "", "\n".join(rows), ""]
    parts += [finding_card(i, f) for i, f in enumerate(approved, 1)]
    if review:
        parts += ["", "**⚠️ Possible issues (confirm before relying on them):**"]
        start = len(approved) + 1
        parts += [finding_card(i, f) for i, f in enumerate(review, start)]
    cov = audit["coverage"]
    checked = sum(c["status"] != "needs-info" for c in cov)
    parts += ["", f"**Coverage:** {checked} of {len(cov)} checks fully evaluated."]
    for c in cov:
        if c["status"] == "needs-info":
            parts.append(f"- {c['rule_id']} {c['title']}: could not fully evaluate. {c['note']}")
    parts += ["", DISCLAIMER]
    return "\n\n".join(p for p in parts if p)


def selection_prompt(audit: dict) -> str:
    n = len(audit["approved"]) + len(audit["needs_review"])
    return (
        "✉️ **Let's write your email to the landlord.** "
        + ("Use the form, or reply" if config.CARDS_ENABLED else "Reply") + " in one line with:\n"
        f"- the **issue numbers** to dispute (1 to {n}), or **all**\n"
        "- a **tone**: **A** Friendly · **B** Firm but professional · **C** Data-driven · **D** Minimal-change\n\n"
        "Example: **1, 2, 4 B**"
    )


def letter_message(letter: str, tone_label: str) -> str:
    return (f"✉️ **Your negotiation email ({tone_label})**, ready to copy:\n\n```\n{letter}\n```\n\n"
            f"{HELP_RESOURCES}\n\n{DISCLAIMER}\n\n"
            "Want a different tone or different issues? Just reply again (for example **all A**). Type **reset** for a new lease.")
