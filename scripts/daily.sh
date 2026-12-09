#!/usr/bin/env bash
# HyprAtlas daily collection. Run from cron or by hand.
# 1) collect raw sources into data/raw/<date>/ and write data/staging.json
# 2) rebuild the site from the currently reviewed data (safe no-op for unreviewed items)
# The AI editor step happens after this script: see EDITOR.md.
set -euo pipefail
cd "$(dirname "$0")/.."

# Use the proxy the user already configured in ~/.zshrc (~/.zshrc is the source
# of truth; we do not guess a port). Skipped when a proxy is already exported.
if [ -z "${HTTP_PROXY:-}" ] && [ -f "$HOME/.zshrc" ]; then
  eval "$(sed -n '/^PROXY_HTTP=/,/^PROXY_SOCKS=/p' "$HOME/.zshrc")"
  if [ -n "${PROXY_HTTP:-}" ]; then
    export HTTP_PROXY="$PROXY_HTTP" HTTPS_PROXY="$PROXY_HTTP" ALL_PROXY="${PROXY_SOCKS:-}"
  fi
fi

python3 scripts/collect.py "$@"
python3 scripts/build.py
echo "staging: data/staging.json — review it, then follow EDITOR.md"
