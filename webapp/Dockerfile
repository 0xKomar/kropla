FROM node:24-bookworm-slim AS frontend
WORKDIR /ui
COPY webapp/frontend/ ./
RUN npm install -g pnpm@12.8.1 && pnpm install --frozen-lockfile && pnpm build

FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends libexpat1 && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.11.13 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev
COPY webapp/backend/pyproject.toml webapp/backend/uv.lock webapp/backend/
RUN uv sync --project webapp/backend --locked --no-dev
COPY dzialki/ dzialki/
COPY prepare_imgw.py ./
RUN --mount=type=cache,target=/app/data/cache .venv/bin/python prepare_imgw.py --all-stations --report-lookback 0 --workers 8 --output /opt/imgw
ENV PARCELS_IMGW_PREPARED=/opt/imgw
COPY . .
RUN .venv/bin/python -c "import parcel_report"
COPY --from=frontend /ui/dist /app/webapp/frontend/dist
ENV PYTHONPATH=/app/webapp/backend PARCELS_PYTHON=/app/.venv/bin/python
CMD ["webapp/backend/.venv/bin/python", "webapp/serve.py"]
