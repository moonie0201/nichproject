"""설명란에는 진짜 블로그 URL 만 나간다.

실측(2026-09-05): 롱폼 영상 설명란에 존재하지 않는
https://investiqs.net/ko/study/test/ (HTTP 404) 가 공개 발행됐다.
직접 원인은 테스트 스크립트가 프로덕션 script_cache 를 덮은 것이었지만,
진짜 문제는 LLM 이 쓴 설명문의 URL 을 아무도 검증하지 않고 내보낸 것이다.
오염이 없었어도 LLM 이 URL 을 지어내면 그대로 나간다. 발행 경계에서 막는다.
"""
from auto_publisher.main import _long_description

REAL = "https://investiqs.net/ko/study/isa-manki/"


def test_drops_url_that_is_not_the_real_post():
    script = {"description": "자세한 가이드:\nhttps://investiqs.net/ko/study/test/\n감사합니다.",
              "chapters": []}
    out = _long_description(script, REAL)
    assert "study/test/" not in out
    assert out.count(REAL) == 1, out
    assert "감사합니다" in out


def test_keeps_the_real_url_where_llm_put_it():
    script = {"description": f"본문 링크: {REAL} 확인하세요.", "chapters": []}
    out = _long_description(script, REAL)
    assert out.count(REAL) == 1, out


def test_drops_external_hallucinated_links():
    script = {"description": "출처 https://www.nts.go.kr/x.do?cntntsId=7875 참고", "chapters": []}
    out = _long_description(script, REAL)
    assert "nts.go.kr" not in out, out


def test_real_url_always_present_even_if_llm_wrote_none():
    out = _long_description({"description": "설명만 있습니다.", "chapters": []}, REAL)
    assert REAL in out


def test_chapters_survive_url_scrubbing():
    script = {
        "description": "링크 https://investiqs.net/ko/study/test/",
        "chapters": [
            {"title": "a", "text": "가" * 10, "start_sec": 0},
            {"title": "b", "text": "가" * 10, "start_sec": 60},
            {"title": "c", "text": "가" * 10, "start_sec": 120},
        ],
    }
    out = _long_description(script, REAL)
    assert "00:00 a" in out and "02:00 c" in out
    assert "study/test/" not in out
