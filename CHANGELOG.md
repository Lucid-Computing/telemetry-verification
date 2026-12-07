# Changelog

## Unreleased

- Recordings from H100, B200 and B300 nodes added to the dataset, the Replay demo and the rule margins: 34 workloads in all.
- The demo site is public: no password, and the box scripts no longer take one.
- Every write to the node needs a key (`node/access.py`). A box's jobs can only be declared by the Slurm cluster it joined, and each cluster is judged by itself. Boxes need collector v0.7 and reporter v0.4.
- Dependencies managed with uv (`pyproject.toml`, `uv.lock`); `make check` runs lint, tests and the Python 3.11 compile check of the box scripts.
- CI on every pull request and on `main`: `make check` on Python 3.12 and 3.13, and a Docker build that checks `/healthz`. Actions pinned to commit SHAs; Dependabot.
- Tests: node smoke tests, and the rules checked against an independent reimplementation of `rules.md` (moved to `tests/test_rules_spec.py`).
- AGENTS.md, CONTRIBUTING.md, SECURITY.md, CODE_OF_CONDUCT.md, CITATION.cff.

## v0.1 (2026-11-29)

The prototype as written up: a verification node that checks live GPU telemetry against what the scheduler declared, using three fixed-threshold rules. Rule margins from the public dataset at commit `9ddc3d22`: 4 pretraining runs and 7 serving points on 8×H200. See the [release](https://github.com/Lucid-Computing/telemetry-verification/releases/tag/v0.1).
