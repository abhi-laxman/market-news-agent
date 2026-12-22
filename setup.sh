#!/usr/bin/env bash
# Scaffold the quant_ai_bot project structure.
# Usage: ./setup_quant_ai_bot.sh [project_dir]   (default: quant_ai_bot)
set -euo pipefail

ROOT="${1:-quant_ai_bot}"
PKG="$ROOT/src/market-news-agent"

echo "Creating project at: $ROOT"

# ---------- Directories ----------
mkdir -p \
  "$ROOT/.github/workflows" \
  "$ROOT/configs" \
  "$ROOT/data/raw" \
  "$ROOT/data/processed" \
  "$ROOT/data/cache" \
  "$ROOT/notebooks" \
  "$PKG/features" \
  "$PKG/execution" \
  "$ROOT/tests"

# ---------- Files ----------
touch \
  "$ROOT/.github/workflows/ci.yml" \
  "$PKG/__init__.py" \
  "$PKG/config.py" \
  "$PKG/schemas.py" \
  "$PKG/execution/alerts.py" \
  "$PKG/main.py" \
  "$ROOT/.pre-commit-config.yaml" \
  "$ROOT/pyproject.toml" \
  "$ROOT/.env.test" \

# Sub-package __init__.py files
for sub in features execution; do
  touch "$PKG/$sub/__init__.py"
done

# Keep empty data dirs in git while ignoring their contents
for d in raw processed cache; do
  touch "$ROOT/data/$d/.gitkeep"
done


# ---------- .gitignore ----------
cat > "$ROOT/.gitignore" <<'EOF'
# Environment
.env.test
.venv/
venv/

# Python
__pycache__/
*.py[cod]
*.egg-info/
.pytest_cache/
.mypy_cache/
.ruff_cache/
dist/
build/

# Notebooks
.ipynb_checkpoints/

# Local data (keep folder structure only)
data/raw/*
data/processed/*
data/cache/*
!data/raw/.gitkeep
!data/processed/.gitkeep
!data/cache/.gitkeep

# OS / IDE
.DS_Store
.idea/
.vscode/
EOF

echo "Done. Structure:"
if command -v tree >/dev/null 2>&1; then
  tree -a -I '.git' "$ROOT"
else
  find "$ROOT" | sort
fi