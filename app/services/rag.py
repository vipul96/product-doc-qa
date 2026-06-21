import logging
import re

from app.config import settings
from app.services.pdf_loader import SECTION_KEYWORDS
from app.services.vector_store import vector_store

from app.services.answer_formatter import format_customer_answer

logger = logging.getLogger(__name__)

STOP_WORDS = {
    "a", "an", "the", "is", "are", "was", "were", "what", "which", "who", "how",
    "when", "where", "why", "do", "does", "did", "can", "could", "would", "should",
    "for", "of", "in", "on", "at", "to", "from", "with", "and", "or", "that", "this",
    "it", "be", "by", "about", "my", "your", "their", "our", "me", "you",
}

TOPIC_EXCLUSIONS: dict[str, list[str]] = {
    "waiting_period": [
        "sum insured",
        "room rent",
        "premium",
        "maternity",
        "day care",
        "no claim bonus",
        "restoration",
        "ambulance",
        "co-pay",
        "zone wise",
        "zone a",
        "zone b",
        "zone c",
    ],
    "coverage": ["waiting period", "pre-existing", "pre existing", "exclusion"],
    "exclusions": ["sum insured", "room rent", "waiting period"],
    "claim_process": ["sum insured", "waiting period", "exclusion"],
}

SECTION_BREAK_KEYWORDS = [
    "sum insured options",
    "sum insured",
    "zone wise premium",
    "zone a:",
    "zone b:",
    "zone c:",
    "mandatory co-pay",
    "premium",
    "room rent",
    "maternity benefit",
    "no claim bonus",
]

CURRENCY_ONLY = re.compile(r"^₹[\d,\s]+$")
AMOUNT_ONLY = re.compile(r"^[\d,\s]+$")

TOPIC_BOOST_QUERIES: dict[str, str] = {
    "waiting_period": (
        "waiting period initial waiting period 30 days specified conditions "
        "pre-existing disease PED 36 months 24 months"
    ),
    "coverage": "sum insured coverage benefit options room rent",
    "exclusions": "exclusions not covered excluded",
    "claim_process": "claim process cashless reimbursement documents",
}


