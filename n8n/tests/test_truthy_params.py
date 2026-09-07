"""JSON 불린 파라미터가 조용히 무시되던 것.

실측(2026-09-07): {"dry_run": true} 로 호출했는데 실제 영상 2편이 공개
업로드됐다. 라우트가

    dry_run = params.get("dry_run") in ("true", "1", "yes")

로 판정하는데 JSON 의 true 는 파이썬 True(불린)라 저 튜플에 없다. 그래서
False 가 되고 dry-run 이 실발행으로 둔갑했다. 조용한 강제 변환의 기본값이
"진짜로 발행" 쪽이라 사고가 됐다.

같은 패턴이 9곳에 있었다 — dry_run, force, deep 전부.
"""
import pytest

from n8n.bridge_api import _truthy


@pytest.mark.parametrize("v", [True, "true", "True", "1", 1, "yes", "YES", "on"])
def test_truthy_values(v):
    assert _truthy(v) is True


@pytest.mark.parametrize("v", [False, "false", "False", "0", 0, "no", "", None, "off"])
def test_falsy_values(v):
    assert _truthy(v) is False


def test_missing_key_is_false():
    assert _truthy({}.get("dry_run")) is False


def test_json_bool_is_the_regression_case():
    """이 한 줄이 오늘 영상 2편을 공개 발행했다."""
    params = {"dry_run": True}
    assert _truthy(params.get("dry_run")) is True
    assert (params.get("dry_run") in ("true", "1", "yes")) is False  # 옛 판정
