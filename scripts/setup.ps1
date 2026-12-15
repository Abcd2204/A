$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
uv sync --frozen
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm.cmd --prefix frontend ci
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm.cmd --prefix frontend run build
if ($LASTEXITCODE) { exit $LASTEXITCODE }
uv run --frozen python -m pytest -q
exit $LASTEXITCODE
