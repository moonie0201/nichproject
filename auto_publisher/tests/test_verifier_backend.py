"""2단계 의미 검증(팩트체커)이 살아 있는 백엔드를 쓰는지 검증한다.

2026-09-01 에 gemini CLI 백엔드를 제외했는데 검증 경로만 그 사실을 몰랐다.
content_verifier 가 디스패처를 우회해 _call_gemini_cli 를 직접 불렀고, 실제로는
이렇게 죽어 있었다.

    IneligibleTierError: This client is no longer supported for
    Gemini Code Assist for individuals.

매 검증마다 3회 재시도 + 9초 대기 후에야 Claude 로 폴백했다. 팩트체커가
사실상 동작하지 않으면서 로그만 조용했다 — 이 사이트는 애드센스 심사에서
콘텐츠 품질로 두 번 거절당했고, 팩트체크는 그 방어선이다.
"""
import pytest

from auto_publisher import content_verifier as cv


def test_verifier_does_not_call_retired_gemini_cli(monkeypatch):
    """제외된 백엔드를 1순위로 부르면 안 된다."""
    called = []

    def boom(*a, **kw):
        called.append("gemini")
        raise RuntimeError("IneligibleTierError: no longer supported")

    monkeypatch.setattr("auto_publisher.content_generator._call_gemini_cli", boom)
    monkeypatch.setattr(
        "auto_publisher.content_generator._call_llm",
        lambda prompt: '{"hallucination": [], "contradiction": [], '
                       '"bad_phrasing": [], "missing_chart_refs": []}',
    )
    ok, report = cv.verify_semantic_gemini(
        {"content_html": "<p>SCHD 배당률은 3.01%입니다.</p>"}, {"SCHD": {"yield_pct": 3.01}}, "ko"
    )
    assert called == [], "죽은 gemini CLI 를 부르면 안 된다"
    assert ok is True
    assert report.get("hallucination") == []


def test_verifier_reports_failure_instead_of_passing_silently(monkeypatch):
    """검증 백엔드가 전부 죽으면 '통과' 로 처리하면 안 된다.

    통과로 처리하면 검증되지 않은 글이 발행된다 — 실패는 실패로 남아야 한다.
    """
    monkeypatch.setattr(
        "auto_publisher.content_generator._call_llm",
        lambda prompt: (_ for _ in ()).throw(RuntimeError("all backends down")),
    )
    ok, report = cv.verify_semantic_gemini({"content_html": "<p>x</p>"}, None, "ko")
    assert ok is False
    assert report.get("critical_count", 0) > 0


def test_verifier_uses_configured_backend_not_hardcoded_model(monkeypatch):
    """모델을 코드에 박지 말고 현재 설정을 따라야 한다."""
    seen = {}

    def fake_llm(prompt):
        seen["called"] = True
        return '{"hallucination": [], "contradiction": [], "bad_phrasing": [], "missing_chart_refs": []}'

    monkeypatch.setattr("auto_publisher.content_generator._call_llm", fake_llm)
    cv.verify_semantic_gemini({"content_html": "<p>x</p>"}, None, "ko")
    assert seen.get("called"), "설정된 백엔드(_call_llm)를 통해 호출해야 한다"
