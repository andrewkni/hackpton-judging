# How the batch optimizer chooses a batch

When a judge requests a batch, the app prioritizes teams with fewer reviews. Among equally reviewed groups, it favors teams that have rarely been judged together. It then uses table numbers to estimate how far the judge will need to walk.

The optimizer makes one decision at a time. It searches every five-team combination **within a shortlist of up to 20 eligible teams**. It does not plan the rest of the event or guarantee that every team will reach the review target.

## Follow a request from Python to C++

Both the judge portal and the organizer's **View as judge** screen call [`assign_batch` in live.py](../backend/routers/live.py). Python locks the event row in PostgreSQL while it checks eligibility, calls the selector, and reserves the result. This keeps simultaneous requests from claiming the same available team.

If the judge already has a batch, the app returns it. To receive a new one, the judge must be checked in, assigned to a building, unpaused, and below the batch limit during live judging.

Python selects active teams in that building and excludes teams that:

- The judge has already marked evaluated or absent.
- Another batch currently holds for a visit.
- Have all configured review slots occupied.

Marking a team **Evaluated** releases the visit hold immediately. The review counts as pending until the judge submits the batch, so another judge can visit if a slot remains. Marking a team **Absent** keeps the hold until the batch ends. The first submitted absence frees the review slot. Each later absence counts as a zero-point review.

If fewer than five teams qualify, Python returns the judge's current status without creating a partial batch. Otherwise, it calls `select_batch(candidates, 5, history)` through [pybind11](../backend/optimizer/bindings.cpp).

Each [`Candidate`](../backend/optimizer/selector.hpp) contains four integers.

| Field | Meaning |
| --- | --- |
| `team_number` | Stable identifier within the event, used to match history and return the result |
| `table_number` | Current location, used to compare distances and order visits |
| `submitted` | Evaluations in submitted batches |
| `pending` | Evaluations in active batches |

History contains the team numbers from each active or submitted batch in the event, filtered to currently eligible teams. Abandoned batches are excluded from the overlap calculation. Matching by team number preserves the history when a team moves tables.

## Build the shortlist

In [selector.cpp](../backend/optimizer/selector.cpp), `review_load` adds `submitted + pending`. A team with one submitted review and one pending review has the same load as a team with two submitted reviews.

1. Copy the candidates and shuffle them with `std::shuffle`.
2. Use `std::stable_sort` to put the lowest review loads first. The stable sort preserves the random order within each tied group.
3. Keep the first 20 candidates, or all candidates if fewer qualify.
4. Sort the shortlist by table number. Each combination will now be generated in visit order.

The shuffle matters at the cutoff. If 30 teams have zero reviews, each has a chance to enter the shortlist. Once the shortlist is fixed, the search can only optimize overlap and walking distance among those teams.

## Compare batches

The selector builds a C++ `std::tuple` for each combination. The **smallest tuple wins**. C++ compares fields from left to right and stops at the first difference.

| Priority | Field | Calculation |
| --- | --- | --- |
| 1 | Review load | Sum of submitted and pending reviews across the five teams |
| 2 | Overlap penalty | Total number of repeated team pairs across active and submitted batches |
| 3 | Table spread | Highest table number minus lowest table number |

For each historical batch, count the shared teams `k` and add `k × (k − 1) / 2` to the penalty. Three shared teams A, B, and C repeat three pairs (AB, AC, BC). If another batch also contained A and B, that pair counts again.

| Shared teams | 0 | 1 | 2 | 3 | 4 | 5 |
| --- | --- | --- | --- | --- | --- | --- |
| Added penalty | 0 | 0 | 1 | 3 | 6 | 10 |

Overlap is allowed when it gives the best available result. Even a large reduction in repeated pairs or walking distance cannot outweigh one extra review. Table spread is a rough estimate because the selector has no floor plan or room distances.

### Worked example

