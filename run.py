"""Entry point."""
import argparse
import asyncio
from pathlib import Path
from src.orchestrator import run

ROOT = Path(__file__).parent
DEFAULT_SOURCES = "simplify,greenhouse,lever,ashby,smartrecruiters"


def main() -> None:
    ap = argparse.ArgumentParser(description="7-agent internship hunter")
    ap.add_argument("--profile", type=Path, default=ROOT / "config" / "profile.yaml")
    ap.add_argument("--data",    type=Path, default=ROOT / "data")
    ap.add_argument("--sources", type=str,  default=DEFAULT_SOURCES,
                    help="comma list: simplify,greenhouse,lever,ashby,smartrecruiters")
    ap.add_argument("--limit",     type=int,   default=200, help="max new listings to process this run")
    ap.add_argument("--min-score", type=float, default=7.0, help="write resume+cover only for score >= N")
    ap.add_argument("--dry-run",   action="store_true", help="scout + enrich only, no LLM calls")
    args = ap.parse_args()

    asyncio.run(run(
        profile_path=args.profile,
        data_dir=args.data,
        sources=set(s.strip() for s in args.sources.split(",") if s.strip()),
        limit=args.limit,
        min_score=args.min_score,
        dry_run=args.dry_run,
    ))


if __name__ == "__main__":
    main()
