"""video_cache 경로가 틀려 중복 제거가 통째로 죽어 있던 것.

실측(2026-09-07): 같은 글이 5~12일 연속 유튜브에 업로드됐다.
  "SCHD 배당 함정"  12회
  "ISA 만기 60일"   10회

run_shorts_auto_latest 가 WORKSPACE/.omc/video_cache 를 봤는데 실제 캐시는
NICHPROJECT/.omc/video_cache 에 있다(146개). 없는 디렉토리라
list_videoed_slugs 가 항상 빈 집합을 돌려줬고, "이미 영상화된 slug 제외"가
아무것도 제외하지 않았다. 조회수도 그에 맞게 무너졌다(151 → 1).
"""
from pathlib import Path

import n8n.bridge_api as bridge


def test_video_cache_dir_exists():
    """경로가 실재해야 중복 제거가 동작한다. 없는 경로는 조용히 빈 집합이 된다."""
    from auto_publisher.shorts_auto import list_videoed_slugs

    cache = bridge.VIDEO_CACHE_DIR
    assert cache.is_dir(), f"video_cache 경로가 없다: {cache}"
    assert len(list_videoed_slugs(cache)) > 0, "영상화된 slug 가 하나도 안 잡힌다"


def test_video_cache_is_under_nichproject():
    assert bridge.VIDEO_CACHE_DIR == bridge.NICHPROJECT / ".omc" / "video_cache"