Suppose six teams qualify. An earlier batch included teams 11, 12, 13, and 14 plus a team that is no longer eligible. Its filtered history entry is `[11, 12, 13, 14]`.

| Team | Table | Submitted | Pending | Load |
| --- | --- | --- | --- | --- |
| 11 | 101 | 1 | 0 | 1 |
| 12 | 102 | 1 | 0 | 1 |
| 13 | 103 | 1 | 0 | 1 |
| 14 | 104 | 1 | 0 | 1 |
| 15 | 105 | 0 | 0 | 0 |
| 16 | 120 | 0 | 1 | 1 |

Choosing five of six teams means leaving out exactly one. Here are all six possibilities.

| Team left out | Load | Overlap | Spread | Result |
| --- | --- | --- | --- | --- |
| **11** | **4** | **3** | **18** | **Wins on spread among batches tied on the first two fields** |
| 12 | 4 | 3 | 19 | Wider spread |
| 13 | 4 | 3 | 19 | Wider spread |
| 14 | 4 | 3 | 19 | Wider spread |
| 15 | 5 | 6 | 19 | Skips the only team with zero reviews |
| 16 | 4 | 6 | 4 | Repeats all six pairs from the earlier group |

The winning tuple is `(4, 3, 18)`. The selector returns team numbers **[12, 13, 14, 15, 16]**, and the judge visits tables **102, 103, 104, 105, 120**. Leaving out team 16 would give a much shorter walk, but repeating three fewer pairs takes priority.

## How the C++ search works

### Bitsets make repeated comparisons cheap

`relevant_history` converts each historical batch into a `std::bitset<20>`. Each bit corresponds to a position in the sorted shortlist. A set bit means the team at that position belongs to the batch. A team number can be much larger than 20.

In the example, the six lowest bits look like this, with shortlist index 0 on the right.

```text
Team number       16 15 14 13 12 11
Earlier batch      0  0  1  1  1  1
Winning batch      1  1  1  1  1  0
Bitwise AND        0  0  1  1  1  0
```

`(selected & batch).count()` gives three shared teams. The earlier batch adds `3 × 2 / 2 = 3` to the penalty. History entries with fewer than two shortlisted teams can be discarded before the search begins.

### Backtracking visits each combination once

The recursive `search(start, load)` lambda builds a batch one team at a time. It tracks shortlist indices in `current` and the same choices as bits in `selected`.

```text
search(start, load):
    if the batch is full:
        compare (load, overlap, spread) with the best score so far
        keep the winner, breaking exact ties randomly
        return

    for each index i from start that leaves enough teams to finish:
        add i to current and set its bit
        search(i + 1, load + review_load(shortlist[i]))
        clear the bit and remove i from current
```

Advancing to `i + 1` prevents duplicates and skips other orderings of the same group. For example, after scoring teams 11 through 15, the search removes team 15 and tries team 16 in its place. This undo step is **backtracking**.

The lambda captures `current` and `selected` by reference through `[&]`, so each recursive call shares them. Each call receives its own copy of `load`, which is why the code never has to subtract a team's reviews when it returns.

### Exact ties get equal chances

The search stores one winning batch. When it encounters the second equally good batch, it replaces the winner with probability 1/2. The third replaces it with probability 1/3, and so on. This technique, called **reservoir sampling**, gives every tied winner an equal chance without saving all the combinations. Finding a strictly better score resets the count to one.

At the maximum shortlist size, the search evaluates `20 choose 5 = 15,504` combinations. Each combination checks every retained history entry, so the amount of history also affects runtime.

## Save the assignment

Python checks that the result contains exactly five distinct eligible team numbers, then saves the batch and reserves a review slot for each team in the same transaction. A retry returns the saved batch even if a fresh search could have broken a tie differently.

The [Python fallback](../backend/optimizer/reference.py) implements the same selection rules when the native extension is absent. If you change the policy, update both versions and follow the [build instructions](setup.md#batch-selector) to rebuild the extension.
