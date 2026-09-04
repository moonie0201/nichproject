"""긴 문장만 골라 재작성하는 repair 패스 검증.

ChatGPT High 권고: 60자 제한은 생성 프롬프트가 아니라 후처리로 보장한다.
프롬프트에 "60자 이내" 를 다섯 곳에 써도 지켜지지 않았다 — 실측(2026-09-03)
롱폼 대본의 문장 30%(17/56)가 60자를 넘었다.

핵심 설계:
  - 기계적 절단은 금물이다. 한국어는 조사·어미가 붙어 있어 글자 수로 자르면
    의미가 깨진다.
  - 문제 문장만 LLM 에 보낸다. 대본 전체를 재생성하면 멀쩡한 문장까지 바뀌고
    호출 비용이 몇 배가 된다.
  - LLM 이 실패하거나 응답이 이상하면 원문을 유지한다. 조용히 망가뜨리는 것이
    긴 문장보다 나쁘다.
"""
import pytest

from auto_publisher.video_script import repair_long_sentences, split_sentences_ko


LONG = "국세청 연금계좌 세액공제 지침에 따르면 ISA 만기 자금을 연금계좌로 이체할 경우 전환금액의 10퍼센트까지 추가 세액공제가 적용됩니다"
SHORT_A = "ISA 만기 자금은 연금계좌로 옮길 수 있습니다."
SHORT_B = "전환금액의 10퍼센트까지 추가 세액공제가 적용됩니다."


def _chapters(*texts):
    return [{"start_sec": i * 60, "title": f"C{i}", "text": t, "chart": None}
            for i, t in enumerate(texts)]


# ── 문장 분리 ────────────────────────────────────────────────

def test_split_keeps_sentence_terminators():
    out = split_sentences_ko("첫 문장이다. 둘째 문장이다! 셋째인가?")
    assert len(out) == 3
    assert out[0].endswith(".") and out[1].endswith("!") and out[2].endswith("?")


def test_split_does_not_break_on_decimal_numbers():
    """3.25% 같은 소수점에서 문장을 끊으면 안 된다 — 금융 글에 흔하다."""
    out = split_sentences_ko("배당률은 3.25% 입니다. 보수는 0.06% 입니다.")
    assert len(out) == 2, out


def test_split_empty_is_safe():
    assert split_sentences_ko("") == []
    assert split_sentences_ko("   ") == []


# ── repair: 긴 문장만 건드린다 ───────────────────────────────

def test_only_long_sentences_are_sent_to_llm():
    seen = []

    def fake(prompt, context=""):
        seen.append(prompt)
        return {"repaired": [[SHORT_A, SHORT_B]]}

    chs = _chapters(f"짧은 문장이다. {LONG}.")
    out = repair_long_sentences(chs, "ko", max_chars=60, llm=fake)
    assert len(seen) == 1, "긴 문장이 있는 챕터만 호출해야 한다"
    assert "짧은 문장이다" not in seen[0], "멀쩡한 문장을 LLM 에 보내지 않는다"
    assert LONG[:20] in seen[0]
    assert "짧은 문장이다." in out[0]["text"], "손대지 않은 문장은 그대로 남는다"


def test_no_long_sentence_means_no_llm_call():
    """고칠 게 없으면 호출하지 않는다 — 비용과 지연을 아낀다."""
    called = []
    chs = _chapters("짧다. 이것도 짧다.")
    out = repair_long_sentences(chs, "ko", max_chars=60,
                                llm=lambda p, context="": called.append(1) or {"repaired": []})
    assert called == []
    assert out == chs


def test_repaired_sentences_replace_the_long_one():
    chs = _chapters(f"{LONG}.")
    out = repair_long_sentences(chs, "ko", max_chars=60,
                                llm=lambda p, context="": {"repaired": [[SHORT_A, SHORT_B]]})
    text = out[0]["text"]
    assert SHORT_A in text and SHORT_B in text
    assert LONG not in text


# ── 실패 시 원문 유지 ────────────────────────────────────────

def test_llm_failure_keeps_original():
    def boom(prompt, context=""):
        raise RuntimeError("LLM down")

    chs = _chapters(f"{LONG}.")
    out = repair_long_sentences(chs, "ko", max_chars=60, llm=boom)
    assert LONG in out[0]["text"], "실패하면 원문을 유지한다"


def test_rejects_replacement_that_is_still_too_long():
    """고쳐 놓고 여전히 길면 받아들이지 않는다."""
    still_long = LONG + " 그리고 덧붙이자면 이 조건은 계좌마다 다르게 적용됩니다"
    chs = _chapters(f"{LONG}.")
    out = repair_long_sentences(chs, "ko", max_chars=60,
                                llm=lambda p, context="": {"repaired": [[still_long]]})
    assert LONG in out[0]["text"]


def test_rejects_empty_replacement():
    chs = _chapters(f"{LONG}.")
    for bad in ({"repaired": []}, {"repaired": [[]]}, {"repaired": [["  "]]}, {}, None):
        out = repair_long_sentences(chs, "ko", max_chars=60, llm=lambda p, context="", b=bad: b)
        assert LONG in out[0]["text"], f"빈 응답 거부 실패: {bad}"


