import assert from "node:assert/strict";
import test from "node:test";
import { rankTeams } from "../lib/standings.ts";

test("two reviews worth 3 and 2 beat seven points across three reviews", () => {
  const ranked = rankTeams([
    { name: "A", points: 7, submitted: 3 },
    { name: "B", points: 5, submitted: 2, pending: 1 },
  ]);
  assert.deepEqual(
    ranked.map((t) => [t.name, t.average]),
    [
      ["B", 2.5],
      ["A", 7 / 3],
    ],
  );
});

test("unreviewed teams follow teams with a real zero", () => {
  const ranked = rankTeams([
    { name: "A", points: 0, submitted: 0 },
    { name: "B", points: 0, submitted: 2 },
  ]);
  assert.deepEqual(
    ranked.map((t) => [t.name, t.average]),
    [
      ["B", 0],
      ["A", null],
    ],
  );
});

test("equal averages retain alphabetical order across review counts", () => {
  const ranked = rankTeams([
    { name: "B", points: 6, submitted: 3 },
    { name: "A", points: 2, submitted: 1 },
  ]);
  assert.deepEqual(
    ranked.map((t) => t.name),
    ["A", "B"],
  );
});
