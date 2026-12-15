"""Tracker — writes a human-readable digest of the scored shortlist."""
from pathlib import Path
from datetime import datetime


def write_digest(scored: list[dict], out_path: Path, min_score: float = 0.0) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"# Internship digest — {datetime.now():%Y-%m-%d %H:%M}", ""]
    buckets = {"10": [], "9": [], "8": [], "7": [], "6-and-below": []}
    for j in scored:
        s = j.get("score") or 0
        if s < min_score:
            continue
        key = str(int(s)) if s >= 7 else "6-and-below"
        if key not in buckets:
            key = "6-and-below"
        buckets[key].append(j)
    for label in ("10", "9", "8", "7", "6-and-below"):
        rows = buckets[label]
        if not rows:
            continue
        lines.append(f"## Score {label} — {len(rows)}")
        for j in rows:
            s = j.get("score")
            r = (j.get("score_reason") or "").strip()
            lines.append(f"- **{j['company']}** — {j['title']}  \n"
                         f"  score **{s}** · {r}  \n"
                         f"  <{j['url']}>  \n"
                         f"  resume: `{j.get('resume_path') or '—'}`  cover: `{j.get('cover_path') or '—'}`")
        lines.append("")
    out_path.write_text("\n".join(lines), encoding="utf-8")
