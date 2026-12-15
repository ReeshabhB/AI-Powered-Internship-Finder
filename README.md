# AI Powered Internship Finder - BETA

7-agent internship hunter. Scrapes listings, scores fit, tailors resume bullets, drafts cover letters, tracks everything in SQLite. All LLM calls go through OpenRouter so you can swap models per role.

## The swarm

| # | Agent          | Role                                               | Model (default)                  |
|---|----------------|----------------------------------------------------|----------------------------------|
| 1 | **Scout**      | Pulls SimplifyJobs listings.json + direct ATS      | none (HTTP only)                 |
| 2 | **Enricher**   | Fetches JD body from Greenhouse/Lever/Ashby        | none (HTTP only)                 |
| 3 | **Dedupe**     | URL canonicalization + (co,title,loc) hash         | none                             |
| 4 | **Triage**     | Cheap first-pass filter against profile            | `deepseek/deepseek-chat`         |
| 5 | **Scorer**     | Deep fit score 1-10 + reasoning                    | `anthropic/claude-sonnet-4.5`    |
| 6 | **ResumeTailor** | Rewrites your bullets to match top matches       | `anthropic/claude-sonnet-4.5`    |
| 7 | **CoverWriter**  | Drafts a short cover letter per top match        | `anthropic/claude-sonnet-4.5`    |
| + | **Tracker**    | Writes SQLite + markdown digest                    | none                             |

Orchestrator (`src/orchestrator.py`) pipelines them with asyncio.

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env            # fill OPENROUTER_API_KEY
# edit config/profile.yaml with your real info
python run.py --limit 50
```

Output:
- `data/jobs.db`         — every listing seen, scored, tracked
- `data/digest.md`       — ranked shortlist with reasoning
- `data/resumes/<id>.md` — tailored resume bullets per top match
- `data/covers/<id>.md`  — cover letter per top match

## Flags

```
python run.py --limit 100          # cap listings
python run.py --min-score 7        # only tailor resume/cover for score >= N
python run.py --sources simplify,greenhouse
python run.py --dry-run            # scout + triage, skip LLM-heavy stages
```

## Costs

Default stack is **OmniRoute** pointed at free-tier providers (Gemini, DeepSeek, Mistral, Groq, NVIDIA NIM). Running ~200 listings/day → **$0**, bounded only by free-provider rate limits.

If you'd rather use paid models (OpenRouter, direct OpenAI/Anthropic, etc.):
- set `LLM_BASE_URL` + `LLM_API_KEY` in `.env` to that endpoint
- override per-role slugs via `MODEL_TRIAGE`, `MODEL_SCORER`, `MODEL_RESUME`, `MODEL_COVER` env vars
- rough spend on `anthropic/claude-sonnet-4.5` for scoring/writing: $0.01–$0.03 per scored listing. 200 listings ≈ $2–$5.

Common hybrid: free models for the bulk (triage/score) + paid model for resume/cover on your top handful of matches.

## Honest notes

- Does **not** auto-submit applications. Submission is the part that gets accounts banned and resumes tossed. This pulls, ranks, and drafts — you click apply.
- LinkedIn is skipped. Use Bright Data if you need it.
- Handshake is skipped. School-locked, scrape your own cookie if you must.
