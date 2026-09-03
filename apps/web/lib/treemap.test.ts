import { test } from "node:test";
import assert from "node:assert/strict";
import { squarify, layoutSignature, type TreemapInput, type TreemapRect } from "./treemap.ts";

const EPS = 1e-6;

function rectsOverlap(a: TreemapRect, b: TreemapRect): boolean {
  return a.x < b.x + b.width - EPS && b.x < a.x + a.width - EPS && a.y < b.y + b.height - EPS && b.y < a.y + a.height - EPS;
}

function totalArea(rects: TreemapRect[]): number {
  return rects.reduce((s, r) => s + r.width * r.height, 0);
}

test("squarify: known 3-item input — non-overlapping and fully tiles the container", () => {
  const items: TreemapInput[] = [
    { symbol: "A", value: 60, colorValue: 1 },
    { symbol: "B", value: 30, colorValue: -1 },
    { symbol: "C", value: 10, colorValue: 0 },
  ];
  const w = 100;
  const h = 50;
  const rects = squarify(items, w, h);

  assert.equal(rects.length, 3);

  for (let i = 0; i < rects.length; i++) {
    for (let j = i + 1; j < rects.length; j++) {
      assert.equal(rectsOverlap(rects[i], rects[j]), false, `${rects[i].symbol} overlaps ${rects[j].symbol}`);
    }
  }

  assert.ok(Math.abs(totalArea(rects) - w * h) < 1e-6, "rectangles must fully tile the container (areas sum to w*h)");

  for (const r of rects) {
    assert.ok(r.x >= -EPS && r.y >= -EPS && r.x + r.width <= w + EPS && r.y + r.height <= h + EPS, `${r.symbol} out of bounds`);
  }
});

test("squarify: box area is proportional to input value", () => {
  const items: TreemapInput[] = [
    { symbol: "A", value: 60, colorValue: null },
    { symbol: "B", value: 30, colorValue: null },
    { symbol: "C", value: 10, colorValue: null },
  ];
  const w = 200;
  const h = 100;
  const total = w * h;
  const valueSum = 100;
  const rects = squarify(items, w, h);
  const bySymbol = Object.fromEntries(rects.map((r) => [r.symbol, r]));

  for (const it of items) {
    const rect = bySymbol[it.symbol];
    const expectedArea = (it.value / valueSum) * total;
    const actualArea = rect.width * rect.height;
    assert.ok(Math.abs(actualArea - expectedArea) / expectedArea < 1e-6, `${it.symbol}: expected area ${expectedArea}, got ${actualArea}`);
  }

  // Larger value -> larger box.
  assert.ok(bySymbol.A.width * bySymbol.A.height > bySymbol.B.width * bySymbol.B.height);
  assert.ok(bySymbol.B.width * bySymbol.B.height > bySymbol.C.width * bySymbol.C.height);
});

test("squarify: 5-item input still tiles exactly and stays non-overlapping", () => {
  const items: TreemapInput[] = [
    { symbol: "A", value: 100, colorValue: 5 },
    { symbol: "B", value: 80, colorValue: 4 },
    { symbol: "C", value: 40, colorValue: 3 },
    { symbol: "D", value: 20, colorValue: 2 },
    { symbol: "E", value: 5, colorValue: 1 },
  ];
  const w = 640;
  const h = 360;
  const rects = squarify(items, w, h);
  assert.equal(rects.length, 5);
  for (let i = 0; i < rects.length; i++) {
    for (let j = i + 1; j < rects.length; j++) {
      assert.equal(rectsOverlap(rects[i], rects[j]), false);
    }
  }
  assert.ok(Math.abs(totalArea(rects) - w * h) < 1e-6);
});

test("squarify: rows stay reasonably square, not thin slivers (sanity on the squarified property)", () => {
  // A classic case where naive slice-and-dice produces very thin slivers but squarify
  // should keep aspect ratios bounded.
  const items: TreemapInput[] = [
    { symbol: "A", value: 6, colorValue: null },
    { symbol: "B", value: 6, colorValue: null },
    { symbol: "C", value: 4, colorValue: null },
    { symbol: "D", value: 3, colorValue: null },
    { symbol: "E", value: 2, colorValue: null },
    { symbol: "F", value: 2, colorValue: null },
    { symbol: "G", value: 1, colorValue: null },
  ];
  const rects = squarify(items, 6, 4);
  for (const r of rects) {
    const aspect = Math.max(r.width, r.height) / Math.min(r.width, r.height);
    assert.ok(aspect < 4, `${r.symbol} aspect ratio ${aspect} too extreme for squarified layout`);
  }
});

test("squarify: empty input, non-positive dimensions, and all-zero values", () => {
  assert.deepEqual(squarify([], 100, 100), []);
  assert.deepEqual(squarify([{ symbol: "A", value: 10, colorValue: null }], 0, 100), []);
  assert.deepEqual(squarify([{ symbol: "A", value: 10, colorValue: null }], 100, -1), []);
  assert.deepEqual(
    squarify(
      [
        { symbol: "A", value: 0, colorValue: null },
        { symbol: "B", value: -5, colorValue: null },
      ],
      100,
      100
    ),
    []
  );
});

test("squarify: single item fills the whole container", () => {
  const rects = squarify([{ symbol: "SOLO", value: 42, colorValue: 1 }], 120, 80);
  assert.equal(rects.length, 1);
  assert.deepEqual(
    { x: rects[0].x, y: rects[0].y, width: rects[0].width, height: rects[0].height },
    { x: 0, y: 0, width: 120, height: 80 }
  );
});

test("squarify: negative/zero-value items are dropped, not fabricated as zero-size boxes", () => {
  const rects = squarify(
    [
      { symbol: "A", value: 10, colorValue: null },
      { symbol: "ZERO", value: 0, colorValue: null },
      { symbol: "NEG", value: -3, colorValue: null },
    ],
    100,
    100
  );
  const symbols = rects.map((r) => r.symbol);
  assert.equal(symbols.includes("A"), true);
  assert.equal(symbols.includes("ZERO"), false);
  assert.equal(symbols.includes("NEG"), false);
});

test("layoutSignature: stable regardless of input order, changes when a rounded value changes", () => {
  const a: TreemapInput[] = [
    { symbol: "A", value: 100.2, colorValue: 1.001 },
    { symbol: "B", value: 50.4, colorValue: null },
  ];
  const reordered: TreemapInput[] = [a[1], a[0]];
  assert.equal(layoutSignature(a), layoutSignature(reordered));

  const tinyNudge: TreemapInput[] = [
    { symbol: "A", value: 100.20001, colorValue: 1.0011 },
    { symbol: "B", value: 50.4, colorValue: null },
  ];
  assert.equal(layoutSignature(a), layoutSignature(tinyNudge), "sub-unit nudges should not change the signature");

  const realChange: TreemapInput[] = [
    { symbol: "A", value: 108, colorValue: 1.001 },
    { symbol: "B", value: 50.4, colorValue: null },
  ];
  assert.notEqual(layoutSignature(a), layoutSignature(realChange));
});
