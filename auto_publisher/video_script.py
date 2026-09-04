"""
YouTube 영상 대사 생성 — 블로그 → 롱폼 + 쇼츠 대사 변환
- 롱폼: 10~15분 (~3000자, 7~10 챕터, mid-roll 광고 슬롯 포함)
- 쇼츠: 60초 (~300자, hook 1포인트, 롱폼 링크 CTA)
"""

import hashlib
import html
import json
import logging
import os
import re
import urllib.request
from pathlib import Path

from auto_publisher.content_generator import _call_llm, _parse_json_response
from auto_publisher.research_pack import build_research_pack
from auto_publisher.affiliate_compliance import build_broker_prompt_block

logger = logging.getLogger(__name__)
_NUMBER_PATTERN = re.compile(r"(?:\$?\d[\d,]*\.?\d*%?|[0-9]+년|[0-9]+개월|[0-9]+배)")
_QUALITY_TARGET_SCORE = 90
_RULE_TARGET_SCORE = 95
_VIDEO_THINK_MODE = os.getenv("OLLAMA_THINK_MODE", "script").strip().lower()
_VIDEO_SCRIPT_MAX_ITER = int(os.getenv("VIDEO_SCRIPT_MAX_ITER", "3"))

# --- 스크립트 캐시 설정 ---
CACHE_DIR = Path(os.getenv("WORKSPACE", "/home/mh/ocstorage/workspace/nichproject")) / ".omc" / "script_cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)


def _cache_key(slug: str, lang: str, kind: str) -> Path:
    return CACHE_DIR / f"{slug}_{lang}_{kind}.json"


# --- Video LLM 백엔드 설정 ---
LLM_VIDEO_BACKEND = os.getenv("LLM_VIDEO_BACKEND", "openrouter").strip().lower()
VIDEO_LLM_MODEL = os.getenv("VIDEO_LLM_MODEL", "meta-llama/llama-3.3-70b-instruct:free")
VIDEO_LLM_TIMEOUT_SEC = int(os.getenv("VIDEO_LLM_TIMEOUT_SEC", "60"))
_OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")

# 환경변수 VIDEO_LLM_MODELS_FALLBACK (콤마 구분) 또는 하드코딩 기본 리스트
def _build_fallback_models() -> list[str]:
    env_fallback = os.getenv("VIDEO_LLM_MODELS_FALLBACK", "").strip()
    if env_fallback:
        return [m.strip() for m in env_fallback.split(",") if m.strip()]
    return [
        os.getenv("VIDEO_LLM_MODEL", "meta-llama/llama-3.3-70b-instruct:free"),
        "qwen/qwen3-next-80b-a3b-instruct:free",
        "nousresearch/hermes-3-llama-3.1-405b:free",
        "meta-llama/llama-3.2-3b-instruct:free",
    ]

FALLBACK_MODELS = _build_fallback_models()


