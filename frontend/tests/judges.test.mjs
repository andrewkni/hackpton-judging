import assert from "node:assert/strict";
import test from "node:test";
import { judgeCodesCsv } from "../app/admin/setup/judgeCodes.ts";
import { canPrefetchBatch, isWaitingForTeams, judgeStatus } from "../app/judge/live-status.ts";

test("judge code downloads preserve quoting, BOM, line endings and spreadsheet protections", () => {
  const csv = judgeCodesCsv([
    ['Lee, "Jo"', "ABCD"],
    [" =1+1", "\tcode"],
    ["+name", "@code"],
    ["-name", "normal"],
  ]);
  assert.equal(
    csv,
    [
      '\uFEFF"Judge name","Personal code"',
      '"Lee, ""Jo""","ABCD"',
      '"\' =1+1","\'\tcode"',
      '"\'+name","\'@code"',
      '"\'-name","normal"',
    ].join("\r\n"),
  );
});

test("both portals may prefetch while ready or waiting for more teams", () => {
  for (const status of [...Object.keys(judgeStatus), "unknown"]) {
    const waiting = ["waiting", "awaiting_submissions", "insufficient_teams"].includes(status);
    assert.equal(isWaitingForTeams(status), waiting, status);
    assert.equal(canPrefetchBatch(status), status === "ready" || waiting, status);
  }
});
