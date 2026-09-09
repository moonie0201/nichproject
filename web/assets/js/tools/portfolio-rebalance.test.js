/* 포트폴리오 리밸런싱 계산기 — 실제 calc-core.js 위에서 DOM 바인딩을 구동한다.
   실행: node assets/js/tools/portfolio-rebalance.test.js
        WIDGET_JS=<빌드된 concat 파일> node assets/js/tools/portfolio-rebalance.test.js

   판매용 위젯(rebalance-widget.js = calc-core + portfolio-rebalance concat)이
   ECB 환율 없이 KRW 로 고정되고 숫자가 검산되는지 본다. WIDGET_JS 가 있으면
   그 파일이 core 를 이미 포함하므로 core 를 따로 싣지 않는다. */
"use strict";
const fs = require("fs");
const path = require("path");
const assert = require("assert");
const vm = require("vm");

const WIDGET = process.env.WIDGET_JS;
const SOURCES = WIDGET
  ? [WIDGET]
  : [path.join(__dirname, "calc-core.js"), path.join(__dirname, "portfolio-rebalance.js")];

function makeEl(id) {
  return {
    id,
    value: "",
    textContent: "",
    _html: "",
    /* 스크립트가 innerHTML = "" 로 행을 지운다 — 스텁도 자식을 비워야 기본행+URL행이 겹치지 않는다. */
    get innerHTML() { return this._html; },
    set innerHTML(v) { this._html = v; if (v === "") this.children = []; },
    hidden: false,
    className: "",
    style: {},
    attrs: {},
    children: [],
    getAttribute(k) { return this.attrs[k] === undefined ? null : this.attrs[k]; },
    setAttribute(k, v) { this.attrs[k] = v; },
    addEventListener() {},
    remove() {},
    appendChild(c) { this.children.push(c); },
    querySelectorAll(sel) { return sel === ".iq-rb-row" ? this.children : []; },
    /* buildRow 가 innerHTML 로 만든 input 을 찾는다 — 자기 innerHTML 에서
       class="rb-x" ... value="…" 를 정규식으로 뽑아 value 만 가진 껍데기를 준다. */
    querySelector(sel) {
      const cls = sel.replace(/^\./, "");
      const m = new RegExp('class="' + cls + '"[^>]*value="([^"]*)"').exec(this.innerHTML);
      const el = makeEl(cls);
      el.value = m ? m[1] : "";
      return el;
    },
  };
}

/** rows: [{label,cur,tgt}] 를 넣고 스크립트를 돌린 뒤 엘리먼트 맵을 돌려준다. */
function run(rows) {
  const els = {};
  [
    "iq-rebalance", "iq-rb-rows", "iq-rb-result", "iq-rb-currency", "iq-rb-tbody",
    "iq-rb-total", "iq-rb-warn", "iq-rb-add", "iq-rb-calc", "iq-rb-reset", "iq-rb-share", "iq-fx",
  ].forEach((id) => (els[id] = makeEl(id)));
  els["iq-rebalance"].attrs = { "data-currency": "KRW" };
  els["iq-rb-result"].hidden = true;
  els["iq-rb-warn"].hidden = true;
  els["iq-fx"].textContent = JSON.stringify({ rates: { USD: 1, KRW: 1 } });

  const sandbox = {
    window: {
      location: { search: rows ? "?rows=" + encodeURIComponent(JSON.stringify(rows)) : "", origin: "", pathname: "/" },
      localStorage: { getItem: () => null, setItem() {} },
    },
    navigator: {},
    document: {
      getElementById: (id) => els[id] || null,
      querySelector: () => null,
      createElement: () => makeEl("created"),
      body: { appendChild() {} },
    },
  };
  sandbox.window.document = sandbox.document;
  sandbox.window.navigator = sandbox.navigator;
  sandbox.location = sandbox.window.location;
  sandbox.localStorage = sandbox.window.localStorage;
  const ctx = vm.createContext(sandbox);
  SOURCES.forEach((f) => vm.runInContext(fs.readFileSync(f, "utf8"), ctx, { filename: f }));
  return els;
}

const rowTexts = (els) => els["iq-rb-tbody"].children.map((tr) => tr.innerHTML);

/* (1) 검산 예시: 6,000/3,000/2,000 @ 50/30/20 → 총 11,000, SCHD -500 / VYM +300 / VOO +200 */
let els = run([
  { label: "SCHD", currentUsd: 6000, targetPct: 50 },
  { label: "VYM", currentUsd: 3000, targetPct: 30 },
  { label: "VOO", currentUsd: 2000, targetPct: 20 },
]);
let total = els["iq-rb-total"].textContent;
assert.ok(total.includes("11,000"), "총액 11,000: " + total);
assert.ok(total.includes("₩"), "원화 기호: " + total);
let texts = rowTexts(els);
assert.strictEqual(texts.length, 3);
assert.ok(texts[0].includes("-₩500"), "SCHD 매도 500: " + texts[0]);
assert.ok(texts[1].includes("+₩300"), "VYM 매수 300: " + texts[1]);
assert.ok(texts[2].includes("+₩200"), "VOO 매수 200: " + texts[2]);
assert.strictEqual(els["iq-rb-warn"].hidden, true, "합 100% 면 경고 없음");
assert.strictEqual(els["iq-rb-result"].hidden, false);

/* (2) 목표 비중 합 120% → 경고 */
els = run([
  { label: "A", currentUsd: 1000, targetPct: 60 },
  { label: "B", currentUsd: 1000, targetPct: 60 },
]);
assert.strictEqual(els["iq-rb-warn"].hidden, false, "합 120% 면 경고");
assert.ok(els["iq-rb-warn"].textContent.includes("120%"), els["iq-rb-warn"].textContent);

/* (3) 통화는 KRW 로 고정 */
assert.strictEqual(els["iq-rb-currency"].value, "KRW");

/* (4) 기본 행(5000/3000/2000) → ₩10,000, 달러 기호 없음 */
els = run(null);
total = els["iq-rb-total"].textContent;
assert.ok(total.includes("₩10,000"), "기본 총액: " + total);
assert.ok(!total.includes("$"), "달러 기호 없음: " + total);
assert.strictEqual(els["iq-rb-currency"].value, "KRW");

console.log("portfolio-rebalance: 모든 검증 통과" + (WIDGET ? " (widget: " + WIDGET + ")" : ""));
