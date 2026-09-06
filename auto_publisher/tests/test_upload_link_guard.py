"""블로그 글이 살아있지 않으면 영상을 올리지 않는다.

실측(2026-09-05): ISA 60일 글은 애드센스 심사용 overlay 의 제외 목록에
들어 있어 사이트에 없었다. 그런데 영상 파이프라인은 그 글로 롱폼을 만들어
공개 발행했고, 설명란은 404 페이지를 가리켰다. 아무도 링크가 살아있는지
확인하지 않았다.

이 검사 하나가 두 구멍을 함께 막는다 — "사이트에서 제외된 글"도 결국
404 이므로 같은 그물에 걸린다.

업로드만 막고 mp4 는 남긴다. 글이 나중에 배포되면 수동으로 올릴 수 있다.
"""
import pytest

from auto_publisher.main import blog_url_is_live


def test_live_url_passes(monkeypatch):
    monkeypatch.setattr("auto_publisher.main._http_status", lambda u, t: 200)
    assert blog_url_is_live("https://investiqs.net/ko/study/x/") is True


@pytest.mark.parametrize("code", [404, 403, 500, 301])
def test_dead_or_redirected_url_fails(monkeypatch, code):
    monkeypatch.setattr("auto_publisher.main._http_status", lambda u, t: code)
    assert blog_url_is_live("https://investiqs.net/ko/study/x/") is False


def test_network_failure_is_treated_as_not_live(monkeypatch):
    """네트워크가 죽었을 때 올리는 쪽으로 기울면 404 를 또 발행한다.

    올리지 않으면 다음 실행에서 다시 시도할 뿐이고, 잘못 올리면 공개된다.
    """
    def _boom(u, t):
        raise OSError("network down")
    monkeypatch.setattr("auto_publisher.main._http_status", _boom)
    assert blog_url_is_live("https://investiqs.net/ko/study/x/") is False


def test_empty_url_fails():
    assert blog_url_is_live("") is False


# ── 업로드 게이트 ────────────────────────────────────────────

def test_gate_blocks_upload_for_dead_article(monkeypatch):
    from auto_publisher.main import should_upload
    monkeypatch.setattr("auto_publisher.main.blog_url_is_live", lambda *a, **k: False)
    results = {}
    assert should_upload(True, "https://investiqs.net/ko/study/a/", results) is False
    assert "upload_skipped" in results, results


def test_gate_allows_upload_for_live_article(monkeypatch):
    from auto_publisher.main import should_upload
    monkeypatch.setattr("auto_publisher.main.blog_url_is_live", lambda *a, **k: True)
    results = {}
    assert should_upload(True, "https://investiqs.net/ko/study/a/", results) is True
    assert "upload_skipped" not in results, results


def test_gate_does_not_probe_when_upload_is_off(monkeypatch):
    """--no-upload 로 도는 로컬 빌드가 네트워크를 두드릴 이유가 없다."""
    from auto_publisher.main import should_upload
    def _boom(*a, **k):
        raise AssertionError("업로드 안 하는데 URL 을 확인했다")
    monkeypatch.setattr("auto_publisher.main.blog_url_is_live", _boom)
    assert should_upload(False, "https://investiqs.net/ko/study/a/", {}) is False


def test_gate_checks_once_per_run(monkeypatch):
    """롱폼·쇼츠 두 번 호출해도 네트워크는 한 번만 두드린다."""
    from auto_publisher.main import should_upload
    n = {"c": 0}
    monkeypatch.setattr("auto_publisher.main.blog_url_is_live",
                        lambda *a, **k: (n.__setitem__("c", n["c"] + 1), True)[1])
    results = {}
    assert should_upload(True, "https://x/", results) is True
    assert should_upload(True, "https://x/", results) is True
    assert n["c"] == 1, n


def test_korean_slug_url_is_encoded():
    """한글 slug 를 그대로 urlopen 에 넘기면 ascii 인코딩 오류가 난다.

    실측(2026-09-07): 첫 구현이 모든 한글 slug 글을 "죽었다"고 판정했다.
    사이트 글 대부분이 한글 slug 라 채널 업로드가 통째로 막힐 뻔했다.
    """
    from auto_publisher.main import _encode_url
    out = _encode_url("https://investiqs.net/ko/study/isa-만기-60일/")
    out.encode("ascii")  # 예외가 나면 실패
    assert out.startswith("https://investiqs.net/ko/study/isa-")
    assert "%EB%A7%8C%EA%B8%B0" in out, out


def test_encode_leaves_ascii_url_unchanged():
    from auto_publisher.main import _encode_url
    u = "https://investiqs.net/ko/study/foreign-tax-credit-2026/"
    assert _encode_url(u) == u