def test_rejects_replacement_that_drops_numbers():
    """숫자가 사라지면 사실이 날아간 것이다 — 이 사이트는 계산 오류로 데였다."""
    chs = _chapters(f"{LONG}.")
    out = repair_long_sentences(chs, "ko", max_chars=60,
                                llm=lambda p, context="": {"repaired": [["ISA 자금은 옮길 수 있습니다.",
                                                                        "추가 세액공제가 적용됩니다."]]})
    assert LONG in out[0]["text"], "10퍼센트가 사라진 교정은 거부해야 한다"


def test_keeps_numbers_when_preserved():
    chs = _chapters(f"{LONG}.")
    out = repair_long_sentences(chs, "ko", max_chars=60,
                                llm=lambda p, context="": {"repaired": [[SHORT_A, SHORT_B]]})
    assert "10퍼센트" in out[0]["text"]


# ── 전체 통과 ────────────────────────────────────────────────

def test_result_has_no_long_sentences_when_repair_succeeds():
    chs = _chapters(f"{LONG}. 짧다.", f"{LONG}.")
    out = repair_long_sentences(chs, "ko", max_chars=60,
                                llm=lambda p, context="": {"repaired": [[SHORT_A, SHORT_B]]})
    for ch in out:
        for s in split_sentences_ko(ch["text"]):
            assert len(s.strip()) <= 60, s


# ── 호출 횟수: 문장마다 부르면 비용이 폭증한다 ───────────────
#
# 실측(2026-09-04): 문장별 개별 호출로 롱폼 1편에 LLM 40회 / 562초가 나왔다.
# 교정 전 12회였다. 챕터의 긴 문장을 한 번에 보내야 한다.

def test_one_call_per_chapter_not_per_sentence():
    calls = []

    def fake(prompt, context=""):
        calls.append(prompt)
        # 프롬프트에 들어온 문장 수만큼 짧은 문장을 돌려준다
        n = prompt.count("\n- ") or 1
        return {"repaired": [[f"짧은 문장 {i}-1이다.", f"짧은 문장 {i}-2이다."] for i in range(n)]}

    long_a = "가나다라마바사아자차카타파하" * 6      # 78자
    long_b = "일이삼사오육칠팔구십" * 8              # 80자
    assert len(long_a) > 60 and len(long_b) > 60
    chs = _chapters(f"{long_a}. {long_b}. 짧다.")
    repair_long_sentences(chs, "ko", max_chars=60, llm=fake)
    assert len(calls) == 1, f"챕터당 1회여야 한다: {len(calls)}회"
    assert long_a[:15] in calls[0] and long_b[:15] in calls[0], "긴 문장을 함께 보낸다"


# ── 조각이 문장으로 끝나야 한다 ──────────────────────────────
#
# 실측(2026-09-04): LLM 이 이렇게 답했다.
#
#   ["주택 구입이나 ... 중도 인출하면요,",          ← 쉼표로 끝남
#    "그동안 감면받았던 세액공제 혜택이 전액 환수됩니다."]
#
# 조각별 길이는 38자/28자로 통과하지만, 다시 이어 붙이면 67자 한 문장으로
# 되돌아간다. 문장 분리는 종결부호를 기준으로 하기 때문이다. 교정을 통과했는데
# 60자 초과가 9개 남아 있던 이유가 이것이다.

def test_rejects_fragment_not_ending_with_terminator():
    """쉼표·연결어미로 끝나는 조각은 문장이 아니다.

    조각별 길이는 통과하지만 이어 붙이면 원래 길이로 되돌아간다 — 문장 분리가
    종결부호 기준이기 때문이다. 실측에서 이 때문에 교정을 "통과" 한 67~104자
    문장이 9개 남았다.
    """
    frag = ["주택 구입이나 긴급 생활자금 등으로 만 55세 전에 중도 인출하면요,",
            "그동안 감면받았던 세액공제 혜택이 전액 환수됩니다."]
    assert all(len(x) <= 60 for x in frag), "조각별로는 통과하는 상황을 재현한다"
    assert len(" ".join(frag)) > 60, "이어 붙이면 초과한다"

    chs = _chapters(" ".join(frag))
    out = repair_long_sentences(chs, "ko", max_chars=60,
                                llm=lambda p, context="": {"repaired": [frag]})
    # 이런 응답은 거부돼 원문이 유지된다(고쳐지지 않은 채 통과하는 것보다 낫다).
    # 실제 해법은 프롬프트에서 "각 문장은 마침표로 끝나야 한다"를 요구하는 것이고,
    # 그 뒤 실측에서 60자 초과가 3개 → 0개가 됐다.
    assert " ".join(frag) in out[0]["text"], "쉼표로 끝나는 조각은 받아들이지 않는다"


def test_result_actually_has_no_long_sentence_after_rejoin():
    """조각을 이어 붙인 뒤 다시 나눠도 60자를 넘지 않아야 한다.

    조각별 검사만으로는 부족하다 — 최종 텍스트를 다시 분리해 확인한다.
    """
    good = ["ISA 만기 자금은 연금계좌로 옮길 수 있습니다.",
            "전환금액의 10퍼센트까지 추가 세액공제가 적용됩니다."]
    chs = _chapters(f"{LONG}.")
    out = repair_long_sentences(chs, "ko", max_chars=60,
                                llm=lambda p, context="": {"repaired": [good]})
    for s in split_sentences_ko(out[0]["text"]):
        assert len(s) <= 60, f"{len(s)}자: {s}"
