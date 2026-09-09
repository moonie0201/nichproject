#!/bin/bash
# 매시간 자동 healthcheck — 이슈 발견 시 logging
set -e
LOG="/tmp/healthcheck.log"
TS=$(date '+%Y-%m-%d %H:%M:%S')

# 1. bridge alive
BRIDGE=$(curl -s -m 5 https://callback.investiqs.net/health 2>/dev/null | grep -c "ok")

# 2. n8n container alive
N8N=$(docker ps -q --filter "name=n8n-n8n-1" 2>/dev/null | wc -l)

# 4. tunnel alive
TUNNEL=$(systemctl is-active cloudflared-investiqs 2>/dev/null)

# 5. disk
DISK=$(df / | tail -1 | awk '{print $5}' | tr -d '%')

echo "[$TS] bridge=$BRIDGE n8n=$N8N tunnel=$TUNNEL disk=$DISK%" >> "$LOG"
