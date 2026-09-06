"""
Auto Publisher Bot — 메인 엔트리포인트

사용법:
    python -m auto_publisher.main run          # 즉시 생성 + 발행
    python -m auto_publisher.main schedule     # 스케줄러 데몬 시작
    python -m auto_publisher.main generate     # 콘텐츠 생성만 (발행 안 함)
    python -m auto_publisher.main setup-tistory # Tistory OAuth 설정
    python -m auto_publisher.main topics       # 토픽 큐 상태
    python -m auto_publisher.main history      # 발행 이력
"""

import argparse
import logging
import os
import subprocess
import sys
import time
from pathlib import Path

from auto_publisher.config import (
    TISTORY_BLOG_NAME,
    TISTORY_KAKAO_ID,
    TISTORY_KAKAO_PW,
    TISTORY_ENABLED,
    CONTENT_NICHE,
    LOG_FILE,
    SUPPORTED_LANGUAGES,
    validate_config,
)
from auto_publisher.content_generator import generate_blog_post, translate_post, CATEGORIES_BY_LANG
from auto_publisher.publishers.hugo import HugoPublisher
from auto_publisher.topic_manager import TopicManager
from auto_publisher.notifier import notify_discord
from auto_publisher.market_analyzer import LANG_TICKERS

HUGO_ENABLED = True

# 로깅 설정
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger(__name__)

VIDEO_CONTENT_ROOT = Path("/home/mh/ocstorage/workspace/nichproject/web/content")
VIDEO_CONTENT_SECTIONS = ("blog", "study", "daily", "weekly")


def resolve_video_source(
    slug: str,
    lang: str = "ko",
    content_root: Path = VIDEO_CONTENT_ROOT,
) -> tuple[str, str, str] | None:
    """영상화할 slug의 실제 콘텐츠 파일과 URL을 찾는다."""
    for section in VIDEO_CONTENT_SECTIONS:
        md_path = Path(content_root) / lang / section / f"{slug}.md"
        if not md_path.is_file():
            continue
        return str(md_path), section, f"https://investiqs.net/{lang}/{section}/{slug}/"
    return None


def do_generate(topic_info: dict | None = None, lang: str = "ko") -> dict | None:
    """콘텐츠 생성"""
    tm = TopicManager(lang=lang)

    if topic_info is None:
        topic_info = tm.get_next_topic("blog")
        if topic_info is None:
            logger.error(f"[{lang}] 발행할 토픽이 없습니다.")
            return None

    logger.info(f"[{lang}] 콘텐츠 생성 시작: {topic_info['topic']}")

    try:
        post = generate_blog_post(
            topic=topic_info["topic"],
            keywords=topic_info["keywords"],
            lang=lang,
            category=topic_info.get("category", ""),
            angle=topic_info.get("angle", ""),
        )
    except Exception as e:
        logger.error(f"[{lang}] 생성 실패, 실패큐에 등록: {e}")
        tm.mark_failed(topic_info["id"], str(e)[:200])
        return None

    # 성공 시 실패큐에서 제거
    tm.clear_failed(topic_info["id"])

    logger.info(f"[{lang}] 콘텐츠 생성 완료: {post['title']} ({len(post['content_html'])}자)")
    return {"topic_info": topic_info, "post": post}


def do_publish(topic_info: dict | None = None, lang: str = "ko") -> dict | None:
    """콘텐츠 생성 + 발행"""
    result = do_generate(topic_info, lang=lang)
    if result is None:
        return None

    topic_info = result["topic_info"]
    post = result["post"]
    tm = TopicManager(lang=lang)
    publish_results = {}

    # Hugo 발행 (마크다운 파일 저장 + 빌드)
    if HUGO_ENABLED:
        try:
            publisher = HugoPublisher(lang=lang)
            hugo_result = publisher.publish(
                title=post["title"],
                content_html=post["content_html"],
                tags=post.get("tags", []),
                meta_description=post.get("meta_description", ""),
                categories=[topic_info.get("category", "재테크 기초"), "재테크"],
                primary_keyword=post.get("primary_keyword", ""),
                keywords_long_tail=post.get("keywords_long_tail", []),
                schema_faq=post.get("schema_faq", []),
                content_type=post.get("content_type", "guide"),
                howto_steps=post.get("howto_steps", []),
            )
            tm.mark_published(topic_info["id"], "hugo", hugo_result["filepath"])
            publish_results["hugo"] = hugo_result
            logger.info(f"Hugo 발행 완료: {hugo_result['filepath']}")
        except Exception as e:
            # SEO hard fail은 manual review 큐에 기록 + 재시도 한도 도달 시 영구 격리
            from auto_publisher.seo_validator import SEOValidationError, record_seo_failure
            if isinstance(e, SEOValidationError):
                failed_entries = tm._load_failed()
                attempts = next(
                    (f["attempts"] for f in failed_entries if f["topic_id"] == topic_info["id"]),
                    0,
                )
                record_seo_failure(
                    topic_id=topic_info["id"],
                    slug=post.get("title", ""),
                    lang=lang,
                    report=e.report,
                    retry_count=attempts + 1,
                )
                tm.mark_failed(topic_info["id"], f"SEO hard fail: {e.report.hard_violations[:3]}")
            logger.error(f"Hugo 발행 실패: {e}", exc_info=True)
            publish_results["hugo"] = {"error": str(e)}

    # Tistory 발행 (Playwright 브라우저 자동화)
    if TISTORY_ENABLED and TISTORY_KAKAO_ID and TISTORY_KAKAO_PW and TISTORY_BLOG_NAME:
        try:
            from auto_publisher.publishers.tistory import TistoryPublisher
            publisher = TistoryPublisher(
                blog_name=TISTORY_BLOG_NAME,
                kakao_id=TISTORY_KAKAO_ID,
                kakao_pw=TISTORY_KAKAO_PW,
            )
            tistory_result = publisher.publish(
                title=post["title"],
                content_html=post["content_html"],
                tags=post.get("tags", []),
            )
            tm.mark_published(topic_info["id"], "tistory", tistory_result["url"])
            publish_results["tistory"] = tistory_result
            logger.info(f"Tistory 발행 완료: {tistory_result['url']}")
        except Exception as e:
            logger.error(f"Tistory 발행 실패: {e}", exc_info=True)
            publish_results["tistory"] = {"error": str(e)}

    # 다른 플랫폼은 Phase 2/3에서 구현
    return {"topic_info": topic_info, "post": post, "publish_results": publish_results}


