import re

BENEFIT_INTROS: dict[str, str] = {
    "hospicash": (
        "Hospicash is a daily hospital cash benefit — it pays you a fixed amount for each day "
        "you are admitted, in addition to your regular hospital claim."
    ),
    "hospi cash": (
        "Hospicash is a daily hospital cash benefit — it pays you a fixed amount for each day "
        "you are admitted, in addition to your regular hospital claim."
    ),
    "sum insured": "Sum insured is the maximum amount your policy will pay for covered medical expenses.",
    "waiting period": (
        "A waiting period is the time you need to wait after buying the policy before certain "
        "claims become eligible."
    ),
    "maternity": "Maternity benefit covers pregnancy-related hospitalization as per your plan terms.",
    "day care": "Day care procedures are treatments that do not require 24-hour hospital admission.",
    "cashless": "Cashless treatment lets you get treated at a network hospital without paying upfront.",
}


def _extract_amounts_and_durations(text: str) -> list[str]:
    found: list[str] = []
    for match in re.finditer(r"₹[\d,]+(?:\s*to\s*₹[\d,]+)?", text):
        found.append(match.group(0))
    day_options = re.search(r"(\d+)\s*/\s*(\d+)\s*/\s*(\d+)\s*/\s*(\d+)\s*days?", text, re.I)
    if day_options:
        days = ", ".join(day_options.groups())
        found.append(f"for {days} days (plan options)")
    for match in re.finditer(r"\d+\s*(?:months?|days?)", text, re.I):
        phrase = match.group(0)
        if phrase not in " ".join(found):
            found.append(phrase)
    return found


def _benefit_intro(question: str) -> str | None:
    lowered = question.lower()
    for key, intro in BENEFIT_INTROS.items():
        if key in lowered:
            return intro
    return None


def _clean_lines(text: str) -> list[str]:
    lines = []
    for line in text.splitlines():
        line = line.strip()
        if not line or re.match(r"^₹[\d,\s]+$", line):
            continue
        if line.lower() in {"not applicable", "available"}:
            continue
        lines.append(line)
    return lines


def format_customer_answer(
    question: str,
    snippets: list[dict],
    *,
    topic: str | None,
    waiting_period_text: str | None = None,
) -> str | None:
    if waiting_period_text:
        return waiting_period_text

    if not snippets:
        return None

    combined = "\n".join(s["text"] for s in snippets)
    intro = _benefit_intro(question)

    if intro:
        details = _extract_amounts_and_durations(combined)
        clean = _clean_lines(combined)
        detail_line = clean[0] if clean else combined[:300]
        if details:
            amounts = ", ".join(dict.fromkeys(details[:4]))
            return f"{intro}\n\nAs per your plan: {amounts}."
        if len(detail_line) < 400:
            return f"{intro}\n\n{detail_line}"
        return f"{intro}\n\n{detail_line[:350]}…"

    clean = _clean_lines(snippets[0]["text"])
    if clean:
        body = ". ".join(clean[:4])
        if not body.endswith("."):
            body += "."
        return f"Here's what your policy brochure says:\n\n{body}"

    text = snippets[0]["text"][:400].strip()
    return f"Here's what your policy brochure says:\n\n{text}{'…' if len(snippets[0]['text']) > 400 else ''}"
