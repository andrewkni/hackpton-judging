# HackPrinceton Judging App

Run hackathon judging from check-in to finalist selection. Judges use their phones to find projects and rank each batch. Organizers can see which buildings still need help and how many teams have reached their review target.

[For judges](#for-judges) · [For organizers](#for-organizers) · [Scoring](#scoring) · [Run locally](docs/setup.md) · [Architecture](docs/architecture.md) · [Performance testing](performance/README.md)

![Live judging dashboard showing review progress and team coverage in two buildings](docs/screenshots/dashboard.png)

*Sample event with 80% of reviews submitted and 60% of teams fully reviewed. The building breakdown shows where more visits are needed.*

## Why use the HackPrinceton Judging App?

- **Self-service scoring.** Judges submit rankings from their phones, saving organizers the work of collecting ballots and entering scores by hand.
- **Automatic assignments.** Judges get their next five projects automatically, so organizers don’t have to plan routes or dispatch judges between batches.
- **Balanced coverage and varied matchups.** The app prioritizes teams with fewer reviews, then favors fewer repeat pairings and nearby tables.
- **Faster follow-up visits.** As soon as a judge marks a demo **Evaluated**, another judge can visit that team without waiting for the rest of the batch.
- **3–2–1 scoring.** Judges rank their top three demos, so they don’t have to agree on what deserves an 8 out of 10.
- **One excused absence.** A team’s first missed visit leaves its average unchanged and keeps a review slot open for another judge.
- **Live coverage by building.** Organizers can see where teams still need reviews and move judges there during the event.
- **Devpost import and table assignments.** Import the project roster, generate seating assignments and preview them before saving.
- **Practice round.** Judges can rehearse a full batch on their phones without affecting live scores.
- **Finalist selection by track.** The app calculates average scores and shows review counts alongside them so organizers can spot gaps before choosing finalists.
- **Spreadsheet backup.** The export includes all the formulas needed to assign judges and calculate scores the old way. Import it into Google Sheets to start judging manually right away.

## For judges

Open the link your organizer shared and choose **Judge sign-in**. You’ll need the event ID and your personal code from check-in. Company representatives use the same sign-in.

1. **Try the practice round.** Practice rankings and notes stay on your device. Once you finish, the app remembers your completion and switches to live judging when it starts.
2. **Get a batch.** Visit the five projects listed for your building. If a team is presenting to another judge, visit another table and come back.
3. **Confirm each visit.** Choose **Evaluated** after the presentation or **Absent** if the team is missing. Double-check before confirming. Only an organizer can correct a submitted result.
4. **Rank and submit.** Live notes save automatically. Rank your top three evaluated projects, or all of them if you saw fewer than three. Submit the batch to count your reviews.
5. **Keep the page open.** The app checks for your next batch automatically. If general judging ends, stay for final judging instructions.

<details>
<summary>See the judge’s visit list</summary>

<img src="docs/screenshots/judge.png" width="380" alt="Judge view with two completed visits and three remaining tables">

</details>

**Lost your code?** Ask an organizer for a replacement. Signing in on another device ends your previous session. You can resume a saved live batch.

## For organizers

Choose **Organizer sign-in** and enter your username or email and password. There’s no public sign-up. If you need access, contact the app owner. [Owner setup and password reset](docs/setup.md#2-organizer-access)

| Step | What to do |
| --- | --- |
| Hackathon settings | Create an event in **My Events**. Set tracks, reviews per team and batches per judge. The defaults are four reviews and five batches. |
| Venues & tables | Add buildings and rooms. Enter table numbers as lists or ranges such as `1-20, 25, 30-35`. |
| Judges & check-in | Add judges, assign buildings and generate personal codes. Check judges in before they sign in. Share the event ID with everyone and each code privately. |
| Teams & Devpost | Preview the [sample CSV](docs/examples/devpost.csv) in a test event. Import your roster, then preview and save table assignments. |
| Practice round | Open practice, monitor completion and close the round before starting live judging. |
| Live judging | Resolve checklist blockers and start judging. Use **Judges**, **Teams** and **Batch log** to investigate delays or correct results. |
| Finalist selection | Review each main track. Check for missing reviews before choosing finalists. |

> [!IMPORTANT]
> Importing a Devpost CSV replaces the event’s project roster, sponsor entries and table assignments. Previewing is safe. The venue map stays in place.

**Ending judging** puts unfinished batches on hold. Only submitted reviews count. Reopen judging to let judges resume, or correct a submitted ballot in **Batch log** with a reason.

## Scoring

First, second and third earn **3, 2 and 1 points**. Other evaluated projects receive zero. A team’s first submitted absence is excused. Each later absence counts as one zero-point review.

**Finalist selection** sorts each main track by average points per counted review. For example, two firsts, a second and an unranked evaluation give a team 8 points across 4 reviews, or **2.00 out of 3**. Teams without reviews appear last.

![Finalist selection showing a sample Education track with review counts and average points](docs/screenshots/finalists.png)

## If the app goes offline

Download a snapshot with **Export spreadsheet** before judging and periodically during the event. Import the latest XLSX into Google Sheets and share one copy with the organizing team. Reconcile submissions since the download before dispatching more judges.

The spreadsheet uses its own assignment and scoring rules. Edits don’t sync back to the app. [Manual dispatch and recovery instructions](docs/architecture.md#spreadsheet-recovery)

## Roadmap

### Small improvements

- [ ] Export each track’s rankings, average scores and review counts as a CSV.

### Larger projects

- [ ] Add sponsor logins so sponsors can sign in and see all projects submitted to their track.
- [ ] Schedule automatic database backups and test restoring an event from a backup.
- [ ] Connect to Discord to automate announcements for deadlines, schedule changes, workshops, and judging rounds.

### Long-term vision

- [ ] Expand into a hackathon operations platform with participant check-in and event scheduling.

## Acknowledgments

The **HackPrinceton team** designed the judging process. The app borrows from [Podium](https://github.com/Kevin-Liu-01/Podium)’s priority framework to decide which teams to include in each judge’s next batch.

## Development

- [Local setup, owner access and Render staging](docs/setup.md)
- [Architecture, event lifecycle and data model](docs/architecture.md)
- [How the batch optimizer works](docs/batch-optimizer.md)
- [Performance results and benchmarks](docs/performance.md)

## License

This project's source code is licensed under the [MIT License](LICENSE).
