# investiqs.net Auto Publisher

## 운영 상태 (2026-09-10 리팩토링 이후)

자동 생산 라인(글 생성·시황·영상 자동 업로드·n8n·bridge)은 **운영에서 제외**했다.
8개월 수익 $0, 검색 클릭 2회, 구독 9명 — 생산을 늘려도 수익이 생기지 않는다는
판정. 코드는 태그 `pre-revenue-refactor-2026-09-09` 에 그대로 있다.

살아있는 것: Cloudflare Pages(정적 사이트), 계산기, `/ko/services/` 유료 서비스
2종(리밸런싱 위젯 판매 `plans/b1-rebalance-widget-outreach.md`, 원고→영상 납품
`docs/b2-video-runbook.md`), cron 2개(`refresh_tools_data.sh` 07:10(ECB 환율만; 배당률·수익률 데이터는 2026-09-10 제거), `rotate_logs.sh` 02:00).
꺼진 것: bridge 프로세스·systemd 유닛, n8n 컨테이너(`docker stop`; DB 행은 남아 있음),
cloudflared 터널(TikTok OAuth 전용이었음), `daily_shorts.sh`·`backup_workflows.sh`·
`healthcheck.sh` cron. 아래 "자동 트리거 시각"·"트러블슈팅" 절은 기록용이다.

## 주요 컴포넌트

### 자동 발행 파이프라인
- `auto_publisher/main.py` — 메인 진입점 (run, make-video, translate 등)
- `auto_publisher/content_generator.py` — LLM 콘텐츠 생성 (agy 우선, Claude/Ollama 폴백)
- `auto_publisher/video_composer.py` — ffmpeg 영상 합성 (NVENC GPU)
- `auto_publisher/video_uploader.py` — YouTube + TikTok + Instagram Reels 업로드
- `auto_publisher/topic_manager.py` — 토픽 큐 (auto_refill로 큐 고갈 시 자동 생성)

### n8n + Bridge API
- `n8n/bridge_api.py` — HTTP API (port 8765)
- n8n 워크플로우는 예비용. 실제 트리거는 호스트 cron (scripts/daily_shorts.sh, scripts/refresh_tools_data.sh)

### Cloudflare 인프라
- Tunnel: `callback.investiqs.net` → localhost:8765 (TikTok OAuth)
- Pages: investiqs.net (Hugo 빌드)
- Functions: web/static/functions/tiktok-callback.js

## 환경변수 (`.env`)
- `OPENROUTER_API_KEY` — OpenRouter (영상 LLM 폴백 + market post)
- `LLM_PRIMARY_BACKEND=agy` — 콘텐츠 LLM 우선 (gemini CLI 는 2026-09-01 제외)
- `AGY_MODEL=gemini-3.7-flash-medium` — agy 모델 고정. 선택지는 `agy models`,
  접미사 `low/medium/high` 는 추론 강도. 지정하지 않으면 agy 기본값이 쓰이는데
  무엇인지 기록에 남지 않는다.
  실측(2026-09-03, 3토픽×2모델): 재시도율·총 호출이 low 와 같아 `low` 가 싸지
  않았고, 품질은 medium 이 검산되는 숫자를 냈다. `low` 는 근거 없는 수치와
  시장 데이터 할루시네이션을 냈다.
- `TIKTOK_CLIENT_KEY/SECRET/ENABLED=true` — TikTok 자동화
- `META_ACCESS_TOKEN/IG_USER_ID` — Instagram Reels (Meta 24h 대기)
- `FFMPEG_VIDEO_CODEC=h264_nvenc` — GPU 인코딩
- `SKIP_LONG_VIDEO=true` — 쇼츠만 (시간 절반)

### URL Hook Bots
- `NICHPROJECT_BRIDGE_URL=http://172.17.0.1:8765` — bridge API 주소
- `NICHPROJECT_CALLBACK_PORT=8900` — Discord hermes 콜백
- `TELEGRAM_BOT_TOKEN` — Telegram 봇 토큰 (선택)
- `TELEGRAM_CALLBACK_PORT=8901` — Telegram webhook 포트
- `TELEGRAM_URL_HOOK_ENABLED=0` — Telegram 활성화 (0=비활성, 1=활성)
- `SLACK_BOT_TOKEN=xoxb-...` — Slack 봇 토큰 (선택)
- `SLACK_APP_TOKEN=xapp-...` — Slack 앱 토큰 (선택)
- `SLACK_CALLBACK_PORT=8902` — Slack webhook 포트
- `SLACK_URL_HOOK_ENABLED=0` — Slack 활성화 (0=비활성, 1=활성)

