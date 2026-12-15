"""Orchestrator — stages the 7-agent pipeline."""
import asyncio
import yaml
from pathlib import Path
from dotenv import load_dotenv

from src.router import Router
from src.storage import Store
from src.agents import scout, enricher, dedupe, triage, scorer, resume_tailor, cover_writer, tracker


async def run(
    profile_path: Path,
    data_dir: Path,
    *,
    sources: set[str],
    limit: int,
    min_score: float,
    dry_run: bool,
) -> None:
    load_dotenv()
    profile = yaml.safe_load(profile_path.read_text(encoding="utf-8"))

    store = Store(data_dir / "jobs.db")

    # ---- 1. Scout ---------------------------------------------------------
    print("[1/7] scouting …")
    listings = await scout.scout(profile.get("companies", []), sources)
    print(f"      pulled {len(listings)} raw listings")

    # ---- 2. Dedupe + dealbreaker ----------------------------------------
    print("[2/7] dedupe + dealbreakers …")
    listings = dedupe.apply(listings, profile["targets"].get("dealbreakers", []))
    print(f"      {len(listings)} after dedupe")

    # upsert into store
    new = sum(1 for j in listings if store.upsert_job(j))
    print(f"      {new} new, {len(listings) - new} seen before")

    # cap to --limit NEW work for this run
    todo_triage = store.jobs_needing_triage(limit=limit)
    if not todo_triage:
        print("      nothing new to triage, done")
        return

    # ---- 3. Enrich (JD bodies) ------------------------------------------
    print(f"[3/7] enriching {len(todo_triage)} JDs …")
    bodies = await enricher.enrich(todo_triage)
    for jid, body in bodies.items():
        store.set_jd(jid, body)
    # attach for in-memory pipeline
    for j in todo_triage:
        j["jd_body"] = bodies.get(j["id"], "")

    if dry_run:
        print("[dry-run] stopping before LLM stages")
        return

    # Router is only needed past this point.
    router = Router.from_env()

    # ---- 4. Triage -------------------------------------------------------
    print(f"[4/7] triage ({len(todo_triage)}) …")
    triage_res = await triage.triage_batch(router, profile, todo_triage)
    kept = []
    for j, (jid, passed, reason) in zip(todo_triage, triage_res):
        store.set_triage(jid, passed, reason)
        if passed:
            kept.append(j)
    print(f"      {len(kept)} passed triage")

    # ---- 4a. Per-company cap --------------------------------------------
    # Prevents one company (looking at you, TikTok) from flooding the scorer.
    PER_CO_CAP = 3
    by_co: dict[str, list[dict]] = {}
    for j in kept:
        by_co.setdefault(j["company"].lower(), []).append(j)
    capped, dropped_cap = [], 0
    for co, lst in by_co.items():
        capped.extend(lst[:PER_CO_CAP])
        dropped_cap += max(0, len(lst) - PER_CO_CAP)
    if dropped_cap:
        print(f"      capped at {PER_CO_CAP}/company, dropped {dropped_cap} duplicates")
    kept = capped

    # ---- 5. Score --------------------------------------------------------
    if not kept:
        return
    print(f"[5/7] scoring ({len(kept)}) …")
    score_res = await scorer.score_batch(router, profile, kept)
    for j, (jid, s, r) in zip(kept, score_res):
        store.set_score(jid, s, r)
        j["score"] = s
        j["score_reason"] = r
    # Print every scored job so you can see the distribution
    scored_sorted = sorted(kept, key=lambda x: x.get("score") or 0, reverse=True)
    for j in scored_sorted:
        s = j.get("score") or 0
        r = (j.get("score_reason") or "")[:80]
        marker = "★" if s >= min_score else " "
        print(f"      {marker} {s:4.1f}  {j['company'][:22]:22} | {j['title'][:48]:48} | {r}")
    top = [j for j in kept if j["score"] >= min_score]
    top.sort(key=lambda x: x["score"], reverse=True)
    print(f"      {len(top)} at score >= {min_score}")

    # ---- 6. Resume tailor -----------------------------------------------
    if top:
        print(f"[6/7] tailoring resumes ({len(top)}) …")
        paths = await resume_tailor.tailor_batch(router, profile, top, data_dir / "resumes")
        for jid, p in paths:
            store.set_resume(jid, p)
        for j, (_, p) in zip(top, paths):
            j["resume_path"] = p

    # ---- 7. Cover letters ------------------------------------------------
    if top:
        print(f"[7/7] writing covers ({len(top)}) …")
        paths = await cover_writer.write_batch(router, profile, top, data_dir / "covers")
        for jid, p in paths:
            store.set_cover(jid, p)
        for j, (_, p) in zip(top, paths):
            j["cover_path"] = p

    # ---- digest ----------------------------------------------------------
    tracker.write_digest(store.all_scored(), data_dir / "digest.md", min_score=min_score)
    print(f"\ndigest -> {data_dir / 'digest.md'}")
