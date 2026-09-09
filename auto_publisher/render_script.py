"""고객 확정 원고 → 세로형 자막 영상 1편. 파이프라인의 렌더 부분만 쓴다.

TTS → SRT → 문장 카드 + kinetic 자막 합성. LLM·업로드·차트·슬라이드·B-roll 없음.
    python -m auto_publisher.render_script --text FILE --out DIR --brand NAME [--aspect 9:16] [--max-sec 60] [--bgm]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

_SENT_SPLIT = re.compile(r"(?<=[.!?…])\s+")


def build_plan(text: str, brand: str) -> list[dict]:
    """문장 1개 = 카드 1장. 마지막은 cta (composer 가 아는 타입은 default/cta 뿐)."""
    sents = [s.strip() for s in _SENT_SPLIT.split(text.strip()) if s.strip()]
    plan = [{"headline": s[:28], "subhead": s[28:88], "accent": brand, "card_type": "default"} for s in sents]
    if plan:
        plan[-1]["card_type"] = "cta"
    return plan


def _tts(text: str, mp3: Path, srt: Path) -> float:
    from auto_publisher.video_tts import synthesize_tts_with_srt
    return synthesize_tts_with_srt(text, "ko", mp3, srt)["duration_sec"]


def _compose(**kw):
    from auto_publisher.video_composer import compose_video
    return compose_video(**kw)


def _probe_ok(mp4: Path, srt: Path, dur: float, aspect: str) -> dict:
    """납품 게이트: 코덱·해상도·길이·자막 끝 시각. 하나라도 틀리면 ok=False."""
    p = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(mp4)],
                       capture_output=True, text=True, check=True)
    info = json.loads(p.stdout)
    st = {s["codec_type"]: s for s in info["streams"]}
    mp4_sec = float(info["format"]["duration"])
    want_wh = (1080, 1920) if aspect == "9:16" else (1920, 1080)
    last_end = 0.0
    for m in re.finditer(r"--> (\d+):(\d+):(\d+),(\d+)", srt.read_text(encoding="utf-8")):
        h, mi, s, ms = map(int, m.groups())
        last_end = max(last_end, h * 3600 + mi * 60 + s + ms / 1000)
    issues = []
    if st.get("video", {}).get("codec_name") != "h264":
        issues.append("video!=h264")
    if st.get("audio", {}).get("codec_name") != "aac":
        issues.append("audio!=aac")
    if (st.get("video", {}).get("width"), st.get("video", {}).get("height")) != want_wh:
        issues.append(f"size!={want_wh}")
    if abs(mp4_sec - dur) > 0.10 * dur:
        issues.append(f"duration {mp4_sec:.2f} vs tts {dur:.2f}")
    if last_end > mp4_sec + 0.05:  # SRT 는 ms, ffprobe 는 μs — 같은 값이 부동소수로 어긋난다
        issues.append(f"srt_end {last_end:.2f} > mp4 {mp4_sec:.2f}")
    return {"ok": not issues, "mp4_sec": round(mp4_sec, 2), "srt_end": round(last_end, 2), "issues": issues}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--brand", required=True)
    ap.add_argument("--aspect", default="9:16")
    ap.add_argument("--max-sec", type=int, default=60)
    ap.add_argument("--bgm", action="store_true")
    a = ap.parse_args()

    # 파이프라인 모듈 import 전에 고정. 고객 영상에 InvestIQs 인트로/AI 고지/B-roll 이 섞이면 안 된다.
    for k, v in {
        "VIDEO_BRANDING": "0", "VIDEO_BGM": "1" if a.bgm else "0", "AI_WATERMARK_DISABLED": "true",
        "SHORTS_SPLIT_SCREEN": "false", "VIDEO_LOWER_THIRD": "0",
        "KINETIC_SUBTITLES_ENABLED": "true", "KINETIC_WORDS_PER_CHUNK": "2",
    }.items():
        os.environ.setdefault(k, v)
    from auto_publisher.video_script import narration_char_budget

    text = a.text.read_text(encoding="utf-8").strip()
    budget = narration_char_budget(a.max_sec, "ko")
    if len(text) > budget:
        print(f"경고: 원고 {len(text)}자 > 예산 {budget}자 ({a.max_sec}초). 자르지 않고 진행한다.", file=sys.stderr)

    a.out.mkdir(parents=True, exist_ok=True)
    mp3, srt, mp4 = a.out / "clip.mp3", a.out / "clip.srt", a.out / "clip.mp4"
    dur = _tts(text, mp3, srt)
    if dur > a.max_sec:
        # 강제 트림 없음 — 고객 원고를 프로그램이 깎으면 납품물이 원고와 달라진다.
        sys.exit(f"오류: 음성 {dur:.1f}초 > 상한 {a.max_sec}초. 원고를 줄여서 다시 보내주세요 (≈{budget}자 이내).")

    plan = build_plan(text, a.brand)
    if not _compose(slug=f"b2_{a.out.name}", audio_path=mp3, srt_path=srt, chart_paths=[],
                    audio_duration_sec=dur, out_path=mp4, aspect=a.aspect,
                    fallback_visual_plan=plan, visual_beats=None, source_data_points=None):
        sys.exit("오류: 영상 합성 실패 (ffmpeg 로그 확인)")

    check = _probe_ok(mp4, srt, dur, a.aspect)
    print(json.dumps({"mp4": str(mp4), "srt": str(srt), "tts_sec": round(dur, 2), "chars": len(text),
                      "cards": len(plan), **check}, ensure_ascii=False))
    if not check["ok"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
