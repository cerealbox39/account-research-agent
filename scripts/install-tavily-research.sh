#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
upstream=".company-research-agent"
revision="23fe92d48ea05750e6fd7cffdb78799cea5278d8"
if [ ! -d "$upstream/.git" ]; then
  git clone --no-checkout https://github.com/guy-hartstein/company-research-agent.git "$upstream"
  git -C "$upstream" checkout --detach "$revision"
fi
if [ "$(git -C "$upstream" rev-parse HEAD)" != "$revision" ]; then
  printf 'Expected Company Research Agent revision %s in %s.\n' "$revision" "$upstream" >&2
  exit 1
fi
python3 -m venv "$upstream/.venv"
"$upstream/.venv/bin/python" -m pip install -r "$upstream/requirements.txt"
printf 'Tavily research backend installed. Add Tavily and OpenAI keys under API keys in Account Cracker.\n'
