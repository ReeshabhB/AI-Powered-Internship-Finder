"""Triage agent — cheap LLM pass. Keeps or kills before the expensive scorer."""
import json
import re
import asyncio
from src.router import Router

SYSTEM = """You triage internship postings for a specific candidate.
Return PASS unless there's a clear reason to drop. The scorer downstream is strict; your job is only to kill obvious mismatches.

DROP only when ANY of these is clearly true:
  - Role is not an internship (it's full-time, senior, staff, manager, PhD-only).
  - Location is onsite and not in the candidate's list, AND no remote option is mentioned.
  - A listed dealbreaker keyword appears in the title.
  - Role domain is completely unrelated (e.g. marketing, finance, HR intern for a software candidate).

Everything else → PASS, even if it's a stretch.

Reply ONLY as compact JSON, nothing else, no prose, no code fences:
{"pass": true, "reason": "short"}"""

_JSON_RE = re.compile(r"\{[^{}]*\}", re.DOTALL)


def _parse(txt: str) -> tuple[bool, str]:
    """Best-effort JSON extract. Models sometimes wrap in ```json fences."""
    if not txt:
        return False, "empty response"
    try:
        d = json.loads(txt.strip())
        return bool(d.get("pass")), str(d.get("reason", ""))[:200]
    except Exception:
        pass
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt.strip(), flags=re.MULTILINE)
    try:
        d = json.loads(cleaned)
        return bool(d.get("pass")), str(d.get("reason", ""))[:200]
    except Exception:
        pass
    m = _JSON_RE.search(txt)
    if m:
        try:
            d = json.loads(m.group(0))
            return bool(d.get("pass")), str(d.get("reason", ""))[:200]
        except Exception:
            pass
    low = txt.lower()
    if '"pass": true' in low or "'pass': true" in low:
        return True, "fallback-parsed"
    return False, f"unparseable: {txt[:100]}"


def _profile_brief(profile: dict) -> str:
    t = profile["targets"]
    return (
        f"Roles wanted: {', '.join(t['roles'])}\n"
        f"Locations ok (remote always ok): {', '.join(t['locations'])}\n"
        f"Season: {t.get('season','')}\n"
        f"Grad: {profile['education'][0]['grad_month']} {profile['education'][0]['grad_year']}\n"
        f"Skills: {', '.join(profile['skills']['languages'] + profile['skills']['frameworks'])}\n"
        f"Dealbreakers: {', '.join(t.get('dealbreakers', []))}\n"
        f"Sponsorship needed: {profile['work_authorization']['requires_sponsorship']}"
    )


async def _one(router: Router, profile_brief: str, job: dict) -> tuple[bool, str]:
    user = (
        f"CANDIDATE:\n{profile_brief}\n\n"
        f"POSTING:\nCompany: {job['company']}\nTitle: {job['title']}\n"
        f"Locations: {job.get('locations')}\n"
        f"JD excerpt: {(job.get('jd_body') or '')[:800]}"
    )
    try:
        txt = await router.chat("triage", SYSTEM, user, json_mode=True, max_tokens=120)
        return _parse(txt)
    except Exception as e:
        return False, f"triage error: {e}"[:200]


async def triage_batch(router: Router, profile: dict, jobs: list[dict]) -> list[tuple[str, bool, str]]:
    brief = _profile_brief(profile)
    results = await asyncio.gather(*(_one(router, brief, j) for j in jobs))
    out = [(j["id"], p, r) for j, (p, r) in zip(jobs, results)]

    passed = [(j, r) for j, (p, r) in zip(jobs, results) if p]
    dropped = [(j, r) for j, (p, r) in zip(jobs, results) if not p]
    print(f"      triage: {len(passed)} pass / {len(dropped)} drop")
    for j, r in dropped[:5]:
        print(f"        DROP  {j['company'][:20]:20} | {j['title'][:50]:50} | {r[:80]}")
    for j, r in passed[:3]:
        print(f"        PASS  {j['company'][:20]:20} | {j['title'][:50]:50} | {r[:80]}")
    return out
