#!/bin/bash
# n8n 워크플로우 백업 — JSON으로 export, 일자별 디렉토리 저장
set -e
BACKUP_DIR="/home/mh/ocstorage/workspace/nichproject/n8n/backups/$(date +%Y%m%d)"
mkdir -p "$BACKUP_DIR"

# 워크플로우 일괄 export
docker exec n8n-n8n-1 n8n export:workflow --all --separate --output=/tmp/wf_export 2>&1 | tail -5
docker cp n8n-n8n-1:/tmp/wf_export/. "$BACKUP_DIR/"
docker exec n8n-n8n-1 rm -rf /tmp/wf_export

# DB 스냅샷
docker cp n8n-n8n-1:/home/node/.n8n/database.sqlite "$BACKUP_DIR/database.sqlite"

# Active 수는 기록만 한다 — 자동 재활성화는 없앴다.
# 2026-09: 워크플로우가 호스트 cron 과 이중 발행돼 예비용으로 내렸는데, 이 블록이 백업 때마다 되살렸다.
ACTIVE_COUNT=$(docker exec n8n-n8n-1 n8n list:workflow --active=true --onlyId 2>/dev/null | grep -c . || echo "0")
TOTAL_COUNT=$(docker exec n8n-n8n-1 n8n list:workflow --onlyId 2>/dev/null | grep -c . || echo "0")

echo "[$(date '+%Y-%m-%d %H:%M:%S')] Backup: $TOTAL_COUNT total, $ACTIVE_COUNT active" >> "$BACKUP_DIR/backup.log"

# 30일 이상 된 백업 자동 삭제
find /home/mh/ocstorage/workspace/nichproject/n8n/backups -type d -mtime +30 -exec rm -rf {} + 2>/dev/null

echo "Backup saved to $BACKUP_DIR (active: $ACTIVE_COUNT/$TOTAL_COUNT)"
