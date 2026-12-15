"""Scorer — deep fit score 0-10 with reasoning. Strong model."""
import json
import asyncio
from src.router import Router

SYSTEM = """You rate internship-candidate fit on a 0-10 scale.
10 = perfect match, immediate apply. 7-9 = strong, worth tailoring. 4-6 = stretch worth applying. <=3 = skip.

Weigh in this order:
  1. Role alignment (does the work match what the candidate wants to do?)
  2. Skill overlap on the STATED tech stack (match their languages/frameworks to the JD's required tech)
  3. Level — intern/co-op vs full-time or senior
  4. Location (remote > listed cities > elsewhere)
  5. Timing — target season vs grad date (be generous: close enough is fine)

CRITICAL calibration rules:
  - Do NOT penalize for degree type (A.A.S., community college, transfer student). Many companies hire non-traditional candidates. Judge on skills and projects, not credential prestige.
  - Do NOT penalize for GPA unless the JD explicitly states a GPA cutoff.
  - "Preferred" qualifications are preferred, not required. Missing one does not drop the score below 6 on its own.
  - If the candidate's actual skill stack matches the JD's core requirements and the role is intern-level, floor the score at 6, even if the company is prestigious or usually hires from top schools.
  - A "stretch" (score 5-6) is still worth applying to. Reserve <=3 for genuine mismatches (wrong role, wrong level, PhD-required, hard skill gap like CUDA/quant/mobile).
  - If the candidate lists military service (Guard/Reserve/active) and the company is in defense, aerospace, government, or federal contracting, add +1 to the score. Those employers actively recruit military-affiliated candidates.
  - Timing: if the posting's start season falls inside the candidate's listed window, that's a match — do not penalize. Only penalize when the posting's season is clearly outside the candidate's availability.

Reply ONLY as compact JSON: {"score": <number>, "reason": "<<=40 words naming the deciding factors>"}"""


def _profile_full(profile: dict) -> str:
    skills = profile["skills"]
    wa = profile["work_authorization"]
    mil = wa.get("military_service", "")
    clr = wa.get("clearance") or "none"
    return (
        f"Name: {profile['personal']['name']}\n"
        f"Education: {profile['education'][0]['degree']} at {profile['education'][0]['school']}, "
        f"grad {profile['education'][0]['grad_month']} {profile['education'][0]['grad_year']}, "
        f"GPA {profile['education'][0].get('gpa','')}\n"
        f"Languages: {', '.join(skills['languages'])}\n"
        f"Frameworks: {', '.join(skills['frameworks'])}\n"
        f"Infra: {', '.join(skills['infra'])}\n"
        f"Targets (roles): {', '.join(profile['targets']['roles'])}\n"
        f"Targets (season): {profile['targets'].get('season','')}\n"
        f"Locations ok: {', '.join(profile['targets']['locations'])}\n"
        f"US citizen/PR: {wa.get('us_citizen_or_pr', False)}; Sponsorship needed: {wa['requires_sponsorship']}; Clearance: {clr}\n"
        + (f"Military: {mil}\n" if mil else "")
        + "Experience summary: " + " | ".join(
            f"{e['org']} ({e['role']}, {e['dates']})" for e in profile['experience']
        )
    )


async def _one(router: Router, profile_blob: str, job: dict) -> tuple[float, str]:
    user = (
        f"CANDIDATE:\n{profile_blob}\n\n"
        f"POSTING:\nCompany: {job['company']}\nTitle: {job['title']}\n"
        f"Locations: {job.get('locations')}\n"
        f"JD:\n{(job.get('jd_body') or '')[:4000]}"
    )
    try:
        txt = await router.chat("scorer", SYSTEM, user, json_mode=True, max_tokens=200)
        data = json.loads(txt)
        return float(data.get("score", 0)), str(data.get("reason", ""))[:400]
    except Exception as e:
        return 0.0, f"scorer error: {e}"[:400]


async def score_batch(router: Router, profile: dict, jobs: list[dict]) -> list[tuple[str, float, str]]:
    blob = _profile_full(profile)
    results = await asyncio.gather(*(_one(router, blob, j) for j in jobs))
    return [(j["id"], s, r) for j, (s, r) in zip(jobs, results)]
