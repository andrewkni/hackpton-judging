# HackPrinceton judging platform

**Planning complete · Implementation pending**

Open [the interactive layout](docs/layout.html) in a browser. Start at Live Judging, open a judge, resolve the remaining presentations and rank the projects. Use Judge preview to see the same workflow without organizer controls. The prototype uses fictional, in-memory examples. Reload to reset. The tables are excerpts, and submissions never leave the page.

## First milestone — required before expanding scope

Build only the parts of phases 1–5 needed for one working judging flow. Use a seeded live event, Supabase Auth, a real PostgreSQL database, the C++ assignment and submission services, the shared mobile judge screen and a minimal organizer view. Prioritize transactional integrity, authentication, assignment correctness and phone usability. Defer full setup, imports, dashboard expansion, exports and visual polish until this checkpoint passes.

### Acceptance checks — pending

- [ ] Authenticate one organizer and two invited judges. Deny cross-judge and cross-event access. Verify organizer edits use the organizer's identity and leave an audit record.
- [ ] With ten eligible teams in one building, request batches concurrently over separate database connections. Confirm two disjoint five-team batches. Retry requests and verify no new assignments. Force a rollback and check for orphan reservations.
- [ ] In a separate seeded case, let judge A reserve five of nine teams. Judge B waits. Mark one team absent and confirm it stays reserved. Evaluate a different team with spare capacity and confirm B can immediately receive it with the other four. Submit A's batch and verify the absence hold clears.
- [ ] Seed two submitted reviews and one pending evaluation for the same team. Verify it cannot be assigned again, even on concurrent requests. Confirm only the two submitted reviews affect results.
- [ ] On a phone-sized screen, refresh during a batch and recover notes, outcomes and draft rankings. Try a stale organizer edit and duplicate submission. Verify no lost changes or double counting. Reconcile reservations, pending counts, submitted scores and organizer totals against PostgreSQL.
- [ ] Record database version, seed, commands, observed results and any failures here. **Do not expand into remaining work until all checks pass against real PostgreSQL.** Mocks and simulations alone cannot establish this.

## Assignment and coverage states

Restore any active batch first during live judging. Track building coverage independently of each judge's availability so one judge reaching a limit cannot imply event completion.

| State | Trigger and response |
| --- | --- |
| Temporary waiting | Fewer than five eligible now, but temporary holds could clear to allow five. Retry every five seconds and on browser return. |
| Permanently insufficient for this judge | Even after temporary holds clear, fewer than five eligible teams remain for this judge while uncovered work exists. Stop polling and alert an organizer. |
| Workload limit reached | Stop allocating to this judge until an organizer raises the limit. Five batches by default is available capacity, never a quota. |
| Pending evaluations | Evaluated but unsubmitted presentations consume capacity without scoring. If all remaining reviews are pending, show awaiting submissions and issue no new work. |
| Building complete | Every active team in this building has three submitted reviews. Stop allocating regardless of unused judge capacity. |

For every automatic, manual and final assignment, recheck under lock that each team's submitted plus pending count is below three. Never fill gaps with teams at capacity.

## Proposed layout

| Route | Main task | Secondary states |
| --- | --- | --- |
| /login | Accept an invitation or request a passwordless code | Expired link, missing membership, event selection |
| /admin/setup | Choose event, configure venues, import teams, invite judges | Validate rows, preview distribution, adjust before applying |
| /admin/live | Compare submitted coverage by building and find waiting judges | Search teams, inspect reservations, absences, shortages and pending reviews |
| /admin/judges/[judgeId] | Work in the same batch as the judge with a persistent organizer banner | History, correction, cancellation, manual assignment and limit override |
| /judge | Visit projects by table, save notes, resolve each visit, rank and submit | Restoring, offline retry, waiting, organizer needed, limit reached, building complete |
| /admin/results | Filter main judging results by main track, category, building and project | Inspect reviews, export results and download separate unranked sponsor lists |
| /admin/settings | Set workload limits and start or close judging | Confirm remaining shortfalls before closing |

Keep the judge workflow single-column with large controls. Keep organizer actions separate from the judge's permissions. Show save status and stale-edit recovery in both views. Use keyboard-accessible controls, visible focus and text alongside status colors.

## Code ownership