def _query_terms(question: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", question.lower())
    return {word for word in words if len(word) > 2 and word not in STOP_WORDS}


def _detect_question_topic(question: str) -> str | None:
    lowered = question.lower()
    scores: dict[str, int] = {}

    for section, keywords in SECTION_KEYWORDS.items():
        score = sum(1 for keyword in keywords if keyword in lowered)
        if score:
            scores[section] = score

    if not scores:
        return None

    return max(scores, key=scores.get)


def _topic_keywords(topic: str | None) -> list[str]:
    if not topic:
        return []
    return SECTION_KEYWORDS.get(topic, [])


def _lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def _is_noise_line(line: str, topic: str | None) -> bool:
    lowered = line.lower().strip()
    if len(lowered) < 2:
        return True
    if CURRENCY_ONLY.match(line.strip()) or AMOUNT_ONLY.match(line.strip()):
        return True
    if lowered in {"not applicable", "available", "mandatory co-pay"}:
        return True
    if "unlimited sum insured" in lowered:
        return True

    if topic == "waiting_period":
        if lowered.startswith("₹") and "waiting" not in lowered and "month" not in lowered:
            return True
        if "sum insured" in lowered and "waiting" not in lowered:
            return True
        if re.match(r"^zone [abc]:", lowered):
            return True
        if "premium" in lowered and "waiting" not in lowered:
            return True

    return False


def _line_matches_topic(line: str, topic: str) -> bool:
    lowered = line.lower()
    keywords = _topic_keywords(topic)
    if any(keyword in lowered for keyword in keywords):
        return True

    if topic == "waiting_period":
        if re.search(r"\d+\s*(months?|days?)", lowered):
            return True
        if re.search(r"pre-?existing|specified condition|initial waiting", lowered):
            return True

    return False


def _should_stop_section(line: str, topic: str, collected: list[str]) -> bool:
    if not collected:
        return False
    lowered = line.lower()
    return any(keyword in lowered for keyword in SECTION_BREAK_KEYWORDS)


def _extract_topic_block(text: str, topic: str) -> str | None:
    """Pull a contiguous block of lines for brochure-style PDF layouts."""
    all_lines = _lines(text)
    if not all_lines:
        return None

    start_index = 0
    for index, line in enumerate(all_lines):
        if _line_matches_topic(line, topic):
            if topic == "waiting_period" and "waiting period" in line.lower():
                start_index = index
                break
            if start_index == 0:
                start_index = index

    collected: list[str] = []
    for line in all_lines[start_index:]:
        if _should_stop_section(line, topic, collected):
            break
        if _is_noise_line(line, topic):
            continue
        if not _line_matches_topic(line, topic) and collected:
            # Stop when we leave the topic block (e.g. hit unrelated prose).
            if topic == "waiting_period" and not re.search(r"\d+\s*(months?|days?)", line.lower()):
                break
        if _line_matches_topic(line, topic) or (
            topic == "waiting_period"
            and collected
            and re.search(r"\d+\s*(months?|days?)", line.lower())
        ):
            collected.append(line)

    if not collected:
        return None

    return "\n".join(collected)


def _split_text_units(text: str) -> list[str]:
    units: list[str] = []
    for line in _lines(text):
        if _is_noise_line(line, None):
            continue
        if len(line) >= 15:
            units.append(line)
        for part in re.split(r"(?<=[.!?])\s+", line):
            part = part.strip()
            if len(part) >= 15 and part not in units:
                units.append(part)
    return units


def _unit_is_on_topic(unit: str, topic: str | None, terms: set[str]) -> bool:
    if _is_noise_line(unit, topic):
        return False

    lowered = unit.lower()
    if topic:
        topic_hits = sum(1 for keyword in _topic_keywords(topic) if keyword in lowered)
        off_topic_hits = sum(1 for keyword in TOPIC_EXCLUSIONS.get(topic, []) if keyword in lowered)

        if topic == "waiting_period":
            has_duration = bool(re.search(r"\d+\s*(months?|days?)", lowered))
            has_topic = topic_hits > 0 or has_duration
            if not has_topic:
                return False
            if off_topic_hits > 0 and not has_duration:
                return False
            return True

        if topic_hits == 0:
            return False
        if off_topic_hits > 0 and topic_hits <= off_topic_hits:
            return False
    elif terms and not any(term in lowered for term in terms):
        return False

    return True


def _unit_score(unit: str, terms: set[str], chunk_score: float, topic: str | None) -> float:
    lowered = unit.lower()
    term_hits = sum(1 for term in terms if term in lowered)
    topic_hits = sum(1 for keyword in _topic_keywords(topic) if keyword in lowered)
    duration_bonus = 2.0 if re.search(r"\d+\s*(months?|days?)", lowered) else 0.0

    return term_hits * 3.0 + topic_hits * 4.0 + duration_bonus + (chunk_score or 0.0) * 0.3


def _filter_matches_by_topic(matches: list[dict], topic: str | None) -> list[dict]:
    if not topic:
        return matches

    topic_matches = [match for match in matches if match.get("section") == topic]
    if topic_matches:
        return topic_matches

    keywords = _topic_keywords(topic)
    keyword_matches = [
        match
        for match in matches
        if any(keyword in match["text"].lower() for keyword in keywords)
    ]
    return keyword_matches or matches


def _pick_snippets(
    question: str,
    matches: list[dict],
    *,
    topic: str | None,
    limit: int = 2,
) -> list[dict]:
    terms = _query_terms(question)
    ranked: list[tuple[float, dict]] = []

    for match in matches:
        chunk_score = match.get("score") or 0.0
        meta = {
            "page": match.get("page"),
            "section": match.get("section"),
            "source_file": match.get("source_file"),
        }

        if topic:
            block = _extract_topic_block(match["text"], topic)
            if block:
                ranked.append(
                    (
                        _unit_score(block, terms, chunk_score, topic) + 10.0,
                        {"text": block, **meta, "score": round(chunk_score, 4)},
                    )
                )
                continue

        for unit in _split_text_units(match["text"]):
            if not _unit_is_on_topic(unit, topic, terms):
                continue
            score = _unit_score(unit, terms, chunk_score, topic)
            if score <= 0:
                continue
            ranked.append(
                (
                    score,
                    {"text": unit, **meta, "score": round(score, 4)},
                )
            )

    ranked.sort(key=lambda item: item[0], reverse=True)

    seen: set[str] = set()
    picked: list[dict] = []
    for _, item in ranked:
        key = item["text"][:80]
        if key in seen:
            continue
        seen.add(key)
        picked.append(item)
        if len(picked) >= limit:
            break
    return picked


def _friendly_waiting_period_intro() -> str:
    return (
        "Here’s how waiting periods work under this policy — "
        "these are the times you need to wait before certain claims are covered:"
    )


def _format_waiting_period_answer(context_chunks: list[dict]) -> str | None:
    """Deterministic answer from PDF lines — customer-friendly wording, no LLM hallucination."""
    seen: set[str] = set()
    items: list[str] = []

    for chunk in context_chunks:
        for line in _lines(chunk["text"]):
            if _is_noise_line(line, "waiting_period"):
                continue
            if not _line_matches_topic(line, "waiting_period"):
                continue
            if line in seen:
                continue
            seen.add(line)
            items.append(_humanize_waiting_period_line(line))

    if not items:
        return None

    has_duration = any(re.search(r"\d+\s*(months?|days?)", line.lower()) for line in items)
    if not has_duration:
        return None

    body = "\n".join(f"• {line}" for line in items)
    return f"{_friendly_waiting_period_intro()}\n\n{body}"


def _humanize_waiting_period_line(line: str) -> str:
    lowered = line.lower()
    if lowered.strip() == "waiting period":
        return line
    if "initial waiting" in lowered:
        return line.replace("Initial waiting period", "For the initial waiting period, the policy requires").replace(
            "initial waiting period", "for the initial waiting period, the policy requires"
        )
    if "pre-existing" in lowered or "(ped)" in lowered:
        return f"For pre-existing diseases (PED): {line.split(':')[-1].strip()}" if ":" in line else line
    if "specified condition" in lowered:
        return line if "month" in lowered else f"For specified conditions and surgeries: {line}"
    return line


def _format_answer(snippets: list[dict], matches: list[dict], question: str, topic: str | None) -> str:
    formatted = format_customer_answer(question, snippets, topic=topic)
    if formatted:
        return formatted
    if snippets:
        return snippets[0]["text"]
    return matches[0]["text"][:700]


def _merge_matches(primary: list[dict], extra: list[dict]) -> list[dict]:
    seen: set[str] = set()
    merged: list[dict] = []
    for match in primary + extra:
        key = match["text"][:200]
        if key in seen:
            continue
        seen.add(key)
        merged.append(match)
    return merged


def _context_priority(text: str, topic: str | None) -> float:
    lowered = text.lower()
    score = 0.0
    if topic == "waiting_period":
        if re.search(r"waiting\s*period", lowered):
            score += 10.0
        if "initial waiting" in lowered:
            score += 8.0
        if "pre-existing" in lowered or "pre existing" in lowered or "(ped)" in lowered:
            score += 7.0
        if "specified condition" in lowered:
            score += 6.0
        score += len(re.findall(r"\d+\s*(months?|days?)", lowered)) * 3.0
    elif topic:
        score += sum(1 for keyword in _topic_keywords(topic) if keyword in lowered) * 2.0
    return score


def _gather_ollama_context(
    matches: list[dict],
    focused_matches: list[dict],
    topic: str | None,
) -> list[dict]:
    pool = _merge_matches(focused_matches, matches)
    seen: set[str] = set()
    chunks: list[tuple[float, dict]] = []

    for match in pool:
        text = match["text"]
        if topic:
            block = _extract_topic_block(text, topic)
            if block:
                text = block

        key = text[:200]
        if key in seen:
            continue
        seen.add(key)

        if topic and not any(keyword in text.lower() for keyword in _topic_keywords(topic)):
            if topic != "waiting_period" or not re.search(r"\d+\s*(months?|days?)", text.lower()):
                continue

        chunks.append((_context_priority(text, topic), {**match, "text": text}))

    chunks.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in chunks[: settings.ollama_context_chunks]]


