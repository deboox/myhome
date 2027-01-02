import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { formatCount, formatNumber, formatPrice, formatWonPrice } from "./format.js";

describe("formatNumber / formatCount", () => {
  it("천단위 콤마(ko-KR)를 적용한다", () => {
    assert.equal(formatCount(1234567), "1,234,567");
    assert.equal(formatCount(0), "0");
    assert.equal(formatNumber(1234.5), "1,234.5");
  });

  it("null/undefined/NaN은 0으로 표시한다", () => {
    assert.equal(formatCount(null), "0");
    assert.equal(formatCount(undefined), "0");
    assert.equal(formatNumber(NaN), "0");
  });
});

describe("formatPrice / formatWonPrice", () => {
  it("억 단위 금액은 억/만으로 축약하고 만 단위에 콤마를 적용한다", () => {
    assert.equal(formatPrice(15.5), "15.5억");
    assert.equal(formatPrice(0.85), "8,500만");
    assert.equal(formatPrice(null), "-");
  });

  it("원 단위 금액은 억/만원으로 표시한다", () => {
    assert.equal(formatWonPrice(1234560000), "12억 3,456만원");
    assert.equal(formatWonPrice(1200000000), "12억원");
    assert.equal(formatWonPrice(34560000), "3,456만원");
    assert.equal(formatWonPrice(1234560000, "en"), "12.35 Eok");
    assert.equal(formatWonPrice(0), "-");
    assert.equal(formatWonPrice(null), "-");
  });
});
