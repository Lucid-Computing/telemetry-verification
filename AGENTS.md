# AGENTS.md

Notes for AI coding agents (and people) working on this repo. The README covers what the project is; this file covers how to work on it.

## Setup and checks

```bash
uv sync                              # Python 3.13 (.python-version); node + eval + dev dependency groups
make run                             # the site at http://localhost:8000, with reload
make check                           # must pass: ruff, pytest, box/*.py compiled on Python 3.11
uv run pytest tests/test_app.py -k records   # one test
```

CI (`.github/workflows/ci.yml`) runs `make check` on Python 3.12 and 3.13, then builds the Docker image and checks `/healthz`. Run `make check` before you call a change done. Actions in CI are pinned to commit SHAs; Dependabot proposes updates weekly.

Dependencies go in `pyproject.toml` (the node's own in `dependencies`; analysis-only ones in the `eval` group; tooling in `dev`), then `uv lock`. Never add a dependency to `box/`.

## Where things are

| Path | What | Constraints |
|---|---|---|
| `node/app.py` | The verification node: one FastAPI app with ingest, the 10 s rule loop, JSON APIs and the pages | State is in memory; recordings go to `TWC_DATA_DIR` |
| `node/rules/` | One file per rule, plus `rules.md`, the spec in plain language | Keep `rules.md`, the code and `tests/test_rules_spec.py` in step (see below) |
| `node/pages/`, `node/static/` | The site: Overview, Replay, BYOG (`walkthrough.html`). Plain HTML + JS, no build step | `replay-data/` is generated; don't hand-edit it |
| `box/` | Scripts that run on rented GPU boxes; the node serves them at `/collector.py`, `/setup.py`, `/slurm_reporter.py` | **Standard library only, Python 3.11+.** They are downloaded with curl and run with the box's `python3` |
| `analysis/` | `make_replay_data.py` (recordings → `node/static/replay-data/`), `evaluate.py` (rule margins from the public Hugging Face dataset) | `evaluate.py` pins a dataset revision; change it on purpose only |
| `recording/` | The scripts that made the published recordings, kept exactly as they ran | Historical record: don't refactor or lint-fix them |
| `docs/signed-path/` | An earlier prototype of the signed data path | Parked; not in the image |
| `tests/` | pytest | |

## Changing a rule

The rules are the core of the project, and `rules.md` is written so someone could reimplement them from it alone. `tests/test_rules_spec.py` is such a reimplementation, compared with the real code on 600 random cases. When you change a threshold or a rule:

1. Change the code in `node/rules/`.
2. Change `rules.md` to match.
3. Change `spec()` in `tests/test_rules_spec.py` to match, written from `rules.md`, not from the code.
4. Regenerate the Replay data (`uv run python analysis/make_replay_data.py`, which needs the raw recordings) and the margins (`uv run python analysis/evaluate.py > analysis/results/margins.txt`), and update the numbers in the README's "Reproduce the margins".

## Things that look wrong but aren't

- **`node/static/theme/` is missing in a clone.** It holds a site theme built on a private design kit and is gitignored. Without it the pages fall back to the plain design; that is expected.
- **The site has no login, but every write needs a key** (`node/access.py`). A box registers its name once (`POST /api/boxes/register`) and sends its key with each write; a browser controls a box's recordings only after the collector's one-time pairing link; `/api/reset` needs `ADMIN_KEY` (a Fly secret). A box's declarations count only from the Slurm cluster it joined, which it proves with that cluster's key in its hello. Anyone can still register a box of their own and stream made-up numbers under its own name: that's the open-demo trade-off, not a bug. Live state is in memory; recordings and key hashes are in `TWC_DATA_DIR`.
- **Telemetry is unsigned.** That is a stated limit of the prototype (README, Limits), not a bug to fix in passing.
- **Dense one-line style** (`a = 1; b = 2`, one-line `if`) is the house style. Ruff's format check is off on purpose; don't reformat whole files.

## Style

- Comments say why, not what. Dates in comments (`2026-11-21`) mark when a decision was made; keep them.
- Page copy is short and plain. Don't add slogans or narrate what the reader can already see.
- Never commit `.env`, `keys/`, the theme folder, or anything in `notes/`, `mock-ups/`, `parked-pages/` (all gitignored).
