"""환경변수 우선순위 검증.

config.py 가 이렇게 로드했다.

    load_dotenv(ENV_PATH)                      # 워크스페이스
    load_dotenv(LOCAL_ENV_PATH, override=True) # 프로젝트 — 여기가 문제

override=True 는 파일 값이 **실제 환경변수까지** 덮어쓴다. 통상은 환경변수가
파일보다 우선인데 반대다. 그래서 이런 게 조용히 무시된다.

    AGY_MODEL=gemini-3.7-flash-medium venv/bin/python3 -m auto_publisher.main ...

실제로 2026-09-03 모델 벤치마크에서 medium 을 지정했는데 low 로 돌아
비교가 무효가 됐다. cron 이나 일회성 실행에서 설정을 바꿀 방법이 없다.

기대 우선순위: 실제 환경변수 > 프로젝트 .env > 워크스페이스 .env
"""
import pytest

from auto_publisher import config


@pytest.fixture
def env_files(tmp_path):
    ws = tmp_path / "workspace.env"
    local = tmp_path / "local.env"
    ws.write_text("SHARED_KEY=워크스페이스\nWS_ONLY=ws값\n", encoding="utf-8")
    local.write_text("SHARED_KEY=프로젝트\nLOCAL_ONLY=local값\n", encoding="utf-8")
    return ws, local


def test_real_env_var_wins_over_files(env_files, monkeypatch):
    """셸/cron 이 준 값을 파일이 덮으면 안 된다 — 설정을 바꿀 방법이 사라진다."""
    ws, local = env_files
    monkeypatch.setenv("SHARED_KEY", "환경변수")
    config.load_env_files(ws, local)
    import os
    assert os.environ["SHARED_KEY"] == "환경변수"


def test_project_env_beats_workspace_env(env_files, monkeypatch):
    """환경변수가 없으면 프로젝트 .env 가 워크스페이스보다 우선이다."""
    ws, local = env_files
    monkeypatch.delenv("SHARED_KEY", raising=False)
    config.load_env_files(ws, local)
    import os
    assert os.environ["SHARED_KEY"] == "프로젝트"


def test_both_files_contribute_their_own_keys(env_files, monkeypatch):
    """한쪽에만 있는 키는 양쪽 다 들어와야 한다."""
    ws, local = env_files
    for k in ("WS_ONLY", "LOCAL_ONLY"):
        monkeypatch.delenv(k, raising=False)
    config.load_env_files(ws, local)
    import os
    assert os.environ["WS_ONLY"] == "ws값"
    assert os.environ["LOCAL_ONLY"] == "local값"


def test_missing_file_does_not_raise(tmp_path, monkeypatch):
    """파일이 없어도 죽지 않는다 — 배포 환경마다 구성이 다르다."""
    monkeypatch.delenv("SHARED_KEY", raising=False)
    config.load_env_files(tmp_path / "없음1.env", tmp_path / "없음2.env")
