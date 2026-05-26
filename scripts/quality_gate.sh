#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

python3 -m py_compile api/main.py scripts/smoke_preview_api.py scripts/smoke_ui_contract.py
python3 scripts/smoke_preview_api.py
python3 scripts/smoke_ui_contract.py
python3 scripts/audit_player_identity.py

cd frontend
npm run lint
npm run build
