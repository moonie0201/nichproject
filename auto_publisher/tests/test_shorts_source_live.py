"""영상 소재는 사이트에 살아있는 글에서만 고른다.

애드센스 심사 모드가 영상 경로를 통과시키는 근거는 "쇼츠는 이미 라이브에
있는 글만 소재로 쓰므로 사이트는 한 글자도 안 바뀐다" 였다(2026-08-28).
그런데 소재 선택은 로컬 .md 의 mtime 만 봤다. 근거가 강제되지 않았다.

실측(2026-09-05): overlay 제외 목록에 든 글이 소재로 뽑혀 롱폼이 만들어졌고
설명란이 404 를 가리킨 채 공개 발행됐다.

업로드 직전 게이트(should_upload)로도 막히지만, 여기서 거르면 영상 합성
6분을 아예 안 쓴다.
"""
from pathlib import Path

import pytest

from auto_publisher.shorts_auto import find_latest_publishable_slug


@pytest.fixture
def content(tmp_path):
    d = tmp_path / "ko" / "study"
    d.mkdir(parents=True)
    for i, name in enumerate(["oldest", "middle", "newest"]):
        f = d / f"{name}.md"
        f.write_text("본문", encoding="utf-8")
        import os
        os.utime(f, (1000 + i * 100, 1000 + i * 100))
    return tmp_path


def test_picks_newest_when_all_live(content):
    got = find_latest_publishable_slug(content, lang="ko", is_live=lambda **k: True)
    assert got["slug"] == "newest"


def test_skips_dead_and_falls_back_to_next_newest(content):
    """제외된 글 하나 때문에 채널이 멈추면 안 된다 — 다음 글로 내려간다."""
    got = find_latest_publishable_slug(
        content, lang="ko", is_live=lambda slug, **k: slug != "newest"
    )
    assert got["slug"] == "middle"


def test_returns_none_when_nothing_is_live(content):
    assert find_latest_publishable_slug(content, lang="ko", is_live=lambda **k: False) is None


def test_no_check_when_predicate_absent(content):
    """기본값은 기존 동작 — 네트워크를 두드리지 않는다."""
    assert find_latest_publishable_slug(content, lang="ko")["slug"] == "newest"


def test_predicate_receives_section_and_lang(content):
    seen = {}
    find_latest_publishable_slug(
        content, lang="ko",
        is_live=lambda slug, section, lang: seen.update(
            {"slug": slug, "section": section, "lang": lang}) or True,
    )
    assert seen == {"slug": "newest", "section": "study", "lang": "ko"}


def test_dead_check_runs_only_until_first_live(content):
    """살아있는 글을 찾으면 더 두드리지 않는다."""
    calls = []
    find_latest_publishable_slug(
        content, lang="ko",
        is_live=lambda slug, **k: calls.append(slug) or True,
    )
    assert calls == ["newest"]
