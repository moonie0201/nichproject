/* 해외주식·ETF 양도소득세 계산기 자체 점검.
   실행: node assets/js/tools/overseas-capital-gains.test.js
   실제 overseas-capital-gains.js 를 최소 DOM 스텁 위에서 구동해
   손익통산·기본공제·세율 처리를 검증한다. */
"use strict";
const fs = require("fs");
const path = require("path");
const assert = require("assert");

const SRC = path.join(__dirname, "overseas-capital-gains.js");

function makeEl(id) {
  return { id, value: "", textContent: "", hidden: true, addEventListener() {} };
}

/** 입력값(만원 단위)을 넣고 스크립트를 돌려 결과를 돌려준다. */
function run({ gain, loss, fee }) {
  const els = {};
  const ids = [
    "iq-cgt", "iq-cgt-gain", "iq-cgt-loss", "iq-cgt-fee", "iq-cgt-result",
    "iq-cgt-res-tax", "iq-cgt-res-base", "iq-cgt-res-net",
    "iq-cgt-row-national", "iq-cgt-row-local", "iq-cgt-row-deduction",
    "iq-cgt-row-unused", "iq-cgt-note",
    "iq-cgt-calc", "iq-cgt-reset", "iq-cgt-share",
  ];
  ids.forEach((id) => (els[id] = makeEl(id)));
  els["iq-cgt"].getAttribute = () => null;
  els["iq-cgt-gain"].value = String(gain);
  els["iq-cgt-loss"].value = String(loss);
  els["iq-cgt-fee"].value = String(fee);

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
  const ctx = vm.createContext(sandbox);
  vm.runInContext(fs.readFileSync(SRC, "utf8"), ctx);

  return {
    tax: Number(els["iq-cgt-res-tax"].textContent),
    base: Number(els["iq-cgt-res-base"].textContent),
    net: Number(els["iq-cgt-res-net"].textContent),
    national: Number(els["iq-cgt-row-national"].textContent),
    local: Number(els["iq-cgt-row-local"].textContent),
    used: Number(els["iq-cgt-row-deduction"].textContent),
    unused: Number(els["iq-cgt-row-unused"].textContent),
    note: els["iq-cgt-note"].textContent,
  };
}

/* 이익 800만 - 수수료 5만 = 795만. 공제 250만 → 과세표준 545만.
   양도세 109만, 지방세 10.9만, 합계 119.9만 */
let r = run({ gain: 800, loss: 0, fee: 5 });
assert.strictEqual(r.net, 7_950_000);
assert.strictEqual(r.base, 5_450_000);
assert.strictEqual(r.national, 1_090_000);
assert.strictEqual(r.local, 109_000);
assert.strictEqual(r.tax, 1_199_000, "실효 22%");

/* 기본공제 이하면 세금 0, 남은 공제가 보고돼야 한다 */
r = run({ gain: 200, loss: 0, fee: 0 });
assert.strictEqual(r.base, 0);
assert.strictEqual(r.tax, 0);
assert.strictEqual(r.used, 2_000_000);
assert.strictEqual(r.unused, 500_000, "250만 중 200만 사용 → 50만 남음");
assert.ok(/더 실현하면/.test(r.note), "남은 공제 활용 안내가 있어야 한다");

/* 정확히 250만원 = 경계. 세금 0, 남은 공제 0 */
r = run({ gain: 250, loss: 0, fee: 0 });
assert.strictEqual(r.base, 0);
assert.strictEqual(r.tax, 0);
assert.strictEqual(r.unused, 0);

/* 손익통산: 이익 1,000만 - 손실 400만 = 600만 → 공제 후 350만 → 77만 */
r = run({ gain: 1000, loss: 400, fee: 0 });
assert.strictEqual(r.net, 6_000_000);
assert.strictEqual(r.base, 3_500_000);
assert.strictEqual(r.tax, 770_000);

/* 손실이 이익보다 크면 과세표준 0, 이월되지 않는다는 안내 */
r = run({ gain: 300, loss: 900, fee: 0 });
assert.strictEqual(r.net, -6_000_000);
assert.strictEqual(r.base, 0);
assert.strictEqual(r.tax, 0);
assert.ok(/이월되지 않/.test(r.note), "이월 불가 안내가 있어야 한다");

/* 순이익이 음수일 때 '남은 공제'가 250만을 넘어 부풀지 않아야 한다 */
assert.strictEqual(r.unused, 2_500_000);
assert.strictEqual(r.used, 0);

console.log("overseas-capital-gains: 모든 검증 통과");
