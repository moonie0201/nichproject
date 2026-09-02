/* 해외 배당 이중과세(외국납부세액) 계산기 자체 점검.
   실행: node assets/js/tools/foreign-tax-credit.test.js */
"use strict";
const fs = require("fs");
const path = require("path");
const assert = require("assert");

const SRC = path.join(__dirname, "foreign-tax-credit.js");

function makeEl(id) {
  return { id, value: "", textContent: "", hidden: true, addEventListener() {} };
}

function run({ foreign, rate, other }) {
  const els = {};
  const ids = [
    "iq-ftc", "iq-ftc-foreign", "iq-ftc-rate", "iq-ftc-other", "iq-ftc-result",
    "iq-ftc-res-extra", "iq-ftc-res-foreign", "iq-ftc-res-total",
    "iq-ftc-row-domestic", "iq-ftc-row-extra", "iq-ftc-row-local", "iq-ftc-row-lost",
    "iq-ftc-note", "iq-ftc-calc", "iq-ftc-reset", "iq-ftc-share",
  ];
  ids.forEach((id) => (els[id] = makeEl(id)));
  els["iq-ftc"].getAttribute = () => null;
  els["iq-ftc-foreign"].value = String(foreign);
  els["iq-ftc-rate"].value = String(rate);
  els["iq-ftc-other"].value = String(other);

  const sandbox = {
    document: { getElementById: (id) => els[id] || null },
    window: {
      IQ: {
        num: (v, fb) => (Number.isFinite(parseFloat(v)) ? parseFloat(v) : fb),
        formatMoney: (n) => String(Math.round(n)),
        save() {},
        load: () => null,
        readParams: () => ({}),
        copyShare() {},
      },
    },
  };
  sandbox.window.document = sandbox.document;

  const vm = require("vm");
  vm.runInContext(fs.readFileSync(SRC, "utf8"), vm.createContext(sandbox));

  return {
    extra: els["iq-ftc-res-extra"].textContent,
    foreignTax: Number(els["iq-ftc-res-foreign"].textContent),
    total: Number(els["iq-ftc-res-total"].textContent),
    domestic: Number(els["iq-ftc-row-domestic"].textContent),
    extraTax: Number(els["iq-ftc-row-extra"].textContent),
    local: Number(els["iq-ftc-row-local"].textContent),
    lost: Number(els["iq-ftc-row-lost"].textContent),
    note: els["iq-ftc-note"].textContent,
  };
}

/* 미국 배당 300만원, 현지 15% → 45만원 원천징수.
   국내 14% 상당은 42만원이므로 추가 납부 없음. 3만원은 소멸. */
let r = run({ foreign: 300, rate: 15, other: 0 });
assert.strictEqual(r.foreignTax, 450_000);
assert.strictEqual(r.domestic, 420_000);
assert.strictEqual(r.extraTax, 0);
assert.strictEqual(r.local, 0);
assert.strictEqual(r.lost, 30_000, "15% - 14% = 1% 는 돌려받지 못한다");
assert.strictEqual(r.extra, "0");
assert.ok(/이월되지도/.test(r.note), "소멸 안내가 있어야 한다");

/* 현지 원천징수가 국내보다 낮은 경우(10%) → 차액 4% + 지방세 */
r = run({ foreign: 300, rate: 10, other: 0 });
assert.strictEqual(r.foreignTax, 300_000);
assert.strictEqual(r.extraTax, 120_000, "42만 - 30만");
assert.strictEqual(r.local, 12_000, "소득세의 10%");
assert.strictEqual(r.lost, 0);
assert.strictEqual(r.extra, "132000");

/* 원천징수 0% (조약 미적용 등) → 국내에서 전액 부담 */
r = run({ foreign: 100, rate: 0, other: 0 });
assert.strictEqual(r.extraTax, 140_000);
assert.strictEqual(r.local, 14_000);
assert.strictEqual(r.extra, "154000", "합치면 15.4%");

/* 금융소득 합계 2,000만원 초과 → 종합과세 대상으로 표시하고 확정 세액을 내지 않는다 */
r = run({ foreign: 500, rate: 15, other: 1600 });
assert.strictEqual(r.total, 21_000_000);
assert.strictEqual(r.extra, "종합과세 대상");
assert.ok(/확정 세액을 낼 수 없습니다/.test(r.note), "한계를 명시해야 한다");

/* 경계값: 정확히 2,000만원은 분리과세 구간(초과가 아님) */
r = run({ foreign: 400, rate: 15, other: 1600 });
assert.strictEqual(r.total, 20_000_000);
assert.notStrictEqual(r.extra, "종합과세 대상");

console.log("foreign-tax-credit: 모든 검증 통과");
