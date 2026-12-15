"""Cover-letter writer. Short, specific, no fluff."""
import asyncio
from pathlib import Path
from src.router import Router

SYSTEM = """Draft a short cover letter (200-280 words) for an internship application.
Rules:
- Open with ONE concrete reason this company/role, drawn from the JD. No "I am writing to apply for..."
- One paragraph tying the candidate's experience to a specific requirement in the JD.
- One paragraph on what they'd push forward in the role.
- Close in one line. No mention of being honored, excited, or a team player.
- Tone matches the 'voice' field exactly. Markdown, no preamble."""


def _candidate_blob(profile: dict) -> str:
    p = profile["personal"]
    e = profile["experience"][0]
    return (
        f"Name: {p['name']}\n"
        f"Education: {profile['education'][0]['degree']}, {profile['education'][0]['school']}, "
        f"grad {profile['education'][0]['grad_month']} {profile['education'][0]['grad_year']}\n"
        f"Most recent: {e['role']} at {e['org']} ({e['dates']}) — "
        + "; ".join(e["bullets"])
        + f"\nVoice: {profile['voice']['tone']}\n"
        f"Signature: {profile['voice']['signature']}"
    )


async def _one(router: Router, blob: str, job: dict, out_dir: Path) -> str:
    user = (
        f"CANDIDATE:\n{blob}\n\n"
        f"JOB:\n{job['company']} — {job['title']}\n\n"
        f"JD:\n{(job.get('jd_body') or '')[:3000]}"
    )
    md = await router.chat("cover", SYSTEM, user, max_tokens=700, temperature=0.4)
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / f"{job['id']}.md"
    header = f"# Cover — {job['company']} — {job['title']}\n\n_Score: {job.get('score')}_  |  {job.get('url','')}\n\n"
    p.write_text(header + md, encoding="utf-8")
    return str(p)


async def write_batch(router: Router, profile: dict, jobs: list[dict], out_dir: Path) -> list[tuple[str, str]]:
    blob = _candidate_blob(profile)
    paths = await asyncio.gather(*(_one(router, blob, j, out_dir) for j in jobs))
    return [(j["id"], p) for j, p in zip(jobs, paths)]
