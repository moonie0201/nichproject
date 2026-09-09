/* 포트폴리오 인컴 계산기 — 티커 데이터 로드 실패 처리 점검.
   실행: node assets/js/tools/portfolio-income.test.js

   이 도구는 예전에 티커 JSON 이 없어도 하드코딩된 이름 7개로 폴백해서,
   수익률·비용이 전부 0 인 채로 화면이 멀쩡하게 채워졌다. 데이터 로드
   실패가 "배당수익률 0%" 라는 정상 답처럼 보이는 게 문제였다.
   실패 경로가 계산을 멈추고 이유를 밝히는지 검증한다. */
"use strict";
const fs = require("fs");
const path = require("path");
const assert = require("assert");
const vm = require("vm");

const SRC = path.join(__dirname, "portfolio-income.js");

function makeEl(id) {
  return {
    id,
    value: "",
    textContent: "",
    innerHTML: "",
    hidden: false,
    disabled: false,
    className: "",
    style: {},
    attrs: {},
    getAttribute(k) { return this.attrs[k] === undefined ? null : this.attrs[k]; },
    setAttribute(k, v) { this.attrs[k] = v; },
    addEventListener() {},
    kids: [],
    appendChild(c) { this.kids.push(c); },
    /* 행 컨테이너가 실제로 행을 담아야 getPositions 가 입력값을 본다. */
    querySelectorAll(sel) { return sel === ".iq-pi-row" ? this.kids : []; },
    /* buildRow 가 innerHTML 로 만든 자식을 찾는다. innerHTML 을 파싱하지 않으므로
       셀렉터별로 값을 흉내 낸다 — 배당률이 사용자 입력이 된 뒤로는 "행에 무엇이
       들어 있나" 가 결과 표시 여부를 가른다. */
    querySelector(sel) {
      const e = makeEl("stub" + sel);
      if (sel === ".pi-amount") e.value = rowValues.amount;
      if (sel === ".pi-yield") e.value = rowValues.yield;
      if (sel === ".pi-ticker") e.value = rowValues.ticker;
      return e;
    },
  };
}

/* 행 입력값 — run() 이 갈아끼운다. */
let rowValues = { amount: "10000", yield: "3.25", ticker: "SCHD" };

/** tickersJson 이 null 이면 <script id="iq-tickers"> 자체가 없는 상황. */
function run(tickersJson, rows) {
  rowValues = Object.assign({ amount: "10000", yield: "3.25", ticker: "SCHD" }, rows || {});
  const els = {};
  [
    "iq-pi", "iq-pi-rows", "iq-pi-result", "iq-pi-currency", "iq-pi-tbody",
    "iq-pi-dataerr", "iq-pi-add", "iq-pi-calc", "iq-pi-reset", "iq-pi-share",
    "iq-pi-total-invested", "iq-pi-annual-div", "iq-pi-monthly-div",
    "iq-pi-blended-yield", "iq-pi-blended-expense", "iq-fx",
  ].forEach((id) => (els[id] = makeEl(id)));
  els["iq-pi"].attrs = { "data-currency": "KRW" };
  /* 마크업에서 hidden 속성을 달고 있는 요소들 — 스텁 초기값을 실제와 맞춘다. */
  els["iq-pi-dataerr"].hidden = true;
  els["iq-pi-result"].hidden = true;
  els["iq-fx"].textContent = JSON.stringify({ rates: { USD: 1, KRW: 1500 } });
  if (tickersJson === null) {
    delete els["iq-tickers"];
  } else {
    els["iq-tickers"] = makeEl("iq-tickers");
    els["iq-tickers"].textContent = tickersJson;
  }

  const created = [];
  const sandbox = {
    document: {
      getElementById: (id) => els[id] || null,
      createElement() { const e = makeEl("created"); created.push(e); return e; },
    },
    window: {
      IQ: {
        num: (v, fb) => (Number.isFinite(parseFloat(v)) ? parseFloat(v) : fb),
        clampNonNeg: (n) => (n < 0 || !Number.isFinite(n) ? 0 : n),
        formatMoney: (n) => String(Math.round(n)),
        safeCurrency: (c) => c,
        convert: (a) => a,
        portfolioIncome: ({ positions, tickerData }) => ({
          /* 배당률이 tickerData 로 제대로 넘어왔는지 여기서 드러난다. */
          totalAmountUsd: positions.reduce((a, p) => a + p.amountUsd, 0),
          totalAnnualDivUsd: positions.reduce(
            (a, p) => a + p.amountUsd * ((tickerData[p.ticker] || {}).yield_pct || 0) / 100, 0),
          monthlyDivUsd: 0, blendedYieldPct: 0, blendedExpensePct: 0, rows: [],
        }),
        initCurrency(el, restored, def) { el.value = (restored && restored.c) || def; },
        save() {}, load: () => null, readParams: () => ({}), copyShare() {},
      },
    },
    location: { search: "" },
  };
  sandbox.window.document = sandbox.document;
  sandbox.window.location = sandbox.location;
  vm.runInContext(fs.readFileSync(SRC, "utf8"), vm.createContext(sandbox));
  return els;
}

