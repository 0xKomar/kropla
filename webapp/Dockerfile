FROM node:24-bookworm-slim AS frontend
WORKDIR /ui
COPY webapp/frontend/ ./
RUN npm install -g pnpm@12.8.1 && pnpm install --frozen-lockfile && pnpm build

FROM python:3.12-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.11.13 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev
COPY webapp/backend/pyproject.toml webapp/backend/uv.lock webapp/backend/
RUN uv sync --project webapp/backend --locked --no-dev
COPY . .
COPY --from=frontend /ui/dist /app/webapp/frontend/dist
ENV PYTHONPATH=/app/webapp/backend PARCELS_PYTHON=/app/.venv/bin/python
CMD ["sh", "-c", "exec webapp/backend/.venv/bin/python -m uvicorn kowr_api.hosted:app --host 0.0.0.0 --port \"${PORT:-8000}\""]
