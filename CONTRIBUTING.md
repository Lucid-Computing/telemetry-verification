# Contributing

This is a research prototype, worked on in the open. The most useful contributions make it more correct, easier to reproduce, or harder to fool: a rule that misfires on a real workload, a recording that breaks a threshold, a way to evade a rule.

## Set up

```sh
git clone https://github.com/Lucid-Computing/telemetry-verification.git
cd telemetry-verification
uv sync
make check
```

You need [uv](https://docs.astral.sh/uv/). No GPU is needed for the node, the tests or the Replay demo. Streaming from a real GPU box is described on the node's Bring Your Own GPUs page (`/byog`).

## Before you open a pull request

- `make check` passes. It runs the same steps as CI: ruff, pytest, and the box scripts compiled on Python 3.11.
- New behaviour has a test; a bug fix has a test that failed before it.
- A change to a rule changes the code, `node/rules/rules.md` and `spec()` in `tests/test_rules_spec.py` together. [AGENTS.md](AGENTS.md) § Changing a rule lists the steps.
- Scripts in `box/` stay standard library only and run on Python 3.11.
- Numbers you add carry their unit, conditions and source.
- Large changes start as an issue, so we can agree on the approach first.

[AGENTS.md](AGENTS.md) has the layout and the conventions, for people and coding agents alike.

## Reporting a vulnerability

Not in a public issue. See [SECURITY.md](SECURITY.md).

## Code of conduct

This project follows the [Contributor Covenant](CODE_OF_CONDUCT.md).