/* ---- 데이터가 없을 때: 계산을 막고 이유를 밝힌다 ---- */
[null, "", "{ this is not json", JSON.stringify({}), JSON.stringify({ tickers: {} })].forEach((bad) => {
  const els = run(bad);
  const label = bad === null ? "(엘리먼트 없음)" : JSON.stringify(bad).slice(0, 24);

  assert.strictEqual(els["iq-pi-dataerr"].hidden, false, `안내가 보여야 한다: ${label}`);
  assert.ok(/불러오지 못/.test(els["iq-pi-dataerr"].textContent), `이유를 밝혀야 한다: ${label}`);
  assert.strictEqual(els["iq-pi-result"].hidden, true, `결과를 숨겨야 한다: ${label}`);

  ["iq-pi-add", "iq-pi-calc", "iq-pi-share"].forEach((id) => {
    assert.strictEqual(els[id].disabled, true, `${id} 를 막아야 한다: ${label}`);
    assert.strictEqual(els[id].getAttribute("aria-disabled"), "true", `${id} aria: ${label}`);
  });

  /* 핵심: 숫자를 지어내지 않는다. 예전에는 여기가 "0" 으로 채워졌다. */
  ["iq-pi-total-invested", "iq-pi-annual-div", "iq-pi-blended-yield"].forEach((id) => {
    assert.strictEqual(els[id].textContent, "", `${id} 에 값을 쓰면 안 된다: ${label}`);
  });
});

/* 배포되는 tickers.json 에는 배당률이 없다 — 이름과 발행사 공시 운용보수뿐이다. */
const TICKERS = JSON.stringify({
  tickers: {
    SCHD: { name: "Schwab", expense_ratio_pct: 0.06 },
    JEPI: { name: "JPM", expense_ratio_pct: 0.35 },
    VYM: { name: "Vanguard", expense_ratio_pct: 0.04 },
  },
});

/* ---- 데이터가 있고 배당률을 넣었을 때: 평소대로 동작한다 ---- */
const ok = run(TICKERS);
assert.strictEqual(ok["iq-pi-dataerr"].hidden, true, "정상이면 안내를 숨긴다");
assert.strictEqual(ok["iq-pi-calc"].disabled, false, "정상이면 계산 버튼이 살아 있다");
assert.strictEqual(ok["iq-pi-result"].hidden, false, "정상이면 결과를 보여준다");
assert.strictEqual(ok["iq-pi-currency"].value, "KRW", "한국어 페이지 기본 통화");
assert.ok(
  Number(ok["iq-pi-annual-div"].textContent) > 0,
  "사용자가 넣은 배당률이 계산에 실제로 쓰여야 한다"
);

/* ---- 배당률을 안 넣었을 때: 0% 로 밀어 계산하지 않는다 ----
   사이트가 배당률 데이터를 더 이상 공급하지 않으므로 빈칸이 기본 상태다.
   빈칸을 0 으로 계산하면 "연 배당 0원" 이 답처럼 보인다. */
const blank = run(TICKERS, { yield: "" });
assert.strictEqual(blank["iq-pi-result"].hidden, true, "배당률이 없으면 결과를 숨긴다");
assert.strictEqual(blank["iq-pi-annual-div"].textContent, "", "숫자를 지어내지 않는다");

console.log("portfolio-income: 모든 검증 통과");
