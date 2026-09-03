"""롱폼 대본의 길이와 챕터 타임스탬프 검증.

2026-09-03 실측: 720초(12분) 목표로 생성한 대본의 실제 나레이션이 1,682자
(재생 350초, 예산의 49%)였는데 아무도 잡지 않았다. 검증의 하한이 200자뿐인데
그건 쇼츠 시절 기준이라, 롱폼이 절반만 채워도 통과한다.

그리고 챕터 start_sec 이 LLM 이 준 값(또는 기본값)을 그대로 쓴다. 실제 낭독
시간과 무관해서 영상 설명란의 챕터 링크가 어긋난다.

    표기 600s "정리와 CTA"  →  실제 298s 에 시작

시청자가 챕터를 클릭하면 엉뚱한 지점으로 간다.
"""
import pytest

from auto_publisher.video_script import (
    _verify_video_script,
    estimate_narration_sec,
    narration_char_budget,
)


def _script(duration_sec, chapter_texts, start_secs=None):
    chs = []
    for i, t in enumerate(chapter_texts):
        chs.append({
            "start_sec": (start_secs[i] if start_secs else i * 60),
            "title": f"챕터{i+1}",
            "text": t,
            "chart": None,
        })
    return {
        "title": "제목",
        "chapters": chs,
        "total_duration_sec": duration_sec,
        "hook_text": chapter_texts[0][:40] if chapter_texts else "",
        "cta_text": "블로그에서 이어집니다.",
    }


def _issues(script, kind=""):
    ok, issues = _verify_video_script(script, "ko")
    return [i for i in issues if kind in i] if kind else issues


# ── 길이 하한: 롱폼이 예산의 절반이면 잡아야 한다 ────────────

def test_long_script_far_under_budget_is_flagged():
    """720초 목표인데 350초짜리 대본이면 영상 절반이 빈다."""
    budget = narration_char_budget(720, "ko")          # 3,456자
    half = "세액공제 한도를 확인한다. " * 120           # 약 1,680자
    assert len(half) < budget * 0.6
    assert _issues(_script(720, [half]), "너무 짧"), "예산의 절반이면 잡혀야 한다"


def test_long_script_near_budget_passes():
    """예산의 80% 이상이면 정상으로 본다 — 정확히 채우라고 강요하지 않는다."""
    budget = narration_char_budget(720, "ko")
    enough = "세액공제 한도를 확인한다. " * 220          # 약 3,080자 (89%)
    assert 0.8 * budget <= len(enough) <= budget
    assert _issues(_script(720, [enough]), "너무 짧") == []


def test_short_script_min_is_not_raised_by_long_rule():
    """쇼츠(60초)는 예산이 288자다. 롱폼 기준을 들이대면 안 된다."""
    ok_short = "핵심만 짚는다. " * 30                    # 약 240자
    assert _issues(_script(60, [ok_short]), "너무 짧") == []


def test_truly_tiny_script_still_flagged():
    """길이 정보와 무관하게 아주 짧은 대본은 여전히 잡는다."""
    assert _issues(_script(720, ["한 줄."]), "너무 짧")


# ── 챕터 타임스탬프: 실제 낭독 시간과 맞아야 한다 ────────────

def test_chapter_start_sec_matches_narration_time():
    """표기된 start_sec 이 실제 낭독 누적 시간과 크게 어긋나면 잡아야 한다.

    실측에서 600s 로 표기된 챕터가 실제로는 298s 에 시작했다.
    """
    texts = ["첫 챕터 내용이다. " * 20,
             "둘째 챕터 내용이다. " * 20,
             "셋째 챕터 내용이다. " * 20]
    # LLM 이 흔히 주는 균등 분할 값 — 실제 낭독보다 훨씬 뒤
    bogus = [0, 240, 600]
    assert _issues(_script(720, texts, start_secs=bogus), "타임스탬프")


def test_accurate_chapter_start_sec_passes():
    """실제 낭독 시간으로 계산한 값은 통과해야 한다."""
    texts = ["첫 챕터 내용이다. " * 20,
             "둘째 챕터 내용이다. " * 20,
             "셋째 챕터 내용이다. " * 20]
    acc, starts = 0.0, []
    for t in texts:
        starts.append(int(acc))
        acc += estimate_narration_sec(t, "ko")
    assert _issues(_script(720, texts, start_secs=starts), "타임스탬프") == []


# ── 타임스탬프는 검증이 아니라 계산으로 확정해야 한다 ────────
#
# 검증만 붙이면 LLM 이 틀린 값을 줄 때마다 재작성 루프를 돈다. 그런데 이건
# LLM 이 알 수 없는 값이다 — 낭독 시간은 텍스트가 정해진 뒤에야 계산된다.
# 코드로 덮어쓰는 게 맞다.

def test_retime_chapters_overwrites_with_narration_time():
    from auto_publisher.video_script import retime_chapters, estimate_narration_sec
    chs = [
        {"start_sec": 0, "title": "A", "text": "가나다라마바사. " * 20, "chart": None},
        {"start_sec": 240, "title": "B", "text": "아자차카타파하. " * 20, "chart": None},
        {"start_sec": 600, "title": "C", "text": "다시 정리한다. " * 20, "chart": None},
    ]
    out = retime_chapters(chs, "ko")
    assert out[0]["start_sec"] == 0
    acc = estimate_narration_sec(chs[0]["text"], "ko")
    assert out[1]["start_sec"] == int(acc)
    acc += estimate_narration_sec(chs[1]["text"], "ko")
    assert out[2]["start_sec"] == int(acc)


def test_retime_chapters_is_monotonic():
    """챕터 시작 시각은 항상 증가해야 한다 — 설명란 링크가 역행하면 안 된다."""
    from auto_publisher.video_script import retime_chapters
    chs = [{"start_sec": 999, "title": f"C{i}", "text": "내용이다. " * 10, "chart": None}
           for i in range(5)]
    out = retime_chapters(chs, "ko")
    starts = [c["start_sec"] for c in out]
    assert starts == sorted(starts)
    assert starts[0] == 0


def test_retime_chapters_handles_empty_text():
    """빈 챕터가 있어도 죽지 않고 앞 시각을 유지한다."""
    from auto_publisher.video_script import retime_chapters
    out = retime_chapters([
        {"start_sec": 0, "title": "A", "text": "내용이다. " * 10, "chart": None},
        {"start_sec": 60, "title": "B", "text": "", "chart": None},
        {"start_sec": 120, "title": "C", "text": "마무리한다. " * 10, "chart": None},
    ], "ko")
    assert [c["start_sec"] for c in out] == sorted(c["start_sec"] for c in out)


def test_verify_passes_after_retime():
    """계산으로 확정한 값은 검증을 통과해야 한다 — 재작성 루프를 안 돈다."""
    from auto_publisher.video_script import retime_chapters
    texts = ["첫 챕터 내용이다. " * 20, "둘째 챕터 내용이다. " * 20, "셋째 챕터 내용이다. " * 20]
    sc = _script(720, texts, start_secs=[0, 240, 600])
    sc["chapters"] = retime_chapters(sc["chapters"], "ko")
    assert _issues(sc, "타임스탬프") == []
