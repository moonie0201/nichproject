"""계산기 데이터 공급 파이프라인 TDD 테스트.

이 파이프라인은 한 번 정지해서 80일 방치됐고, 그동안 환율이 11% 틀어졌으며
QYLD 배당률은 3배 잘못된 값이 라이브에 떠 있었다. 그래서 "값을 잘 가져오는가"
보다 **실패할 때 어떻게 실패하는가**를 주로 검증한다.

핵심 불변조건:
  1. 실패는 조용히 넘어가면 안 된다 — 특히 성공으로 위장하면 안 된다.
  2. 갱신에 실패한 값은 사라지지 않고 직전 값이 남아야 한다.
  3. 갱신이 실제로 일어났을 때만 data_as_of 를 찍는다.
  4. 말이 안 되는 값은 받아쓰지 않는다.

배당률·수익률은 더 이상 이 파이프라인이 공급하지 않는다. Yahoo(yfinance)
재배포 금지 때문에 통째로 뺐고, 계산기에서 사용자가 직접 넣는다. 그래서
남은 자동 갱신 대상은 환율뿐이고, 티커 파일은 발행사 공시 운용보수만
사람이 손으로 유지한다.

네트워크는 타지 않는다. urlopen 을 스텁으로 갈아끼운다.
"""

import io
import json
import sys
import types
from datetime import date, datetime, timedelta, timezone

import pytest

from auto_publisher import tools_data


# ── 공통 픽스처 ──────────────────────────────────────────────

FX_SEED = {
    "data_as_of": "2026-06-14",
    "source": "이전 출처",
    "base": "USD",
    "rates": {"USD": 1, "KRW": 1517.89, "JPY": 160.185, "IDR": 17916.0},
}