def do_analyze(ticker: str, lang: str = "ko") -> dict | None:
    """티커 분석 + 분석 포스트 생성 + Hugo 발행"""
    from auto_publisher.market_analyzer import run_analysis

    logger.info(f"[{lang}] {ticker} 분석 시작")
    try:
        analysis = run_analysis(ticker)
    except Exception as e:
        logger.error(f"[{ticker}] 분석 실패: {e}", exc_info=True)
        return None

    logger.info(f"[{ticker}] 신호: {analysis['final_action']}, 포스트 생성 중")
    try:
        from auto_publisher.content_generator import generate_analysis_post
    except ImportError:
        logger.error("generate_analysis_post 없음 — content_generator.py 확인 필요")
        return None
    post = generate_analysis_post(ticker=ticker, analysis=analysis, lang=lang)

    publisher = HugoPublisher(lang=lang, section="blog")
    hugo_result = publisher.publish(
        title=post["title"],
        content_html=post["content_html"],
        tags=post.get("tags", []),
        meta_description=post.get("meta_description", ""),
        categories=["시장분석", "AI분석"],
        primary_keyword=post.get("primary_keyword", ticker),
        keywords_long_tail=post.get("keywords_long_tail", []),
        schema_faq=post.get("schema_faq", []),
        content_type="analysis",
        ticker=ticker,
        mkt_data=analysis.get("mkt_data"),
    )
    logger.info(f"Hugo 분석 포스트 발행: {hugo_result['filepath']}")

    # 예측 신호 기록 (60일 후 자동 검증용)
    from datetime import date as _date
    from auto_publisher.prediction_tracker import PredictionTracker
    try:
        mkt = analysis.get("mkt_data", {}) or {}
        price = mkt.get("current_price")
        if price:
            _tracker = PredictionTracker()
            _tracker.record(
                slug=hugo_result.get("slug", ticker),
                ticker=ticker,
                signal=analysis["final_action"],
                price_at_publish=float(price),
                published_at=_date.today().isoformat(),
            )
            _tracker.export_json()
            logger.info(f"[{ticker}] 예측 기록: {analysis['final_action']} @ {price}")
    except Exception as e:
        logger.warning(f"예측 기록 실패 (무시): {e}")

    notify_discord(
        title=post["title"],
        url=hugo_result["url"],
        ticker=ticker,
        signal=analysis["final_action"],
        description=post.get("meta_description", ""),
        lang=lang,
        post_type="analysis",
    )

    return {
        "ticker": ticker,
        "final_action": analysis["final_action"],
        "post": post,
        "hugo": hugo_result,
    }


def _validate_video_file(path: str, expected_duration_sec: float,
                         expected_aspect: str = "16:9") -> dict:
    """ffprobe로 생성된 mp4 검증. ok=False 시 issues 목록 반환."""
    import json as _json
    probe = subprocess.run(
        ["ffprobe", "-v", "quiet", "-print_format", "json",
         "-show_streams", "-show_format", str(path)],
        capture_output=True, text=True, timeout=30,
    )
    if probe.returncode != 0:
        return {"ok": False, "issues": ["ffprobe_failed"]}
    data = _json.loads(probe.stdout)
    streams = data.get("streams", [])
    video = next((s for s in streams if s["codec_type"] == "video"), None)
    audio = next((s for s in streams if s["codec_type"] == "audio"), None)
    issues = []
    if not video:
        issues.append("no_video_stream")
    if not audio:
        issues.append("no_audio_stream")
    if video:
        w, h = video.get("width", 0), video.get("height", 0)
        if expected_aspect == "16:9" and not (w >= 1920 and h >= 1080):
            issues.append(f"low_resolution_{w}x{h}")
        elif expected_aspect == "9:16" and not (w >= 1080 and h >= 1920):
            issues.append(f"low_resolution_shorts_{w}x{h}")
    duration = float(data.get("format", {}).get("duration", 0))
    if expected_duration_sec > 0 and abs(duration - expected_duration_sec) > expected_duration_sec * 0.15:
        issues.append(f"duration_mismatch_expected_{expected_duration_sec:.0f}s_got_{duration:.0f}s")
    return {
        "ok": len(issues) == 0,
        "issues": issues,
        "duration": duration,
        "resolution": f"{video.get('width')}x{video.get('height')}" if video else None,
    }


def _encode_url(url: str) -> str:
    """한글 경로를 퍼센트 인코딩한다.

    한글 slug 를 그대로 urlopen 에 넘기면 'ascii' codec can't encode 로 죽는다.
    첫 구현이 이걸 빠뜨려 모든 한글 slug 글을 "죽었다" 고 판정했다 — 사이트
    글 대부분이 한글 slug 라 채널 업로드가 통째로 막힐 뻔했다. (2026-09-07)
    """
    import urllib.parse

    parts = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((
        parts.scheme, parts.netloc,
        urllib.parse.quote(parts.path, safe="/%"),
        urllib.parse.quote(parts.query, safe="=&%"),
        parts.fragment,
    ))


