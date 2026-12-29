# How HackPrinceton Judging works

[Event-day guide](../README.md) · [Installation](setup.md) · [Batch optimizer](batch-optimizer.md)

## Request flow

```mermaid
flowchart LR
  J[Judge browser] --> UI[Next.js]
  O[Organizer browser] --> UI
  UI -->|/api| API[FastAPI]
  API -->|SQLAlchemy| DB[(PostgreSQL)]
  API -->|Eligible teams| S[Batch selector]
  S -->|Five team numbers| API
  API --> X[XLSX snapshot]
```

The [Next.js frontend](../frontend/next.config.mjs) forwards browser requests under `/api` to `API_ORIGIN`, which defaults to `http://127.0.0.1:8000`. [FastAPI](../backend/main.py) handles access, event rules and transactions. PostgreSQL stores the shared state. Alembic manages schema changes.

The [polling helper](../frontend/lib/polling.ts) refreshes visible pages. The live dashboard, practice screen, judge portal and finalist standings can update independently. Reading a judge’s status does not reserve teams.

## Access and event setup

- **Organizer.** [Owner bootstrap](../backend/create_owner.py) creates or resets the installation owner. [Authorization](../backend/auth.py) verifies the session and event access. Browser writes must come from the configured app origin.
- **Judge.** [Judge access](../backend/routers/judge_access.py) checks the event ID, personal code and check-in state. A new sign-in replaces the previous 12-hour session. Checking out revokes access. Generated codes have no fixed expiry by default. Replacing a code invalidates the previous one. The API keeps a digest for lookup and an encrypted copy for organizer retrieval.
- **Venues.** An event contains buildings, rooms and numbered tables. A team’s event-local number stays stable when its table changes. Moving a table also moves its assigned team. Live moves exclude tables in active batches.
- **Projects.** [Devpost import](../backend/routers/devpost.py) groups rows by submission URL. Each project has one main track and can enter several sponsor prizes. Sponsor entries do not create extra reviews or affect main-track ranking.

### Import and seating

Use a UTF-8 CSV up to 30 MB, 20,000 rows and 1,000 projects. Map **Opt-In Prize** separately from **Opt In**. When **Project Status** is mapped, blank statuses and Submitted rows (including parenthesized variants) pass the status filter. Resolve conflicting main tracks before importing.

Preview makes no writes. Confirming the import during setup replaces the event’s roster, sponsor entries and placements. **Delete table assignments** clears placements while preserving teams and the venue map. Automatic seating requires all teams to be unassigned. Apply overrides, preview the remaining placements in submission URL order, then save. Manual roster edits can swap tables in one save.

## Event lifecycle

| State | What happens |
| --- | --- |
| `setup` | Organizers configure the event and can open or close practice. The [readiness check](../backend/routers/readiness.py) separates blockers from warnings about staffing and coverage. |
| `live` | Judges request batches. Organizers monitor coverage, change limits, pause assignments and assist judges. Existing batches retain their projects. |
| `closed` | General judging stops even if some teams still need reviews. Active batches remain on hold. Organizers can correct submitted ballots or reopen judging to resume saved work. |

[Practice](../frontend/app/practice/%5BeventId%5D/JudgePractice.tsx) and live judging share [BatchForm](../frontend/app/judge/BatchForm.tsx). The practice UI keeps outcomes, rankings and notes in memory. It calls the [completion endpoint](../backend/routers/practice.py) to persist completion without sending a scored ballot. Refreshing restores the completion screen. Polling continues during practice so live judging can take over even mid-batch.

## Live assignments

Both the [judge portal](../frontend/app/judge/live/%5BeventId%5D/JudgeLive.tsx) and [View as judge](../frontend/app/admin/setup/OrganizerJudgeView.tsx) use the same [assignment and save logic](../backend/routers/live.py).

