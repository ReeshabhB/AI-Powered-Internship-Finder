"""Enricher — fetches JD body text for scoring, best-effort."""
import httpx
import re
import asyncio

TAG_RE = re.compile(r"<[^>]+>")
WS_RE  = re.compile(r"\s+")


def _strip(html: str) -> str:
    txt = TAG_RE.sub(" ", html or "")
    return WS_RE.sub(" ", txt).strip()


async def _one(client: httpx.AsyncClient, job: dict) -> tuple[str, str]:
    src = job["source"]
    try:
        if src == "greenhouse":
            co = job["company"]
            # list endpoint with content=true gives body in bulk, but we're one-off here
            r = await client.get(
                f"https://boards-api.greenhouse.io/v1/boards/{co}/jobs?content=true",
                timeout=20,
            )
            r.raise_for_status()
            for j in r.json().get("jobs", []):
                if j.get("absolute_url") == job["url"]:
                    return job["id"], _strip(j.get("content", ""))[:6000]
        elif src == "lever":
            r = await client.get(job["url"] + "?mode=json", timeout=20)
            if r.status_code == 200:
                data = r.json()
                parts = [data.get("descriptionPlain", "")]
                for s in data.get("lists", []):
                    parts.append(s.get("text", ""))
                    parts.append(_strip(s.get("content", "")))
                return job["id"], _strip(" ".join(parts))[:6000]
        # fallback: just fetch the URL and strip
        r = await client.get(job["url"], timeout=20, follow_redirects=True)
        if r.status_code == 200:
            return job["id"], _strip(r.text)[:6000]
    except Exception as e:
        print(f"[enricher] {job['company']} {job['title'][:40]} failed: {e}")
    return job["id"], ""


async def enrich(jobs: list[dict]) -> dict[str, str]:
    """Returns {job_id: jd_body}."""
    out: dict[str, str] = {}
    async with httpx.AsyncClient(http2=True, headers={"User-Agent": "ai_intern_find/0.1"}) as client:
        sem = asyncio.Semaphore(10)

        async def wrap(j):
            async with sem:
                jid, body = await _one(client, j)
                if body:
                    out[jid] = body

        await asyncio.gather(*(wrap(j) for j in jobs))
    return out
