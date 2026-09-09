/* 주식 평단가(물타기) 계산기 — 실제 calc-core.js 위에서 DOM 바인딩을 구동한다.
   실행: node assets/js/tools/average-cost-calc.test.js

   순수 산술이라 환율·티커 데이터가 없다. 검산 가능한 숫자가 화면에 그대로
   나오는지, 그리고 도달 불가능한 목표를 "불가"로 말하는지를 본다. */
"use strict";
const fs = require("fs");
const path = require("path");
const assert = require("assert");
const vm = require("vm");

const SOURCES = [
  path.join(__dirname, "calc-core.js"),
  path.join(__dirname, "average-cost-calc.js"),
];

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
    querySelectorAll(sel) { return sel === ".iq-ac-row" ? this.children : []; },
    /* buildRow 가 innerHTML 로 만든 input 을 찾는다 — class="ac-x" ... value="…" 를
       정규식으로 뽑아 value 만 가진 껍데기를 준다. */
    querySelector(sel) {
      const cls = sel.replace(/^\./, "");
      const m = new RegExp('class="' + cls + '"[^>]*value="([^"]*)"').exec(this.innerHTML);
      const el = makeEl(cls);
      el.value = m ? m[1] : "";
      return el;
    },
  };
}

const IDS = [
  "iq-avgcost", "iq-ac-p0", "iq-ac-q0", "iq-ac-rows", "iq-ac-cur", "iq-ac-target",
  "iq-ac-currency", "iq-ac-result", "iq-ac-warn", "iq-ac-avg", "iq-ac-qty",
  "iq-ac-cost", "iq-ac-pnl", "iq-ac-goal", "iq-ac-add", "iq-ac-calc",
  "iq-ac-reset", "iq-ac-share",
];

/** params: {p0,q0,rows,cur,t,c} 를 URL 쿼리로 넣고 스크립트를 돌린다. */
function run(params) {
  const els = {};
  IDS.forEach((id) => (els[id] = makeEl(id)));
  els["iq-avgcost"].attrs = { "data-currency": "KRW" };
  els["iq-ac-result"].hidden = true;
  els["iq-ac-warn"].hidden = true;

  const q = Object.keys(params || {})
    .map((k) => k + "=" + encodeURIComponent(
      typeof params[k] === "string" ? params[k] : JSON.stringify(params[k])))
    .join("&");

  const sandbox = {
    window: {
      location: { search: q ? "?" + q : "", origin: "", pathname: "/ko/tools/average-cost-calculator/" },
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

/* (1) 검산 예시: 50,000원 100주 + 40,000원 100주 → 평단가 45,000, 200주, 900만원 */
let els = run({ p0: "50000", q0: "100", rows: [{ price: 40000, qty: 100 }], c: "KRW" });
assert.ok(els["iq-ac-avg"].textContent.includes("45,000"), "평단가 45,000: " + els["iq-ac-avg"].textContent);
assert.ok(els["iq-ac-avg"].textContent.includes("₩"), "원화 기호: " + els["iq-ac-avg"].textContent);
assert.strictEqual(els["iq-ac-qty"].textContent, "200", "총 수량 200: " + els["iq-ac-qty"].textContent);
assert.ok(els["iq-ac-cost"].textContent.includes("9,000,000"), "총 매입금액: " + els["iq-ac-cost"].textContent);
assert.strictEqual(els["iq-ac-result"].hidden, false);
assert.strictEqual(els["iq-ac-warn"].hidden, true, "정상 입력이면 경고 없음");

/* (2) 역산: 평단가 50,000 100주, 목표 42,000, 현재가 30,000
       n = 100 × (50000−42000) ÷ (42000−30000) = 66.67 → 67주, 67 × 30,000 = 2,010,000 */
els = run({ p0: "50000", q0: "100", cur: "30000", t: "42000", c: "KRW" });
let goal = els["iq-ac-goal"].textContent;
assert.ok(goal.includes("66.67"), "필요 수량 66.67: " + goal);
assert.ok(goal.includes("67"), "올림 67주: " + goal);
assert.ok(goal.includes("2,010,000"), "필요 금액 2,010,000: " + goal);
/* 현재가 30,000 vs 평단가 50,000 → −40.00% */
assert.ok(els["iq-ac-pnl"].textContent.includes("-40.00%"), "손익률: " + els["iq-ac-pnl"].textContent);

/* (3) 도달 불가: 목표가 현재 평단가 이상 */
els = run({ p0: "50000", q0: "100", cur: "30000", t: "60000", c: "KRW" });
assert.strictEqual(els["iq-ac-warn"].hidden, false, "목표 ≥ 평단가면 경고");
assert.ok(els["iq-ac-warn"].textContent.includes("불가"), els["iq-ac-warn"].textContent);
/* 목표가 현재가 이하 — 아무리 사도 목표 아래로 못 내려간다 */
els = run({ p0: "50000", q0: "100", cur: "30000", t: "30000", c: "KRW" });
assert.strictEqual(els["iq-ac-warn"].hidden, false, "목표 ≤ 현재가면 경고");
assert.ok(els["iq-ac-warn"].textContent.includes("불가"), els["iq-ac-warn"].textContent);

/* (4) 수량이 0이거나 빈 행은 무시 */
els = run({
  p0: "50000", q0: "100",
  rows: [{ price: 40000, qty: 0 }, { price: 0, qty: 0 }, { price: 30000, qty: "" }],
  c: "KRW",
});
assert.ok(els["iq-ac-avg"].textContent.includes("50,000"), "빈 행 무시: " + els["iq-ac-avg"].textContent);
assert.strictEqual(els["iq-ac-qty"].textContent, "100", "총 수량 100: " + els["iq-ac-qty"].textContent);

/* (5) USD 는 소수점 둘째 자리까지 — 미국주식·코인 소수 수량용 */
els = run({ p0: "50", q0: "10", rows: [{ price: 40, qty: 10 }], c: "USD" });
assert.ok(els["iq-ac-avg"].textContent.includes("$45.00"), "USD 평단가: " + els["iq-ac-avg"].textContent);
assert.ok(els["iq-ac-cost"].textContent.includes("$900.00"), "USD 총액: " + els["iq-ac-cost"].textContent);
assert.strictEqual(els["iq-ac-currency"].value, "USD");

/* (6) 공유 URL 왕복: 파라미터가 입력칸으로 복원된다 */
els = run({ p0: "50000", q0: "100", cur: "30000", t: "42000", c: "KRW" });
assert.strictEqual(els["iq-ac-p0"].value, "50000");
assert.strictEqual(els["iq-ac-q0"].value, "100");
assert.strictEqual(els["iq-ac-cur"].value, "30000");
assert.strictEqual(els["iq-ac-target"].value, "42000");
assert.strictEqual(els["iq-ac-currency"].value, "KRW");

console.log("average-cost-calc: 모든 검증 통과");
