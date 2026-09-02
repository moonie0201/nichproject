"""Tests for video_script quality improvements (Improvements 1 & 2)."""
import pytest
from auto_publisher import video_script


def test_strip_markup():
    """_strip_blog_markup should remove all markdown syntax."""
    raw = "## h2\n**bold**\n> quote\n[link](url)\n|table|col|"
    result = video_script._strip_blog_markup(raw)
    assert "#" not in result, f"heading marker found: {result!r}"
    assert "**" not in result, f"bold marker found: {result!r}"
    assert result.lstrip().startswith(">") is False, f"blockquote marker found: {result!r}"
    assert "[" not in result, f"link bracket found: {result!r}"
    assert "|" not in result, f"table pipe found: {result!r}"
    # the text content should survive
    assert "h2" in result
    assert "bold" in result
    assert "quote" in result
    assert "link" in result


def test_max_iter_default_3():
    """VIDEO_SCRIPT_MAX_ITER source-code default should be >= 3.
    We reload the module without the env override to check the true default."""
    import importlib
    import os
    import sys

    # Remove any env override so we see the coded default
    old_val = os.environ.pop("VIDEO_SCRIPT_MAX_ITER", None)
    mod_name = "auto_publisher.video_script"
    # 원본 모듈 객체를 잡아 둔다. 새로 import 하면 sys.modules 자리에 다른
    # 객체가 들어가는데, 그러면 이미 `from ... import fn` 으로 이름을 묶어 둔
    # 다른 테스트는 옛 모듈의 함수를 부르고 monkeypatch 는 새 모듈에 걸린다.
    # 패치가 빗나가 실제 LLM 네트워크 호출이 나가고, test_video_quality 가
    # 단독으로는 통과하는데 전체 실행에서만 실패했다. (2026-09-02)
    orig_mod = sys.modules.get(mod_name)
    try:
        # Force fresh module load without the env var
        if mod_name in sys.modules:
            del sys.modules[mod_name]
        import auto_publisher.video_script as fresh_vs
        assert fresh_vs._VIDEO_SCRIPT_MAX_ITER >= 3
    finally:
        # Restore original env state
        if old_val is not None:
            os.environ["VIDEO_SCRIPT_MAX_ITER"] = old_val
        # 새 객체를 버리고 원본을 제자리에 돌려놓는다.
        # sys.modules 만으로는 부족하다 — `import a.b as x` 는 부모 패키지의
        # 속성(auto_publisher.video_script)을 읽으므로 그쪽도 되돌려야 한다.
        if orig_mod is not None:
            sys.modules[mod_name] = orig_mod
            import auto_publisher as _pkg
            setattr(_pkg, "video_script", orig_mod)
        elif mod_name in sys.modules:
            del sys.modules[mod_name]
            importlib.import_module(mod_name)


def test_reload_does_not_swap_module_object():
    """모듈을 다시 임포트해도 sys.modules 의 객체 동일성이 유지돼야 한다.

    video_script 를 sys.modules 에서 지우고 새로 import 하면 새 모듈 객체가
    자리를 차지한다. 그러면 이미 `from ... import generate_long_video_script`
    로 이름을 묶어 둔 다른 테스트는 옛 모듈의 함수를 부르는데,
    monkeypatch("auto_publisher.video_script._video_llm_json") 는 새 모듈에
    걸린다 — 패치가 무력화돼 실제 LLM 네트워크 호출이 나간다.
    실제로 test_video_quality 가 단독 실행에서는 통과하고 전체 실행에서만
    실패하고 있었다. (2026-09-02)
    """
    import sys
    import auto_publisher.video_script as before

    test_max_iter_default_3()

    assert sys.modules["auto_publisher.video_script"] is before, (
        "재임포트 후 모듈 객체가 바뀌었다 — 다른 테스트의 monkeypatch 가 빗나간다"
    )
    import auto_publisher.video_script as after
    assert after is before