TICKERS_SEED = {
    "data_as_of": "2026-06-14",
    "source": "이전 출처",
    "tickers": {
        "SCHD": {"name": "Schwab", "expense_ratio_pct": 0.06},
        "QYLD": {"name": "Global X", "expense_ratio_pct": 0.6},
    },
}


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """tools_data 가 tmp 디렉토리를 보게 한다. 실제 사이트 데이터를 건드리지 않는다."""
    d = tmp_path / "tools"
    d.mkdir()
    (d / "fx.json").write_text(json.dumps(FX_SEED, ensure_ascii=False), encoding="utf-8")
    (d / "tickers.json").write_text(json.dumps(TICKERS_SEED, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(tools_data, "DATA_DIR", d)
    return d


def read(d, name):
    return json.loads((d / name).read_text(encoding="utf-8"))


def stub_urlopen(monkeypatch, payload=None, exc=None):
    """urllib.request.urlopen 을 갈아끼운다. exc 가 주어지면 그것을 던진다."""
    class _Resp:
        def __init__(self, body):
            self._body = body
        def read(self):
            return self._body
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    def fake(req, timeout=None):
        if exc is not None:
            raise exc
        return _Resp(json.dumps(payload).encode("utf-8"))

    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen", fake)


# ── _sane: 말이 안 되는 값을 걸러낸다 ────────────────────────

@pytest.mark.parametrize("field,value,ok", [
    ("expense_ratio_pct", 0.06, True),
    ("expense_ratio_pct", 0.0, True),
    ("expense_ratio_pct", 3.0, True),
    ("expense_ratio_pct", 3.5, False),
    ("expense_ratio_pct", -0.1, False),
])
def test_sane_ranges(field, value, ok):
    assert tools_data._sane(field, value) is ok


def test_sane_unknown_field_passes():
    """모르는 필드는 막지 않는다 — 새 필드를 추가할 때 조용히 죽으면 안 된다."""
    assert tools_data._sane("무슨필드", 1e9) is True


# ── _atomic_write_json: 반쪽 파일이 남으면 안 된다 ───────────

def test_atomic_write_replaces_content(tmp_path):
    p = tmp_path / "a.json"
    p.write_text('{"old": 1}', encoding="utf-8")
    tools_data._atomic_write_json(p, {"new": 2})
    assert json.loads(p.read_text(encoding="utf-8")) == {"new": 2}


def test_atomic_write_leaves_original_on_failure(tmp_path, monkeypatch):
    """직렬화가 도중에 터져도 원본이 살아 있어야 한다.

    반쪽짜리 JSON 이 남으면 사이트가 그걸 읽고 계산기가 통째로 죽는다.
    """
    p = tmp_path / "a.json"
    p.write_text('{"old": 1}', encoding="utf-8")

    class Boom(Exception):
        pass

    def exploding_dump(obj, fp, **kw):
        fp.write('{"partial":')   # 반쪽만 쓰고
        raise Boom()

    monkeypatch.setattr(tools_data.json, "dump", exploding_dump)
    with pytest.raises(Boom):
        tools_data._atomic_write_json(p, {"new": 2})

    assert json.loads(p.read_text(encoding="utf-8")) == {"old": 1}
    leftovers = [f.name for f in tmp_path.iterdir() if f.name != "a.json"]
    assert leftovers == [], f"임시 파일이 남았다: {leftovers}"


# ── refresh_fx ───────────────────────────────────────────────

def test_refresh_fx_success(data_dir, monkeypatch):
    stub_urlopen(monkeypatch, {"date": "2026-09-01",
                              "rates": {"KRW": 1374.61, "JPY": 160.16, "IDR": 17745.0}})
    assert tools_data.refresh_fx() is True
    fx = read(data_dir, "fx.json")
    assert fx["rates"]["KRW"] == 1374.61
    assert fx["rates"]["USD"] == 1, "USD 는 항상 기준통화 1 이어야 한다"
    assert fx["data_as_of"] == "2026-09-01", "ECB 고시일을 그대로 쓴다"
    assert "European Central Bank" in fx["source"]


def test_refresh_fx_network_failure_keeps_everything(data_dir, monkeypatch):
    """네트워크가 죽어도 기존 환율이 그대로 남아야 한다."""
    stub_urlopen(monkeypatch, exc=OSError("network down"))
    assert tools_data.refresh_fx() is False
    assert read(data_dir, "fx.json") == FX_SEED, "파일이 전혀 바뀌면 안 된다"


def test_refresh_fx_empty_payload_keeps_everything(data_dir, monkeypatch):
    """빈 응답을 성공으로 착각하면 모든 금액이 USD 로 강등된다."""
    stub_urlopen(monkeypatch, {"date": "2026-09-01", "rates": {}})
    assert tools_data.refresh_fx() is False
    assert read(data_dir, "fx.json") == FX_SEED


def test_refresh_fx_partial_failure_keeps_previous_rate(data_dir, monkeypatch):
    """일부 통화만 못 받아도 그 통화의 직전 값이 남아야 한다.

    사라지면 safeCurrency 가 USD 로 강등해서, 한국어 페이지가 갑자기 달러로
    바뀐다. 값이 조금 낡은 것보다 통화가 통째로 사라지는 쪽이 나쁘다.
    """
    stub_urlopen(monkeypatch, {"date": "2026-09-01", "rates": {"JPY": 160.16}})
    assert tools_data.refresh_fx() is True
    fx = read(data_dir, "fx.json")
    rates = fx["rates"]
    assert rates["JPY"] == 160.16, "받은 값은 갱신"
    assert rates["KRW"] == FX_SEED["rates"]["KRW"], "못 받은 값은 직전 값 유지"
    assert rates["IDR"] == FX_SEED["rates"]["IDR"]
    assert fx["data_as_of"] == FX_SEED["data_as_of"], (
        "일부만 받았는데 오늘 날짜를 찍으면 낡은 KRW 가 최신인 척하게 된다"
    )


def test_refresh_fx_rejects_nonpositive_rate(data_dir, monkeypatch):
    """0 이나 음수 환율을 받아쓰면 모든 금액이 0 이 된다."""
    stub_urlopen(monkeypatch, {"date": "2026-09-01",
                              "rates": {"KRW": 0, "JPY": -1, "IDR": 17745.0}})
    assert tools_data.refresh_fx() is True
    rates = read(data_dir, "fx.json")["rates"]
    assert rates["KRW"] == FX_SEED["rates"]["KRW"]
    assert rates["JPY"] == FX_SEED["rates"]["JPY"]
    assert rates["IDR"] == 17745.0


# ── check_freshness ──────────────────────────────────────────

def _stamp(d, name, days_ago):
    p = d / name
    obj = json.loads(p.read_text(encoding="utf-8"))
    obj["data_as_of"] = (date.today() - timedelta(days=days_ago)).isoformat()
    p.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def test_check_freshness_ok_when_recent(data_dir):
    _stamp(data_dir, "fx.json", 1)
    _stamp(data_dir, "tickers.json", 3)
    assert tools_data.check_freshness(max_age_days=45) is True


def test_check_freshness_boundary(data_dir):
    """정확히 임계일은 아직 STALE 이 아니다 — 하루 차이로 알림이 튀면 안 된다."""
    _stamp(data_dir, "fx.json", 45)
    _stamp(data_dir, "tickers.json", 45)
    assert tools_data.check_freshness(max_age_days=45) is True
    _stamp(data_dir, "fx.json", 46)
    assert tools_data.check_freshness(max_age_days=45) is False


def test_check_freshness_detects_the_80_day_outage(data_dir):
    """실제로 일어났던 상황 — 80일 정지를 잡아야 한다."""
    _stamp(data_dir, "fx.json", 80)
    _stamp(data_dir, "tickers.json", 80)
    assert tools_data.check_freshness(max_age_days=45) is False


def test_check_freshness_unreadable_file_is_not_ok(data_dir):
    """파일이 깨졌는데 '정상' 이라고 하면 아무도 모른 채 방치된다."""
    (data_dir / "fx.json").write_text("{ 깨진 json", encoding="utf-8")
    assert tools_data.check_freshness(max_age_days=45) is False


# ── update_tickers: 사람이 손으로 넣는 경로 ──────────────────

def _answers(monkeypatch, seq):
    """input() 을 정해진 답변 순서로 갈아끼운다."""
    it = iter(seq)
    monkeypatch.setattr("builtins.input", lambda prompt="": next(it, ""))


def test_update_tickers_applies_valid_value(data_dir, monkeypatch):
    _answers(monkeypatch, ["0.07", "0.61"])
    assert tools_data.update_tickers() is True
    tk = read(data_dir, "tickers.json")["tickers"]
    assert tk["SCHD"]["expense_ratio_pct"] == 0.07
    assert tk["QYLD"]["expense_ratio_pct"] == 0.61


def test_update_tickers_blank_keeps_value(data_dir, monkeypatch):
    """엔터만 치면 건드리지 않는다. 전부 엔터면 날짜도 그대로."""
    _answers(monkeypatch, ["", ""])
    assert tools_data.update_tickers() is False
    d = read(data_dir, "tickers.json")
    assert d["tickers"]["SCHD"]["expense_ratio_pct"] == 0.06
    assert d["data_as_of"] == "2026-06-14", "안 바뀌었으면 최신인 척하지 않는다"


def test_update_tickers_rejects_out_of_range(data_dir, monkeypatch):
    """오타로 0.06 대신 6 을 넣어도 그대로 받아쓰면 안 된다."""
    _answers(monkeypatch, ["6", ""])
    tools_data.update_tickers()
    assert read(data_dir, "tickers.json")["tickers"]["SCHD"]["expense_ratio_pct"] == 0.06


def test_update_tickers_rejects_non_numeric(data_dir, monkeypatch):
    _answers(monkeypatch, ["영점영육", ""])
    tools_data.update_tickers()
    assert read(data_dir, "tickers.json")["tickers"]["SCHD"]["expense_ratio_pct"] == 0.06


def test_update_tickers_records_sources(data_dir, monkeypatch):
    """어디서 가져온 값인지 남겨야 나중에 검증할 수 있다."""
    _answers(monkeypatch, ["0.07", ""])
    tools_data.update_tickers()
    d = read(data_dir, "tickers.json")
    assert "source_urls" in d and "SCHD" in d["source_urls"]


# ── 배포되는 tickers.json 자체를 검사한다 ────────────────────

def test_shipped_tickers_has_no_market_data():
    """Yahoo 유래 필드가 다시 기어들어오면 여기서 잡는다.

    배당률·수익률은 재배포 금지라 통째로 뺐고 계산기에서 사용자가 넣는다.
    누군가 편하다고 되살리면 라이선스 위반이 조용히 라이브로 나간다.
    """
    d = json.loads((tools_data.DATA_DIR / "tickers.json").read_text(encoding="utf-8"))
    banned = ("yield", "return", "dividend", "distribution", "price", "nav")
    raw = json.dumps(d, ensure_ascii=False).lower()
    assert "yahoo" not in raw, "Yahoo 유래 데이터를 배포하면 안 된다"
    for key in d:
        assert not any(b in key.lower() for b in banned), f"금지 필드: {key}"
    for tk, meta in d["tickers"].items():
        for key in meta:
            assert not any(b in key.lower() for b in banned), f"{tk}.{key} 는 배포 금지"


def test_shipped_tickers_source_note_is_true():
    """note 가 '발행사 공식 자료 기준' 이라 써 있는데 실제로는 Yahoo 였다.
    적어도 무엇이 남아 있고 무엇이 없는지는 맞게 적혀 있어야 한다."""
    d = json.loads((tools_data.DATA_DIR / "tickers.json").read_text(encoding="utf-8"))
    text = d.get("source", "") + d.get("note", "")
    assert "운용보수" in text and "직접 입력" in text
