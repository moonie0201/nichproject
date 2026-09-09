/* 배당률이 사용자 입력이 된 뒤의 두 DOM 바인딩 점검 — dividend-calc, compare-calc.
   실행: node assets/js/tools/yield-input.test.js

   예전에는 서버가 Yahoo 유래 배당률을 data 속성으로 실어 보냈고 계산기는 그걸
   썼다. 이제 입력칸이 비어 있는 게 기본 상태다. 빈칸을 0 으로 계산해 "연 배당
   0원" 을 띄우면 그게 답처럼 보인다 — 결과를 감추는지가 핵심이다. */
"use strict";
const fs = require("fs");
const path = require("path");
const assert = require("assert");
const vm = require("vm");

function makeEl(id) {
  return {
    id,
    value: "",
    textContent: "",
    innerHTML: "",
    hidden: false,
    checked: true,
    disabled: false,
    attrs: {},
    children: [],
    getAttribute(k) { return this.attrs[k] === undefined ? null : this.attrs[k]; },
    setAttribute(k, v) { this.attrs[k] = v; },
    addEventListener() {},
    appendChild(c) { this.children.push(c); },
    querySelectorAll() { return []; },
    querySelector() { return null; },
  };
}

const IQ = {
  num: (v, fb) => (Number.isFinite(parseFloat(v)) ? parseFloat(v) : fb),
  clampNonNeg: (n) => (n < 0 || !Number.isFinite(n) ? 0 : n),
  formatMoney: (n) => String(Math.round(n)),
  safeCurrency: (c) => c,
  convert: (a) => a,
  projectDividends: ({ principalUsd, yieldPct }) => ({
    years: 10,
    firstAnnualDivUsd: principalUsd * yieldPct / 100,
    firstMonthlyDivUsd: principalUsd * yieldPct / 1200,
    cumulativeDivUsd: 0, finalBalanceUsd: 0, rows: [],
  }),
  compareTickerIncome: ({ amountUsd, tickerA, tickerB, tickerData }) => ({
    a: { annualDivUsd: amountUsd * (tickerData[tickerA].yield_pct || 0) / 100, monthlyDivUsd: 0 },
    b: { annualDivUsd: amountUsd * (tickerData[tickerB].yield_pct || 0) / 100, monthlyDivUsd: 0 },
  }),
  initCurrency(el, restored, def) { el.value = def; },
  save() {}, load: () => null, readParams: () => ({}), copyShare() {},
};

function run(file, ids, setup) {
  const els = {};
  ids.forEach((id) => (els[id] = makeEl(id)));
  setup(els);
  const sandbox = {
    document: {
      getElementById: (id) => els[id] || null,
      createElement: () => makeEl("created"),
    },
    window: { IQ },
    location: { search: "" },
  };
  sandbox.window.document = sandbox.document;
  vm.runInContext(
    fs.readFileSync(path.join(__dirname, file), "utf8"),
    vm.createContext(sandbox)
  );
  return els;
}

/* ---- 배당계산기 ---- */
const DIV_IDS = [
  "iq-dividend", "iq-principal", "iq-yield", "iq-growth", "iq-period", "iq-reinvest",
  "iq-currency", "iq-result", "iq-res-annual", "iq-res-monthly", "iq-res-cumulative",
  "iq-res-final", "iq-tbody", "iq-calc", "iq-reset", "iq-share",
];
function divSetup(yieldValue) {
  return function (els) {
    els["iq-dividend"].attrs = { "data-ticker": "SCHD", "data-currency": "KRW" };
    els["iq-result"].hidden = true;
    els["iq-principal"].value = "10000";
    els["iq-period"].value = "10";
    els["iq-growth"].value = "5";
    els["iq-yield"].value = yieldValue;
  };
}

const divBlank = run("dividend-calc.js", DIV_IDS, divSetup(""));
assert.strictEqual(divBlank["iq-result"].hidden, true, "배당률이 비면 결과를 감춘다");
assert.strictEqual(divBlank["iq-res-annual"].textContent, "", "숫자를 지어내지 않는다");

const divFilled = run("dividend-calc.js", DIV_IDS, divSetup("3.25"));
assert.strictEqual(divFilled["iq-result"].hidden, false, "배당률을 넣으면 계산한다");
assert.strictEqual(divFilled["iq-res-annual"].textContent, "325", "입력한 배당률이 쓰인다");

/* 서버가 배당률을 실어 보내지 않는다 — data-yield 를 읽던 자리다. */
assert.ok(
  !/data-yield/.test(fs.readFileSync(path.join(__dirname, "dividend-calc.js"), "utf8")),
  "data-yield 를 다시 읽으면 안 된다"
);

/* ---- 비교 계산기 ---- */
const CMP_IDS = [
  "iq-compare", "iq-cmp-amount", "iq-cmp-yield-a", "iq-cmp-yield-b", "iq-cmp-currency",
  "iq-cmp-result", "iq-cmp-a-annual", "iq-cmp-a-monthly", "iq-cmp-b-annual",
  "iq-cmp-b-monthly", "iq-cmp-calc", "iq-cmp-reset", "iq-cmp-share",
];
function cmpSetup(ya, yb) {
  return function (els) {
    els["iq-compare"].attrs = {
      "data-ticker-a": "SCHD", "data-ticker-b": "JEPI",
      "data-fee-a": "0.06", "data-fee-b": "0.35", "data-currency": "KRW",
    };
    els["iq-cmp-result"].hidden = true;
    els["iq-cmp-amount"].value = "10000";
    els["iq-cmp-yield-a"].value = ya;
    els["iq-cmp-yield-b"].value = yb;
  };
}

const cmpBlank = run("compare-calc.js", CMP_IDS, cmpSetup("", ""));
assert.strictEqual(cmpBlank["iq-cmp-result"].hidden, true, "양쪽 배당률이 비면 감춘다");

/* 한쪽만 넣은 상태로 비교하면 "이쪽이 배당이 많다" 는 틀린 결론이 나온다. */
const cmpHalf = run("compare-calc.js", CMP_IDS, cmpSetup("3.25", ""));
assert.strictEqual(cmpHalf["iq-cmp-result"].hidden, true, "한쪽만 넣어도 감춘다");

const cmpFilled = run("compare-calc.js", CMP_IDS, cmpSetup("3.25", "8.45"));
assert.strictEqual(cmpFilled["iq-cmp-result"].hidden, false, "둘 다 넣으면 계산한다");
assert.strictEqual(cmpFilled["iq-cmp-a-annual"].textContent, "325", "A 배당률이 쓰인다");
assert.strictEqual(cmpFilled["iq-cmp-b-annual"].textContent, "845", "B 배당률이 쓰인다");

console.log("yield-input: 모든 검증 통과");
