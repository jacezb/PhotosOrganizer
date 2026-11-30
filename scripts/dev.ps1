$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
# Starts the API (port 8765) and the Vite dev server (port 5173). Open http://localhost:5173
Start-Process pwsh -ArgumentList "-NoExit", "-Command", "uv run --directory backend photos-organizer"
Set-Location frontend
npm run dev
