"""URL fetching and main article text extraction for /check-url."""
import os
import re
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

REQUEST_TIMEOUT = float(os.getenv("REQUEST_TIMEOUT", "10"))

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; TruthLens/0.1; +https://github.com/truthlens)",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}
NOISE_TAGS = ("script", "style", "noscript", "nav", "header", "footer", "aside", "form", "svg")
MAX_HTML_BYTES = 2 * 1024 * 1024
MAX_TEXT_CHARS = 8000


def validate_http_url(url: str) -> str:
    clean = (url or "").strip()
    parsed = urlparse(clean)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Please enter a valid http:// or https:// URL")
    return clean


def extract_from_html(html: str) -> tuple[str, str]:
    """Extract (title, main_text) from an HTML document."""
    soup = BeautifulSoup(html, "html.parser")

    title = ""
    og_title = soup.find("meta", attrs={"property": "og:title"})
    tw_title = soup.find("meta", attrs={"name": "twitter:title"})
    if og_title and og_title.get("content"):
        title = og_title["content"].strip()
    elif tw_title and tw_title.get("content"):
        title = tw_title["content"].strip()
    elif soup.title and soup.title.string:
        title = soup.title.string.strip()
    else:
        h1 = soup.find("h1")
        if h1:
            title = h1.get_text(" ", strip=True)

    for tag in soup(NOISE_TAGS):
        tag.decompose()

    container = soup.find("article") or soup.find("main") or soup.body or soup
    paragraphs = [
        re.sub(r"\s+", " ", p.get_text(" ", strip=True))
        for p in container.find_all("p")
    ]
    paragraphs = [p for p in paragraphs if len(p) >= 25]

    if paragraphs:
        text = " ".join(paragraphs)
    else:
        text = re.sub(r"\s+", " ", container.get_text(" ", strip=True))

    title = re.sub(r"\s+", " ", title).strip()[:300]
    text = text.strip()[:MAX_TEXT_CHARS]
    return title, text


def fetch_url_text(url: str, timeout: float | None = None) -> tuple[str, str]:
    """Fetch a web page and return (title, main_text)."""
    clean_url = validate_http_url(url)
    t = REQUEST_TIMEOUT if timeout is None else timeout
    r = requests.get(clean_url, headers=HEADERS, timeout=t, allow_redirects=True)
    r.raise_for_status()
    ctype = (r.headers.get("Content-Type") or "").lower()
    if ctype and not any(t in ctype for t in ("text/", "html", "xml", "xhtml")):
        raise ValueError(f"URL did not return a readable web page ({ctype.split(';')[0]})")

    html = r.text[:MAX_HTML_BYTES]
    title, text = extract_from_html(html)
    if len(text) < 20 and len(title) < 15:
        raise ValueError("Could not extract enough readable text from this page")
    return title, text
