#!/usr/bin/env bash
# 계산기 데이터 갱신 — 환율은 매일 자동, 티커는 오래되면 알림.
#
# 환율은 ECB 공표 참조환율(공공 데이터)이라 자동 갱신에 문제가 없다.
# 배당률은 발행사 표기를 긁어오지 않는다 — 페이지가 전부 JS 렌더링이고
# Schwab 은 봇을 403 으로 막는다. 대신 분배금 이력과 종가로 12개월 실적
# 분배율을 직접 계산한다. 상품마다 정의가 다른 "배당수익률" 을 그대로 쓰면
# 비교가 성립하지 않는다(QYLD: SEC 수익률 0.02% vs 분배율 12.25%).
# 운용보수는 연 단위로만 바뀌므로 자동화하지 않고 update-tickers 로 손본다.
#
# cron 예시 (매일 07:10 KST):
#   10 7 * * * /home/mh/ocstorage/workspace/nichproject/scripts/refresh_tools_data.sh
set -uo pipefail

ROOT="/home/mh/ocstorage/workspace/nichproject"
PY="$ROOT/venv/bin/python3"
LOG="/tmp/tools_data_refresh.log"
MAX_AGE_DAYS=45

cd "$ROOT" || exit 1
exec >>"$LOG" 2>&1
echo "=== $(date '+%F %T') refresh_tools_data ==="

notify() {
  # Discord webhook 이 있으면 알린다. 없으면 로그만 남긴다.
  local msg="$1"
  echo "ALERT: $msg"
  local hook
  hook=$(grep -m1 '^DISCORD_WEBHOOK_URL=' "$ROOT/.env" 2>/dev/null | cut -d= -f2-)
  [ -z "$hook" ] && return 0
  curl -s -m 15 -X POST -H 'Content-Type: application/json' \
    -d "$(printf '{"content": %s}' "$(printf '%s' "$msg" | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read()))')")" \
    "$hook" >/dev/null || true
}

# 1) 환율 — 실패해도 기존 값을 유지하므로 사이트가 깨지지 않는다.
if ! "$PY" -m auto_publisher.tools_data refresh-fx; then
  notify "InvestIQs: 환율 갱신 실패. 기존 값을 유지 중입니다. 로그: $LOG"
fi

# 2) 배당률 — 12개월 실적 분배율을 직접 계산해 갱신한다. 주 1회면 충분하다
#    (분배금은 월·분기 단위로 들어온다). 요일을 고정해 매일 두드리지 않는다.
if [ "$(date +%u)" = "1" ] || [ "${FORCE_YIELDS:-0}" = "1" ]; then
  "$PY" -m auto_publisher.tools_data refresh-yields
fi

# 3) 신선도 — 자동 갱신이 계속 실패하면 사람이 알아야 한다.
if ! "$PY" -m auto_publisher.tools_data check; then
  notify "InvestIQs: 계산기 데이터가 ${MAX_AGE_DAYS}일 넘게 갱신되지 않았습니다. 자동 갱신이 실패하고 있을 수 있습니다. 로그: $LOG"
fi

# 4) 데이터가 바뀌었으면 사이트에 반영한다. 변경이 없으면 배포하지 않는다.
if ! git -C "$ROOT" diff --quiet -- web/data/tools/; then
  echo "데이터 변경 감지 — 빌드·배포"
  cd "$ROOT/web" || exit 1
  # 심사 모드면 축소 overlay 로, 아니면 기본 설정으로 빌드한다.
  CONFIG_ARGS=()
  [ -f "$ROOT/.adsense_review" ] && CONFIG_ARGS=(--config hugo.toml,hugo.adsense.toml)
  rm -rf public
  if hugo "${CONFIG_ARGS[@]}" --gc --minify; then
    set -a; . "$ROOT/.env"; set +a
    npx wrangler pages deploy public --project-name invest-korea --branch main \
      && echo "배포 완료" \
      || notify "InvestIQs: 환율은 갱신됐으나 배포에 실패했습니다. 로그: $LOG"
  else
    notify "InvestIQs: 환율 갱신 후 Hugo 빌드 실패. 로그: $LOG"
  fi
else
  echo "데이터 변경 없음 — 배포 생략"
fi

echo "=== 종료 $(date '+%F %T') ==="