def _build_retrieval_query(question: str, topic: str | None) -> str:
    """One combined query instead of multiple slow vector searches."""
    parts = [question.strip()]
    if topic and topic in TOPIC_BOOST_QUERIES:
        parts.append(TOPIC_BOOST_QUERIES[topic])
    if len(question.split()) <= 4:
        parts.append("benefit coverage")
    return " ".join(parts)


def search_documents(
    product_id: str,
    query: str,
    *,
    doc_type: str | None = None,
    section: str | None = None,
    language: str | None = None,
    top_k: int | None = None,
) -> list[dict]:
    if not vector_store.product_exists(product_id):
        raise ValueError(f"No document indexed for product '{product_id}'. Upload a PDF first.")

    return vector_store.search(
        product_id,
        query,
        top_k=top_k or settings.top_k,
        doc_type=doc_type,
        section=section,
        language=language,
    )


def _vector_only_answer(
    question: str,
    topic: str | None,
    matches: list[dict],
    focused_matches: list[dict],
    snippets: list[dict],
) -> tuple[str, list[dict]]:
    sources = snippets if snippets else (focused_matches[:1] or matches[:1])
    answer = _format_answer(snippets, focused_matches or matches, question, topic)
    return answer, sources


def _top_score(matches: list[dict]) -> float:
    if not matches:
        return 0.0
    return matches[0].get("score") or 0.0