1. Lock the event row and return the judge’s active batch if one exists. A new assignment requires live judging, check-in, a building, an unpaused judge and remaining batch capacity.
2. Gather active teams in that building. Exclude teams already evaluated or marked absent by this judge, held teams and teams without a free review slot.
3. For at least five candidates, the [selector](batch-optimizer.md) shortlists up to 20. It minimizes review load, repeated pairings and table span in that order. Python validates the selection and reserves five teams in the transaction. The [optimizer module](../backend/optimizer/__init__.py) uses the native extension when installed and the Python implementation otherwise.
4. After submission the UI can request the next batch during the ten-second countdown. The result appears after the countdown. A waiting screen can refresh without requiring another click.

### Reading the judge status

The API checks event state first. An active batch takes precedence over a pause or workload limit during live judging.

| Status | Meaning |
| --- | --- |
| `setup` / `closed` | Practice or pre-live waiting / organizer ended general judging. |
| `judging` / `ready` | A batch is active / a full batch can be requested. |
| `paused` / `not_checked_in` / `needs_building` | Organizer intervention is needed. Check-in is also required for a judge session. |
| `workload_limit` | The judge has submitted the configured maximum number of batches. |
| `building_complete` | Every active team in the building has reached the target with submitted reviews. |
| `awaiting_submissions` | Pending evaluations cover the remaining review needs if submitted. |
| `waiting` | At least five unseen teams still need reviews, but holds or occupied slots prevent a full batch now. |
| `insufficient_teams` | Fewer than five unseen teams remain for this judge. Releasing holds alone cannot create a full batch. |

## Visits, scoring and corrections

A **hold** prevents two judges from visiting the same team at once. A **review slot** limits how many reviews a team can receive. The [database constraints](../backend/models/live.py) enforce one active batch per judge, one hold per team, unique team slots and distinct ranks within a batch.

| Action | Hold and review slot | Effect on standings |
| --- | --- | --- |
| Assign | Hold each team and allocate a slot | None |
| Confirm evaluated | Release the hold and keep the slot pending | None until submission |
| Confirm absent | Keep the hold and slot until the batch ends | None until submission |
| Submit | Release holds and free the first excused absence slot | Count evaluations and subsequent absences |
| Abandon | Release all holds and slots, pause the judge | Discard pending reviews. Recorded visits still prevent repeats. |

Live notes autosave after 700 ms of inactivity. Each write includes the batch version. A stale edit returns HTTP 409 and the UI offers conflicting note text for copying. Repeating an identical submission returns the saved result. A different ballot for an already submitted batch is rejected.

Only submitted reviews contribute to points. The top three receive 3, 2 and 1 points. Unranked evaluations and repeated absences count as zero. The first submitted absence is excused. Older exemptions retain their recorded treatment. Corrections can shift the exemption to a different visit. Changes to submitted ballots record the organizer, reason, time, version and before/after values.

The dashboard caps each active team’s contribution to target progress at its review target. Extra reviews cannot cover another team’s shortfall. [Finalist selection](../frontend/app/admin/setup/FinalistSelection.tsx) includes active and paused teams by main track. [Standings](../frontend/lib/standings.ts) divide points by counted reviews, sort descending, break ties alphabetically and put unreviewed teams last.

## Spreadsheet recovery

**Export spreadsheet** downloads a [timestamped XLSX snapshot](../backend/spreadsheet_export.py). Import it into Google Sheets, share a single working copy and reconcile activity since the UTC snapshot. The export uses current table numbers, includes submitted picks and leaves active picks blank. It omits abandoned batches and practice.

1. In **Judge Dispatch**, enter the judge in column B of the next empty row.
2. Find **Next 5** in E–I for the judge’s building. Paste values only into D–H of the judge’s row.
3. Enter winning table numbers in I–K. The first pick triggers scoring. Check the status in L.
4. Record absences in Notes. Use **Skip?** in settings to remove a table from suggestions.

The workbook runs its own formulas and review target. Unpicked tables receive zero on scored rows, so manually reconcile excused absences before comparing rankings. Spreadsheet edits stay in the workbook.
