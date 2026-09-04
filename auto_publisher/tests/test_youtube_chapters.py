"""설명란 유튜브 챕터.

롱폼 재개(2026-09-05) 확인 중 발견: start_sec / mid_roll_marks_sec 를
대본에 채워두고 어디서도 쓰지 않았다. 죽은 데이터였다.

시각도 틀려 있었다. retime_chapters 는 _TTS_CHARS_PER_SEC[ko]=4.8 로 시각을
계산하는데, 그 값은 "쇼츠가 상한을 넘지 않게" 고른 보수적 하한(70편 실측
10퍼센타일)이다. 실측 발화는 6.05자/초라 마지막 챕터가 563초로 계산됐지만
실제 영상은 532초였다. 예산에는 보수값이 맞고, 시각에는 실측이 맞다.
TTS 를 마친 뒤에는 진짜 길이를 알 수 있으니 그때 비율로 다시 맞춘다.
"""
import pytest

from auto_publisher.video_script import build_youtube_chapters, rescale_chapter_times


def _chs():
    return [
        {"title": "도입", "text": "가" * 100, "start_sec": 0},
        {"title": "본론", "text": "가" * 200, "start_sec": 21},
        {"title": "정리", "text": "가" * 100, "start_sec": 63},
    ]


def test_rescale_matches_actual_duration():
    out = rescale_chapter_times(_chs(), actual_sec=200)
    assert out[0]["start_sec"] == 0
    # 글자 비율 100:200:100 → 0, 50, 150
    assert out[1]["start_sec"] == 50
    assert out[2]["start_sec"] == 150
    assert out[-1]["start_sec"] < 200


def test_no_chapter_starts_past_the_video():
    out = rescale_chapter_times(_chs(), actual_sec=60)
    assert all(c["start_sec"] < 60 for c in out), out


def test_rescale_is_safe_on_edges():
    assert rescale_chapter_times([], actual_sec=100) == []
    assert rescale_chapter_times(_chs(), actual_sec=0)[0]["start_sec"] == 0


def test_chapters_render_youtube_format():
    text = build_youtube_chapters(rescale_chapter_times(_chs(), actual_sec=200))
    lines = text.strip().split("\n")
    assert lines[0].startswith("00:00"), lines
    assert "00:50 본론" in text and "02:30 정리" in text, text


def test_youtube_requires_three_chapters_and_ten_second_gaps():
    """조건을 못 맞추면 유튜브가 챕터로 인식하지 않는다 — 빈 문자열이 낫다."""
    assert build_youtube_chapters([{"title": "하나", "text": "가", "start_sec": 0}]) == ""
    tight = [
        {"title": "a", "text": "가", "start_sec": 0},
        {"title": "b", "text": "가", "start_sec": 5},
        {"title": "c", "text": "가", "start_sec": 9},
    ]
    assert build_youtube_chapters(tight) == ""


def test_hour_long_video_uses_hhmmss():
    chs = [
        {"title": "a", "text": "가", "start_sec": 0},
        {"title": "b", "text": "가", "start_sec": 1800},
        {"title": "c", "text": "가", "start_sec": 3700},
    ]
    out = build_youtube_chapters(chs)
    assert "1:01:40 c" in out, out
