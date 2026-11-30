$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

Write-Host "Building frontend..."
npm run build --prefix frontend

Write-Host "Running backend checks..."
uv run --no-sync --directory backend ruff check .
uv run --no-sync --directory backend mypy photos_organizer

Write-Host "Build complete. Start the app with:"
Write-Host "  uv run --directory backend photos-organizer"
Write-Host "Then open http://127.0.0.1:8765"
