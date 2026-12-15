"""Scout agent — pulls listings from SimplifyJobs + seeded direct ATS boards."""
import hashlib
import httpx
from typing import Iterable

# Primary feeds. The 404-safe `_fetch_json` catches dead URLs so we can keep
# all plausible repos here and let the unused ones fail quietly.
SIMPLIFY_FEEDS = [
    # Summer 2027 cycle (active for Summer-27 recruiting, open Dec 2026)
    "https://raw.githubusercontent.com/SimplifyJobs/Summer2027-Internships/dev/.github/scripts/listings.json",
    "https://raw.githubusercontent.com/vanshb03/Summer2027-Internships/dev/.github/scripts/listings.json",
    # Summer 2026 cycle (still open — some roles get posted late)
    "https://raw.githubusercontent.com/SimplifyJobs/Summer2026-Internships/dev/.github/scripts/listings.json",
    "https://raw.githubusercontent.com/vanshb03/Summer2026-Internships/dev/.github/scripts/listings.json",
    # Off-season tracker — Fall 2026, Spring 2027, Winter cycles
    "https://raw.githubusercontent.com/SimplifyJobs/New-Grad-Positions/dev/.github/scripts/listings.json",
    "https://raw.githubusercontent.com/SimplifyJobs/Off-Season-Internships/dev/.github/scripts/listings.json",
]


def _hash(company: str, title: str, locs: list[str]) -> str:
    key = f"{company.lower().strip()}|{title.lower().strip()}|{','.join(sorted(l.lower() for l in locs))}"
    return hashlib.sha1(key.encode()).hexdigest()[:16]


async def _fetch_json(client: httpx.AsyncClient, url: str) -> list:
    r = await client.get(url, timeout=30, follow_redirects=True)
    r.raise_for_status()
    return r.json()


async def pull_simplify(client: httpx.AsyncClient) -> list[dict]:
    """Primary source. Walks every known feed; dead URLs are logged and skipped."""
    out = []
    feed_counts = {}
    for url in SIMPLIFY_FEEDS:
        try:
            data = await _fetch_json(client, url)
        except Exception as e:
            print(f"[scout] feed skipped ({e.__class__.__name__}): {url.split('/')[4]}")
            continue
        feed_counts[url.split('/')[4]] = len(data)
        for row in data:
            if not row.get("active", True) or not row.get("is_visible", True):
                continue
            company = row.get("company_name") or row.get("company") or ""
            title   = row.get("title") or ""
            locs    = row.get("locations") or []
            url_    = row.get("url") or ""
            if not (company and title and url_):
                continue
            out.append({
                "id":         _hash(company, title, locs),
                "company":    company,
                "title":      title,
                "locations":  locs,
                "url":        url_,
                "source":     "simplify",
                "posted_at":  row.get("date_posted"),
            })
    if feed_counts:
        parts = ", ".join(f"{k.split('-')[0]}:{v}" for k, v in feed_counts.items())
        print(f"[scout] feeds pulled — {parts}")
    return out


async def pull_greenhouse(client: httpx.AsyncClient, slug: str) -> list[dict]:
    url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=false"
    try:
        r = await client.get(url, timeout=30)
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        print(f"[scout] greenhouse {slug} failed: {e}")
        return []
    out = []
    for j in data.get("jobs", []):
        title = j.get("title", "")
        if "intern" not in title.lower():
            continue
        locs = [j.get("location", {}).get("name", "")]
        out.append({
            "id":        _hash(slug, title, locs),
            "company":   slug,
            "title":     title,
            "locations": locs,
            "url":       j.get("absolute_url", ""),
            "source":    "greenhouse",
            "posted_at": None,
        })
    return out


async def pull_lever(client: httpx.AsyncClient, slug: str) -> list[dict]:
    url = f"https://api.lever.co/v0/postings/{slug}?mode=json"
    try:
        r = await client.get(url, timeout=30)
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        print(f"[scout] lever {slug} failed: {e}")
        return []
    out = []
    for j in data:
        title = j.get("text", "")
        if "intern" not in title.lower():
            continue
        cat = j.get("categories", {}) or {}
        locs = [cat.get("location", "")]
        out.append({
            "id":        _hash(slug, title, locs),
            "company":   slug,
            "title":     title,
            "locations": locs,
            "url":       j.get("hostedUrl", ""),
            "source":    "lever",
            "posted_at": (j.get("createdAt") or 0) // 1000 or None,
        })
    return out


async def pull_ashby(client: httpx.AsyncClient, slug: str) -> list[dict]:
    url = f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=false"
    try:
        r = await client.get(url, timeout=30)
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        print(f"[scout] ashby {slug} failed: {e}")
        return []
    out = []
    for j in data.get("jobs", []):
        title = j.get("title", "")
        if "intern" not in title.lower():
            continue
        locs = [j.get("location", "") or j.get("locationName", "")]
        out.append({
            "id":        _hash(slug, title, locs),
            "company":   slug,
            "title":     title,
            "locations": locs,
            "url":       j.get("jobUrl", ""),
            "source":    "ashby",
            "posted_at": None,
        })
    return out


async def pull_smartrecruiters(client: httpx.AsyncClient, slug: str) -> list[dict]:
    url = f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=100"
    try:
        r = await client.get(url, timeout=30)
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        print(f"[scout] smartrecruiters {slug} failed: {e}")
        return []
    out = []
    for j in data.get("content", []):
        title = j.get("name", "")
        if "intern" not in title.lower():
            continue
        loc = j.get("location", {}) or {}
        locs = [f"{loc.get('city','')}, {loc.get('country','')}".strip(", ")]
        out.append({
            "id":        _hash(slug, title, locs),
            "company":   slug,
            "title":     title,
            "locations": locs,
            "url":       j.get("ref", "") or j.get("applyUrl", ""),
            "source":    "smartrecruiters",
            "posted_at": None,
        })
    return out


_ATS = {
    "greenhouse":      pull_greenhouse,
    "lever":           pull_lever,
    "ashby":           pull_ashby,
    "smartrecruiters": pull_smartrecruiters,
}


async def scout(companies: Iterable[dict], sources: set[str]) -> list[dict]:
    """Main entry. Returns deduped list of job dicts."""
    seen, out = set(), []
    async with httpx.AsyncClient(http2=True, headers={"User-Agent": "ai_intern_find/0.1"}) as client:
        batches: list[list[dict]] = []
        if "simplify" in sources:
            batches.append(await pull_simplify(client))
        for co in companies:
            ats, slug = co.get("ats"), co.get("slug")
            if ats in sources and ats in _ATS:
                batches.append(await _ATS[ats](client, slug))
        for b in batches:
            for j in b:
                if j["id"] in seen:
                    continue
                seen.add(j["id"])
                out.append(j)
    return out
