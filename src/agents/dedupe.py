"""Dedupe — URL canonicalization + dealbreaker filter. No LLM."""
from urllib.parse import urlparse, urlunparse, parse_qs, urlencode


def _canonical(url: str) -> str:
    try:
        p = urlparse(url)
        q = {k: v for k, v in parse_qs(p.query).items() if not k.startswith(("utm_", "gh_"))}
        return urlunparse((p.scheme, p.netloc.lower(), p.path.rstrip("/"), "", urlencode(q, doseq=True), ""))
    except Exception:
        return url


def apply(jobs: list[dict], dealbreakers: list[str]) -> list[dict]:
    db = [d.lower() for d in (dealbreakers or [])]
    seen_urls: set[str] = set()
    out: list[dict] = []
    for j in jobs:
        u = _canonical(j.get("url", ""))
        if u in seen_urls:
            continue
        seen_urls.add(u)
        title_lc = j["title"].lower()
        if any(d in title_lc for d in db):
            continue
        j["url"] = u
        out.append(j)
    return out