```text
frontend/
  app/                   Next.js routes above, React, TypeScript, Tailwind
  components/            judge/ shared by both roles, admin/, shared/
  hooks/ lib/ types/     REST client, Supabase session, polling, draft state
  tests/                 Playwright workflows
backend/
  controllers/           Drogon request parsing and responses
  middleware/            token validation, authorization and rate limits
  services/              assignment, reservations, ranking, results, import
  algorithms/            pure C++20 batch scorer, generator and distributor
  repositories/ models/  parameterized PostgreSQL access and domain types
  tests/                 GoogleTest unit and database integration suites
  CMakeLists.txt Dockerfile main.cc
database/                migrations/ and synthetic seeds/
simulations/             executable linked to the production algorithm
docs/                    architecture, REST contract, operations and rehearsal
.github/workflows/       build, test and deployment checks
docker-compose.yml .env.example README.md
```

Use one modular C++ service. The browser sends a Supabase access token to the REST API. C++ owns eligibility, reservations, validation and scoring. PostgreSQL backs those rules with transactions and constraints. Keep service credentials server-side. No judging logic in Next.js routes.

## Delivery sequence

After the first milestone passes, finish the remaining items below in order, reusing the milestone implementation. Check a phase off only after its verification passes. Record commands, failures and decisions here as work proceeds.

### 1. Foundation
- [ ] Initialize Git, pin dependencies, scaffold Next.js, Drogon/CMake, Docker Compose and CI. Provide a local Supabase setup, first-organizer bootstrap, environment template and synthetic two-event seed.
- [ ] Migrate users, events, memberships, buildings, rooms, teams, batches, batch teams, prizes, eligibility and audit logs. Use UUIDs, time-zone-aware timestamps and event-scoped foreign keys. Add version and retry records.
- [ ] Validate JWT signature, issuer, audience, expiry, identity, membership, role and resource ownership. Restrict direct database access. Configure CORS and rate limits.
- **Verify** a clean build and migration, real passwordless sign-in, rejected expired tokens and denied access across judges and events.

### 2. Organizer setup
- [ ] Implement event, building, room, table and team management, including pause and withdrawal. Prioritize team, judge and Devpost CSV imports with preview and row errors for missing fields, duplicates and invalid locations. XLSX is optional after the MVP.
- [ ] Import and invite judges. Preview proportional allocation by active teams and allow edits. Show active teams × 3 ÷ (judges × 5) per building. Flag unstaffed buildings explicitly.
- **Verify** invalid imports make no writes, re-imports do not duplicate records, and every assigned judge has exactly one building.

### 3. Assignment and reservation engine
- [ ] Return an existing active batch on retry. Enforce live status, building, active teams, unique judge visits, exclusive reservations, workload limit (default five), absence exclusions and a three-review cap including pending presentations.
- [ ] Shuffle then stable-sort by effective reviews. Keep the shortlist size as an internal configurable C++ constant defaulting to 20, with no organizer setting. Enumerate five-team combinations within the shortlist (at most 15,504 at the default). Minimize in order the sum of effective reviews, count of previous non-cancelled same-building batches sharing at least four teams, then table spread. Randomize exact ties. Benchmark with seeded simulations.
- [ ] Distinguish temporary shortages from permanent ones by checking eligibility again without temporary reservations and considering pending work. Return waiting, organizer needed, limit reached or building complete separately. Never auto-fill a short batch.
- **Verify** concurrent requests, rollback, exact ties, soft similarity, no repeated judge/team evaluations and no fourth review. Use real PostgreSQL connections for race tests.

### 4. Mobile judge portal
- [ ] Restore the active batch in table order. Autosave notes and draft ranks with version checks. Retry acknowledged operations safely. Show unsaved edits and offer retry on disconnect.
- [ ] Resolve every visit before ranking. Require distinct places for the top min(3, evaluated count), including an empty submission for all absent. Submit atomically, then request the next batch. Poll every five seconds only while waiting and refresh on return.
- **Verify** the first milestone above, plus all evaluated counts from zero to five, refresh recovery, duplicate submissions and a stale draft.

