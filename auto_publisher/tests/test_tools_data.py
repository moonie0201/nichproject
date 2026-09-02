"""계산기 데이터 공급 파이프라인 TDD 테스트.

이 파이프라인은 한 번 정지해서 80일 방치됐고, 그동안 환율이 11% 틀어졌으며
QYLD 배당률은 3배 잘못된 값이 라이브에 떠 있었다. 그래서 "값을 잘 가져오는가"
보다 **실패할 때 어떻게 실패하는가**를 주로 검증한다.

핵심 불변조건:
  1. 실패는 조용히 넘어가면 안 된다 — 특히 성공으로 위장하면 안 된다.
  2. 갱신에 실패한 값은 사라지지 않고 직전 값이 남아야 한다.
  3. 갱신이 실제로 일어났을 때만 data_as_of 를 찍는다.
  4. 말이 안 되는 값은 받아쓰지 않는다.

네트워크는 타지 않는다. urlopen 과 yfinance 를 스텁으로 갈아끼운다.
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
        "SCHD": {"name": "Schwab", "yield_pct": 3.25, "expense_ratio_pct": 0.06},
        "QYLD": {"name": "Global X", "yield_pct": 4.0, "expense_ratio_pct": 0.6},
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


def stub_yfinance(monkeypatch, per_ticker):
    """yfinance 를 갈아끼운다.

    per_ticker: {티커: (분배금리스트, 종가)} 또는 {티커: Exception}
    """
    import pandas as pd

    now = datetime.now(timezone.utc)

    class _Ticker:
        def __init__(self, sym):
            self.sym = sym
            spec = per_ticker.get(sym)
            if isinstance(spec, Exception):
                raise spec
            self.spec = spec

        @property
        def dividends(self):
            divs, _ = self.spec
            idx = [now - timedelta(days=30 * (i + 1)) for i in range(len(divs))]
            return pd.Series(divs, index=pd.DatetimeIndex(idx))

        def history(self, period=None):
            _, px = self.spec
            if px is None:
                return pd.DataFrame({"Close": []})
            return pd.DataFrame({"Close": [px]})

    mod = types.ModuleType("yfinance")
    mod.Ticker = _Ticker
    monkeypatch.setitem(sys.modules, "yfinance", mod)


# ── _sane: 말이 안 되는 값을 걸러낸다 ────────────────────────

@pytest.mark.parametrize("field,value,ok", [
    ("yield_pct", 3.01, True),
    ("yield_pct", 0.0, True),
    ("yield_pct", 25.0, True),
    ("yield_pct", 25.1, False),
    ("yield_pct", -0.1, False),
    ("expense_ratio_pct", 0.06, True),
    ("expense_ratio_pct", 3.5, False),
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


# ── refresh_yields ───────────────────────────────────────────

def test_refresh_yields_computes_trailing_rate(data_dir, monkeypatch):
    """12개월 분배금 합계 ÷ 종가. QYLD 3배 오류를 잡아낸 계산식."""
    stub_yfinance(monkeypatch, {
        "SCHD": ([0.262, 0.262, 0.262, 0.262], 34.81),   # 1.048 / 34.81 = 3.01%
        "QYLD": ([0.1772] * 12, 18.17),                   # 2.1264 / 18.17 = 11.70%
    })
    assert tools_data.refresh_yields() is True
    tk = read(data_dir, "tickers.json")["tickers"]
    assert tk["SCHD"]["yield_pct"] == pytest.approx(3.01, abs=0.01)
    assert tk["QYLD"]["yield_pct"] == pytest.approx(11.7, abs=0.02)


def test_refresh_yields_stamps_date_and_metric(data_dir, monkeypatch):
    stub_yfinance(monkeypatch, {
        "SCHD": ([0.30] * 4, 34.81),
        "QYLD": ([0.1772] * 12, 18.17),
    })
    tools_data.refresh_yields()
    d = read(data_dir, "tickers.json")
    assert d["data_as_of"] == date.today().isoformat()
    assert d["yield_metric"] == "trailing_12m_distribution_rate"
    assert "12개월" in d["yield_metric_note"], "어떤 정의를 썼는지 밝혀야 한다"


def test_refresh_yields_total_failure_does_not_stamp_date(data_dir, monkeypatch):
    """전부 실패했는데 날짜만 새로 찍히면 최신 데이터인 척하게 된다.

    이 파이프라인이 실제로 갖고 있던 결함이다.
    """
    stub_yfinance(monkeypatch, {
        "SCHD": RuntimeError("boom"),
        "QYLD": RuntimeError("boom"),
    })
    assert tools_data.refresh_yields() is False
    d = read(data_dir, "tickers.json")
    assert d["data_as_of"] == "2026-06-14", "날짜를 건드리면 안 된다"
    assert d["tickers"]["QYLD"]["yield_pct"] == 4.0, "기존 값 유지"


def test_refresh_yields_isolates_per_ticker_failure(data_dir, monkeypatch):
    """한 티커가 죽어도 나머지는 갱신돼야 한다."""
    stub_yfinance(monkeypatch, {
        "SCHD": ([0.262] * 4, 34.81),
        "QYLD": RuntimeError("데이터 없음"),
    })
    assert tools_data.refresh_yields() is True
    tk = read(data_dir, "tickers.json")["tickers"]
    assert tk["SCHD"]["yield_pct"] == pytest.approx(3.01, abs=0.01)
    assert tk["QYLD"]["yield_pct"] == 4.0, "실패한 티커는 직전 값 유지"


def test_refresh_yields_skips_missing_price(data_dir, monkeypatch):
    """종가가 없으면 0 으로 나누게 된다 — 계산 자체를 건너뛴다."""
    stub_yfinance(monkeypatch, {
        "SCHD": ([0.262] * 4, 34.81),
        "QYLD": ([0.1772] * 12, None),
    })
    tools_data.refresh_yields()
    assert read(data_dir, "tickers.json")["tickers"]["QYLD"]["yield_pct"] == 4.0


def test_refresh_yields_rejects_out_of_range(data_dir, monkeypatch):
    """분배금이 말이 안 되게 크면(데이터 오염) 받아쓰지 않는다."""
    stub_yfinance(monkeypatch, {
        "SCHD": ([0.262] * 4, 34.81),
        "QYLD": ([10.0] * 12, 18.17),   # 660% — sanity 밖
    })
    tools_data.refresh_yields()
    assert read(data_dir, "tickers.json")["tickers"]["QYLD"]["yield_pct"] == 4.0


def test_refresh_yields_no_change_does_not_stamp(data_dir, monkeypatch):
    """값이 그대로면 날짜도 그대로. 안 바뀐 걸 새 데이터인 척하면 안 된다."""
    stub_yfinance(monkeypatch, {
        "SCHD": ([3.25 * 34.81 / 100 / 4] * 4, 34.81),
        "QYLD": ([4.0 * 18.17 / 100 / 12] * 12, 18.17),
    })
    assert tools_data.refresh_yields() is False
    assert read(data_dir, "tickers.json")["data_as_of"] == "2026-06-14"


def test_refresh_yields_warns_on_large_drift(data_dir, monkeypatch, capsys):
    """QYLD 4.0% → 11.7% 같은 큰 변동은 적용하되 반드시 알린다."""
    stub_yfinance(monkeypatch, {
        "SCHD": ([0.262] * 4, 34.81),
        "QYLD": ([0.1772] * 12, 18.17),
    })
    tools_data.refresh_yields()
    out = capsys.readouterr().out
    assert "QYLD" in out and "변동" in out, f"드리프트 경보가 없다: {out}"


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
    _answers(monkeypatch, ["3.10", "11.70"])
    assert tools_data.update_tickers() is True
    tk = read(data_dir, "tickers.json")["tickers"]
    assert tk["SCHD"]["yield_pct"] == 3.10
    assert tk["QYLD"]["yield_pct"] == 11.70


def test_update_tickers_blank_keeps_value(data_dir, monkeypatch):
    """엔터만 치면 건드리지 않는다. 전부 엔터면 날짜도 그대로."""
    _answers(monkeypatch, ["", ""])
    assert tools_data.update_tickers() is False
    d = read(data_dir, "tickers.json")
    assert d["tickers"]["SCHD"]["yield_pct"] == 3.25
    assert d["data_as_of"] == "2026-06-14", "안 바뀌었으면 최신인 척하지 않는다"


def test_update_tickers_rejects_out_of_range(data_dir, monkeypatch):
    """오타로 3.25 대신 325 를 넣어도 그대로 받아쓰면 안 된다."""
    _answers(monkeypatch, ["325", ""])
    tools_data.update_tickers()
    assert read(data_dir, "tickers.json")["tickers"]["SCHD"]["yield_pct"] == 3.25


def test_update_tickers_rejects_non_numeric(data_dir, monkeypatch):
    _answers(monkeypatch, ["삼점이오", ""])
    tools_data.update_tickers()
    assert read(data_dir, "tickers.json")["tickers"]["SCHD"]["yield_pct"] == 3.25


def test_update_tickers_records_sources(data_dir, monkeypatch):
    """어디서 가져온 값인지 남겨야 나중에 검증할 수 있다."""
    _answers(monkeypatch, ["3.10", ""])
    tools_data.update_tickers()
    d = read(data_dir, "tickers.json")
    assert "source_urls" in d and "SCHD" in d["source_urls"]
