#!/bin/sh
# Builds alertmanager.yml from the ALERT_* settings in .env, then starts Alertmanager.
# Telegram, email, both or neither (alerts then show only in Prometheus and Grafana).
set -eu

q() { printf '"%s"' "$(printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g')"; }

CONFIG=/tmp/alertmanager.yml
TG_TOKEN="${ALERT_TELEGRAM_BOT_TOKEN:-}"
TG_CHAT="${ALERT_TELEGRAM_CHAT_ID:-}"
MAIL_TO="${ALERT_EMAIL_TO:-}"

{
  echo "route:"
  echo "  receiver: notify"
  echo "  group_by: [alertname, job, app, device]"
  echo "  group_wait: 30s"
  echo "  group_interval: 5m"
  echo "  repeat_interval: ${ALERT_REPEAT_INTERVAL:-4h}"
  echo "receivers:"
  echo "  - name: notify"
  if [ -n "$TG_TOKEN" ] && [ -n "$TG_CHAT" ]; then
    case "$TG_CHAT" in
      ''|*[!0-9-]*) echo "ALERT_TELEGRAM_CHAT_ID must be a number, e.g. 123456789 or -1001234567890" >&2; exit 1 ;;
    esac
    echo "    telegram_configs:"
    echo "      - bot_token: $(q "$TG_TOKEN")"
    echo "        chat_id: $TG_CHAT"
    echo "        send_resolved: true"
  fi
  if [ -n "$MAIL_TO" ]; then
    echo "    email_configs:"
    echo "      - to: $(q "$MAIL_TO")"
    echo "        from: $(q "${ALERT_EMAIL_FROM:-$MAIL_TO}")"
    echo "        smarthost: $(q "${ALERT_SMTP_HOST:?set ALERT_SMTP_HOST, e.g. smtp.gmail.com:587}")"
    echo "        auth_username: $(q "${ALERT_SMTP_USER:-${ALERT_EMAIL_FROM:-$MAIL_TO}}")"
    echo "        auth_password: $(q "${ALERT_SMTP_PASSWORD:-}")"
    echo "        require_tls: true"
    echo "        send_resolved: true"
  fi
} > "$CONFIG"

channels=""
[ -n "$TG_TOKEN" ] && [ -n "$TG_CHAT" ] && channels="telegram"
[ -n "$MAIL_TO" ] && channels="${channels:+$channels + }email"
echo "alertmanager: sending alerts to ${channels:-nowhere yet (set ALERT_TELEGRAM_* or ALERT_EMAIL_* in .env)}"

exec /bin/alertmanager --config.file="$CONFIG" --storage.path=/alertmanager \
  --web.external-url="${ALERTMANAGER_URL:-http://localhost:9093}"
