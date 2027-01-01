# Judging refactor plan

This is a planning-only review. Start with ballot validation because the rules match in two places and have observable error responses. Leave transactional live writes until last. Each module below can ship independently once its checks pass.

## Execution contract

- **Zero behavioral changes.** Preserve HTTP paths, methods, dependencies, authorization, cookies, status codes, error text and precedence, response shapes, ordering, database effects, UI text, focus, timing and downloads. Treat any discovered bug as separate work.
- **Preserve every public signature and API unless explicitly approved.** Keep existing import paths, parameter names, defaults, keyword-only arguments, component props, exports, CLI options and native bindings. Keep wrappers at original paths where needed. Compare FastAPI's OpenAPI output to the baseline after backend changes.
- **Run all existing tests after every single file change.** This includes additions, test edits, cleanup, renames and reversions. Never batch edits across files. Run the same gate before starting to establish a green baseline. Record the path, commands, pass counts and skips in the review notes. A failure, unavailable suite or unexpected skip blocks the next task. Repair or revert only the current change and repeat the gate.

### Full test gate

Use [.github/workflows/ci.yml](.github/workflows/ci.yml) for setup. Use Python 3.13 with backend dev dependencies active, Node 24, a disposable local PostgreSQL 17 database with `DATABASE_URL` set and migrations applied, the built native selector, `npm ci`, and Playwright Chromium and WebKit. Playwright starts its own API and frontend on ports 8100 and 3100 and needs local database creation privileges. Prepare the separate performance environment per [performance/README.md](performance/README.md). Read [frontend/AGENTS.md](frontend/AGENTS.md) and the relevant installed Next.js guides before frontend work.

Run these commands from the repository root after **each** file edit. Rebuild native artifacts before testing if their inputs changed. Build the frontend afresh so Playwright tests the current production bundle.

```sh
(cd backend && python -c "import optimizer._native" && RUN_EVENT_REHEARSAL=1 python -m pytest -q)
(cd frontend && node --test tests/*.test.mjs)
performance/.venv/bin/python -m unittest discover -s performance
(cd frontend && API_ORIGIN=http://127.0.0.1:8100 npm run build && CI=1 npm run test:e2e)
```

Also run `python -m ruff check .` at the root and `npm run format:check`, `npm run lint`, and `npm run typecheck` in `frontend/`. Use check-only formatting. Inspect the diff for incidental generated changes. Offline performance tests are part of the gate. Remote load trials are outside this cleanup.

## Findings

Line numbers refer to the reviewed tree. The main risk is how many decisions must be understood together in each file.

