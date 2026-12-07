FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.9.18 /uv /usr/local/bin/uv
WORKDIR /app
# Use the image's Python; compile bytecode once at build time.
ENV UV_PYTHON_DOWNLOADS=never UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-default-groups   # the node's dependencies only (no eval/dev groups)
COPY box ./box
COPY node ./node
# Compress the Replay data once, here, instead of on every request (SiteStatic in node/app.py serves the .gz copies).
RUN find node/static/replay-data -name "*.json" -size +10k -exec gzip -9 -k {} +
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
EXPOSE 8080
CMD ["uvicorn", "node.app:app", "--host", "0.0.0.0", "--port", "8080", "--proxy-headers"]
