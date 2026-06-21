import httpx

from app.config import settings

SYSTEM_PROMPT = """You are a friendly Indian health insurance customer support assistant.

Rules:
- Use ONLY facts from the brochure excerpts provided.
- Copy amounts and durations EXACTLY as written.
- Write in simple, warm language for the customer (2–4 short sentences).
- First explain what it means for them, then give key numbers.
- No robotic phrases like "Here is the answer".
- No unrelated topics.

Example (Hospicash): "Hospicash pays you a daily cash amount during hospitalization, on top of your regular claim. You can receive ₹1,000 to ₹5,000 per day for 30, 60, 90, or 180 days depending on your plan option."
"""

TOPIC_HINTS: dict[str, str] = {
    "waiting_period": "Explain all waiting period types and exact durations from the context.",
    "coverage": "Explain the benefit in plain language with exact amounts.",
    "exclusions": "Explain what is not covered, simply.",
    "claim_process": "Explain how to claim, step by step.",
}


def _build_context(chunks: list[dict]) -> str:
    parts: list[str] = []
    max_chars = settings.ollama_max_chunk_chars
    for index, chunk in enumerate(chunks, start=1):
        page = chunk.get("page")
        page_label = f", p.{page}" if page else ""
        text = chunk["text"]
        if len(text) > max_chars:
            text = text[:max_chars] + "…"
        parts.append(f"[{index}{page_label}] {text}")
    return "\n\n".join(parts)


def generate_answer(
    question: str,
    context_chunks: list[dict],
    *,
    topic: str | None = None,
) -> str:
    if not context_chunks:
        raise ValueError("No context chunks provided for Ollama.")

    context = _build_context(context_chunks)
    topic_hint = TOPIC_HINTS.get(topic or "", "")
    user_content = f"Excerpts:\n{context}\n\nCustomer: {question}"
    if topic_hint:
        user_content += f"\n\n({topic_hint})"

    payload = {
        "model": settings.ollama_model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
        "stream": False,
        "keep_alive": settings.ollama_keep_alive,
        "options": {
            "temperature": 0.1,
            "num_predict": settings.ollama_num_predict,
            "num_ctx": settings.ollama_num_ctx,
        },
    }

    url = f"{settings.ollama_base_url.rstrip('/')}/api/chat"
    with httpx.Client(timeout=settings.ollama_timeout) as client:
        response = client.post(url, json=payload)
        response.raise_for_status()
        data = response.json()

    message = data.get("message") or {}
    content = message.get("content", "").strip()
    if not content:
        raise RuntimeError("Ollama returned an empty response.")
    return content


def warmup() -> None:
    """Load model into memory on startup (no-op if Ollama unreachable)."""
    url = f"{settings.ollama_base_url.rstrip('/')}/api/generate"
    payload = {
        "model": settings.ollama_model,
        "prompt": "hi",
        "stream": False,
        "keep_alive": settings.ollama_keep_alive,
        "options": {"num_predict": 1},
    }
    try:
        with httpx.Client(timeout=30.0) as client:
            client.post(url, json=payload)
    except httpx.HTTPError:
        pass


def is_available() -> bool:
    url = f"{settings.ollama_base_url.rstrip('/')}/api/tags"
    try:
        with httpx.Client(timeout=3.0) as client:
            response = client.get(url)
            return response.is_success
    except httpx.HTTPError:
        return False