def _call_openrouter(prompt: str) -> str:
    """OpenRouter HTTP API 직접 호출 — 429/5xx 시 다음 무료 모델로 순차 폴백."""
    if not _OPENROUTER_API_KEY:
        raise RuntimeError("OPENROUTER_API_KEY 미설정")
    last_exc: Exception | None = None
    for model in FALLBACK_MODELS:
        body = json.dumps({
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
        }).encode()
        req = urllib.request.Request(
            "https://openrouter.ai/api/v1/chat/completions",
            data=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {_OPENROUTER_API_KEY}",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=VIDEO_LLM_TIMEOUT_SEC) as resp:
                data = json.loads(resp.read())
            if "choices" not in data:
                _err = data.get("error", {})
                raise RuntimeError(f"OpenRouter error: {_err.get('message', str(data))[:200]}")
            logger.info("[openrouter] 모델 성공: %s", model)
            return data["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 500, 502, 503, 504):
                logger.warning("[openrouter] 모델 %s HTTP %d, 다음 모델 시도", model, exc.code)
                last_exc = exc
                continue
            raise
        except Exception as exc:
            logger.warning("[openrouter] 모델 %s 오류: %s, 다음 모델 시도", model, exc)
            last_exc = exc
            continue
    raise RuntimeError(f"OpenRouter 모든 모델 실패: {last_exc}") from last_exc


def _strip_blog_markup(text: str) -> str:
    """마크다운 + HTML 태그 제거 — 본문 텍스트만 추출"""
    # 1. Fenced code blocks and inline code
    text = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    text = re.sub(r"`[^`]+`", "", text)
    # 2. Table lines
    text = re.sub(r"^\|.*\|.*$", "", text, flags=re.MULTILINE)
    # 3. Headings
    text = re.sub(r"^#{1,6}\s+", "", text, flags=re.MULTILINE)
    # 4. Emphasis: **bold**, __bold__, ~~strike~~
    text = re.sub(r"\*{1,2}([^*]+)\*{1,2}", r"\1", text)
    text = re.sub(r"__([^_]+)__", r"\1", text)
    text = re.sub(r"~~([^~]+)~~", r"\1", text)
    # 5. Blockquotes
    text = re.sub(r"^>\s+", "", text, flags=re.MULTILINE)
    # 6. Links and images
    text = re.sub(r"!\[([^\]]*)\]\([^)]+\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    # 7. HTML entities
    text = html.unescape(text)
    # 8. HTML tags
    text = re.sub(r"<script.*?</script>", "", text, flags=re.DOTALL)
    text = re.sub(r"<style.*?</style>", "", text, flags=re.DOTALL)
    text = re.sub(r"<[^>]+>", " ", text)
    # 9. Whitespace collapse
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _extract_blog_text(blog_md_path: Path) -> tuple[str, str, list[str]]:
    """블로그 .md 파일에서 (title, body_text, chart_paths) 추출"""
    raw = blog_md_path.read_text(encoding="utf-8")
    parts = raw.split("---", 2)
    if len(parts) < 3:
        return "", raw, []
    front, body = parts[1], parts[2]

    title_match = re.search(r'^title:\s*"(.+)"', front, re.MULTILINE)
    title = title_match.group(1) if title_match else blog_md_path.stem

    chart_paths = re.findall(r'(/images/[^\s")]+\.png)', body)
    body_text = _strip_blog_markup(body)

    return title, body_text, chart_paths


def _read_blog_sections(blog_md_path: Path) -> tuple[str, str]:
    raw = blog_md_path.read_text(encoding="utf-8")
    parts = raw.split("---", 2)
    if len(parts) < 3:
        return "", raw
    return parts[1], parts[2]


def _split_sentences(text: str) -> list[str]:
    normalized = re.sub(r"\s+", " ", text.replace("\n", " ")).strip()
    chunks = re.split(r"(?<=[.!?。다요\.])\s+|(?<=\))\s+", normalized)
    return [chunk.strip(" -") for chunk in chunks if chunk.strip()]


def _pick_sentences(sentences: list[str], limit: int, *, risk: bool = False) -> list[str]:
    keywords = ("리스크", "위험", "반면", "하지만", "다만", "낙폭", "변동성", "금리", "실적", "경고")

    def score(sentence: str) -> tuple[int, int, int]:
        has_number = len(_pick_key_numbers(sentence, limit=3))
        risk_score = sum(1 for kw in keywords if kw in sentence)
        length_score = min(len(sentence), 120)
        if risk:
            return (risk_score * 4 + has_number, has_number, length_score)
        return (has_number * 4 + risk_score, risk_score, length_score)

    ranked = sorted(sentences, key=score, reverse=True)
    picked: list[str] = []
    for sentence in ranked:
        if sentence in picked:
            continue
        picked.append(sentence)
        if len(picked) >= limit:
            break
    return picked


def _point_priority(sentence: str, idx: int) -> str:
    if any(token in sentence for token in ("리스크", "위험", "다만", "변동성", "금리", "틀릴 수")):
        return "risk"
    if idx == 0:
        return "hook"
    if idx >= 4:
        return "cta"
    return "body"


def _clean_display_value(value: str) -> str:
    tokens = _pick_key_numbers(value, limit=2)
    if tokens:
        cleaned = []
        for token in tokens:
            token = token.rstrip(",")
            if token and token not in cleaned:
                cleaned.append(token)
        return ", ".join(cleaned)
    return _pick_focus_line(value, limit=18)


def _spoken_value(value: str) -> str:
    text = value.replace("$", "")
    text = text.replace("%", "퍼센트")
    # 소수점 3자리 이상 숫자 → 반올림 (TTS 긴 숫자 방지)
    def _round_decimal(m: re.Match) -> str:
        try:
            return str(round(float(m.group()), 1))
        except ValueError:
            return m.group()
    text = re.sub(r"\d+\.\d{3,}", _round_decimal, text)
    return re.sub(r"\s+", " ", text).strip()


def build_video_data_pack(blog_md_path: Path, blog_url: str = "") -> dict:
    title, body_text, chart_paths = _extract_blog_text(blog_md_path)
    front, body_md = _read_blog_sections(blog_md_path)
    headings = re.findall(r"^#{2,3}\s+(.+)$", body_md, flags=re.MULTILINE)
    sentences = _split_sentences(body_text)
    key_points = _pick_sentences(sentences, limit=4)
    risk_points = _pick_sentences(sentences, limit=2, risk=True)

    key_numbers: list[str] = []
    for sentence in key_points + risk_points:
        for token in _pick_key_numbers(sentence, limit=3):
            if token not in key_numbers:
                key_numbers.append(token)
            if len(key_numbers) >= 6:
                break
        if len(key_numbers) >= 6:
            break

    source_data_points = []
    seen_points: set[tuple[str, str]] = set()
    for idx, sentence in enumerate(key_points + risk_points):
        numbers = _pick_key_numbers(sentence, limit=2)
        label = headings[min(idx, len(headings) - 1)] if headings else f"핵심 포인트 {idx + 1}"
        value = ", ".join(numbers) if numbers else _pick_focus_line(sentence, limit=24)
        display_value = _clean_display_value(value)
        point_key = (display_value, _pick_focus_line(sentence, limit=60))
        if point_key in seen_points:
            continue
        seen_points.add(point_key)
        source_data_points.append(
            {
                "label": _pick_focus_line(label, limit=28),
                "value": value,
                "display_value": display_value,
                "spoken_value": _spoken_value(display_value),
                "anchor_sentence": _pick_focus_line(sentence, limit=88),
                "priority": _point_priority(sentence, idx),
                "confidence": "exact" if numbers else "inferred",
                "context": _pick_focus_line(sentence, limit=88),
            }
        )
    if not source_data_points:
        source_data_points.append(
            {
                "label": "핵심 요약",
                "value": title,
                "display_value": _pick_focus_line(title, limit=18),
                "spoken_value": _pick_focus_line(title, limit=18),
                "anchor_sentence": _pick_focus_line(body_text, limit=88),
                "priority": "hook",
                "confidence": "inferred",
                "context": _pick_focus_line(body_text, limit=88),
            }
        )

    research_pack = build_research_pack(
        title=title or blog_md_path.stem,
        headings=headings[:6],
        key_points=key_points,
        risk_points=risk_points,
        source_data_points=source_data_points[:6],
        chart_paths=chart_paths,
        blog_url=blog_url,
    )

    return {
        "title": title or blog_md_path.stem,
        "body_text": body_text,
        "frontmatter": front,
        "headings": headings[:6],
        "chart_paths": chart_paths,
        "key_numbers": key_numbers,
        "key_points": key_points,
        "risk_points": risk_points,
        "source_data_points": source_data_points[:6],
        "research_pack": research_pack,
        "blog_url": blog_url,
        "body_excerpt": body_text[:6000],
    }


def _replace_for_tts(text: str, replacements: dict[str, str]) -> str:
    """낭독용 표현 치환. 단어 경계를 지켜 정상 단어를 깨뜨리지 않는다.

    부분문자열로 바꾸면 멀쩡한 문장이 부서진다. 실측(2026-09-04) 롱폼 Hook:

        "혜택은 이대로 완전히 끝나는 것일까요?"
          → "혜택은 이대로 완전히 끝이 관점은 것일까요?"

    "끝나는" 안의 "나는" 이 "이 관점은" 으로 치환됐다. 비평 LLM 이 "명백한
    비문" 이라고 지적했다. 같은 유형을 오늘만 세 번째 고친다 —
    content_verifier, video_script 의 1인칭 검사, 그리고 여기.
    compliance._phrase_pattern 의 앞쪽 경계 (?<![가-힣]) 를 쓴다.
    """
    from auto_publisher.compliance import _phrase_pattern
    text = text or ""
    for old, new in replacements.items():
        text = _phrase_pattern(old).sub(new, text)
    return re.sub(r"\s+", " ", text).strip()


def _pick_key_numbers(text: str, limit: int = 4) -> list[str]:
    seen: list[str] = []
    for match in _NUMBER_PATTERN.findall(text):
        token = match.strip()
        if token and token not in seen:
            seen.append(token)
        if len(seen) >= limit:
            break
    return seen


def _pick_focus_line(text: str, limit: int = 68) -> str:
    cleaned = re.sub(r"\[[^\]]+\]", "", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.")
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1].rstrip() + "…"


def _build_visual_beats(script: dict, source_data_points: list[dict] | None = None) -> list[dict]:
    beats: list[dict] = []
    for chapter in script.get("chapters", []):
        text = chapter.get("text", "")
        numbers = _pick_key_numbers(text, limit=2)
        if not numbers and source_data_points:
            point = source_data_points[min(len(beats), len(source_data_points) - 1)]
            numbers = _pick_key_numbers(point.get("value", ""), limit=2)
        beats.append(
            {
                "title": chapter.get("title", ""),
                "focus": _pick_focus_line(text, limit=72),
                "numbers": numbers,
            }
        )
    return beats


def _build_fallback_visual_plan(
    script: dict,
    title: str,
    blog_url: str,
    is_short: bool,
    source_data_points: list[dict] | None = None,
) -> list[dict]:
    beats = _build_visual_beats(script, source_data_points=source_data_points)
    research_scenes = script.get("research_pack", {}).get("visual_scenes", []) if isinstance(script.get("research_pack"), dict) else []
    cards: list[dict] = []
    if is_short:
        short_point = source_data_points[0] if source_data_points else {}
        cards.append(
            {
                "headline": _pick_focus_line(title, limit=38),
                "subhead": "3초 안에 핵심부터 짚습니다",
                "accent": (
                    short_point.get("value")
                    or (beats[0]["numbers"][0] if beats and beats[0]["numbers"] else "핵심 데이터")
                ),
                "card_type": "number",
            }
        )
        if beats:
            point = source_data_points[min(1, len(source_data_points) - 1)] if source_data_points else {}
            cards.append(
                {
                    "headline": _pick_focus_line(point.get("context") or beats[min(1, len(beats) - 1)]["focus"], limit=34),
                    "subhead": "데이터가 말하는 한 가지 포인트",
                    "accent": (
                        point.get("value")
                        or (beats[min(1, len(beats) - 1)]["numbers"][0] if beats[min(1, len(beats) - 1)]["numbers"] else "숫자로 확인")
                    ),
                    "card_type": "comparison",
                }
            )
        cards.append(
            {
                "headline": "전체 분석은 본 영상으로",
                "subhead": _pick_focus_line(blog_url.replace("https://", ""), limit=38),
                "accent": "InvestIQs",
                "card_type": "cta",
            }
        )
        return cards

    cards.append(
        {
            "headline": _pick_focus_line(title, limit=52),
            "subhead": _pick_focus_line(
                script.get("research_pack", {}).get("core_thesis", "")
                if isinstance(script.get("research_pack"), dict)
                else "핵심 숫자와 리스크를 순서대로 정리합니다",
                limit=70,
            ),
            "accent": (
                source_data_points[0].get("display_value") or source_data_points[0].get("value")
                if source_data_points
                else (beats[0]["numbers"][0] if beats and beats[0]["numbers"] else "Long-form")
            ),
            "card_type": "thesis",
        }
    )
    for scene in research_scenes[:3]:
        cards.append(
            {
                "headline": scene.get("headline") or "리서치 포인트",
                "subhead": scene.get("supporting_text") or "소스 기반 근거를 확인합니다",
                "accent": ", ".join(scene.get("numbers", [])[:2]) or "Source-grounded",
                "card_type": scene.get("scene_type", "market_dashboard"),
            }
        )
    if beats:
        lead = beats[min(1, len(beats) - 1)]
        point = source_data_points[min(1, len(source_data_points) - 1)] if source_data_points else {}
        cards.append(
            {
                "headline": _pick_focus_line(point.get("context") or lead["focus"], limit=58),
                "subhead": "시장 통념보다 데이터 흐름을 우선합니다",
                "accent": (point.get("display_value") or point.get("value") or (lead["numbers"][0] if lead["numbers"] else "데이터 포인트")),
                "card_type": "comparison",
            }
        )
    if len(beats) > 2:
        risk = beats[-2]
        risk_point = source_data_points[-1] if source_data_points else {}
        cards.append(
            {
                "headline": _pick_focus_line(risk_point.get("context") or risk["focus"], limit=58),
                "subhead": "틀릴 수 있는 구간과 변수도 함께 확인합니다",
                "accent": (risk_point.get("display_value") or risk_point.get("value") or (risk["numbers"][0] if risk["numbers"] else "리스크 체크")),
                "card_type": "risk",
            }
        )
    cards.append(
        {
            "headline": "핵심 요약과 다음 액션",
            "subhead": "전체 데이터 해석은 블로그와 롱폼에서 이어집니다",
            "accent": "InvestIQs Research",
            "card_type": "cta",
        }
    )
    return cards


# 소수점(3.25%)이나 약어의 마침표에서 문장을 끊으면 안 된다. 금융 글에는
# 소수가 흔하다. 종결부호 뒤에 공백이 오고, 그 앞이 숫자가 아닐 때만 끊는다.
_SENT_SPLIT_RE = re.compile(r"(?<=[.!?。])(?<!\d\.)\s+")


def split_sentences_ko(text: str) -> list[str]:
    """한국어 문장 분리. 종결부호를 남긴다."""
    t = (text or "").strip()
    if not t:
        return []
    return [x.strip() for x in _SENT_SPLIT_RE.split(t) if x.strip()]


_REPAIR_PROMPT = """다음 문장들이 낭독하기에 너무 깁니다. 각각을 2~3개의 짧은 문장으로 나누세요.

규칙:
- 각 문장은 45자 이하로 만든다.
- **각 문장은 반드시 마침표로 끝나는 완전한 문장이어야 한다.** 쉼표나
  연결어미("~하면요,", "~인데요,")로 끝내지 마라. 그렇게 하면 두 조각이
  다시 한 문장이 되어 아무것도 고쳐지지 않는다.
- 숫자, 고유명사, 조건, 인과관계를 하나도 빼지 않는다.
- 없던 사실을 만들지 않는다.
- 1인칭(제가/저는/내가)을 쓰지 않는다.
- 문어체가 아니라 말하는 문장으로 쓴다.

원문 문장 목록:
{sentences}

각 원문에 대응하는 결과를 순서대로, 원문 개수와 같은 길이의 배열로 출력하세요.
JSON만 출력:
{{"repaired": [["첫 원문의 새 문장1", "새 문장2"], ["둘째 원문의 새 문장1", "새 문장2"]]}}"""


_NUM_RE = re.compile(r"\d[\d,.]*")


def _numbers_in(text: str) -> set:
    return set(_NUM_RE.findall(text or ""))


def repair_long_sentences(
    chapters: list[dict],
    lang: str = "ko",
    max_chars: int | None = None,
    llm=None,
) -> list[dict]:
    """길이 제한을 넘는 문장만 골라 재작성한다.

    프롬프트에 "60자 이내" 를 다섯 곳에 써도 지켜지지 않았다 — 실측
    (2026-09-03) 롱폼 대본의 문장 30%(17/56)가 60자를 넘었다. 정량 제약은
    모델에게 요구하는 것보다 파이프라인이 강제하는 편이 안정적이다.

    기계적으로 자르지 않는 이유: 한국어는 조사·어미가 붙어 있어 글자 수로
    끊으면 의미가 깨진다. 대신 문제 문장만 LLM 에 보내 다시 쓰게 한다.
    대본 전체를 재생성하면 멀쩡한 문장까지 바뀌고 호출이 몇 배가 된다.

    교정본이 이상하면 원문을 유지한다 — 조용히 망가뜨리는 것이 긴 문장보다
    나쁘다. 특히 숫자가 사라지면 사실이 날아간 것이라 반드시 거부한다.
    (2026-09-04)
    """
    limit = max_chars or int(os.getenv("MAX_SENTENCE_CHARS", "60"))
    if llm is None:
        llm = _video_llm_json

    out = []
    for ch in chapters:
        sents = split_sentences_ko(ch.get("text", ""))
        longs = [x for x in sents if len(x) > limit]
        if not longs:
            out.append(ch)
            continue

        # 챕터의 긴 문장을 한 번에 보낸다. 문장마다 호출하면 롱폼 1편에 LLM
        # 40회가 나갔다(실측 2026-09-04, 562초). 챕터 단위면 7회면 된다.
        listed = "\n".join(f"- {x}" for x in longs)
        try:
            res = llm(_REPAIR_PROMPT.format(sentences=listed), context="sentence_repair")
            groups = (res or {}).get("repaired") or []
        except Exception as e:
            logger.warning("문장 교정 실패 — 원문 유지: %s", str(e)[:100])
            out.append(ch)
            continue

        # 원문 하나당 교정본 묶음 하나. 개수가 안 맞으면 통째로 버린다 —
        # 짝이 어긋난 채 갖다 붙이면 엉뚱한 문장이 자리를 차지한다.
        fixed: dict[str, list[str]] = {}
        if len(groups) == len(longs):
            for src, grp in zip(longs, groups):
                cand = [x.strip() for x in (grp if isinstance(grp, list) else [grp])
                        if isinstance(x, str) and x.strip()]
                joined = " ".join(cand)
                # 조각별 길이만 보면 안 된다. LLM 이 첫 조각을 쉼표로 끝내면
                # (실측 2026-09-04: "…중도 인출하면요," + "…환수됩니다.")
                # 38자/28자로 각각 통과하지만, 이어 붙이면 문장 분리가 종결부호
                # 기준이라 67자 한 문장으로 되돌아간다. 교정을 "통과" 한 60자
                # 초과 문장이 9개 남아 있던 이유다.
                # 이어 붙인 결과를 다시 분리해 확인한다.
                rejoined_ok = all(len(x) <= limit for x in split_sentences_ko(joined))
                if (cand
                        and all(len(x) <= limit for x in cand)
                        and rejoined_ok
                        and _numbers_in(src) <= _numbers_in(joined)):
                    fixed[src] = cand
                else:
                    logger.info("문장 교정 거부(길이·재결합·숫자 검사 실패) — 원문 유지")
        else:
            logger.warning("문장 교정 응답 개수 불일치(%s vs %s) — 원문 유지",
                           len(groups), len(longs))

        repaired: list[str] = []
        for sent in sents:
            repaired.extend(fixed.get(sent, [sent]))
        c = dict(ch)
        c["text"] = " ".join(repaired)
        out.append(c)
    return out


# 제목에서 자주 붙는 꼬리말. 주제어로는 필요 없다.
_TOPIC_TAIL_RE = re.compile(
    r"(을|를|이|가|은|는)?\s*(확인할|알아야 할|놓치면|제대로|살리는|쓰는|하는)?\s*"
    r"\d*\s*(가지|단계|방법|법|이유|전략|체크리스트|정리|가이드|총정리)\s*$"
)


# 영상 대본은 소리 내어 읽는다. URL·쿼리 파라미터·화면 식별번호는 낭독할 수
# 없다. 실측(2026-09-04) 롱폼에 이런 문장이 나왔다.
#
#   "국세청 세법 가이드(콘텐츠 식별번호 7875, 메뉴 6449)에 따르면요, …" (133자)
#
# 출처 URL 이 프롬프트에 통째로 실려 LLM 이 쿼리 파라미터를 대본에 옮겨 적었다.
# 이 괄호 하나가 "식별번호 낭독", "133자 초장문" 두 지적을 동시에 만들었다.
_URL_RE = re.compile(r"https?://\S+|\bwww\.\S+")
# 괄호 안이 통째로 식별자인 경우만 지운다. "(연 300만원)" 같은 정보는 남긴다.
_ID_PAREN_RE = re.compile(
    r"[\(（][^)）]*?(?:식별번호|메뉴\s*\d|cntntsId|menuNo|mi=)[^)）]*[\)）]"
)
_ID_TOKEN_RE = re.compile(r"\b(?:cntntsId|menuNo|mi)\s*=\s*\d+")


# 종결어미. 방송 대본은 한 어투로 통일돼야 한다 — 비평 LLM 이 "평어체와
# 경어체 혼용" 을 반복 지적했다. 다수 어투를 기준으로 소수를 골라낸다.
_POLITE_END_RE = re.compile(r"(습니다|합니다|됩니다|입니다|바랍니다|시다|세요)$")
_PLAIN_END_RE = re.compile(r"(한다|된다|이다|않다|있다|없다|같다)$")


# 평서체 → 경어체 변환. 어미가 붙는 자리가 정해져 있어 규칙으로 처리된다.
# 긴 목록이 아니라 실측에서 실제로 나온 형태만 넣는다 — 없는 활용을 상상해
# 규칙을 늘리면 오히려 멀쩡한 문장을 건드린다.
_PLAIN_TO_POLITE = [
    (re.compile(r"해야 한다$"), "해야 합니다"),
    (re.compile(r"([가-힣])야 한다$"), r"\1야 합니다"),
    (re.compile(r"안 된다$"), "안 됩니다"),
    (re.compile(r"([가-힣])된다$"), r"\1됩니다"),
    (re.compile(r"때문이다$"), "때문입니다"),
    (re.compile(r"([가-힣])이다$"), r"\1입니다"),
    (re.compile(r"있다$"), "있습니다"),
    (re.compile(r"없다$"), "없습니다"),
    (re.compile(r"같다$"), "같습니다"),
    (re.compile(r"않다$"), "않습니다"),
    (re.compile(r"([가-힣])한다$"), r"\1합니다"),
]


def normalize_ending_style(chapters: list[dict], target: str = "polite") -> list[dict]:
    """종결어미를 한 어투로 맞춘다.

    실측(2026-09-04): 한 챕터가 통째로 평서체(경어 0 : 평서 7)였다. 탐지는
    7건 잡았고 재작성도 돌았는데 고쳐지지 않았다. 어투는 문장 길이처럼
    기계적으로 교정 가능한 문제다 — 지적하고 재생성을 기다릴 게 아니라
    코드로 바꾼다. (2026-09-04)

    의문문·감탄문은 건드리지 않는다. 지금은 경어체(polite)만 지원한다.
    """
    if target != "polite":
        return [dict(c) for c in chapters or []]

    out = []
    for ch in chapters or []:
        c = dict(ch)
        sents = split_sentences_ko(ch.get("text", ""))
        fixed = []
        for sent in sents:
            stripped = sent.rstrip()
            if stripped.endswith(("?", "!")):
                fixed.append(sent)
                continue
            tail = ""
            body = stripped
            while body and body[-1] in ".…\"'":
                tail = body[-1] + tail
                body = body[:-1]
            for pat, rep in _PLAIN_TO_POLITE:
                new = pat.sub(rep, body)
                if new != body:
                    body = new
                    break
            fixed.append(body + (tail or "."))
        c["text"] = " ".join(fixed) if sents else ch.get("text", "")
        out.append(c)
    return out


def strip_unspeakable_deep(data):
    """중첩 구조 안의 문자열에서 낭독 불가 토큰을 지운다.

    strip_unspeakable 을 챕터 텍스트에만 적용했더니 research_pack(13건),
    source_data_points(10건), fallback_visual_plan(2건)에 URL 파라미터가
    그대로 남았다. 비평 LLM 이 "URL 파라미터가 유의미한 수치 데이터처럼
    노출되는 데이터 정제 오류" 라고 지적했다. (2026-09-04)
    """
    if isinstance(data, str):
        return strip_unspeakable(data)
    if isinstance(data, dict):
        return {k: strip_unspeakable_deep(v) for k, v in data.items()}
    if isinstance(data, list):
        return [strip_unspeakable_deep(x) for x in data]
    return data


def find_style_inconsistency(chapters: list[dict], min_ratio: float = 0.15) -> list[str]:
    """섞여 있는 소수 어투 문장을 돌려준다.

    의문문·감탄문은 어투 판정에서 뺀다. 소수 비율이 min_ratio 를 넘으면
    "둘 다 쓰는 대본" 이므로 굳이 지적하지 않는다 — 한쪽이 명백한 실수일 때만
    잡는다. (2026-09-04)
    """
    polite, plain = [], []
    for ch in chapters or []:
        for sent in split_sentences_ko(ch.get("text", "")):
            body = sent.rstrip(".!?…\"' ")
            if sent.rstrip().endswith(("?", "!")):
                continue
            if _POLITE_END_RE.search(body):
                polite.append(sent)
            elif _PLAIN_END_RE.search(body):
                plain.append(sent)

    total = len(polite) + len(plain)
    if total < 4 or not polite or not plain:
        return []
    minority = plain if len(plain) <= len(polite) else polite
    if len(minority) / total > min_ratio:
        return []
    return minority


def strip_unspeakable(text: str) -> str:
    """낭독할 수 없는 토큰을 지운다.

    금액·비율·기간 같은 의미 있는 숫자는 건드리지 않는다 — 식별자 형태만
    골라낸다. 지운 뒤 남는 빈 괄호와 겹친 공백, 조사 앞 공백을 정리한다.
    """
    t = text or ""
    t = _ID_PAREN_RE.sub("", t)
    t = _URL_RE.sub("", t)
    t = _ID_TOKEN_RE.sub("", t)
    t = re.sub(r"[\(（]\s*[\)）]", "", t)          # 빈 괄호
    t = re.sub(r"\s+([,.!?])", r"\1", t)          # 문장부호 앞 공백
    t = re.sub(r"\s{2,}", " ", t)
    return t.strip()


def strip_unspeakable_chapters(chapters: list[dict]) -> list[dict]:
    out = []
    for ch in chapters:
        c = dict(ch)
        c["text"] = strip_unspeakable(ch.get("text", ""))
        out.append(c)
    return out


def topic_keyword(title: str, max_chars: int = 12) -> str:
    """제목에서 짧은 주제어를 뽑는다.

    ensure_narrative_beats 가 문구에 주제를 넣는데, 여기에 제목 전체를 주면
    긴 문장이 세 곳에 그대로 박힌다(실측 2026-09-04).

        "ISA 만기 60일 놓쳤을 때 확인할 4가지, 끝까지 보면…"
        "다만 ISA 만기 60일 놓쳤을 때 확인할 4가지에서 전제가 달라지면…"

    비평 LLM 이 "Reference Title 이 기계식으로 삽입됨" 이라고 지적했다.
    고정 문구를 없앴더니 이번엔 제목이 그 자리를 차지한 것이다.
    앞쪽 명사구만 남겨 짧게 만든다.
    """
    t = (title or "").strip()
    if not t:
        return "이 주제"
    # 부제 분리: "본제목? 부제" / "본제목: 부제" / "본제목 — 부제"
    t = re.split(r"[?:—–]|\s-\s", t)[0].strip()
    t = _TOPIC_TAIL_RE.sub("", t).strip()
    if not t:
        return "이 주제"
    if len(t) <= max_chars:
        return t
    # 어절 단위로 앞에서부터 담는다 — 글자 중간에서 끊지 않는다.
    words, acc = t.split(), []
    for w in words:
        cand = " ".join(acc + [w])
        if acc and len(cand) > max_chars:
            break
        acc.append(w)
    kw = " ".join(acc) if acc else t[:max_chars]
    return _strip_trailing_particle(kw)


# 뒤에 붙은 조사만 떼어낸다. 어절 단위로 자르면 "적립식 투자에서" 처럼 조사가
# 딸려 오고, 뒤에 다시 조사를 붙이면 "적립식 투자에서의 전체 계산" 이 된다.
# 조사를 떼고 남는 부분이 2글자 이상일 때만 자른다 — "국가" 의 "가" 처럼
# 단어 일부를 조사로 오인해 훼손하는 것을 막는다.
_PARTICLE_RE = re.compile(r"(에서|에게|으로|에|을|를|은|는|이|가|와|과|의|도)$")


def _strip_trailing_particle(text: str) -> str:
    words = (text or "").split()
    if not words:
        return text
    last = words[-1]
    stripped = _PARTICLE_RE.sub("", last)
    if stripped and stripped != last and len(stripped) >= 2:
        words[-1] = stripped
    return " ".join(words)


def _josa(word: str, with_batchim: str, without: str) -> str:
    """받침에 맞는 조사를 고른다.

    문구를 변형하면서 "수익률는", "이전는" 이 나왔다. 주제어가 매번 달라지는
    이상 조사도 같이 골라야 한다. (2026-09-04)
    """
    if not word:
        return without
    ch = word[-1]
    if "가" <= ch <= "힣":
        return with_batchim if (ord(ch) - 0xAC00) % 28 else without
    # 숫자·영문으로 끝나면 발음 기준으로 판단하기 어렵다 — 받침 없는 쪽이 무난하다.
    return without


def ensure_narrative_beats(chapters: list[dict], topic: str = "", lang: str = "ko") -> list[dict]:
    """훅 유인·반론·CTA 가 없으면 채우되, 문구에 그 대본의 주제를 담는다.

    예전에는 세 문장을 고정 문자열로 갖다 붙였다.

        "끝까지 보면, 데이터가 어디서 갈리는지 알게 됩니다."
        "다만 이 관점이 틀릴 수 있는 경우는, 실적과 금리 변수가 동시에
         뒤집히는 구간입니다."
        "전체 데이터 해석은 블로그와 본문 링크에서 이어서 확인할 수 있습니다."

    그래서 ISA 세금 대본에 "실적과 금리 변수" 가 나왔다. LLM 이 few-shot 을
    복사한 줄 알았는데 코드가 직접 넣고 있었다. 비평 LLM 이 매번 "주제와
    동떨어진 기계적 템플릿" 이라고 지적했고 editorial_score 를 깎았다.

    주입을 통째로 없애면 훅 유인·반론·CTA 가 빠질 수 있으므로, 없을 때만
    채우고 문구는 주제어를 넣어 매 대본마다 달라지게 한다. (2026-09-04)
    """
    if not chapters:
        return chapters

    out = [dict(c) for c in chapters]
    subject = topic_keyword(topic)
    joined = " ".join(c.get("text", "") for c in out)

    # 주제어만 갈아끼우면 문장 틀이 매번 같아 "기계식 템플릿" 으로 읽힌다.
    # 주제 해시로 변형을 고른다 — 무작위가 아니라 결정적이어야 캐시 비교가
    # 성립한다. (2026-09-04)
    pick = int(hashlib.sha1(subject.encode("utf-8")).hexdigest(), 16)

    if not any(k in out[0].get("text", "") for k in ("끝까지", "마지막까지")):
        hooks = [
            f"{subject}{_josa(subject, '은', '는')} 조건에 따라 답이 갈립니다. 어디서 갈리는지 끝까지 보시죠.",
            f"{subject}, 여기서 한 가지만 잘못 알아도 손해를 봅니다. 끝까지 보시죠.",
            f"{subject}, 숫자 하나만 바뀌어도 결론이 달라집니다. 마지막까지 함께 보시죠.",
            f"{subject}에서 사람들이 가장 많이 놓치는 지점을 끝까지 짚어보겠습니다.",
            f"{subject}{_josa(subject, '을', '를')} 판단하는 기준이 뭔지, 끝까지 보시면 정리됩니다.",
        ]
        out[0]["text"] = f"{out[0].get('text', '')} {hooks[pick % len(hooks)]}".strip()

    if "틀릴 수 있" not in joined and len(out) >= 2:
        i = -2
        counters = [
            f"물론 {subject}의 전제가 달라지면 이 결론도 틀릴 수 있습니다.",
            f"다만 세법이나 상품 구조가 바뀌면 {subject}의 답도 틀릴 수 있습니다.",
            f"{subject}{_josa(subject, '은', '는')} 개인 상황에 따라 반대 결론이 나올 수도 있습니다.",
            f"반대로 조건이 맞지 않으면 {subject}의 이점은 사라집니다.",
            f"여기서 든 가정이 본인과 다르다면 {subject}의 판단도 달라집니다.",
        ]
        out[i]["text"] = f"{out[i].get('text', '')} {counters[pick % len(counters)]}".strip()

    last = out[-1]
    if "블로그" not in last.get("text", ""):
        ctas = [
            f"{subject} 계산 과정은 블로그에 표로 정리해뒀습니다.",
            f"{subject}의 근거 자료와 계산기는 블로그에서 확인하세요.",
            f"숫자를 직접 넣어보고 싶으시면 블로그 글을 참고하시면 됩니다.",
            f"{subject}{_josa(subject, '을', '를')} 사례별로 나눠 정리한 글이 블로그에 있습니다.",
            f"더 자세한 조건별 정리는 블로그 글에 있습니다.",
        ]
        last["text"] = f"{last.get('text', '')} {ctas[pick % len(ctas)]}".strip()

    return out


def retime_chapters(chapters: list[dict], lang: str = "ko") -> list[dict]:
    """챕터 start_sec 을 실제 낭독 시간 누적으로 다시 계산한다.

    LLM 이 주는 start_sec 은 균등 분할 추정값이라 실제와 어긋난다. 실측
    (2026-09-03)에서 600s 로 표기된 챕터가 실제로는 298s 에 시작했다. 이 값이
    영상 설명란의 챕터 링크가 되므로 시청자가 클릭하면 엉뚱한 데로 간다.

    이건 LLM 이 알 수 없는 값이다 — 낭독 시간은 텍스트가 확정된 뒤에야 나온다.
    검증으로 잡아 재작성시키면 고칠 수 없는 것을 두고 루프만 돈다. 코드로
    덮어쓴다. (2026-09-03)
    """
    out, acc = [], 0.0
    for ch in chapters:
        c = dict(ch)
        c["start_sec"] = int(acc)
        out.append(c)
        acc += estimate_narration_sec(ch.get("text", ""), lang)
    return out


def _normalize_chapters(chapters: list[dict], defaults: list[tuple[int, str]]) -> list[dict]:
    normalized = []
    for idx, chapter in enumerate(chapters):
        start_sec = chapter.get("start_sec")
        if start_sec is None:
            start_sec = defaults[min(idx, len(defaults) - 1)][0]
        title = chapter.get("title") or defaults[min(idx, len(defaults) - 1)][1]
        normalized.append(
            {
                "start_sec": start_sec,
                "title": title,
                "text": chapter.get("text", "").strip(),
                "chart": chapter.get("chart"),
            }
        )
    return normalized


def _postprocess_long_script(
    result: dict,
    title: str,
    blog_url: str,
    lang: str,
    source_data_points: list[dict] | None = None,
    quality_report: dict | None = None,
) -> dict:
    replacements = {
        "제가": "이 분석에서는",
        "저는": "이 분석은",
        "나는": "이 관점은",
        "내가": "이 분석이",
        "결론적으로": "그러니까 핵심은",
        "다음과 같이": "이렇게 보면 됩니다",
        "앞서 살펴본 바와 같이": "방금 본 흐름처럼",
        "살펴보겠습니다": "같이 보죠",
        "본 분석은": "이 분석은",
        "확인됩니다": "보입니다",
        "관찰됩니다": "나옵니다",
        "명시됩니다": "나와 있습니다",
    }

    defaults = [
        (0, "Hook"),
        (30, "왜 문제인가"),
        (90, "데이터 근거"),
        (240, "반전 포인트"),
        (360, "실전 적용"),
        (480, "리스크"),
        (600, "정리와 CTA"),
    ]
    result["chapters"] = _normalize_chapters(result.get("chapters", []), defaults)
    # 낭독할 수 없는 토큰(URL·식별번호)을 먼저 걷어낸다. 이걸 남긴 채 문장을
    # 쪼개면 식별번호가 든 조각이 그대로 남는다 — 실측에서 이 괄호 하나가
    # "식별번호 낭독"과 "133자 초장문" 두 지적을 동시에 만들었다.
    result["chapters"] = strip_unspeakable_chapters(result["chapters"])
    # 긴 문장을 쪼갠다. 프롬프트로는 지켜지지 않아(실측: 문장 30%가 60자
    # 초과) 파이프라인이 강제한다. 텍스트가 바뀌므로 낭독 시간 계산보다 앞선다.
    if os.getenv("SENTENCE_REPAIR", "1") == "1":
        result["chapters"] = repair_long_sentences(result["chapters"], lang)
    # 실제 낭독 시간으로 챕터 시각을 확정한다. LLM 의 start_sec 은 균등 분할
    # 추정이라 설명란 챕터 링크가 어긋난다(실측: 표기 600s → 실제 298s).
    result["chapters"] = retime_chapters(result["chapters"], lang)
    for chapter in result["chapters"]:
        chapter["text"] = _replace_for_tts(chapter.get("text", ""), replacements)

    # 훅 유인·반론·CTA 를 채우되 문구에 주제를 담는다. 예전에는 고정 문자열을
    # 갖다 붙여 ISA 세금 대본에 "실적과 금리 변수" 가 나왔고, 비평 LLM 이 매번
    # "주제와 동떨어진 기계적 템플릿" 이라고 지적했다. (2026-09-04)
    result["chapters"] = ensure_narrative_beats(result["chapters"], topic=title, lang=lang)
    # 어투 통일은 문구 주입 뒤에 돌려야 주입된 문장까지 함께 맞춰진다.
    result["chapters"] = normalize_ending_style(result["chapters"], target="polite")
    # 대본 외 산출물(research_pack, visual_beats 등)에도 URL 파라미터가 남는다.
    for _key in ("research_pack", "visual_beats", "fallback_visual_plan", "source_data_points"):
        if _key in result:
            result[_key] = strip_unspeakable_deep(result[_key])

    result["format"] = "longform_broadcast"
    result["hook_text"] = result["chapters"][0]["text"] if result["chapters"] else title
    result["cta_text"] = result["chapters"][-1]["text"] if result["chapters"] else title
    result["visual_beats"] = _build_visual_beats(result, source_data_points=source_data_points)
    result["fallback_visual_plan"] = _build_fallback_visual_plan(
        result, title, blog_url, is_short=False, source_data_points=source_data_points
    )
    result["quality_report"] = quality_report or {"score": 0, "issues": [], "regenerated": False}
    result["source_data_points"] = source_data_points or []
    return result


def _postprocess_short_script(
    result: dict,
    long_title: str,
    blog_url: str,
    lang: str,
    source_data_points: list[dict] | None = None,
    quality_report: dict | None = None,
) -> dict:
    replacements = {
        "제가": "이 포인트는",
        "저는": "핵심은",
        "나는": "이 관점은",
        "내가": "이 분석이",
        "결론적으로": "핵심은",
    }
    # 챕터 제목은 화면 자막이 아니라 내부 구획 라벨이지만, 부족한 챕터를 채울 때
    # 그대로 들어간다. non-ko 대본에 한국어가 섞이지 않게 언어를 따른다.
    defaults = [
        (0, "Hook"),
        (3, "핵심" if lang == "ko" else "Body"),
        (50, "CTA"),
    ]
    result["chapters"] = _normalize_chapters(result.get("chapters", []), defaults)
    for chapter in result["chapters"]:
        chapter["text"] = _replace_for_tts(chapter.get("text", ""), replacements)

    if len(result["chapters"]) < 3:
        while len(result["chapters"]) < 3:
            idx = len(result["chapters"])
            start_sec, title = defaults[idx]
            result["chapters"].append({"start_sec": start_sec, "title": title, "text": "", "chart": None})

    hook, body, cta = result["chapters"][0], result["chapters"][1], result["chapters"][2]

    # 아래 보정 문구는 전부 한국어 하드코딩이다. lang 인자를 받아놓고 쓰지 않아서
    # 영어 대본에도 "끝까지 보면, ..." 이 그대로 붙었다(Codex 리뷰 지적).
    # 다른 언어는 LLM 출력을 그대로 둔다 — 섞인 대본보다 낫다.
    if lang != "ko":
        return _finalize_short_script(result, long_title, blog_url, source_data_points, quality_report)

    primary_point = source_data_points[0] if source_data_points else {}
    secondary_point = source_data_points[min(1, len(source_data_points) - 1)] if source_data_points else {}
    risk_point = source_data_points[-1] if source_data_points else {}
    if "숫자" not in hook["text"] and not _pick_key_numbers(hook["text"], limit=1):
        hook_seed = primary_point.get("value") or "핵심 숫자 하나"
        hook["text"] = f"{hook_seed}. {hook['text']} 핵심 숫자 하나만 먼저 보면, 판단 기준이 확 달라집니다.".strip()
    if "끝까지 보면" not in hook["text"]:
        hook["text"] = f"{hook['text']} 끝까지 보면, 이 숫자의 함정까지 한 번에 정리됩니다.".strip()
    source_body = []
    if primary_point:
        source_body.append(
            f"{primary_point.get('label', '핵심 데이터')}는 {primary_point.get('spoken_value') or primary_point.get('display_value') or primary_point.get('value', '')}입니다. "
            f"{primary_point.get('anchor_sentence') or primary_point.get('context', '')}"
        )
    if secondary_point and secondary_point != primary_point:
        source_body.append(
            f"여기에 {secondary_point.get('label', '두 번째 포인트')} {secondary_point.get('spoken_value') or secondary_point.get('display_value') or secondary_point.get('value', '')}를 같이 보면, "
            f"{secondary_point.get('anchor_sentence') or secondary_point.get('context', '')}"
        )
    if risk_point and risk_point not in (primary_point, secondary_point):
        source_body.append(
            f"다만 리스크는 {risk_point.get('spoken_value') or risk_point.get('display_value') or risk_point.get('value', '')} 쪽입니다. "
            f"{risk_point.get('anchor_sentence') or risk_point.get('context', '')}"
        )
    source_body_text = " ".join(_pick_focus_line(line, limit=110) for line in source_body if line.strip())
    if source_body_text:
        body["text"] = source_body_text.strip()
    elif len(" ".join(ch["text"] for ch in result["chapters"])) < 220:
        body["text"] = (
            f"{body['text']} 시장에서는 단순한 방향성만 보지만, 실제로는 수익률과 변동성, "
            "그리고 리스크 구간을 같이 봐야 이 숫자의 의미가 선명해집니다. "
            "특히 최근 1년 수익률 하나만 볼 게 아니라, 낙폭이 얼마나 깊었는지도 함께 봐야 "
            "숫자가 과장인지 아닌지 구분할 수 있습니다."
        ).strip()
    if "전체 분석" not in cta["text"]:
        cta_seed = risk_point.get("spoken_value") or risk_point.get("display_value") or risk_point.get("value") or risk_point.get("label") or "변동성 구간"
        # "본 영상"(롱폼)은 실측 조회수 0~2회짜리 죽은 목적지다. 설명문 링크와
        # 목적지를 맞춘다 — 구독이 유일하게 복리로 쌓이는 전환이다.
        cta["text"] = f"{cta_seed}까지 정리한 전체 분석은 설명란 링크에, 매일 받아보려면 구독을 눌러주세요.".strip()

    return _finalize_short_script(result, long_title, blog_url, source_data_points, quality_report)


def _finalize_short_script(
    result: dict,
    long_title: str,
    blog_url: str,
    source_data_points: list[dict] | None,
    quality_report: dict | None,
) -> dict:
    """언어와 무관한 마무리 — 제목, 비주얼 플랜, 메타데이터."""
    hook, cta = result["chapters"][0], result["chapters"][2]
    title = result.get("title", long_title[:50]).strip()
    if "#shorts" not in title.lower():
        title = f"{title} #shorts"
    result["title"] = title
    result["format"] = "shorts_reveal"
    result["hook_text"] = hook["text"]
    result["cta_text"] = cta["text"]
    result["visual_beats"] = _build_visual_beats(result, source_data_points=source_data_points)
    result["fallback_visual_plan"] = _build_fallback_visual_plan(
        result, long_title, blog_url, is_short=True, source_data_points=source_data_points
    )
    result["quality_report"] = quality_report or {"score": 0, "issues": [], "regenerated": False}
    result["source_data_points"] = source_data_points or []
    return result


def _format_source_points(source_data_points: list[dict]) -> str:
    if not source_data_points:
        return "  - (핵심 데이터 포인트 없음)"
    return "\n".join(
        f"  - {point.get('label', '포인트')}: {point.get('display_value') or point.get('value', '')}"
        f" / priority={point.get('priority', 'body')}"
        f" / confidence={point.get('confidence', 'inferred')}"
        f" / {point.get('anchor_sentence') or point.get('context', '')}"
        for point in source_data_points[:6]
    )


def _extract_claims_pass(body_text: str, source_data_points: list, lang: str) -> list:
    """Pass 1: extract 5 verifiable claims from blog body. Each must cite an exact number."""
    prompt = f"""아래 블로그 본문과 원본 데이터에서 방송 스크립트에 쓸 수 있는 핵심 클레임 5개를 추출하세요.
반드시 원본 데이터에 있는 숫자만 인용하세요.

[원본 데이터 포인트]
{json.dumps(source_data_points, ensure_ascii=False)}

[블로그 본문]
{body_text[:3000]}

[출력: 순수 JSON만]
[
  {{"claim": "클레임 요약", "exact_number": "원본에서 가져온 숫자+단위", "evidence": "근거 문장", "chapter_hint": "hook|frame|evidence|contrarian|risk|action|cta"}},
  ...
]"""
    try:
        raw = _video_llm_json(prompt, "claims_pass")
        if isinstance(raw, list):
            return raw[:5]
        return []
    except Exception as e:
        logger.warning("[claims_pass] 실패, 단일 패스 폴백: %s", e)
        return []


def _build_long_script_prompt(data_pack: dict, lang: str, locked_claims: list | None = None) -> str:
    title = data_pack["title"]
    body_excerpt = data_pack["body_excerpt"]
    chart_list = "\n".join(f"  · {c}" for c in data_pack["chart_paths"][:7]) or "  · (차트 없음)"
    source_points = _format_source_points(data_pack.get("source_data_points", []))
    headings = "\n".join(f"  - {h}" for h in data_pack.get("headings", [])[:6]) or "  - (소제목 없음)"
    risk_points = "\n".join(f"  - {line}" for line in data_pack.get("risk_points", [])[:3]) or "  - (리스크 포인트 없음)"
    research_pack = json.dumps(data_pack.get("research_pack", {}), ensure_ascii=False, indent=2)
    forbidden = '"매수하세요", "사야 한다", "추천", "투자 권유", "Buy", "Sell", "지금 사도 될까"'
    if lang != "ko":
        forbidden = '"Buy now", "Should you buy", "Recommend", "Invest now"'

    locked_block = ""
    if locked_claims:
        locked_block = "\n[Locked Claims — 이 숫자만 사용하세요. 목록에 없는 숫자 발명 금지]\n" + "\n".join(
            f"  - {c.get('claim','')} | 숫자: {c.get('exact_number','')} | 챕터: {c.get('chapter_hint','')}"
            for c in locked_claims
        ) + "\n"

    broker_block = build_broker_prompt_block(lang)

    return f"""당신은 한국 재테크 유튜브 톱티어 크리에이터입니다.
모델 톤: 테이버 / 김단테 / 전인구 — 친구가 옆에서 차분하게 설명해주는 voice.
한 문장에 한 가지 메시지만. 절대 academic / 보고서 톤 금지.
{broker_block}
아래 블로그 포스트를 10~15분 롱폼 대사 스크립트로 변환하세요.

[Blog Title]
{title}

[Blog Body Excerpt]
{body_excerpt}

[Video Data Pack]
{source_points}

[Headings]
{headings}

[Risk / Counterpoints]
{risk_points}

[Research Pack]
{research_pack}

[Available Charts]
{chart_list}
{locked_block}
[Narrative Arc — 7 chapters fixed]
1. Hook (0-30s): 첫 문장 안에 구체 숫자 1개. "끝까지 보면 [구체 베네핏]" 약속 포함.
2. 문제 제기 (30-90s): 이 숫자가 왜 보통 사람한테 문제가 되는가.
3. 데이터 근거 (90-240s): Locked Claims 숫자 3개를 차례로 풀이.
4. 반전 포인트 (240-360s): 시장 통념과 다른 한 가지 — "그런데 진짜 문제는…"
5. 실전 적용 (360-480s): "내 계좌에서 어떻게 적용?" — 구체 시나리오 1개.
6. 리스크 (480-600s): "이 관점이 틀릴 수 있는 경우"를 솔직하게.
7. 정리와 CTA (600-720s): 핵심 1줄 요약 + 블로그 링크 안내.

[Voice Rules]
- "~입니다" / "~인데요" / "~죠" 자연스럽게 섞기.
- 한 문장 60자 이하. 두 문장 연속 길면 짧은 문장 끼우기.
- "여러분" 호칭 OK, 1인칭("제가/저는") 금지.
- 숫자 강조 시: "이게 진짜 핵심인데", "여기서 한 번 멈춰서 보면" 같은 구어 마커.
- 챕터마다 "근데/그런데/사실은" 같은 전환 단어로 시작 가능.

[Forbidden phrases]
"다음과 같이", "결론적으로", "앞서 살펴본 바와 같이", "~를 살펴보겠습니다", "본 분석은", "확인됩니다", "관찰됩니다"

[CRITICAL RULES]
- Output language: {"한국어" if lang == "ko" else "English"}
- 숫자 근거는 위 Video Data Pack과 Locked Claims를 우선 활용
- Research Pack의 claims/counterpoints/visual_scenes를 각 챕터에 반영
- 각 챕터는 말뿐인 설명이 아니라 화면에 표시할 데이터/리스크/타임라인 단서를 포함
- 절대 금지 표현: {forbidden}
- 마지막 1분: 핵심 요약 + 실행 포인트 + 블로그 링크 CTA

[Output: pure JSON only, no markdown]
{{
  "title": "60자 이내 SEO 제목",
  "description": "1500자 이내 설명란",
  "tags": ["태그1", "태그2"],
  "chapters": [
    {{"start_sec": 0, "title": "Hook", "text": "...", "chart": null}},
    {{"start_sec": 30, "title": "왜 문제인가", "text": "...", "chart": null}},
    {{"start_sec": 90, "title": "데이터 근거", "text": "...", "chart": "/images/.../chart.png"}},
    {{"start_sec": 240, "title": "반전 포인트", "text": "...", "chart": null}},
    {{"start_sec": 360, "title": "실전 적용", "text": "...", "chart": null}},
    {{"start_sec": 480, "title": "리스크", "text": "...", "chart": null}},
    {{"start_sec": 600, "title": "정리와 CTA", "text": "...", "chart": null}}
  ],
  "mid_roll_marks_sec": [240, 480, 720],
  "total_duration_sec": 720,
  "hashtags": ["#ETF", "#투자분석"]
}}"""


def _build_short_script_prompt(long_script: dict, blog_url: str, lang: str = "ko", locked_claims: list | None = None) -> str:
    long_title = long_script.get("title", "")
    source_points = _format_source_points(long_script.get("source_data_points", []))
    forbidden = '"매수하세요", "사야 한다", "추천", "투자 권유", "Buy", "Sell"'
    # 아래 지시문은 영어지만 결과물은 lang 언어여야 한다. 한국어 고정 문구를
    # 요구하면 영어 대본에 한국어가 섞이고, 검증기가 그 문구를 다시 요구해
    # 정상 영어 대본이 재작성 루프를 돈다(Codex 리뷰 2차 지적).
    _cta_phrase = 'CTA 문장에 "전체 분석" 이라는 표현을 포함하세요.'
    if lang != "ko":
        forbidden = '"Buy now", "Recommend"'
        _cta_phrase = f"Write every chapter's text in {lang}."

    locked_block = ""
    if locked_claims:
        locked_block = "\n[Locked Claims — 이 숫자만 사용하세요. 목록에 없는 숫자 발명 금지]\n" + "\n".join(
            f"  - {c.get('claim','')} | 숫자: {c.get('exact_number','')} | 챕터: {c.get('chapter_hint','')}"
            for c in locked_claims
        ) + "\n"

    broker_block = build_broker_prompt_block(lang)

    _max_sec = int(os.getenv("SHORT_DURATION_SEC", "60"))
    _budget = narration_char_budget(_max_sec, lang)

    return f"""You are creating a {_max_sec}-second YouTube SHORTS script from exact data points.
{broker_block}
[Long-form Title]
{long_title}

[Source Data Points]
{source_points}

[Long-form URL]
{blog_url}
{locked_block}
[CRITICAL RULES]
- Output language: {"한국어" if lang == "ko" else "English"}
- **HARD LIMIT: total narration across all chapters must be at most {_budget} characters.**
  This is a spoken-length budget, not a style preference. {_max_sec}s of narration in this
  language fits ~{_budget} characters. Anything longer is cut off mid-sentence and the CTA
  never plays. Count characters and stay under the limit. Cut content, do not compress wording.
- Use at least two confidence=exact data points verbatim via display_value or spoken_value.
- **Sentence 1 (first 3 seconds) must open a curiosity gap, not read a price.**
  Half of all viewers leave within 3 seconds, so this sentence decides the video.
  Good: a counterintuitive claim, a reversal, or a question the number will answer.
  Bad: "X is trading at $Y right now." — a routine quote gives nobody a reason to stay.
  The exact numbers belong in sentence 2 onward, where they pay off the tension.
- Sentence 2: the exact number that grounds the claim in sentence 1.
- Sentence 3: one interpretation of that number.
- Then: one risk or reversal.
- Final sentence: an information CTA pointing at the description link, plus a subscribe ask.
  {_cta_phrase}
- Do not add facts that are absent from Source Data Points.
- 절대 금지: {forbidden}

[Output: pure JSON only]
{{
  "title": "shorts title, max 60 chars, must contain #shorts",
  "description": "shorts description",
  "tags": ["tag"],
  "chapters": [
    {{"start_sec": 0, "title": "Hook", "text": "0-3s hook", "chart": null}},
    {{"start_sec": 3, "title": "Body", "text": "3-50s body", "chart": "/images/.../chart.png"}},
    {{"start_sec": 50, "title": "CTA", "text": "50-60s close", "chart": null}}
  ],
  "mid_roll_marks_sec": [],
  "total_duration_sec": 60,
  "hashtags": ["#shorts", "#ETF분석"]
}}"""


def _video_llm_json(prompt: str, context: str) -> dict:
    """Call LLM for video JSON — OpenRouter HTTP API 우선, 실패 시 CLI 폴백."""
    if LLM_VIDEO_BACKEND == "openrouter":
        try:
            logger.info("[%s] LLM_START backend=openrouter model=%s", context, VIDEO_LLM_MODEL)
            raw = _call_openrouter(prompt)
            logger.info("[%s] LLM_END backend=openrouter response_len=%d", context, len(raw))
            return _parse_json_response(raw, context)
        except Exception as exc:
            logger.warning("[%s] OpenRouter 실패, CLI 폴백: %s", context, exc)

    # CLI 폴백 (기존 _call_llm 경로)
    use_think = _VIDEO_THINK_MODE in {"script", "video", "all", "true", "1", "yes"}
    if use_think:
        try:
            logger.info("[%s] LLM_START backend=cli think=True", context)
            raw = _call_llm(prompt, think=True)
            logger.info("[%s] LLM_END backend=cli response_len=%d", context, len(raw))
            return _parse_json_response(raw, context)
        except Exception as exc:
            logger.warning("[%s] think mode JSON 실패, no-think 재시도: %s", context, exc)
    logger.info("[%s] LLM_START backend=cli think=False", context)
    raw = _call_llm(prompt, think=False)
    logger.info("[%s] LLM_END backend=cli response_len=%d", context, len(raw))
    return _parse_json_response(raw, context)


def _rewrite_short_part(script: dict, data_pack: dict, blog_url: str, part: str, critique: dict) -> dict:
    prompt = f"""Rewrite only the {part} part of this Korean shorts script.
Return the full JSON script with all other parts preserved.

[Source Data Points]
{_format_source_points(data_pack.get("source_data_points", []))}

[Current Script JSON]
{json.dumps(script, ensure_ascii=False)}

[Critique]
{json.dumps(critique, ensure_ascii=False)}

[Rules]
- Use exact display_value or spoken_value from Source Data Points.
- Hook must contain one exact number and "끝까지 보면".
- Body must contain two exact data points and one interpretation.
- CTA must contain "전체 분석" and one risk or action data point.

[Output JSON]
{json.dumps(script, ensure_ascii=False)}"""
    return _video_llm_json(prompt, "short_video_part_rewrite")


def _rewrite_weak_parts(script: dict, critique: dict, data_pack: dict, blog_url: str, script_kind: str) -> dict:
    if script_kind != "short":
        return script
    issues_text = " ".join(critique.get("issues", []) + critique.get("must_fix", []))
    parts = []
    if any(token in issues_text for token in ("훅", "hook", "Hook")):
        parts.append("hook")
    if any(token in issues_text for token in ("숫자", "근거", "body", "본문", "데이터")):
        parts.append("body")
    if any(token in issues_text for token in ("CTA", "cta", "클릭", "마지막")):
        parts.append("cta")
    for part in parts[:2]:
        script = _rewrite_short_part(script, data_pack, blog_url, part, critique)
    return script


def _critique_script(script: dict, data_pack: dict, lang: str, script_kind: str, verify_issues: list[str] | None = None) -> dict:
    verify_block = "\n".join(f"- {issue}" for issue in (verify_issues or [])) or "- (없음)"
    prompt = f"""You are reviewing a {"long-form" if script_kind == "long" else "short-form"} Korean finance video script.
Score it strictly and return JSON only.

[Reference Title]
{data_pack.get("title", "")}

[Source Data Points]
{_format_source_points(data_pack.get("source_data_points", []))}

[Current Script JSON]
{json.dumps(script, ensure_ascii=False)}

[Automatic Verification Issues]
{verify_block}

[Review Criteria]
- hook 흡입력
- 숫자 근거의 선명함
- 반론/리스크 존재
- 1인칭/교과서 문체 제거
- CTA 강도
- 한국어 방송형 리듬감
- source data point 직접 활용 비율

[Output JSON]
{{
  "score": 0,
  "strengths": ["..."],
  "issues": ["..."],
  "must_fix": ["..."],
  "regenerate": true,
  "summary": "한 줄 총평"
}}"""
    try:
        critique = _video_llm_json(prompt, f"{script_kind}_video_critique")
    except Exception:
        critique = {}
    critique.setdefault("score", 0 if verify_issues else 70)
    critique.setdefault("strengths", [])
    critique.setdefault("issues", verify_issues or [])
    critique.setdefault("must_fix", verify_issues or critique.get("issues", []))
    critique.setdefault("regenerate", bool(critique.get("must_fix")))
    critique.setdefault("summary", "자동 비평 결과")
    return critique


def _rewrite_script(
    script: dict,
    critique: dict,
    data_pack: dict,
    blog_url: str,
    lang: str,
    script_kind: str,
) -> dict:
    prompt = f"""Rewrite the {"long-form" if script_kind == "long" else "short-form"} script below.
Return JSON only and preserve the same schema.

[Reference Title]
{data_pack.get("title", "")}

[Source Data Points]
{_format_source_points(data_pack.get("source_data_points", []))}

[Current Script JSON]
{json.dumps(script, ensure_ascii=False)}

[Critique]
{json.dumps(critique, ensure_ascii=False)}

[Required Fixes]
- Apply every must_fix item
- Keep Korean broadcast tone
- Keep 3rd-person analyst voice
- Keep CTA linked to: {blog_url}
- For long-form, ensure a distinct risk/counterpoint section
- For shorts, use at least two exact source data points and do not invent absent facts

[Output JSON]
{{
  "title": "...",
  "description": "...",
  "tags": ["..."],
  "chapters": [{{"start_sec": 0, "title": "Hook", "text": "...", "chart": null}}],
  "mid_roll_marks_sec": [],
  "total_duration_sec": 60,
  "hashtags": ["#shorts"]
}}"""
    return _video_llm_json(prompt, f"{script_kind}_video_rewrite")


def _count_exact_points_used(script: dict) -> int:
    combined = " ".join(ch.get("text", "") for ch in script.get("chapters", []))
    used = 0
    for point in script.get("source_data_points", []):
        if point.get("confidence") != "exact":
            continue
        candidates = [
            point.get("display_value", ""),
            point.get("spoken_value", ""),
            point.get("value", ""),
        ]
        for token in _pick_key_numbers(point.get("display_value", "") + " " + point.get("value", ""), limit=4):
            candidates.append(token)
            candidates.append(_spoken_value(token))
        if any(candidate and candidate in combined for candidate in candidates):
            used += 1
    return used


# 위반 등급. 예전에는 모든 verify_issue 를 일률적으로 10점씩 깎고 최대 40점에서
# 멈췄다. 문장이 63자인 것과 금융 권유 표현을 쓴 것이 같은 무게였고, 4건이면
# 이미 상한이라 그 뒤로는 아무리 나빠져도 점수가 같았다. 반대로 문장 길이만
# 5건 어겨도 60점이 상한이라 사실 오류가 없는 대본이 목표 90점에 닿지 못했다.
# 실측(2026-09-03) 롱폼이 정확히 그 경우였다 — 개선해도 안 움직이는 지표는
# 나침반이 못 된다. (2026-09-04)
#
# 등급 판정은 문자열 매칭이라 규칙 문구를 바꾸면 여기도 함께 고쳐야 한다.
# 분류에 없는 위반은 medium 으로 떨어뜨린다 — 새 규칙이 조용히 0점 감점이
# 되는 것보다 낫다.
_ISSUE_SEVERITY: list[tuple[tuple[str, ...], str]] = [
    # 규제·사실 — 이게 있으면 발행하면 안 된다
    (("금융 권유",), "critical"),
    # 신뢰를 깎는 문제
    (("1인칭 표현", "레거시 페르소나", "리스크 파트 부족", "핵심 숫자 부족",
      "너무 짧음", "너무 김"), "major"),
    # 읽기 흐름
    (("교과서 문체", "CTA 약함", "시청 유인 문구 부족", "종결어미 혼용"), "medium"),
    # 자동 교정이 가능한 것들 — 크게 벌하지 않는다
    (("문장 과장", "마크다운 누출", "타임스탬프 불일치"), "minor"),
]

_SEVERITY_PENALTY = {"critical": 25, "major": 8, "medium": 4, "minor": 1}

# 카테고리별 상한. 한 종류가 점수를 독식하지 못하게 막는다.
_SEVERITY_CAP = {"critical": 60, "major": 30, "medium": 12, "minor": 8}


def classify_issue(issue: str) -> str:
    """검증 이슈 문구를 등급으로 분류한다."""
    text = issue or ""
    for keys, sev in _ISSUE_SEVERITY:
        if any(k in text for k in keys):
            return sev
    return "medium"


def _severity_penalty(issues: list[str]) -> int:
    """등급별로 감점하되 카테고리 상한을 적용한다."""
    per: dict[str, int] = {}
    for issue in issues:
        sev = classify_issue(issue)
        per[sev] = per.get(sev, 0) + _SEVERITY_PENALTY[sev]
    return sum(min(v, _SEVERITY_CAP[k]) for k, v in per.items())


def _score_rules(script: dict, verify_issues: list[str]) -> tuple[int, list[str]]:
    issues = list(verify_issues)
    chapters = script.get("chapters", [])
    combined = " ".join(ch.get("text", "") for ch in chapters)
    is_short = script.get("format") == "shorts_reveal"
    available_exact = sum(1 for point in script.get("source_data_points", []) if point.get("confidence") == "exact")
    required_exact = 2 if is_short else 4
    required_exact = min(required_exact, available_exact) if available_exact else 0
    used_exact = _count_exact_points_used(script)

    if required_exact and used_exact < required_exact:
        issues.append(f"exact 데이터 직접 인용 부족: {used_exact}/{required_exact}")
    if is_short and len(chapters) >= 3:
        if len(_split_sentences(chapters[1].get("text", ""))) > 4:
            issues.append("쇼츠 본문 문장 수 과다")
    if len(chapters) >= 1 and not script.get("hook_text"):
        issues.append("hook_text 누락")
    if len(chapters) >= 1 and not script.get("cta_text"):
        issues.append("cta_text 누락")
    if not _pick_key_numbers(combined, limit=2):
        issues.append("직접 숫자 언급 부족")

    score = 100
    score -= _severity_penalty(verify_issues)
    score -= max(required_exact - used_exact, 0) * 8
    if any("문장 수" in issue for issue in issues):
        score -= 5
    return max(score, 0), issues


def _editorial_score(critique: dict) -> int:
    return int(critique.get("score", 0) or 0)


def _finalize_quality_report(script: dict, critique: dict, verify_issues: list[str], regenerated: bool) -> dict:
    rule_score, rule_issues = _score_rules(script, verify_issues)
    editorial_score = _editorial_score(critique)
    merged_issues: list[str] = []
    for issue in (critique.get("issues", []) + rule_issues):
        if issue and issue not in merged_issues:
            merged_issues.append(issue)
    score = min(rule_score, editorial_score)
    quality_failed = rule_score < _RULE_TARGET_SCORE or editorial_score < _QUALITY_TARGET_SCORE
    return {
        "score": score,
        "rule_score": rule_score,
        "editorial_score": editorial_score,
        "quality_failed": quality_failed,
        "issues": merged_issues,
        "strengths": critique.get("strengths", []),
        "summary": critique.get("summary", ""),
        "regenerated": regenerated,
    }


def _needs_more_revision(script: dict, critique: dict, issues: list[str]) -> bool:
    rule_score, _ = _score_rules(script, issues)
    editorial_score = _editorial_score(critique)
    if rule_score < _RULE_TARGET_SCORE:
        return True
    if editorial_score < _QUALITY_TARGET_SCORE:
        return True
    return False


def generate_long_video_script(
    blog_md_path: Path,
    lang: str = "ko",
    blog_url: str = "",
    data_pack: dict | None = None,
) -> dict:
    """블로그 .md 파일 → 10~15분 롱폼 대사.

    Returns:
        {
          'title': str,           # SEO 영상 제목
          'description': str,     # 설명란 + 챕터 타임스탬프 + 블로그 링크
          'tags': list[str],
          'chapters': [
            {'start_sec': 0, 'title': 'Hook', 'text': '...', 'chart': None}
          ],
          'mid_roll_marks_sec': [240, 480, 720],
          'total_duration_sec': int,
          'hashtags': list[str],
        }
    """
    slug = blog_md_path.stem
    cache_path = _cache_key(slug, lang, "long")
    if cache_path.exists() and not os.getenv("FORCE_REGEN_SCRIPT"):
        logger.info("[long_video_script] 캐시 적중: %s", cache_path)
        return json.loads(cache_path.read_text(encoding="utf-8"))

    data_pack = data_pack or build_video_data_pack(blog_md_path, blog_url=blog_url)
    title = data_pack["title"]
    body_text = data_pack["body_text"]
    if not body_text:
        raise ValueError(f"블로그 본문 추출 실패: {blog_md_path}")

    locked_claims: list = []
    if os.getenv("VIDEO_TWO_PASS_BODY", "1") == "1":
        locked_claims = _extract_claims_pass(
            data_pack.get("body_excerpt", ""),
            data_pack.get("source_data_points", []),
            lang,
        )

    result = _video_llm_json(_build_long_script_prompt(data_pack, lang, locked_claims=locked_claims), "long_video_script")

    # 기본값
    result.setdefault("title", title)
    result.setdefault("tags", [])
    result.setdefault("chapters", [])
    result.setdefault("mid_roll_marks_sec", [240, 480, 720])
    result.setdefault("hashtags", [])
    result["research_pack"] = data_pack.get("research_pack", {})

    # 총 길이 검증/계산
    if not result.get("total_duration_sec"):
        if result["chapters"]:
            last = result["chapters"][-1]
            result["total_duration_sec"] = last.get("start_sec", 0) + 90
        else:
            result["total_duration_sec"] = 720

    critique = _critique_script(result, data_pack, lang, "long")
    regenerated = False
    ok, issues = True, []
    prev_score = 0
    for _iter in range(_VIDEO_SCRIPT_MAX_ITER):
        if critique.get("regenerate", True) or int(critique.get("score", 0) or 0) < _QUALITY_TARGET_SCORE:
            result = _rewrite_script(result, critique, data_pack, blog_url, lang, "long")
            regenerated = True
        result = _postprocess_long_script(
            result,
            title=title,
            blog_url=blog_url,
            lang=lang,
            source_data_points=data_pack.get("source_data_points", []),
            quality_report={"score": critique.get("score", 0), "issues": [], "regenerated": regenerated},
        )
        result["research_pack"] = data_pack.get("research_pack", {})
        ok, issues = _verify_video_script(result, lang)
        if not _needs_more_revision(result, critique, issues):
            break
        critique = _critique_script(result, data_pack, lang, "long", verify_issues=issues)
        new_score = result.get("quality_report", {}).get("score", 0)
        if new_score - prev_score < 3:
            break
        prev_score = new_score

    quality_report = _finalize_quality_report(result, critique, issues, regenerated)
    result["quality_report"] = quality_report

    if not ok:
        for issue in issues:
            logger.warning("[long_video_script] 스크립트 검증 경고: %s", issue)

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    logger.info("[long_video_script] 캐시 저장: %s", cache_path)

    return result


def generate_short_video_script(
    long_script: dict,
    blog_url: str,
    lang: str = "ko",
    data_pack: dict | None = None,
) -> dict:
    """롱폼 대사 → 60초 쇼츠 hook 압축.

    Returns: long_script와 동일 구조, 60초 짧은 버전 + 롱폼 링크 CTA
    """
    long_title = long_script.get("title", "")
    slug = hashlib.md5(long_title.encode()).hexdigest()[:16]
    cache_path = _cache_key(slug, lang, "short")
    if cache_path.exists() and not os.getenv("FORCE_REGEN_SCRIPT"):
        logger.info("[short_video_script] 캐시 적중: %s", cache_path)
        return json.loads(cache_path.read_text(encoding="utf-8"))

    data_pack = data_pack or {
        "title": long_title,
        "source_data_points": long_script.get("source_data_points", []),
        "body_excerpt": long_script.get("body_excerpt", ""),
    }

    _short_max_sec = int(os.getenv("SHORT_DURATION_SEC", "60"))

    locked_claims: list = []
    if os.getenv("VIDEO_TWO_PASS_BODY", "1") == "1":
        locked_claims = _extract_claims_pass(
            data_pack.get("body_excerpt", ""),
            data_pack.get("source_data_points", []),
            lang,
        )

    result = _video_llm_json(_build_short_script_prompt(long_script, blog_url, lang, locked_claims=locked_claims), "short_video_script")
    result.setdefault("title", f"{data_pack.get('title', '')[:50]} #shorts")
    result.setdefault("tags", [])
    result.setdefault("chapters", [])
    result.setdefault("mid_roll_marks_sec", [])
    result.setdefault("total_duration_sec", _short_max_sec)
    result.setdefault("hashtags", ["#shorts"])

    critique = _critique_script(result, data_pack, lang, "short")
    regenerated = False
    ok, issues = True, []
    prev_score = 0
    for _iter in range(_VIDEO_SCRIPT_MAX_ITER):
        if critique.get("regenerate", True) or int(critique.get("score", 0) or 0) < _QUALITY_TARGET_SCORE:
            result = _rewrite_script(result, critique, data_pack, blog_url, lang, "short")
            regenerated = True
        result = _postprocess_short_script(
            result,
            long_title=data_pack.get("title", ""),
            blog_url=blog_url,
            lang=lang,
            source_data_points=data_pack.get("source_data_points", []),
            quality_report={"score": critique.get("score", 0), "issues": [], "regenerated": regenerated},
        )
        ok, issues = _verify_video_script(result, lang)
        if not _needs_more_revision(result, critique, issues):
            break
        critique = _critique_script(result, data_pack, lang, "short", verify_issues=issues)
        result = _rewrite_weak_parts(result, critique, data_pack, blog_url, "short")
        new_score = result.get("quality_report", {}).get("score", 0)
        if new_score - prev_score < 3:
            break
        prev_score = new_score

    quality_report = _finalize_quality_report(result, critique, issues, regenerated)
    result["quality_report"] = quality_report

    if not ok:
        for issue in issues:
            logger.warning("[short_video_script] 스크립트 검증 경고: %s", issue)

    # SHORT_DURATION_SEC 환경변수 캡 적용.
    # 이전에는 이 메타데이터 필드만 60으로 고쳐 쓰고 대사는 그대로 뒀다. 그래서
    # "캡 적용" 로그는 찍히는데 실제 낭독은 2배로 길었고, TTS 오디오가 60초에서
    # 통째로 잘려 문장 중간이 끊기고 CTA 가 유실됐다.
    # 실제 대사 축약은 훅까지 붙은 뒤 trim_narration_text 한 곳에서 처리한다.
    if result.get("total_duration_sec", 0) > _short_max_sec:
        result["total_duration_sec"] = _short_max_sec
        logger.info(f"[short_video_script] total_duration_sec 캡 적용: {_short_max_sec}s")

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    logger.info("[short_video_script] 캐시 저장: %s", cache_path)

    return result


def _verify_video_script(script: dict, lang: str = "ko") -> tuple[bool, list[str]]:
    """스크립트 품질 검증 — 금지 표현, 레거시 페르소나, 최소 길이 확인.

    Returns:
        (ok, issues)  — ok=True면 문제 없음, issues는 발견된 문제 목록
    """
    chapters = script.get("chapters", [])
    combined = " ".join(ch.get("text", "") for ch in chapters)

    issues: list[str] = []

    # 1인칭 표현. 부분문자열로 찾으면 정상 한국어가 걸린다 —
    # "전제가/규제가/공제가" 안에 "제가", "국내가" 안에 "내가",
    # "나타나는" 안에 "나는" 이 들어 있다. 금융·세무 글에서 이런 단어는 피할 수
    # 없으므로 어떤 모델도 통과하지 못한다. compliance._phrase_pattern 이
    # 앞쪽 경계 (?<![가-힣]) 로 같은 문제를 이미 풀어 놨다. (2026-09-04)
    from auto_publisher.compliance import _phrase_pattern
    for w in ("내가", "제가", "저는", "나는"):
        if _phrase_pattern(w).search(combined):
            issues.append(f"1인칭 표현 발견: '{w}'")

    # 금융 권유 표현 (기존)
    fin_phrases = ["매수하세요", "사야 한다", "추천합니다", "BUY 신호", "SELL 신호"]
    for w in fin_phrases:
        if w in combined:
            issues.append(f"금융 권유 표현 발견: '{w}'")

    # 자본시장법/금융소비자보호법/유사수신법 위반 표현 (강화)
    from auto_publisher.content_verifier import check_financial_compliance
    fin_violations = check_financial_compliance(combined, lang)
    issues.extend(fin_violations)

    # 영상 스크립트 전용 엄격 패턴: "이 종목은 ... 사세요/파세요"
    _strict_script_patterns = [
        re.compile(r"이\s*종목은.{0,30}(사세요|파세요|매수|매도)", re.DOTALL),
        re.compile(r"(사세요|파세요).{0,20}(지금|바로|즉시)"),
        re.compile(r"(지금|바로|즉시).{0,20}(사세요|파세요|매수하세요|매도하세요)"),
    ]
    for pat in _strict_script_patterns:
        m = pat.search(combined)
        if m:
            issues.append(f"스크립트 금융 권유 패턴 발견: '{m.group(0)[:40]}'")

    # 교과서 문체 클리셰
    cliches = ["결론적으로", "다음과 같이", "앞서 살펴본 바와 같이"]
    for w in cliches:
        if w in combined:
            issues.append(f"교과서 문체 발견: '{w}'")

    # 레거시 페르소나 참조
    legacy = ["이재훈", "34세 직장인", "월 70만원 시뮬레이션"]
    for w in legacy:
        if w in combined:
            issues.append(f"레거시 페르소나 발견: '{w}'")

    # 예산은 그 영상의 길이로 잰다. 쇼츠 기준(60초)을 롱폼에도 적용해서,
    # 720초짜리 대본이 288자 예산에 걸려 매번 "너무 김" 이 붙었다. 그러면
    # _needs_more_revision 이 계속 True 라 재작성 루프를 끝까지 돌아 LLM 호출이
    # 몇 배로 나가고 품질 점수도 0 으로 기록됐다. 길이 정보가 없으면 짧은 쪽으로
    # 보수적으로 가정한다. (2026-09-02)
    _short_default = int(os.getenv("SHORT_DURATION_SEC", "60"))
    try:
        _max_sec = int(script.get("total_duration_sec") or _short_default)
    except (TypeError, ValueError):
        _max_sec = _short_default
    if _max_sec <= 0:
        _max_sec = _short_default
    _budget = narration_char_budget(_max_sec, lang)
    _narration_chars = sum(len(ch.get("text", "")) for ch in chapters)

    # 최소 길이. 200자 고정은 쇼츠 시절 기준이라 720초 롱폼이 절반만 채워도
    # 통과했다 — 실측(2026-09-03)에서 12분 목표 대본의 실제 재생이 5분 50초
    # (예산의 49%)였는데 아무도 잡지 않았다. 영상 뒷부분이 빈 화면이 된다.
    # 예산의 일정 비율을 하한으로 두되, 정확히 채우라고 강요하지는 않는다.
    _MIN_RATIO = 0.8
    _floor = max(200, int(_budget * _MIN_RATIO))
    if _narration_chars < _floor:
        issues.append(
            f"스크립트 너무 짧음: 합산 {_narration_chars}자 "
            f"({_max_sec}초 예산 {_budget}자의 {_MIN_RATIO:.0%}인 {_floor}자 미만)"
        )

    # 최대 길이 — 낭독 시간이 상한을 넘으면 영상 끝이 잘린다.
    # 이 검증이 없어서 한국어 대본이 60초 상한의 2배로 생성돼 왔다.
    if _narration_chars > _budget:
        issues.append(
            f"스크립트 너무 김: 합산 {_narration_chars}자 ({_max_sec}초 예산 {_budget}자)"
        )

    # 챕터 타임스탬프가 실제 낭독 시간과 맞는지 본다.
    # start_sec 은 LLM 이 준 값(또는 균등 분할 기본값)을 그대로 쓴다 — 실제
    # 낭독 길이와 무관하다. 실측(2026-09-03)에서 600s 로 표기된 챕터가 실제로는
    # 298s 에 시작했다. 이 값이 영상 설명란의 챕터 링크가 되므로, 어긋나면
    # 시청자가 클릭했을 때 엉뚱한 지점으로 간다.
    _acc = 0.0
    for _i, _ch in enumerate(chapters):
        _declared = _ch.get("start_sec")
        if isinstance(_declared, (int, float)):
            # 허용 오차: 낭독 추정 자체가 근사라 초반 몇 초 차이는 문제가 아니다.
            # 뒤로 갈수록 오차가 누적되므로 비율로도 본다.
            _tol = max(15.0, _acc * 0.15)
            if abs(_declared - _acc) > _tol:
                issues.append(
                    f"챕터 타임스탬프 불일치: {_i + 1}번째 '{_ch.get('title', '')}' "
                    f"표기 {int(_declared)}s vs 실제 낭독 {int(_acc)}s"
                )
                break   # 하나만 보고한다 — 한 번 어긋나면 뒤는 전부 밀린다
        _acc += estimate_narration_sec(_ch.get("text", ""), lang)

    # 종결어미 혼용. 방송 대본은 한 어투로 통일돼야 한다 — 비평 LLM 이 반복
    # 지적하던 항목이라 코드로 잡아 재작성 프롬프트에 넘긴다. (2026-09-04)
    for _sent in find_style_inconsistency(chapters):
        issues.append(f"종결어미 혼용: '{_sent.strip()[:30]}…'")

    hook_text = script.get("hook_text") or (chapters[0].get("text", "") if chapters else "")
    cta_text = script.get("cta_text") or (chapters[-1].get("text", "") if chapters else "")

    # 아래 토큰 검사는 전부 한국어다. 다른 언어 대본에 적용하면 정상 결과가
    # 항상 실패로 잡혀 재생성 루프를 돈다(Codex 리뷰 2차 지적).
    if lang == "ko":
        if hook_text and "끝까지 보면" not in hook_text:
            issues.append("훅에 시청 유인 문구 부족")
        if cta_text and "전체 분석" not in cta_text and "블로그" not in cta_text:
            issues.append("마지막 CTA 약함")
    if lang == "ko" and len(chapters) >= 4:
        risk_text = " ".join(ch.get("title", "") + " " + ch.get("text", "") for ch in chapters)
        if not any(token in risk_text for token in ("리스크", "반론", "틀릴 수", "변수", "위험")):
            issues.append("리스크 파트 부족")
    if len(_pick_key_numbers(combined, limit=3)) < 1:
        issues.append("핵심 숫자 부족")

    # 마크다운 누출 체크
    combined_text = " ".join(ch.get("text", "") for ch in chapters)
    markdown_leak_patterns = [r"^##\s", r"\*\*\w", r"^>\s", r"```", r"^\|"]
    for pat in markdown_leak_patterns:
        if re.search(pat, combined_text, re.MULTILINE):
            issues.append(f"본문 마크다운 누출: {pat}")

    # 문장 길이 리듬 체크
    # 챕터마다 break 로 빠져나가 챕터당 1건만 보고했다. 실측(2026-09-03)에서
    # 실제 60자 초과가 17개인데 5건으로 집계됐다. 감점이 상한 40점에 걸려 있던
    # 때는 차이가 안 보였지만, 등급제로 바꾸면 건수가 점수에 직접 반영되므로
    # 전부 세야 한다. 다만 목록이 끝없이 늘면 재작성 프롬프트가 비대해지므로
    # 보고 건수만 제한한다 — 점수 계산에는 실제 건수가 들어간다. (2026-09-04)
    max_sent = int(os.getenv("MAX_SENTENCE_CHARS", "60"))
    _MAX_REPORTED = 12
    _long_hits = 0
    for ch in chapters:
        for sent in re.split(r"[.!?。]\s*", ch.get("text", "")):
            if len(sent.strip()) > max_sent:
                _long_hits += 1
                if _long_hits <= _MAX_REPORTED:
                    issues.append(f"문장 과장({len(sent.strip())}자): {sent.strip()[:30]}…")

    ok = len(issues) == 0
    return ok, issues


# 언어별 TTS 발화 속도 (글자/초). 기존 생성물 100편의 SRT 타임스탬프에서 실측했다.
# 한국어는 음절 밀도가 높아 같은 시간에 들어가는 글자 수가 라틴 문자의 절반이다.
# 이 차이를 무시한 탓에 한국어 대본만 60초 상한의 2배로 생성돼 왔다.
#
# 평균이 아니라 하위 10퍼센타일(느린 쪽)을 쓴다. 평균으로 잡으면 정의상 절반의
# 영상이 상한을 넘는다 — ko 평균 5.30 기준 317자 예산은 최저 4.65자/초 케이스에서
# 68초가 되어 8초가 잘렸다. 느린 쪽에 맞춰야 상한이 보장된다.
# 실측 분포(ko 표본 70편): 평균 5.30 / 최저 4.65 / 10퍼센타일 4.80
_TTS_CHARS_PER_SEC = {
    "ko": 4.8,
    "ja": 6.2,
    "en": 8.6,
    # vi/id 는 표본이 1편 이하라 라틴 문자권인 en 값을 보수적으로 공유한다.
    "vi": 8.6,
    "id": 8.6,
}
_DEFAULT_CHARS_PER_SEC = 8.6


def narration_char_budget(max_sec: int, lang: str = "ko") -> int:
    """max_sec 안에 실제로 낭독 가능한 글자 수."""
    return int(max_sec * _TTS_CHARS_PER_SEC.get(lang, _DEFAULT_CHARS_PER_SEC))


def estimate_narration_sec(text: str, lang: str = "ko") -> float:
    """대사 텍스트의 예상 나레이션 길이(초)."""
    return len(text or "") / _TTS_CHARS_PER_SEC.get(lang, _DEFAULT_CHARS_PER_SEC)


def trim_narration_text(text: str, max_sec: int, lang: str = "ko") -> str:
    """TTS 직전 최종 안전망 — 예산 초과 시 가운데를 덜어내고 앞뒤를 보존한다.

    앞은 훅, 뒤는 CTA 라 둘 다 살려야 한다. 오디오를 통째로 자르면 이 둘 중
    뒤가 통째로 사라진다.
    """
    budget = narration_char_budget(max_sec, lang)
    text = (text or "").strip()
    if len(text) <= budget:
        return text

    sentences = [s for s in re.split(r"(?<=[.!?。])\s+|\n{2,}", text) if s and s.strip()]
    if len(sentences) <= 2:
        return text[:budget].rstrip()

    tail = sentences[-1].strip()          # CTA
    head_budget = max(budget - len(tail) - 1, 0)

    kept, used = [], 0
    for s in sentences[:-1]:
        s = s.strip()
        if used + len(s) + 1 > head_budget:
            break
        kept.append(s)
        used += len(s) + 1

    out = " ".join(kept + [tail]).strip()

    # CTA 자체가 예산보다 길면 위 조립만으로는 상한을 못 지킨다(head_budget 이 0 이 되고
    # tail 이 그대로 남는다). 그대로 두면 ffmpeg 강제 절단으로 넘어가 문장 중간이 끊긴다.
    # 마지막에 무조건 상한을 강제한다 — 단어 경계 우선, 없으면 하드 컷.
    if len(out) > budget:
        cut = out[:budget]
        sp = cut.rfind(" ")
        out = (cut[:sp] if sp > budget * 0.6 else cut).rstrip()

    logger.warning(
        "[short_tts] 나레이션 예산 초과로 축약: %d자 → %d자 (예산 %d자, %s, %ds)",
        len(text), len(out), budget, lang, max_sec,
    )
    return out


def script_to_plain_text(script: dict) -> str:
    """대사를 TTS 입력용 단일 문자열로 변환 (챕터 사이 자연스러운 일시 정지)"""
    parts = []
    for ch in script.get("chapters", []):
        text = ch.get("text", "").strip()
        if text:
            parts.append(text)
    return "\n\n".join(parts)


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO)
    if len(sys.argv) < 2:
        print("usage: python -m auto_publisher.video_script <blog_md_path>")
        sys.exit(1)
    p = Path(sys.argv[1])
    long_script = generate_long_video_script(p)
    print(json.dumps(long_script, ensure_ascii=False, indent=2)[:1500])
    print("---")
    short_script = generate_short_video_script(long_script, "https://investiqs.net/blog")
    print(json.dumps(short_script, ensure_ascii=False, indent=2)[:1000])