### Paperclip Audit
- `PAPERCLIP_AUDIT_ENABLED=1` — Paperclip 감시 활성화
- `PAPERCLIP_COMPANY_ID=ccd0c00a-d565-4fc4-910f-9d823665313b` — 회사 ID
- `PAPERCLIP_DAILY_COST_LIMIT_USD=5.0` — 일일 비용 한도 (초과 시 alert)
- `DISCORD_WEBHOOK_URL=<webhook>` — 비용 alert 수신 Discord webhook
- 자세한 항목은 `.env.example` 참조

## 자주 쓰는 명령
```bash
# 수동 발행
venv/bin/python3 -m auto_publisher.main run --lang ko

# 영상 생성
venv/bin/python3 -m auto_publisher.main make-video --slug XXX --lang ko

# 시스템 상태
curl -s https://callback.investiqs.net/health/full

# bridge 재시작
pkill -f bridge_api.py
nohup venv/bin/python3 n8n/bridge_api.py > /tmp/bridge.log 2>&1 &

# 다중 봇 상태 확인
scripts/start_bots.sh status

# Paperclip 월간 비용 요약
venv/bin/python3 -m auto_publisher.paperclip_audit summary

# Paperclip 일일 비용 alert 확인
venv/bin/python3 -m auto_publisher.paperclip_audit alert
```

## 자동 트리거 시각 (KST)
- 06:00~07:50 daily_publisher
- 07:30~08:15 us_market_wrap (en/ja/vi/id)
- 08:30 shorts_auto
- 22:30~23:30 us_market_intraday
- 토 09:00~10:15 us_market_weekly
- 일 21:00 benchmark_youtube_tracker

## 🛠️ 트러블슈팅

### 자동 발행이 안 될 때
1. **bridge_api 살아있나**: `curl https://callback.investiqs.net/health`
2. **n8n 컨테이너 살아있나**: `docker ps | grep n8n`
3. **OpenRouter 크레딧**: https://openrouter.ai/settings/credits — Gemini Flash로 자동 폴백되지만 확인 권장

### 영상 합성이 느릴 때
1. **GPU 사용 확인**: `nvidia-smi --query-gpu=utilization.gpu --format=csv,noheader`
2. **agy 모델 확인**: `grep AGY_MODEL .env` (gemini-3.7-flash-medium 권장 — 실측상 low 와 호출 수가 같고 품질이 낫다)
3. **SKIP_LONG_VIDEO 활성화**: `.env`에 `SKIP_LONG_VIDEO=true` (쇼츠만 만듦)
4. **stuck 프로세스 정리**: `pkill -f "auto_publisher.main make-video"`

### TikTok 업로드 실패 시
1. **token 갱신**: 자동 (24h refresh) — `/health/full`에서 expires_in_sec 확인
2. **403 unaudited**: SELF_ONLY로 자동 재시도 (코드에 폴백 있음)
3. **재인증 필요 시**: 브라우저에서 https://www.tiktok.com/v2/auth/authorize/?client_key=... 방문 (URL은 tiktok_auth_setup() 출력 참조)

### Cloudflare Pages 배포 실패 시
- wrangler CLI 직접 호출: `cd web && npx wrangler pages deploy public --project-name invest-korea`
- 환경변수: `CLOUDFLARE_API_TOKEN` 만료 안 됐는지 확인

## 📁 파일 위치
- 환경변수: `.env`
- 비밀: `.tiktok_secrets/token.json`, `.youtube_secrets/token.json`
- 로그: `/tmp/bridge.log`, `auto_publisher/auto_publisher.log`
- 영상 캐시: `.omc/video_cache/`
- 스크립트 캐시: `.omc/script_cache/`
- 발행 이력: `auto_publisher/data/published_history.json`
- 토픽 큐: `auto_publisher/data/topics_ko.json`
- n8n 백업: `n8n/backups/YYYYMMDD/`

## 🔐 보안 체크리스트
- [x] `.env`는 .gitignore에 등록
- [x] `.tiktok_secrets/`, `.youtube_secrets/`는 .gitignore에 등록
- [x] GitHub repo는 private
- [ ] OPENROUTER_API_KEY는 만료 시 교체
- [ ] CLOUDFLARE_API_TOKEN은 6개월마다 교체 권장

## URL → 콘텐츠 자동화

### 동작 흐름
Discord (Hermes), Telegram, Slack URL hook이 YouTube/Instagram/TikTok/뉴스 기사 링크를 감지하면:
1. 사용자가 봇에 URL 전송 (Discord, Telegram, Slack)
2. 봇이 bridge `/url-to-content` API 호출
3. `url_fetcher.py`가 메타데이터 추출 (제목, 설명, 이미지 등)
4. 콘텐츠 생성기가 자동 마켓 포스트/분석글 생성
5. Paperclip issue 자동 생성 + token/cost 기록