| Location | Readability and maintenance issue |
| --- | --- |
| [live.py](backend/routers/live.py) (817 lines) | Routes, queries, eligibility, scoring, reservations and serialization share a module. In `EventBatches` (212 onward), nested batch and visit loops update several indexes. In `write_batch` (698–774), retry handling, actor-specific responses, version checks and slot release depend on branch order. |
| [practice.py](backend/routers/practice.py#L128) and [live.py](backend/routers/live.py#L49) | Both check outcome count, distinct evaluated rankings and submission completeness. Practice and live handle repeated submissions differently. Live and readiness also import shared definitions from the practice router. |
| [judges.py](backend/routers/judges.py#L153) | `import_judges` nests header discovery, optional email handling and per-row validation inside decoding and stream cleanup, then switches to transactional deduplication. Devpost has a different CSV contract. |
| [spreadsheet_export.py](backend/spreadsheet_export.py) (444 lines) | Database snapshot isolation, workbook XML editing, roster population and formulas share a file. Parameters such as `first`, `last` and `end` are easy to confuse across sheets. |
| [Setup.tsx](frontend/app/admin/setup/Setup.tsx#L346) (621 lines) | Loading, error and empty states wrap a long chain of step ternaries. The venues branch maps buildings, rooms and tables inside that chain. `selected`, `building` and `b` obscure the difference between IDs and records. |
| [LiveDashboard.tsx](frontend/app/admin/setup/LiveDashboard.tsx#L181) (659 lines) | Two timers, mutations, filtering, coverage math and four tab views share one component. A search change could accidentally alter event-wide totals. `awaiting` sums pending reviews, while `awaiting_submissions` is a judge status. |
| [Judges.tsx](frontend/app/admin/setup/Judges.tsx) (648 lines) | CSV encoding and browser download, polling, inline edits, bulk operations and access codes all live with the form markup. `judgeFields(judge?)` serves both creation and editing. |
| [JudgeLive.tsx](frontend/app/judge/live/%5BeventId%5D/JudgeLive.tsx#L167) and [OrganizerJudgeView.tsx](frontend/app/admin/setup/OrganizerJudgeView.tsx#L134) | Both repeat the same four prefetch statuses and 700 ms notes delay. The judge retains retry payloads while the organizer refreshes the portal. Combining both save functions would conceal these differences. |
| [run.py](performance/run.py#L355) | CLI validation mixes scenario combinations, environment checks and local versus staging dispatch. Error order is observable to callers. |

## Proposed module boundaries

Create directories only as their first extraction lands. Existing entry points remain in place. Paths below show destinations for new internals.

```text
backend/
  routers/                 HTTP dependencies, transaction boundaries, response adapters
  schemas/                 existing request and response models
  domain/ballots.py        pure validation shared by practice and live
  services/live/           assignment, dashboard aggregation, visit updates
  queries/live.py          scoped SQL reads using the caller's Session
  imports/judge_csv.py     judge file decoding and row parsing
  exports/                 workbook_xml.py, formulas.py
  models/                  existing ORM mappings
frontend/
  app/                     routes, layouts and existing component entry points
  app/judge/live-status.ts shared status labels, predicates and timing constants
  features/
    setup/                 venue grouping, venue panel and step rendering
    dashboard/             selectors, tab components and polling hook
    judges/                code CSV encoding and roster fields
  lib/                     existing API transport, polling and standings helpers
performance/
  run.py                   CLI entry point and orchestration
  cli_options.py           scenario option validation
```

Keep pure rules independent of FastAPI, SQLAlchemy and React. Pass loaded values into rules and translate failures at the existing boundary. Queries accept an existing session and never start or commit transactions. Services may call queries and rules. They must not import routers. Keep judge-scoped reads, full-event reconstruction and cached read-only polls distinct. On the frontend, components render props, hooks own effects, and selectors operate on values without network or browser access. Reuse `lib/api.ts`, `lib/polling.ts` and `BatchForm.tsx`.

## One-module execution queue

Each numbered item is a small task. For every extraction, use this sequence with the **full gate between every step**, even within a numbered item.

1. Check the named coverage. If an invariant is missing, add a passing characterization case against the existing public entry point in one test file. Gate each test file separately.
2. Add one destination file or one helper to an existing file, leaving callers working. Test it through a separate test-file edit where useful.
3. Switch one caller file and remove its redundant implementation in that same edit. Keep any public wrapper. Repeat separately for each caller. If a move requires a cycle or a broken intermediate import, first isolate the dependency in place.
4. Compare observed behavior with the baseline. Remove any remaining private duplication one file at a time. Stop at a green, reviewable boundary before beginning another task.

### A. Ballot rules

1. Cover wrong length, duplicate or unevaluated ranks, partial drafts, fewer than three evaluations and incomplete submissions in `test_practice.py` and `test_live.py`. Include multiple invalid fields to pin the first error.
2. Extract a pure validator taking expected count, outcomes, ranking and submit mode. Return the first error or no error. Keep one-based positions and the exact three existing messages. Delegate from `live.validate_progress` first, preserving its signature and HTTP 422 handling.
3. Delegate from `practice.write_progress` after its current version check. Leave retry and closed-state branches intact. Check `test_corrections.py` because corrections also validate ballots.
4. Move `BATCH_SIZE` and `MAX_BATCH_SIZE` to shared domain constants, then move `Progress` to a schema module in a separate task. Re-export each from practice before updating live and readiness imports independently. Verify schema names, validation responses and support for previously issued batch sizes.

### B. Judge portals

1. Add a prefetch predicate to `live-status.ts`. Test all four matching statuses, closed, paused and unknown values. Adopt it in the judge screen, then the organizer screen.
2. Name the shared notes delay there and migrate each timer separately. Keep each effect's dependencies, cancellation, conflict recovery, cooldown and sign-out behavior local. Verify typing during a save, a stale 409 and switching batches with `judge.spec.ts`, `sync.spec.ts` and `mobile.spec.ts`. Keep the 30-second poll unchanged.

### C. Organizer dashboard

1. Extract review totals and building progress into pure selectors. Use `pendingReviews` for the local sum. Add Node cases for zero teams, inactive teams, unassigned buildings and surplus reviews after a target reduction. Preserve per-team caps, truncation of review percentage and rounding of completion percentage.
2. Extract search and oldest-first sorting separately. Verify name tie-breaking, missing batches and table searches. Totals must still use all active teams regardless of search.
3. Extract the building view first, then the batch log, teams and judges, one tab per task. Keep dialogs and mutation handlers in the parent. Preserve table markup, keys and mobile labels.
4. Isolate dashboard reads in a hook only after the views are stable. Preserve hidden-tab suspension, stale-response guards, the five-second refresh and the separate one-second elapsed clock. Check `polling.test.mjs`, `organizer.spec.ts` and `scoring.spec.ts`, including navigation on closure.

### D. Setup and judge roster

1. In `Setup.tsx`, rename local bindings to `selectedEventId`, `buildingId` and `buildingRecord` where applicable. Keep API keys and local storage key `event` unchanged. Extract room and table grouping next, preserving order.
2. Extract the venues panel with callbacks for table moves. Then flatten the step ternaries into an explicit renderer, retaining the current fallback and mount behavior. Keep `loadVersion`, event selection, dialog refs and save sequencing in the parent. Check rapid event switches and empty events in `setup.spec.ts`.
3. Extract pure code CSV serialization from `Judges.tsx`. Test BOM, CRLF, quotes, formula prefixes and leading control characters. Keep Blob creation, filename and URL revocation in the browser layer.
4. Extract roster fields with separate create and edit props. Preserve draft values during polling, per-field save ordering, code visibility and bulk update behavior. Verify organizer and mobile workflows.

### E. Imports, exports and tooling

1. No dedicated judge CSV import tests were found. First add endpoint characterization cases in a new `backend/tests/test_judge_import.py` for byte and row limits, BOM handling, header priority, record numbers, optional email, duplicate counts and atomic writes. Extract judge header detection first, then row parsing. Keep stream ownership and `finally` cleanup with the upload handler. Keep Devpost parsing separate.
2. Extract workbook row primitives first. Move project, dispatch and score formula builders one at a time. Use sheet-specific row names internally while preserving public parameters. Keep `TEMPLATE`, `read_snapshot`, `require_event` lookup and `build_workbook` in `spreadsheet_export.py`. Verify repeatable reads, cell types, formulas, dropdown ranges and large events with `test_spreadsheet_export.py`. Compare workbook contents after normalizing timestamps.
3. Extract scenario option checks from `performance/run.py` into `cli_options.py`. Preserve parser error text, ordering, defaults and invocation style. Exercise invalid combinations offline before changing dispatch. Leave server startup and staging cleanup in place.

### F. Live judging internals, highest risk

1. Pin the existing call sites patched by `test_live.py` and `test_dashboard_cache.py` for `live.measured_select`, `live.EventBatches` and `live.build_dashboard`. Keep runtime lookups in the original module or pass the looked-up objects into helpers. A re-export alone cannot preserve a patched lookup in another module.
2. Extract the history query from `prepare_candidates`. Rename internal `data` references to `availability` without changing the original keyword argument. Preserve the opening shortcut, eligible team IDs, abandoned-batch exclusion, history grouping, selector inputs and timing labels. Check `test_optimizer.py` and `test_event_scale.py`.
3. Separate ordered batch loading from `EventBatches` aggregation. Then isolate visit indexing within that aggregation. Preserve eager loading, uniqueness, order, held slots, seen teams and scoring. Verify `test_availability.py` and dashboard cache tests. Judge polls must never trigger full-event reconstruction.
4. Extract the submitted-ballot comparison from `write_batch`. Preserve omitted versus empty notes, identical retries, conflicting retries and the different judge and organizer payloads. Keep the retry branch ahead of closed and version checks.
5. Extract prior-absence reads, then visit updates as independent tasks. Keep the event lock before the batch lock, shared event locks for drafts, exclusive event locks for submissions, immutable saved outcomes, first-absence slot release, organizer attribution, version increments and flush order. Check `test_concurrency.py`, `test_corrections.py`, `test_live.py` and the event rehearsal before closing this module.

## Completion criteria

Each module has a green per-file test record, unchanged public contracts and a diff limited to that module and its direct callers or tests. No migrations, dependency upgrades, selector algorithm changes, new caching policies or visual redesigns are part of this plan. Report any remaining behavioral uncertainty before continuing.
