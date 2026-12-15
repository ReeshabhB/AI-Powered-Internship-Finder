"""Resume tailor — rewrites your bullets per JD. One file per job."""
import asyncio
from pathlib import Path
from src.router import Router

SYSTEM = """You tailor resume bullets to match a job description without lying.
Rules:
- Keep every bullet TRUE to the source material. Rewording ok; invention not ok.
- Lead with strong verbs, quantify where the source has numbers.
- Prefer the JD's own vocabulary (framework names, acronyms) when it genuinely matches the source.
- Max 2 lines per bullet. Return markdown only, no preamble."""


def _bullets_blob(profile: dict) -> str:
    out = []
    for e in profile["experience"]:
        out.append(f"### {e['org']} — {e['role']} ({e['dates']})")
        for b in e["bullets"]:
            out.append(f"- {b}")
    return "\n".join(out)


async def _one(router: Router, blob: str, job: dict, out_dir: Path) -> str:
    user = (
        f"JOB:\n{job['company']} — {job['title']}\n\n"
        f"JD excerpt:\n{(job.get('jd_body') or '')[:3000]}\n\n"
        f"SOURCE BULLETS (do not invent beyond these):\n{blob}\n\n"
        f"Rewrite each section's bullets, preserving section headers. Markdown only."
    )
    md = await router.chat("resume", SYSTEM, user, max_tokens=1200, temperature=0.3)
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / f"{job['id']}.md"
    header = f"# Resume for {job['company']} — {job['title']}\n\n_Score: {job.get('score')}_\n\n"
    p.write_text(header + md, encoding="utf-8")
    return str(p)


async def tailor_batch(router: Router, profile: dict, jobs: list[dict], out_dir: Path) -> list[tuple[str, str]]:
    blob = _bullets_blob(profile)
    paths = await asyncio.gather(*(_one(router, blob, j, out_dir) for j in jobs))
    return [(j["id"], p) for j, p in zip(jobs, paths)]