def _http_status(url: str, timeout: int) -> int:
    import urllib.request

    req = urllib.request.Request(_encode_url(url), method="HEAD",
                                 headers={"User-Agent": "investiqs-publisher"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status


def blog_url_is_live(url: str, timeout: int = 10) -> bool:
    """원본 글이 실제로 사이트에 있는지 확인한다.

    실측(2026-09-05): ISA 60일 글은 애드센스 심사용 overlay 의 제외 목록에
    들어 있어 사이트에 없었다. 그런데 영상 파이프라인은 그 글로 롱폼을 만들어
    공개 발행했고 설명란이 404 를 가리켰다. 아무도 링크를 확인하지 않았다.

    이 검사 하나가 "사이트에서 제외된 글" 도 함께 막는다 — 제외된 글도 결국
    404 다. 네트워크 오류는 살아있지 않은 쪽으로 판정한다. 안 올리면 다음
    실행에서 다시 시도하면 되지만, 잘못 올리면 공개된다.
    """
    if not url:
        return False
    try:
        return _http_status(url, timeout) == 200
    except Exception as exc:
        logger.warning("블로그 URL 확인 실패 (%s): %s", url, exc)
        return False


def should_upload(upload: bool, blog_url: str, results: dict) -> bool:
    """업로드해도 되는지. 원본 글이 404 면 올리지 않는다.

    한 번 확인한 결과는 results 에 캐시한다 — 롱폼과 쇼츠가 각각 부른다.
    """
    if not upload:
        return False
    if "_url_live" not in results:
        results["_url_live"] = blog_url_is_live(blog_url)
        if not results["_url_live"]:
            reason = f"원본 글이 열리지 않는다({blog_url}) — 404 를 가리키는 영상은 올리지 않는다"
            logger.error(reason)
            results["upload_skipped"] = reason
    return results["_url_live"]


def _long_description(long_script: dict, blog_url: str) -> str:
    """롱폼 설명란 = 설명 + 유튜브 챕터 + 블로그 링크.

    챕터는 시청 유지율과 미드롤 배치에 직결된다. start_sec 를 대본에 채워두고
    어디서도 쓰지 않고 있었다. (2026-09-05)

    LLM 이 쓴 설명문의 URL 은 믿지 않는다. 실측(2026-09-05)에서 존재하지 않는
    https://investiqs.net/ko/study/test/ (HTTP 404) 가 공개 발행됐다. 직접
    원인은 테스트가 프로덕션 script_cache 를 덮은 것이었지만, 아무도 URL 을
    검증하지 않았다는 게 진짜 문제다. 오염이 없었어도 LLM 이 URL 을 지어내면
    그대로 나간다. 진짜 블로그 주소가 아닌 링크는 지운다.
    """
    import re as _re

    from auto_publisher.video_script import build_youtube_chapters

    desc = long_script.get("description", "") or ""
    desc = _re.sub(r"https?://\S+", lambda m: blog_url if m.group().rstrip(".,)") == blog_url else "", desc)
    # 링크만 있던 줄이 빈 줄로 남는다 — 빈 줄 세 개 이상은 하나로 줄인다.
    desc = _re.sub(r"\n[ \t]*\n[ \t]*\n+", "\n\n", desc).strip()

    parts = [desc]
    chapters = build_youtube_chapters(long_script.get("chapters", []))
    if chapters:
        parts.append("챕터\n" + chapters)
    if blog_url not in desc:
        parts.append(f"원본 블로그: {blog_url}")
    return "\n\n".join(p for p in parts if p.strip())


def _build_longform(slug, blog_md, lang, blog_url, video_data_pack, cache_dir,
                    authoritative_charts, upload, privacy, results) -> dict | None:
    """롱폼 대본·TTS·합성·업로드. 실패하면 None 을 돌려주고 쇼츠는 계속 간다.

    SKIP_LONG_VIDEO=true 로 오래 꺼둔 동안 이 경로의 `return None` 두 개가
    do_make_video 전체를 중단시킨다는 게 드러나지 않았다. 롱폼을 다시 켜면
    대본이 비거나 ffmpeg 가 실패할 때 쇼츠까지 같이 죽는다. 지금 조회수를
    내는 쪽은 쇼츠다 — 롱폼 실패가 쇼츠를 끌고 내려가면 안 된다.
    실패는 results["long_error"] 에 남긴다. 조용히 넘어가면 롱폼이 몇 주째
    안 올라가도 아무도 모른다. (2026-09-05)
    """
    import time
    from pathlib import Path

    import auto_publisher.video_composer as _vc
    import auto_publisher.video_script as _vs
    import auto_publisher.video_tts as _vt
    from auto_publisher.video_composer import _resolve_chart_path

    try:
        _t0 = time.time()
        logger.info(f"[STEP_START] generate_long_video_script slug={slug}")
        long_script = _vs.generate_long_video_script(blog_md, lang, blog_url=blog_url, data_pack=video_data_pack)
        logger.info(f"[STEP_END] generate_long_video_script took {time.time()-_t0:.1f}s")
        long_text = _vs.script_to_plain_text(long_script)
        if not long_text:
            logger.error("롱폼 대사 비어있음")
            return None

        long_mp3 = cache_dir / "long.mp3"
        long_srt = cache_dir / "long.srt"
        _t0 = time.time()
        logger.info(f"[STEP_START] long_tts slug={slug}")
        tts_info = _vt.synthesize_tts_with_srt(long_text, lang, long_mp3, long_srt)
        # 챕터 시각은 여기서 확정한다. 대본 단계 추정치는 쇼츠 상한을 지키려고
        # 고른 보수적 발화 속도(4.8자/초)라 실제(6.05자/초)와 어긋난다.
        long_script["chapters"] = _vs.rescale_chapter_times(
            long_script.get("chapters", []), tts_info["duration_sec"]
        )
        logger.info(f"[STEP_END] long_tts took {time.time()-_t0:.1f}s")

        # 롱폼 차트: 블로그 실제 차트 우선 + LLM 지정 차트 중 유효한 것만 추가
        llm_long_charts = [c.get("chart") for c in long_script.get("chapters", []) if c.get("chart")]
        valid_llm_long = [c for c in llm_long_charts
                          if _resolve_chart_path(c) and Path(_resolve_chart_path(c)).exists()]
        long_charts = authoritative_charts + [c for c in valid_llm_long if c not in authoritative_charts]
        if not long_charts:
            logger.warning(f"[{slug}] 블로그에 차트 없음 — fallback 카드 비주얼로 합성")

        # Sonnet PPT 슬라이드 prepend (롱폼 시각 풍부도 ↑)
        if os.getenv("USE_SONNET_SLIDES", "true").lower() in ("true", "1", "yes"):
            try:
                from auto_publisher.sonnet_slides import generate_slides
                from auto_publisher.slide_renderer import render_slides
                slide_summary = (video_data_pack.get("summary")
                                 or video_data_pack.get("description")
                                 or long_text[:500])
                slides_data = generate_slides(
                    title=video_data_pack.get("title", slug),
                    summary=slide_summary[:500],
                    num_slides=int(os.getenv("SONNET_SLIDES_COUNT", "5")),
                )
                if slides_data:
                    slide_pngs = render_slides(slides_data, cache_dir / "slides")
                    if slide_pngs:
                        long_charts = [str(p) for p in slide_pngs] + long_charts
                        logger.info(f"[{slug}] PPT 슬라이드 {len(slide_pngs)}개 prepend "
                                    f"→ 총 차트 {len(long_charts)}개")
            except Exception as e:
                logger.warning(f"PPT 슬라이드 생성 실패 (원본 차트만 사용): {e}")

        long_mp4 = cache_dir / "long.mp4"
        _t0 = time.time()
        logger.info(f"[STEP_START] long_video_compose slug={slug}")
        if not _vc.compose_video(slug=f"{slug}_long",
                             audio_path=long_mp3, srt_path=long_srt,
                             chart_paths=long_charts,
                             audio_duration_sec=tts_info["duration_sec"],
                             out_path=long_mp4, aspect="16:9",
                             fallback_visual_plan=long_script.get("fallback_visual_plan"),
                             visual_beats=long_script.get("visual_beats"),
                             source_data_points=long_script.get("source_data_points")):
            logger.error("롱폼 영상 합성 실패")
            return None
        logger.info(f"[STEP_END] long_video_compose took {time.time()-_t0:.1f}s")
        vq = _validate_video_file(long_mp4, tts_info["duration_sec"], "16:9")
        if not vq["ok"]:
            logger.warning(f"롱폼 품질 검증 실패: {vq['issues']}")
        results["long_mp4"] = str(long_mp4)
        results["long_duration_sec"] = tts_info["duration_sec"]
        results["long_video_quality"] = vq

        # 업로드 — 원본 글이 살아있을 때만. 404 를 가리키는 영상은 올리지 않는다.
        if should_upload(upload, blog_url, results):
            try:
                from auto_publisher.video_uploader import upload_youtube
                _t0 = time.time()
                logger.info(f"[STEP_START] long_youtube_upload slug={slug}")
                up = upload_youtube(
                    video_path=long_mp4,
                    title=long_script["title"],
                    description=_long_description(long_script, blog_url),
                    tags=long_script.get("tags", []),
                    is_short=False, privacy=privacy,
                )
                logger.info(f"[STEP_END] long_youtube_upload took {time.time()-_t0:.1f}s")
                results["long_youtube"] = up
            except Exception as e:
                logger.error(f"롱폼 업로드 실패: {e}")
                results["long_upload_error"] = str(e)

    except Exception as exc:
        logger.error("[%s] 롱폼 실패 — 쇼츠만 진행: %s", slug, exc)
        results["long_error"] = str(exc)
        return None
    return {"script": long_script,
            "url": results.get("long_youtube", {}).get("url", blog_url)}


def do_make_video(slug: str, lang: str = "ko",
                  upload: bool = True, privacy: str = "public") -> dict | None:
    """블로그 slug → 롱폼 + 쇼츠 영상 생성 + YouTube 업로드"""
    from pathlib import Path
    from auto_publisher.video_script import (
        build_video_data_pack, generate_long_video_script, generate_short_video_script, script_to_plain_text
    )
    from auto_publisher.video_tts import synthesize_tts_with_srt
    from auto_publisher.video_composer import compose_video

    source = resolve_video_source(slug=slug, lang=lang)
    if source is None:
        logger.error(f"영상 원본 파일 없음: slug={slug}, lang={lang}, sections={VIDEO_CONTENT_SECTIONS}")
        return None
    blog_md = Path(source[0])
    content_section = source[1]
    blog_url = source[2]

    cache_dir = Path(f"/home/mh/ocstorage/workspace/nichproject/.omc/video_cache/{slug}")
    cache_dir.mkdir(parents=True, exist_ok=True)
    results = {
        "slug": slug,
        "lang": lang,
        "blog_url": blog_url,
        "section": content_section,
        "source_path": str(blog_md),
    }

    # 블로그 파일에서 실제 존재하는 차트 경로 추출 (LLM 할루시네이션 방지용 원본)
    from auto_publisher.video_script import _extract_blog_text
    from auto_publisher.video_composer import _resolve_chart_path
    _title, _body, blog_chart_paths = _extract_blog_text(blog_md)
    video_data_pack = build_video_data_pack(blog_md, blog_url=blog_url)
    authoritative_charts = []
    for c in blog_chart_paths:
        p = _resolve_chart_path(c)
        if p and Path(p).exists():
            authoritative_charts.append(c)
    logger.info(f"블로그 실제 차트 {len(authoritative_charts)}개: {authoritative_charts}")

    skip_long = os.getenv("SKIP_LONG_VIDEO", "false").lower() == "true"
    _t_total = time.time()

    # ─── 1) 롱폼 ───
    if skip_long:
        logger.info(f"[{slug}] SKIP_LONG_VIDEO=true — 롱폼 스킵, 쇼츠만 생성")
        long_script = {"title": video_data_pack.get("title", slug), "chapters": [], "tags": [], "description": ""}
        long_url = blog_url
    else:
        _long = _build_longform(slug, blog_md, lang, blog_url, video_data_pack, cache_dir,
                                authoritative_charts, upload, privacy, results)
        if _long is None:
            # 롱폼이 죽어도 쇼츠는 만든다. 대본은 스킵 경로와 같은 스텁을 쓴다.
            long_script = {"title": video_data_pack.get("title", slug),
                           "chapters": [], "tags": [], "description": ""}
            long_url = blog_url
        else:
            long_script, long_url = _long["script"], _long["url"]

    # ─── 2) 쇼츠 (롱폼 압축) ───
    _t0 = time.time()
    logger.info(f"[STEP_START] generate_short_video_script slug={slug}")
    short_script = generate_short_video_script(long_script, long_url, lang, data_pack=video_data_pack)
    logger.info(f"[STEP_END] generate_short_video_script took {time.time()-_t0:.1f}s")
    short_text = script_to_plain_text(short_script)

    # Sonnet hook (첫 3초 임팩트) — 한국어만 우선 적용
    if lang == "ko":
        try:
            from auto_publisher.shorts_hook import generate_hook
            hook = generate_hook(
                title=short_script.get("title", slug),
                summary=short_text[:200],
            )
            if hook:
                short_text = f"{hook}. {short_text}"
                logger.info(f"[{slug}] hook prepended: {hook!r}")
        except Exception as e:
            logger.warning(f"shorts_hook 생성 실패: {e}")

    _short_max_sec = int(os.getenv("SHORT_DURATION_SEC", "60"))

    # 훅은 대본 예산이 적용된 뒤에 덧붙으므로 여기서 한 번 더 확인한다.
    # 넘치면 가운데를 덜어내고 훅과 CTA 를 보존한다 — 오디오를 통째로 자르면 CTA 가 날아간다.
    from auto_publisher.video_script import trim_narration_text
    short_text = trim_narration_text(short_text, _short_max_sec, lang)

    short_mp3 = cache_dir / "short.mp3"
    short_srt = cache_dir / "short.srt"
    _t0 = time.time()
    logger.info(f"[STEP_START] short_tts slug={slug}")
    tts_info_s = synthesize_tts_with_srt(short_text, lang, short_mp3, short_srt)
    logger.info(f"[STEP_END] short_tts took {time.time()-_t0:.1f}s")

    _orig_dur = tts_info_s.get("duration_sec", 0)
    if _orig_dur > _short_max_sec:
        import subprocess as _sp
        _trimmed = short_mp3.with_suffix(".trim.mp3")
        _trimmed.unlink(missing_ok=True)
        _sp.run(
            ["ffmpeg", "-y", "-i", str(short_mp3),
             "-t", str(_short_max_sec),
             "-c:a", "libmp3lame", "-q:a", "2",
             str(_trimmed)],
            check=False, capture_output=True,
        )
        if _trimmed.exists() and _trimmed.stat().st_size > 1024:
            _trimmed.replace(short_mp3)
            tts_info_s["duration_sec"] = _short_max_sec
            # 여기까지 왔다는 건 텍스트 단계 예산 통제가 새고 있다는 뜻이다.
            # 이 절단은 문장 중간을 끊으므로 정상 경로가 아니다.
            logger.warning(
                "쇼츠 오디오 강제 절단: %.1fs → %ds — 문장 중간이 끊긴다. "
                "발화 속도 추정치(_TTS_CHARS_PER_SEC[%s])가 실제와 어긋났을 수 있다.",
                _orig_dur, _short_max_sec, lang,
            )
        else:
            _trimmed.unlink(missing_ok=True)
            logger.warning(f"쇼츠 오디오 트림 실패 — 원본 사용 ({_orig_dur:.1f}s)")

    # 쇼츠 비주얼: 블로그 차트 1~2개 + PPT 슬라이드.
    # 슬라이드 생성은 롱폼 분기 안에만 있어서 SKIP_LONG_VIDEO=true 면 쇼츠가
    # 차트 1~2장으로 60초를 버텼다 — 한 장이 30초씩 머무는 정지 화면이었다.
    # 쇼츠도 자체 슬라이드를 확보한다.
    short_charts = authoritative_charts[:2] if authoritative_charts else []

    _slides_dir = cache_dir / "slides"
    _slide_pngs = sorted(_slides_dir.glob("*.png")) if _slides_dir.is_dir() else []
    if not _slide_pngs:
        try:
            from auto_publisher.sonnet_slides import generate_slides
            from auto_publisher.slide_renderer import render_slides
            _summary = (video_data_pack.get("summary")
                        or video_data_pack.get("description")
                        or script_to_plain_text(short_script))
            _slides_data = generate_slides(
                title=video_data_pack.get("title", slug),
                summary=_summary[:500],
                num_slides=int(os.getenv("SHORTS_SLIDES_COUNT", "6")),
            )
            if _slides_data:
                _slide_pngs = render_slides(_slides_data, _slides_dir)
        except Exception as e:
            logger.warning(f"쇼츠 슬라이드 생성 실패 (차트만 사용): {e}")

    short_charts = short_charts + [str(p) for p in _slide_pngs]
    logger.info(f"쇼츠 비주얼 {len(short_charts)}개 (차트 {len(authoritative_charts[:2])} + 슬라이드 {len(_slide_pngs)})")
    short_mp4 = cache_dir / "short.mp4"
    _t0 = time.time()
    logger.info(f"[STEP_START] short_video_compose slug={slug}")
    if not compose_video(slug=f"{slug}_short",
                         audio_path=short_mp3, srt_path=short_srt,
                         chart_paths=short_charts,
                         audio_duration_sec=tts_info_s["duration_sec"],
                         out_path=short_mp4, aspect="9:16",
                         fallback_visual_plan=short_script.get("fallback_visual_plan"),
                         visual_beats=short_script.get("visual_beats"),
                         source_data_points=short_script.get("source_data_points")):
        logger.error("쇼츠 영상 합성 실패")
    else:
        logger.info(f"[STEP_END] short_video_compose took {time.time()-_t0:.1f}s")
        vq_s = _validate_video_file(short_mp4, tts_info_s["duration_sec"], "9:16")
        if not vq_s["ok"]:
            logger.warning(f"쇼츠 품질 검증 실패: {vq_s['issues']}")
        results["short_mp4"] = str(short_mp4)
        results["short_duration_sec"] = tts_info_s["duration_sec"]
        results["short_video_quality"] = vq_s
        if should_upload(upload, blog_url, results):
            try:
                from auto_publisher.video_uploader import upload_youtube
                _t0 = time.time()
                logger.info(f"[STEP_START] short_youtube_upload slug={slug}")
                from auto_publisher.stock_broll import slug_to_category
                # 롱폼 링크는 붙이지 않는다. 실측(2026-08) 상 롱폼 120편의 총 조회수가
                # 약 300회(편당 0~2회)로, 쇼츠 143편의 8.3만 회 대비 0.4% 다.
                # 죽은 목적지로 보내면서 구독 CTA 를 아래로 밀어내던 구조였다.
                up = upload_youtube(
                    video_path=short_mp4,
                    title=short_script["title"],
                    description=short_script.get("description", ""),
                    tags=short_script.get("tags", []),
                    is_short=True, privacy=privacy,
                    blog_url=blog_url,
                    shorts_category=slug_to_category(slug),
                )
                logger.info(f"[STEP_END] short_youtube_upload took {time.time()-_t0:.1f}s")
                results["short_youtube"] = up
            except Exception as e:
                logger.error(f"쇼츠 업로드 실패: {e}")
                results["short_upload_error"] = str(e)

            if os.getenv("TIKTOK_ENABLED", "false").lower() == "true":
                try:
                    from auto_publisher.video_uploader import upload_tiktok
                    _t0 = time.time()
                    logger.info(f"[STEP_START] tiktok_upload slug={slug}")
                    tt_up = upload_tiktok(
                        video_path=short_mp4,
                        title=short_script["title"],
                        tags=short_script.get("tags", []),
                    )
                    logger.info(f"[STEP_END] tiktok_upload took {time.time()-_t0:.1f}s")
                    results["short_tiktok"] = tt_up
                    logger.info(f"TikTok 쇼츠 업로드 완료: {tt_up['url']}")
                except Exception as e:
                    logger.error(f"TikTok 쇼츠 업로드 실패: {e}")
                    results["short_tiktok_error"] = str(e)

            if os.getenv("IG_REELS_ENABLED", "false").lower() == "true":
                try:
                    from auto_publisher.video_uploader import upload_instagram_reels
                    ig_host = os.getenv("INSTAGRAM_VIDEO_HOST_URL", "")
                    if not ig_host:
                        raise RuntimeError("INSTAGRAM_VIDEO_HOST_URL 미설정")
                    public_url = ig_host.rstrip("/") + "/" + short_mp4.name
                    ig_caption = (short_script.get("title", "") + "\n\n" +
                                  short_script.get("description", ""))[:2200]
                    ig_up = upload_instagram_reels(
                        public_video_url=public_url,
                        caption=ig_caption,
                    )
                    results["short_instagram"] = ig_up
                    logger.info(f"Instagram Reels 업로드 완료: {ig_up['url']}")
                except Exception as e:
                    logger.error(f"Instagram Reels 업로드 실패: {e}")
                    results["short_instagram_error"] = str(e)

    logger.info(f"[STEP_END] do_make_video TOTAL took {time.time()-_t_total:.1f}s slug={slug}")

    # Discord 알림
    try:
        long_url_final = results.get("long_youtube", {}).get("url", "")
        short_url_final = results.get("short_youtube", {}).get("url", "")
        msg = f"📺 롱폼: {long_url_final or '업로드 X'}\n📱 쇼츠: {short_url_final or '업로드 X'}"
        # "업로드 X" 만 보내면 왜 안 올라갔는지 알 수 없어 며칠씩 지나간다.
        for _key, _label in (("upload_skipped", "⚠️ 업로드 보류"), ("long_error", "⚠️ 롱폼 실패")):
            if results.get(_key):
                msg += f"\n{_label}: {results[_key]}"
        notify_discord(
            title=f"[YouTube] {long_script['title'][:60]}",
            url=long_url_final or blog_url,
            description=msg,
            lang=lang, post_type="blog",
        )
    except Exception:
        pass

    return results


def cmd_make_video(args):
    """블로그 slug로 YouTube 영상 생성 + 업로드"""
    slug = args.slug
    lang = getattr(args, "lang", "ko")
    upload = not getattr(args, "no_upload", False)
    privacy = getattr(args, "privacy", "public")
    result = do_make_video(slug=slug, lang=lang, upload=upload, privacy=privacy)
    if result:
        print(f"\n[YouTube] 영상 생성 완료")
        if "long_youtube" in result:
            print(f"  롱폼: {result['long_youtube']['url']}")
        if "short_youtube" in result:
            print(f"  쇼츠: {result['short_youtube']['url']}")
        print(f"  로컬: {result.get('long_mp4', '-')}, {result.get('short_mp4', '-')}")
    else:
        print(f"[YouTube] 실패")
        sys.exit(1)


def cmd_analyze(args):
    """AI 분석 포스트 생성 + 발행"""
    langs = SUPPORTED_LANGUAGES if getattr(args, "all_langs", False) else [getattr(args, "lang", "ko")]

    for lang in langs:
        tickers = getattr(args, "ticker", None)
        if tickers:
            ticker_list = [tickers]
        elif getattr(args, "all_tickers", False):
            ticker_list = LANG_TICKERS.get(lang, ["VOO"])
        else:
            ticker_list = [LANG_TICKERS.get(lang, ["VOO"])[0]]

        for ticker in ticker_list:
            result = do_analyze(ticker=ticker, lang=lang)
            if result:
                print(f"\n[{lang}] {ticker} 분석 완료 — {result['final_action']}")
                print(f"  제목: {result['post']['title']}")
                print(f"  URL: {result['hugo']['url']}")
            else:
                print(f"[{lang}] {ticker} 분석 실패")


def cmd_run(args):
    """즉시 생성 + 발행 (--with-video 시 영상까지 자동 chain)"""
    errors = validate_config()
    if errors:
        for e in errors:
            logger.error(e)
        print("\n설정 오류가 있습니다. .env 파일을 확인해주세요.")
        sys.exit(1)

    langs = SUPPORTED_LANGUAGES if getattr(args, "all_langs", False) else [getattr(args, "lang", "ko")]
    with_video = getattr(args, "with_video", True)

    for lang in langs:
        result = None
        for _attempt in range(5):
            result = do_publish(lang=lang)
            if result:
                break
            logger.warning(f"[{lang}] 토픽 생성 실패, 다음 토픽으로 재시도 ({_attempt + 1}/5)")
        if result:
            print(f"\n[{lang}] 발행 완료!")
            print(f"  제목: {result['post']['title']}")
            for platform, pr in result["publish_results"].items():
                if "url" in pr:
                    print(f"  {platform}: {pr['url']}")
                elif "error" in pr:
                    print(f"  {platform}: 실패 — {pr['error']}")

            # 영상 자동 chain — hugo slug 추출하여 do_make_video 호출
            if with_video:
                hugo_pr = result.get("publish_results", {}).get("hugo") or {}
                slug = hugo_pr.get("slug")
                if slug:
                    logger.info(f"[{lang}] --with-video chain: do_make_video(slug={slug})")
                    try:
                        do_make_video(slug=slug, lang=lang)
                    except Exception as e:
                        logger.error(f"[{lang}] make-video chain 실패 (블로그는 이미 발행됨): {e}",
                                     exc_info=True)
                else:
                    logger.info(f"[{lang}] hugo slug 없음 — make-video chain 스킵")
        else:
            print(f"[{lang}] 발행할 토픽이 없습니다.")


def cmd_schedule(args):
    """스케줄러 데몬 시작"""
    errors = validate_config()
    if errors:
        for e in errors:
            logger.error(e)
        print("\n설정 오류가 있습니다. .env 파일을 확인해주세요.")
        sys.exit(1)

    from auto_publisher.scheduler import start_scheduler
    start_scheduler()


def cmd_generate(args):
    """콘텐츠 생성만 (발행 안 함, 테스트용)"""
    if not validate_config():
        pass  # Gemini만 있으면 됨

    result = do_generate()
    if result:
        post = result["post"]
        print(f"\n{'='*60}")
        print(f"제목: {post['title']}")
        print(f"{'='*60}")
        print(f"메타: {post.get('meta_description', 'N/A')}")
        print(f"태그: {', '.join(post.get('tags', []))}")
        print(f"{'='*60}")
        print(post["content_html"][:2000])
        if len(post["content_html"]) > 2000:
            print(f"\n... (총 {len(post['content_html'])}자, 일부만 표시)")
        print(f"{'='*60}")
    else:
        print("생성할 토픽이 없습니다.")


def cmd_test_login(args):
    """Tistory 로그인 테스트"""
    print("\n=== Tistory 로그인 테스트 ===\n")

    if not TISTORY_KAKAO_ID or not TISTORY_KAKAO_PW or not TISTORY_BLOG_NAME:
        print(".env에 다음 값을 설정해주세요:")
        print("  TISTORY_BLOG_NAME=블로그주소 (xxx.tistory.com의 xxx)")
        print("  TISTORY_KAKAO_ID=카카오 이메일")
        print("  TISTORY_KAKAO_PW=카카오 비밀번호")
        return

    from auto_publisher.publishers.tistory import TistoryPublisher
    publisher = TistoryPublisher(
        blog_name=TISTORY_BLOG_NAME,
        kakao_id=TISTORY_KAKAO_ID,
        kakao_pw=TISTORY_KAKAO_PW,
        headless=False,  # 테스트시 브라우저 보이게
    )

    if publisher.test_login():
        print("✅ 로그인 성공! 세션이 저장되었습니다.")
        print("   이후 자동 발행 시 저장된 세션을 사용합니다.")
    else:
        print("❌ 로그인 실패. 카카오 계정 정보를 확인해주세요.")


def cmd_topics(args):
    """토픽 큐 상태 표시"""
    tm = TopicManager()
    status = tm.get_status()

    print(f"\n=== 토픽 큐 상태 ===")
    print(f"전체: {status['total']}개 | 발행됨: {status['published']}개 | 남은 토픽: {status['remaining']}개")
    print(f"\n카테고리별:")

    for cat, info in status["categories"].items():
        bar = "█" * info["remaining"] + "░" * info["published"]
        print(f"  {cat:12s} | {bar} | 남음 {info['remaining']}/{info['total']}")

    # 다음 토픽 미리보기
    next_topic = tm.get_next_topic()
    if next_topic:
        print(f"\n다음 발행 토픽:")
        print(f"  [{next_topic['category']}] {next_topic['topic']}")
        print(f"  키워드: {', '.join(next_topic['keywords'])}")


def cmd_history(args):
    """발행 이력 표시"""
    tm = TopicManager()
    history = tm.get_history()

    if not history:
        print("\n발행 이력이 없습니다.")
        return

    print(f"\n=== 발행 이력 ({len(history)}건) ===")
    for h in history[-20:]:  # 최근 20건
        print(f"  [{h['published_at'][:16]}] {h['platform']:8s} | {h['topic_id']:12s} | {h.get('url', 'N/A')}")


def do_translate_publish(source_lang: str = "ko", target_lang: str = "en",
                         source_topic_info: dict = None) -> dict | None:
    """ko 포스트 1개를 target_lang으로 번역+현지화하여 발행"""
    import re
    from pathlib import Path

    # 가장 최근 source_lang 포스트 찾기
    src_tm = TopicManager(lang=source_lang)
    src_history = src_tm.get_history()
    if not src_history:
        logger.error(f"[{source_lang}] 번역 원본 없음")
        return None

    # 가장 최근 발행된 포스트 파일 읽기
    latest = src_history[-1]
    src_filepath = Path(latest["url"])
    if not src_filepath.exists():
        logger.error(f"원본 파일 없음: {src_filepath}")
        return None

    src_text = src_filepath.read_text(encoding="utf-8")
    # frontmatter title 추출
    m = re.search(r'^title:\s*"(.+)"', src_text, re.MULTILINE)
    src_title = m.group(1) if m else "untitled"
    # body는 frontmatter 이후
    parts = src_text.split("---", 2)
    src_body = parts[2] if len(parts) >= 3 else src_text

    source_post = {"title": src_title, "content_html": src_body}

    logger.info(f"[{target_lang}] 번역 시작: {src_title}")
    try:
        translated = translate_post(source_post, source_lang, target_lang)
    except Exception as e:
        logger.error(f"번역 실패: {e}", exc_info=True)
        return None

    publisher = HugoPublisher(lang=target_lang)
    hugo_result = publisher.publish(
        title=translated["title"],
        content_html=translated["content_html"],
        tags=translated.get("tags", []),
        meta_description=translated.get("meta_description", ""),
        categories=translated.get("categories") or CATEGORIES_BY_LANG.get(target_lang, ["Investing", "Personal Finance"]),
        primary_keyword=translated.get("primary_keyword", ""),
        keywords_long_tail=translated.get("keywords_long_tail", []),
        schema_faq=translated.get("schema_faq", []),
        content_type=translated.get("content_type", "guide"),
    )
    logger.info(f"[{target_lang}] 번역 발행 완료: {hugo_result['filepath']}")
    notify_discord(translated["title"], hugo_result["url"], lang=target_lang)
    return hugo_result


def cmd_translate(args):
    do_translate_publish(source_lang=args.source_lang, target_lang=args.target_lang)


def cmd_prefill_broll(args):
    """카테고리별 stock B-roll 풀 미리 채우기 — 첫 합성도 캐시 hit 보장."""
    import os
    from auto_publisher.stock_broll import (
        _CATEGORY_QUERIES, _cache_dir, _download_via_pexels, _download_via_pixabay,
    )
    has_pexels = bool(os.getenv("PEXELS_API_KEY", "").strip())
    has_pixabay = bool(os.getenv("PIXABAY_API_KEY", "").strip())
    if not has_pexels and not has_pixabay:
        print("ERROR: PEXELS_API_KEY 또는 PIXABAY_API_KEY 가 .env 에 필요합니다.")
        return
    cats = list(_CATEGORY_QUERIES.keys()) if args.category == "all" else [args.category]
    n = args.per_category
    for cat in cats:
        cdir = _cache_dir() / cat
        cdir.mkdir(parents=True, exist_ok=True)
        existing = len(list(cdir.glob("*.mp4")))
        needed = max(0, n - existing)
        if needed == 0:
            print(f"[{cat}] {existing}개 보유 → skip")
            continue
        print(f"[{cat}] {existing}개 보유, {needed}개 다운로드 중...")
        for i in range(needed):
            result = None
            if has_pexels:
                result = _download_via_pexels(cat, 60.0)
            if result is None and has_pixabay:
                result = _download_via_pixabay(cat, 60.0)
            print(f"  [{i+1}/{needed}] {'OK ' + result.name if result else 'FAIL'}")


def main():
    parser = argparse.ArgumentParser(
        description="Auto Publisher Bot — 한국 투자 니치 콘텐츠 자동 발행",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", help="명령어")

    run_p = subparsers.add_parser("run", help="즉시 생성 + 발행 (기본: 영상까지 chain)")
    run_p.add_argument("--lang", default="ko", choices=SUPPORTED_LANGUAGES, help="발행 언어")
    run_p.add_argument("--all-langs", action="store_true", help="전체 언어 순차 발행")
    run_p.add_argument("--with-video", dest="with_video", action="store_true", default=True,
                       help="블로그 발행 후 자동으로 make-video 실행 (기본 True)")
    run_p.add_argument("--no-video", dest="with_video", action="store_false",
                       help="영상 chain 비활성화 — 블로그만 발행")
    subparsers.add_parser("schedule", help="스케줄러 데몬 시작")
    subparsers.add_parser("generate", help="콘텐츠 생성만 (테스트)")
    subparsers.add_parser("test-login", help="Tistory 로그인 테스트")
    subparsers.add_parser("topics", help="토픽 큐 상태")
    subparsers.add_parser("history", help="발행 이력")
    analyze_p = subparsers.add_parser("analyze", help="AI 시장 분석 포스트 생성 + 발행")
    analyze_p.add_argument("--ticker", default=None, help="분석할 티커 (예: VOO)")
    analyze_p.add_argument("--lang", default="ko", choices=SUPPORTED_LANGUAGES, help="출력 언어")
    analyze_p.add_argument("--all-tickers", action="store_true", help="언어별 기본 티커 전체 분석")
    analyze_p.add_argument("--all-langs", action="store_true", help="전체 언어 순차 발행")

    p_trans = subparsers.add_parser("translate", help="ko 포스트를 다른 언어로 번역+현지화 발행")
    p_trans.add_argument("--from", dest="source_lang", default="ko")
    p_trans.add_argument("--to", dest="target_lang", required=True, choices=["en", "ja", "vi", "id"])

    p_video = subparsers.add_parser("make-video", help="블로그 → 롱폼+쇼츠 영상 생성 + YouTube 업로드")
    p_video.add_argument("--slug", required=True, help="블로그 파일명 (확장자 제외)")
    p_video.add_argument("--lang", default="ko")
    p_video.add_argument("--no-upload", action="store_true", help="로컬 mp4만 생성, YouTube 업로드 스킵")
    p_video.add_argument("--privacy", default="public", choices=["public", "unlisted", "private"])

    p_pre = subparsers.add_parser("prefill-broll",
                                  help="stock B-roll 캐시 풀 미리 채우기 (첫 합성도 캐시 hit)")
    p_pre.add_argument("--category", default="all",
                       help="카테고리 ('all' = 전체 8개, 또는 'etf-analysis' 등 특정)")
    p_pre.add_argument("--per-category", type=int, default=3,
                       help="카테고리당 보유 목표 개수 (default 3)")

    args = parser.parse_args()

    commands = {
        "run": cmd_run,
        "schedule": cmd_schedule,
        "generate": cmd_generate,
        "test-login": cmd_test_login,
        "topics": cmd_topics,
        "history": cmd_history,
        "analyze": cmd_analyze,
        "translate": cmd_translate,
        "make-video": cmd_make_video,
        "prefill-broll": cmd_prefill_broll,
    }

    if args.command in commands:
        commands[args.command](args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
