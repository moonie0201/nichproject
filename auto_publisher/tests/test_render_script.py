"""render_script — 고객 원고 → 자막 영상 CLI 의 순수 로직 검사 (네트워크·ffmpeg 없음)."""
from __future__ import annotations
import json
import sys
from pathlib import Path

import pytest


def test_build_plan_shape_and_last_cta():
    from auto_publisher.render_script import build_plan
    text = "첫 문장입니다. 두 번째 문장은 조금 더 길어서 헤드라인 28자를 넘기고 서브헤드로 흘러갑니다! 셋째?"
    plan = build_plan(text, brand="테스트")
    assert len(plan) == 3
    assert [c["card_type"] for c in plan] == ["default", "default", "cta"]
    assert all(c["accent"] == "테스트" for c in plan)
    assert plan[0] == {"headline": "첫 문장입니다.", "subhead": "", "accent": "테스트", "card_type": "default"}
    s2 = "두 번째 문장은 조금 더 길어서 헤드라인 28자를 넘기고 서브헤드로 흘러갑니다!"
    assert plan[1]["headline"] == s2[:28] and plan[1]["subhead"] == s2[28:88]


def test_build_plan_single_sentence_is_cta():
    from auto_publisher.render_script import build_plan
    assert build_plan("한 문장.", "b")[0]["card_type"] == "cta"


def _run(monkeypatch, tmp_path, text, max_sec, tts_dur):
    import auto_publisher.render_script as rs
    (tmp_path / "in.txt").write_text(text, encoding="utf-8")
    calls = {}
    monkeypatch.setattr(rs, "_tts", lambda t, mp3, srt: (srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nx\n"), tts_dur)[1])
    monkeypatch.setattr(rs, "_compose", lambda **kw: calls.setdefault("compose", kw))
    monkeypatch.setattr(rs, "_probe_ok", lambda mp4, srt, dur, aspect: {"ok": True, "mp4_sec": dur})
    monkeypatch.setattr(sys, "argv", ["x", "--text", str(tmp_path / "in.txt"), "--out", str(tmp_path / "o"),
                                      "--brand", "B", "--max-sec", str(max_sec)])
    rs.main()
    return calls


def test_over_budget_tts_exits_nonzero(monkeypatch, tmp_path):
    with pytest.raises(SystemExit) as e:
        _run(monkeypatch, tmp_path, "문장 하나. 문장 둘.", max_sec=30, tts_dur=45.0)
    assert e.value.code != 0


def test_happy_path_passes_plan_to_compose(monkeypatch, tmp_path, capsys):
    calls = _run(monkeypatch, tmp_path, "문장 하나. 문장 둘.", max_sec=30, tts_dur=10.0)
    kw = calls["compose"]
    assert kw["chart_paths"] == [] and kw["aspect"] == "9:16"
    assert kw["fallback_visual_plan"][-1]["card_type"] == "cta"
    assert kw["slug"] == "b2_o"
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["ok"] is True