### 5. Live operations
- [ ] Show submitted, pending and remaining work, 0–3 review distribution, absences, reservations and judge statuses. Support searches, building filters and individual limit increases.
- [ ] The Judge Management View must reuse the judge portal's React components and C++ backend services. Add a visible organizer banner and permission checks. Audit the actual actor, target and before/after values. Support history, correction, controlled cancellation, clearing a no-show restriction and valid manual assignments.
- [ ] Only an organizer may explicitly authorize a final coverage batch of one to four eligible teams. Never generate one automatically. Warn before approval that fewer competitors can make points easier to earn. Flag this same fairness issue in results and exports whenever fewer than five teams were evaluated. Show assigned size, evaluated count and whether final coverage, absences or both reduced the group.
- [ ] Confirm incomplete closure and preserve missing reviews. Block subsequent judging mutations except authorized corrections.
- **Verify** simultaneous organizer and judge edits, partial cancellation, final coverage, closed-event restrictions and audit records.

### 6. Results and Devpost
- [ ] Each project selects exactly one main track. Store a single main track per project. Flag missing or conflicting selections in the import preview for organizer resolution. Export the main leaderboard and detailed reviews separately.
- [ ] Each project may enter zero or more sponsor tracks independently. Store each project–sponsor track pair once. Sponsor entries never affect main judge assignments, review counts or scores.
- [ ] Let organizers download an unranked CSV for each sponsor track containing every submitted project in that track, including projects with incomplete main reviews. Include project names, descriptions and Devpost links. Exclude internal scores, rankings and judge notes. Sponsors choose winners independently and send them directly to organizers. No sponsor judge pairing or winner selection in the app.
- **Verify** a project in one main track and three sponsor tracks appears once in main judging and once in each relevant sponsor list. Check duplicate rows, conflicting main tracks and projects with no sponsor entries.
- [ ] Sum submitted placements at 3/2/1 points. Evaluated unranked projects count for zero. Absences and cancelled work contribute no review. Mark incomplete teams and reduced comparison groups, including those caused by absences.
- **Verify** three firsts give nine, draft scores stay private, corrections reconcile with both exports and multiple prize rows never multiply a team's score.

### 7. Rehearsal and release
- [ ] Simulate 30/6, 100/20, 200/40 and 330/67 teams/judges across one or more buildings with uneven staffing, absences, varied speeds and departures. Report coverage, overages, conflicts, repeats, waiting, similarity, spread and runtime. Require zero duplicate reservations, repeats and over-cap evaluations. Report shortfalls honestly.
- [ ] Run Playwright from event creation through invitation, absence, submission, organizer intervention and export. Rehearse on phones with concurrent judges. Verify accessibility, retries and database recovery.
- [ ] Build the production Docker image, stage the frontend on Vercel and backend over HTTPS with Supabase. Document local startup, migrations, APIs, secrets, deployment, backup, rollback and event-day recovery. Run a mock event before production.

## Transaction rules

Lock the event row first for every eligibility or assignment mutation. Recheck permissions and state under lock. Use partial unique indexes for one active batch per judge, one reservation per team, unique completed judge/team visits and distinct ranks per batch. Enforce the three-review limit with a transactionally guarded capacity check and database backstop. Store idempotency keys scoped to actor and operation. Reject stale versions with the latest state. Commit or roll back on every path.

| Action | Reservation | Coverage and score |
| --- | --- | --- |
| Assign | Reserve all selected teams atomically | No change |
| Evaluate | Release immediately | Pending counts toward cap only |
| Mark absent | Hold through submission | No points or review |
| Submit | Release remaining holds and record absences | Convert pending to submitted once |
| Cancel active batch | Release all holds | Remove pending counts, retain completed visit history to prevent repeats |

No timeout releases. Full coverage requires three submitted reviews for each active team. Show outstanding submitted reviews separately from work still available to assign.

## Reference decisions and open questions

- [Podium's algorithm](https://github.com/Kevin-Liu-01/Podium) informs pressure, variety and proximity. Follow the specification's ordered comparison and soft similarity penalty. Use table numbers for distance. Preserve MIT notices if source is reused.
- Map `Project Title`, `Submission Url` and `About The Project` to project details. Read the single main track from `What Main Hack Princeton Track Are You Submitted For?`. Collect sponsor tracks from `Opt-In Prize` across rows sharing the same submission URL. Keep `Opt In` separate. Preview matches before linking to teams. Never silently join on title alone.
- Proposed defaults pending organizer review: share rank on tied totals, require unique table numbers within a building, and flag paused teams separately at closure. Confirm how to handle outstanding active batches before forced closure. Prefer explicit resolution or audited cancellation so pending work is never silently lost.
- Defer sponsor-specific judging, custom rubrics, normalization, routing, native apps and live Devpost integration. Batch limits provide capacity without guaranteeing coverage.