### 지원 도메인
- YouTube: `youtube.com`, `youtu.be`
- Instagram: `instagram.com`, `instagr.am`
- TikTok: `tiktok.com`, `vm.tiktok.com`
- 뉴스: CNBC, Reuters, Yahoo Finance, 기타 금융 매체

### Bridge API 사용
```bash
# URL → 콘텐츠 변환
curl -X POST http://localhost:8765/url-to-content \
  -H "Content-Type: application/json" \
  -d '{
    "url": "https://www.youtube.com/watch?v=...",
    "lang": "ko",
    "source": "discord"
  }'

# 상태 확인 (비동기 작업용)
curl http://localhost:8765/url-to-content-status?job_id=<job_id>
```

### 봇 활성화 절차
1. `.env`에서 원하는 봇 토큰 설정:
   - Telegram: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_URL_HOOK_ENABLED=1`
   - Slack: `SLACK_BOT_TOKEN`, `SLACK_APP_TOKEN`, `SLACK_URL_HOOK_ENABLED=1`
   - Discord: 이미 Hermes로 실행 중
2. `scripts/start_bots.sh start` 실행 (tmux 세션 자동 시작)
3. 각 플랫폼에서 봇에 URL 전송

## Paperclip Audit + 비용 추적

### 개요
모든 `url-to-content`, `market-wrap`, `weekly`, `intraday` 작업이 Paperclip에 자동 이슈 생성하고:
- token 수, 비용 (USD) 기록
- 모델별 cost_events 누적
- 일일/월간 집계 및 alert 발송

### 비용 추적의 전제 (2026-09-02)
agy 는 구독 정액제라 호출당 과금이 없다. 그래서 `cost_usd` 는 0 으로 기록되고
그게 정상이다. 정액제에서 실제로 감시해야 할 것은 USD 가 아니라 **토큰 사용량**
(구독 한도)이다. `token_estimator.UNMETERED_MODELS` 가 정액제 모델을 명시하며,
"정액제라서 0" 과 "가격을 몰라서 0" 을 구분한다. 후자를 방치했다가 비용 알림이
통째로 죽어 있었다 — 백엔드 이름 "agy" 가 모델명 자리에 기록돼 가격표를 못 찾았다.

메터링되는 백엔드(claude 등)로 바꾸면 그때부터 아래 alert 가 의미를 갖는다.

### 일일 비용 alert
```bash
# 현재 일일 비용 확인 + 한도 초과 시 Discord alert
venv/bin/python3 -m auto_publisher.paperclip_audit alert
```
- 임계값: `PAPERCLIP_DAILY_COST_LIMIT_USD` (기본 5.0 USD)
- 초과 시: Discord webhook으로 alert 발송

### 월간 요약
```bash
# 전월 비용, 모델별 분포, 이슈 건수
venv/bin/python3 -m auto_publisher.paperclip_audit summary
```
- 출력: 모델별 token 수, 총 비용, top 5 고비용 이슈

### Paperclip 이슈 구조
```
Title: [url-to-content] YouTube: "제목" (KO, Gemini Flash, 0.005 USD)
Tags: url-to-content, source:discord, model:gemini-2.5-flash
Custom Fields:
  - tokens_used: 1234
  - cost_usd: 0.005
  - model: gemini-2.5-flash
  - content_type: youtube
  - source_platform: discord
```

## 봇 Launcher

### 다중 봇 시작/중지
```bash
# 모든 봇 시작 (tmux 세션)
scripts/start_bots.sh start

# 상태 확인
scripts/start_bots.sh status

# 모든 봇 중지
scripts/start_bots.sh stop

# 재시작
scripts/start_bots.sh restart
```

### tmux 세션
- `nich-tg`: Telegram 봇 (포트 8901)
- `nich-slack`: Slack 봇 (포트 8902)
- Discord Hermes: 별도 프로세스 (포트 8900, 이미 실행 중)

### 로그 확인
```bash
# Telegram 봇 로그
tmux capture-pane -t nich-tg -p

# Slack 봇 로그
tmux capture-pane -t nich-slack -p
```

## 파일 위치 (추가)
- URL fetcher: `auto_publisher/url_fetcher.py`
- Telegram hook: `auto_publisher/telegram_url_hook.py`
- Slack hook: `auto_publisher/slack_url_hook.py`
- Paperclip audit: `auto_publisher/paperclip_audit.py`
- Token estimator: `auto_publisher/token_estimator.py`
- Bot launcher: `scripts/start_bots.sh`
- Bridge API routes: `n8n/bridge_api.py` (`/url-to-content`, `/paperclip/poll-and-publish` 등)
