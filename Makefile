# `make check` runs every check CI runs, in the same order. CI calls it too.
.PHONY: check lint test box run

check: lint test box

lint:
	uv run ruff check .

test:
	uv run pytest

# The box scripts run on rented GPU boxes with whatever python3 is there: standard library only, Python 3.11+.
box:
	uv run --no-project --python 3.11 python -m py_compile box/collector.py box/setup.py box/slurm_reporter.py

run:
	uv run uvicorn node.app:app --port 8000 --reload
