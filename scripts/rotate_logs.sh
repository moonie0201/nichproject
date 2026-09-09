#!/bin/bash
# Rotate logs larger than 50MB — gzip + archive, truncate original (preserves file handle)
set -e

ARCHIVE_DIR="/home/mh/ocstorage/workspace/nichproject/.omc/log_archive/$(date +%Y%m)"
mkdir -p "$ARCHIVE_DIR"

LOGS=(
  /tmp/bridge.log
  /tmp/n8n_backup.log
  /home/mh/ocstorage/workspace/nichproject/n8n/bridge.log
  /home/mh/ocstorage/workspace/nichproject/auto_publisher/auto_publisher.log
)

ROTATED=0

for log in "${LOGS[@]}"; do
  [ -f "$log" ] || continue
  SIZE=$(stat -c%s "$log" 2>/dev/null || echo 0)
  if [ "$SIZE" -gt 52428800 ]; then  # 50MB
    DEST="$ARCHIVE_DIR/$(basename "$log")-$(date +%Y%m%d-%H%M%S).gz"
    gzip -c "$log" > "$DEST"
    : > "$log"  # truncate — preserves open file handles held by running processes
    echo "Rotated: $log -> $DEST"
    ROTATED=$((ROTATED + 1))
  fi
done

# Remove archives older than 30 days
find /home/mh/ocstorage/workspace/nichproject/.omc/log_archive -type f -mtime +30 -delete 2>/dev/null

echo "Done. Files rotated: $ROTATED"

# video_cache: 슬러그 디렉토리는 남기고(쇼츠 중복 제거 키 — shorts_auto.list_videoed_slugs
# 가 디렉토리 이름으로 판정한다) 30일 넘은 렌더 산출물(mp4/mp3)만 지운다.
# 2026-09-09 실측 4.5GB, 146개 중 141개가 30일 초과. srt/ass/png 는 KB 단위라 둔다.
# DRY_RUN=1 이면 지울 파일만 출력한다.
VC=/home/mh/ocstorage/workspace/nichproject/.omc/video_cache
if [ -d "$VC" ]; then
  if [ "${DRY_RUN:-0}" = 1 ]; then
    find "$VC" -mindepth 2 -type f \( -name '*.mp4' -o -name '*.mp3' \) -mtime +30 -print
  else
    find "$VC" -mindepth 2 -type f \( -name '*.mp4' -o -name '*.mp3' \) -mtime +30 -delete
    echo "video_cache 프루닝 완료: $(du -sh "$VC" | cut -f1)"
  fi
fi
