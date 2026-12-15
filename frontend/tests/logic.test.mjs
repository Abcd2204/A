import { test } from "node:test";
import assert from "node:assert/strict";
import { annualTarget, scenario, correlation, pct, usd } from "../src/types.ts";

test("Net annual rate round-trips to monthly HKD equivalent", () => {
  for (const target of [1000, 3000, 5000]) {
    assert.ok(Math.abs(scenario(10000, annualTarget(10000, target)) - target) < 1e-8);
  }
  assert.ok(annualTarget(10000, 1000) > 2);
});
test("Missing ratios produce no invented numbers", () => {
  assert.equal(pct(null), "—");
  assert.equal(usd(undefined), "—");
  assert.equal(pct(0), "0.00%");
});
test("Correlation uses only matched intervals", () => {
  const a = [1, 3, 2, 4].map((equity, i) => ({ date: String(i), equity }));
  assert.equal(correlation(a, a), 1);
  assert.equal(correlation(a, a.slice(1)), null);
  assert.equal(
    correlation(
      a,
      a.map((d) => ({ ...d, equity: 2 })),
    ),
    null,
  );
});
