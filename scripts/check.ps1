$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
$fail = 0
uv run python scripts/check_progress.py; if ($LASTEXITCODE) { $fail = 1 }
uv run python scripts/check_data_model_docs.py; if ($LASTEXITCODE) { $fail = 1 }
uvx --with mkdocs-material mkdocs build --strict -q; if ($LASTEXITCODE) { $fail = 1 }
if (Test-Path scripts/export_openapi.py) { uv run --directory backend python ../scripts/export_openapi.py --check; if ($LASTEXITCODE) { $fail = 1 } }
if (Test-Path scripts/export_config_docs.py) { uv run --directory backend python ../scripts/export_config_docs.py --check; if ($LASTEXITCODE) { $fail = 1 } }
if ($fail) { Write-Host "CHECKS FAILED"; exit 1 } else { Write-Host "ALL CHECKS PASSED" }
