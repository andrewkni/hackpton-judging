import assert from "node:assert/strict";
import test from "node:test";
import { judgePollDelay } from "../app/judge/live-status.ts";
import { pollWhileVisible } from "../lib/polling.ts";

test("polling follows the latest judge state, including pauses mid-batch", () => {
  for (const status of ["judging", "building_complete", "workload_limit", "closed"]) {
    assert.equal(judgePollDelay({ status, paused: false }), 30_000);
  }
  for (const status of [
    "waiting",
    "ready",
    "awaiting_submissions",
    "insufficient_teams",
    "paused",
    "not_checked_in",
    "needs_building",
  ]) {
    assert.equal(judgePollDelay({ status, paused: false }), 10_000);
  }
  assert.equal(judgePollDelay({ status: "judging", paused: true }), 10_000);
});

function browser(t) {
  const document = new EventTarget();
  document.visibilityState = "visible";
  globalThis.document = document;
  t.mock.timers.enable({ apis: ["setTimeout"] });
  globalThis.window = { setTimeout, clearTimeout };
  t.after(() => {
    delete globalThis.window;
    delete globalThis.document;
  });
  return (state) => {
    document.visibilityState = state;
    document.dispatchEvent(new Event("visibilitychange"));
  };
}

test("slow polls never overlap and only the latest delay runs after completion", async (t) => {
  const visibility = browser(t);
  let delay = 10_000;
  const pending = Promise.withResolvers();
  const task = t.mock.fn(() => pending.promise);
  const stop = pollWhileVisible(task, () => delay);
  visibility("hidden");
  visibility("visible");
  t.mock.timers.tick(60_000);
  assert.equal(task.mock.callCount(), 1);
  delay = 30_000;
  pending.resolve();
  await pending.promise;
  t.mock.timers.tick(29_999);
  assert.equal(task.mock.callCount(), 1);
  t.mock.timers.tick(1);
  assert.equal(task.mock.callCount(), 2);
  stop();
  await pending.promise;
  t.mock.timers.tick(60_000);
  assert.equal(task.mock.callCount(), 2);
});

test("hidden tabs suspend timers and visibility restores an immediate refresh", async (t) => {
  const visibility = browser(t);
  const task = t.mock.fn();
  const stop = pollWhileVisible(task, 5000, { immediate: false });
  t.mock.timers.tick(4999);
  assert.equal(task.mock.callCount(), 0);
  visibility("hidden");
  t.mock.timers.tick(60_000);
  assert.equal(task.mock.callCount(), 0);
  visibility("visible");
  assert.equal(task.mock.callCount(), 1);
  await Promise.resolve();
  t.mock.timers.tick(5000);
  assert.equal(task.mock.callCount(), 2);
  stop();
  visibility("visible");
  assert.equal(task.mock.callCount(), 2);
});
