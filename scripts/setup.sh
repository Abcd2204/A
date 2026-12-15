#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")/.."
uv sync --frozen
npm --prefix frontend ci
npm --prefix frontend run build
uv run --frozen python -m pytest -q
