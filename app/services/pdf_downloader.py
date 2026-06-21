from pathlib import Path
from urllib.parse import unquote, urlparse

import httpx


def filename_from_url(url: str) -> str:
    path = urlparse(url).path
    name = unquote(Path(path).name)
    if name.lower().endswith(".pdf"):
        return name
    return "document.pdf"


async def download_pdf(url: str, dest: Path, *, timeout: float = 60.0) -> None:
    async with httpx.AsyncClient(follow_redirects=True, timeout=timeout) as client:
        response = await client.get(url)
        response.raise_for_status()

        content_type = response.headers.get("content-type", "")
        if "pdf" not in content_type.lower() and not url.lower().endswith(".pdf"):
            raise ValueError(f"URL does not appear to be a PDF (content-type: {content_type})")

        dest.write_bytes(response.content)
