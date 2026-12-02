# Security

## Reporting a vulnerability

Report privately through [GitHub's private vulnerability reporting](https://github.com/Lucid-Computing/telemetry-verification/security/advisories/new). Do not open a public issue.

We aim to acknowledge a report within five working days and agree a disclosure date with you, normally within 90 days.

## What counts

- A way to make the verification node report a window as passing when, on the telemetry it received, a rule in [`node/rules/rules.md`](node/rules/rules.md) is broken.
- Code execution on the node, or reading files on it beyond what the site serves.
- The box scripts (`collector.py`, `setup.py`, `slurm_reporter.py`) doing anything on a GPU box beyond what their docstrings describe.
- Secrets or personal data exposed by the node, the site or CI.

## Scope

In scope: `main` and the latest release.

Out of scope, because the README's Limits already state them:

- Spoofed telemetry. Telemetry is unsigned in this prototype, so a box operator can send any numbers.
- Workloads shaped to evade the thresholds. The rules have not been red-teamed; we still welcome these as ordinary issues, since they make the rules better.
- The public demo's open write endpoints. The demo has no login by design, so anyone can post telemetry or declarations for any box name; state is in memory.
- Third-party dependencies, which go to their own projects.

This is research software. It has not been audited.
