"""롱폼이 실패해도 쇼츠는 살아야 한다.

SKIP_LONG_VIDEO=true 로 오래 꺼둔 동안 롱폼 경로의 `return None` 두 개가
드러나지 않았다. 롱폼을 다시 켜면 대본이 비거나 ffmpeg 합성이 실패할 때
쇼츠까지 같이 죽는다. 지금 수익을 내는 쪽은 쇼츠다 — 롱폼 실패가 쇼츠를
끌고 내려가면 안 된다. (2026-09-05)
"""
import pytest

from auto_publisher.main import _build_longform


class _Ctx:
    """_build_longform 이 필요로 하는 최소 입력."""

    def __init__(self, tmp_path):
        self.slug = "s"
        self.lang = "ko"
        self.blog_md = tmp_path / "a.md"
        self.blog_md.write_text("# t\n본문", encoding="utf-8")
        self.blog_url = "https://investiqs.net/ko/study/a/"
        self.cache_dir = tmp_path
        self.data_pack = {"title": "제목"}
        self.charts = []
        self.results = {}


def test_returns_none_when_script_generation_raises(tmp_path, monkeypatch):
    import auto_publisher.video_script as vs
    monkeypatch.setattr(vs, "generate_long_video_script",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("LLM 죽음")))
    c = _Ctx(tmp_path)
    assert _build_longform(c.slug, c.blog_md, c.lang, c.blog_url, c.data_pack,
                           c.cache_dir, c.charts, upload=False, privacy="private",
                           results=c.results) is None


def test_returns_none_when_script_empty(tmp_path, monkeypatch):
    import auto_publisher.video_script as vs
    monkeypatch.setattr(vs, "generate_long_video_script",
                        lambda *a, **k: {"title": "t", "chapters": []})
    c = _Ctx(tmp_path)
    assert _build_longform(c.slug, c.blog_md, c.lang, c.blog_url, c.data_pack,
                           c.cache_dir, c.charts, upload=False, privacy="private",
                           results=c.results) is None


def test_returns_none_when_compose_fails(tmp_path, monkeypatch):
    import auto_publisher.video_composer as vc
    import auto_publisher.video_script as vs
    import auto_publisher.video_tts as vt
    monkeypatch.setattr(vs, "generate_long_video_script",
                        lambda *a, **k: {"title": "t", "chapters": [{"text": "본문입니다."}],
                                         "tags": [], "description": ""})
    monkeypatch.setattr(vt, "synthesize_tts_with_srt", lambda *a, **k: {"duration_sec": 700})
    monkeypatch.setattr(vc, "compose_video", lambda **k: False)
    monkeypatch.setenv("USE_SONNET_SLIDES", "false")
    c = _Ctx(tmp_path)
    assert _build_longform(c.slug, c.blog_md, c.lang, c.blog_url, c.data_pack,
                           c.cache_dir, c.charts, upload=False, privacy="private",
                           results=c.results) is None


def test_failure_is_recorded_not_silent(tmp_path, monkeypatch):
    """조용히 실패하면 롱폼이 몇 주째 안 올라가도 아무도 모른다."""
    import auto_publisher.video_script as vs
    monkeypatch.setattr(vs, "generate_long_video_script",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("LLM 죽음")))
    c = _Ctx(tmp_path)
    _build_longform(c.slug, c.blog_md, c.lang, c.blog_url, c.data_pack,
                    c.cache_dir, c.charts, upload=False, privacy="private", results=c.results)
    assert c.results.get("long_error"), c.results
