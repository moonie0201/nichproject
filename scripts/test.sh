#!/usr/bin/env bash
# 전체 검사 한 줄. pytest(auto_publisher + n8n) 뒤에 계산기 node 테스트.
# 어느 하나라도 실패하면 non-zero. 인자는 pytest 로 그대로 넘어간다.
set -e
cd "$(dirname "$0")/.."
venv/bin/python3 -m pytest "$@"
for t in web/assets/js/tools/*.test.js; do node "$t"; done