def _should_use_ollama(matches: list[dict], snippets: list[dict]) -> bool:
    if not settings.use_ollama:
        return False
    if not snippets and _top_score(matches) < settings.ollama_confidence_threshold:
        return True
    if _top_score(matches) >= settings.ollama_confidence_threshold and snippets:
        return False
    return True


def answer_question(
    product_id: str,
    question: str,
    *,
    doc_type: str | None = None,
    section: str | None = None,
    language: str | None = None,
    top_k: int | None = None,
) -> tuple[str, list[dict]]:
    topic = section or _detect_question_topic(question)
    retrieval_k = top_k or (settings.ollama_top_k if settings.use_ollama else settings.top_k)
    search_query = _build_retrieval_query(question, topic)

    matches = search_documents(
        product_id,
        search_query,
        doc_type=doc_type,
        section=section,
        language=language,
        top_k=retrieval_k,
    )

    if not matches:
        return (
            "Sorry, I couldn't find information about that in this product's documents. "
            "Please try rephrasing your question.",
            [],
        )

    focused_matches = _filter_matches_by_topic(matches, topic)
    snippets = _pick_snippets(question, focused_matches, topic=topic)

    if not snippets and topic:
        snippets = _pick_snippets(question, matches, topic=topic)

    context_chunks = _gather_ollama_context(matches, focused_matches, topic)

    if topic == "waiting_period":
        structured = _format_waiting_period_answer(context_chunks)
        if structured:
            return structured, context_chunks[:2]

    customer_answer = format_customer_answer(
        question,
        snippets or context_chunks[:2],
        topic=topic,
    )
    if customer_answer and not _should_use_ollama(matches, snippets):
        return customer_answer, (snippets or context_chunks[:2])[:2]

    if _should_use_ollama(matches, snippets):
        try:
            from app.services.ollama import generate_answer

            answer = generate_answer(question, context_chunks, topic=topic)
            return answer, context_chunks[:2]
        except Exception as exc:
            logger.warning("Ollama unavailable, falling back to formatted answer: %s", exc)

    if customer_answer:
        return customer_answer, (snippets or context_chunks[:2])[:2]

    return _vector_only_answer(question, topic, matches, focused_matches, snippets)
