# Judging rehearsal — 2026-12-27

## Reproduce the automated checks

Use a disposable PostgreSQL database with schema creation rights. Set DATABASE_URL
to that database before running migrations. With the backend virtual environment
active, dependencies installed, and the native selector built as in CI, run from
the repository root in a fresh shell.

```sh
cd backend
python -m alembic upgrade head
python -c "import optimizer._native"
RUN_EVENT_REHEARSAL=1 python -m pytest -q
cd ../frontend
npm run typecheck
npm run build
```

PostgreSQL 17.12 passed 51 tests, up from 32. TypeScript and the production
build passed. CI includes the full rehearsal. Without RUN_EVENT_REHEARSAL=1
the larger event test is skipped. Concurrency tests create and drop their own
schemas with independent transactions. Other API tests roll back their fixtures.

## What was exercised

- Two simultaneous batch requests reserved disjoint sets of five out of ten.
  Retrying returned the same assignments. A forced failure after database flush
  left no visits or batches. Two concurrent requests were blocked when two
  submitted reviews and one pending evaluation occupied all three slots.
- With nine teams, an absence held its reservation through submission. An
  evaluation released the table immediately for another judge.
- Two devices originally got success for conflicting rankings. Now the first
  submission wins, conflicting retries return 409, and identical retries succeed.
  The tests reconcile saved rankings, organizer attribution and dashboard totals.
- Both selectors matched exhaustive scoring on 70 small pools each, seeded
  with 20261227. Equal scores and shortlist sampling remain randomized.
- One synthetic building had 331 teams, 90 checked-in judges and no absences.
  Requests ran sequentially within each wave, with all reservations held until
  the wave was assigned. Three waves of 66 batches produced 990 reviews and
  1,188 points. Three teams were one review short in the observed run. Team
  identities and the distribution of missing reviews can vary.
- Separate local Chromium smoke check with a production frontend build and
  temporary API on loopback. At 375 × 667, sign in, request a batch, cancel an
  absence, confirm five evaluations, save notes and three ranks, then reload.
  The draft survived and the page fit horizontally. Submit with the limit set
  to one and reload to verify the completion screen. In a separate organizer
  session, verify all six unclassified teams appear in No track assigned,
  open View as judge and return to the dashboard. These browser checks passed
  locally and are outside CI.

## Before the judging meeting

1. Check each building separately. With full attendance, three reviews per team
   and groups of five, the minimum shortfall is (3 × teams) modulo 5. Even a
   multiple of five can stall if no judge can visit five distinct eligible teams.
   The readiness warning does not change batch size or scoring. Review incomplete
   teams manually before using average points per submitted review for finalist selection.
2. Confirm building assignments, codes and check-in before the login rush.
   The app counts successful and failed attempts toward 180 per client IP in
   five minutes. Two sign-ins per judge for 90 judges sharing one address use
   the entire window. Keep existing sessions open and avoid synchronized retries.
3. Rehearse on venue Wi-Fi and the deployment host with real phones. The local
   wave test checks data integrity. It does not measure 90 simultaneous browsers,
   reverse-proxy behavior, sustained polling, outages or device-specific rendering.
