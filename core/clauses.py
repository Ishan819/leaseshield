"""Clause agent logic: split a lease into numbered clauses and sentences."""
import re

CLAUSE_START = re.compile(r"^\s*(?:Section\s+)?(\d{1,2})[.)]\s+(.*)$", re.I)
HEADING = re.compile(r"^([A-Z][A-Z0-9 &/,'()-]{1,60})[.:]\s*(.*)$")
SENTENCE_SPLIT = re.compile(r"(?<=[.!?;])\s+(?=[A-Z0-9(\"“$])")


def split_clauses(text: str) -> list[dict]:
    clauses: list[dict] = []
    preamble: list[str] = []
    current = None
    for line in text.splitlines():
        m = CLAUSE_START.match(line)
        if m:
            if current:
                clauses.append(current)
            no, rest = int(m.group(1)), m.group(2).strip()
            h = HEADING.match(rest)
            heading, body = (h.group(1).strip().title(), h.group(2).strip()) if h else (f"Clause {no}", rest)
            current = {"no": no, "heading": heading, "text": body}
        elif current is not None:
            if line.strip():
                current["text"] = (current["text"] + " " + line.strip()).strip()
        elif line.strip():
            preamble.append(line.strip())
    if current:
        clauses.append(current)

    inline = split_inline(text)
    if len(clauses) < 3 and len(inline) >= 3:  # line breaks were lost (e.g. pasted into a chat box)
        return inline

    if not clauses:  # unnumbered lease: fall back to paragraphs
        paras = [p.strip().replace("\n", " ") for p in re.split(r"\n\s*\n", text) if p.strip()]
        return [{"no": i + 1, "heading": f"Paragraph {i + 1}", "text": p} for i, p in enumerate(paras)]

    if preamble:
        clauses.insert(0, {"no": 0, "heading": "Preamble", "text": " ".join(preamble)})
    return clauses


INLINE_CLAUSE = re.compile(r"(?:(?<=\s)|^)(\d{1,2})[.)]\s+([A-Z][A-Z0-9 &/,'()-]{1,60}?)[.:]\s+(?=[A-Z0-9\"“(])")


def split_inline(text: str) -> list[dict]:
    """Find 'N. HEADING.' markers anywhere in the text, in increasing order."""
    marks, expected = [], 1
    for m in INLINE_CLAUSE.finditer(text):
        n = int(m.group(1))
        if n == expected or (marks and n == marks[-1][0] + 1):
            marks.append((n, m.group(2).strip().title(), m.start(), m.end()))
            expected = n + 1
    if len(marks) < 3:
        return []
    out = []
    pre = text[:marks[0][2]].strip()
    if pre:
        out.append({"no": 0, "heading": "Preamble", "text": re.sub(r"\s+", " ", pre)})
    for i, (n, heading, _start, end) in enumerate(marks):
        stop = marks[i + 1][2] if i + 1 < len(marks) else len(text)
        body = text[end:stop]
        body = re.split(r"\s(?:Signed|SIGNED|Signatures?|IN WITNESS WHEREOF)\s*:", body)[0]
        out.append({"no": n, "heading": heading, "text": re.sub(r"\s+", " ", body).strip()})
    return out


def sentences(text: str) -> list[str]:
    return [s.strip() for s in SENTENCE_SPLIT.split(text) if s.strip()]
