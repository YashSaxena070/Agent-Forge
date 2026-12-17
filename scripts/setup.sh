#!/usr/bin/env bash
# AgentForge first-time setup (Linux/macOS/Git Bash): creates .env with random secrets.
set -euo pipefail
cd "$(dirname "$0")/.."

rand() { head -c "$1" /dev/urandom | base64 | tr -d '\n'; }
token() { rand "$1" | tr '+/' 'AB' | tr -d '='; }

[ -f .env ] && cp .env ".env.backup-$(date +%Y%m%d-%H%M%S)" && echo "Existing .env backed up"

echo "Which LLM should the agents use?"
echo "  1) Google Gemini (free key: https://aistudio.google.com/apikey)"
echo "  2) Groq (free key: https://console.groq.com/keys)"
echo "  3) Ollama (local, no key)"
read -rp "Choose 1, 2 or 3 [1]: " choice
provider=gemini; base_url=""; key=""
case "${choice:-1}" in
  2) provider=groq; read -rp "Groq API key: " key ;;
  3) provider=ollama; base_url="http://host.docker.internal:11434/v1"; echo "Run: ollama pull qwen2.5-coder:7b" ;;
  *) read -rp "Gemini API key: " key ;;
esac

declare -A v=(
  [POSTGRES_PASSWORD]="$(token 24)"
  [ENCRYPTION_KEY]="$(rand 32)"
  [INTERNAL_API_TOKEN]="$(token 36)"
  [GRAFANA_ADMIN_PASSWORD]="$(token 16)"
  [LLM_PROVIDER]="$provider"
  [LLM_API_KEY]="$key"
  [LLM_BASE_URL]="$base_url"
)
: > .env
while IFS= read -r line; do
  name="${line%%=*}"
  if [[ "$line" =~ ^[A-Z_]+= ]] && [[ -n "${v[$name]+x}" ]]; then
    echo "$name=${v[$name]}" >> .env
  else
    echo "$line" >> .env
  fi
done < .env.example
chmod 600 .env
echo ".env created. Next: docker compose up -d --build && open http://localhost:3000"
