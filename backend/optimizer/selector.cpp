#include "selector.hpp"

#include <algorithm>
#include <bitset>
#include <functional>
#include <random>
#include <tuple>

namespace judging {
namespace {
// Helpers in an unnamed namespace are private to this source file.
// With 20 candidates, we examine at most 20 choose 5 = 15,504 batches.
constexpr std::size_t shortlist_limit = 20;

// Count submitted and pending reviews to prioritize teams with fewer reviews.
// A review is pending when a judge has evaluated the team but hasn't submitted the ranking.
int review_load(const Candidate& candidate) {
    return candidate.submitted + candidate.pending;
}

// Bit i represents the team at shortlist[i]. For example, positions 0 and 2
// together make the bit pattern 0101. Team numbers themselves can exceed 20.
using TeamSet = std::bitset<shortlist_limit>;

// Convert past batches into bitsets so the search can compare them quickly.
// A batch needs at least two shortlisted teams to repeat a pair.
std::vector<TeamSet> relevant_history(const std::vector<Candidate>& shortlist,
                                      const History& history) {
    std::vector<TeamSet> previous;
    for (const auto& batch : history) {
        TeamSet members;
        for (std::size_t i = 0; i < shortlist.size(); ++i) {
            // std::find returns the end iterator when the team isn't present.
            if (std::find(batch.begin(), batch.end(), shortlist[i].team_number) != batch.end()) {
                members.set(i);
            }
        }
        if (members.count() >= 2) previous.push_back(members);
    }
    return previous;
}

// Count repeated pairs across all previous batches. If A and B appeared
// together twice, selecting them together again adds two to the penalty.
std::size_t overlap_score(const TeamSet& selected, const std::vector<TeamSet>& previous) {
    std::size_t penalty = 0;
    for (const auto& batch : previous) {
        // Bitwise AND keeps just the shared teams. Each has k - 1 partners.
        // Divide by two because A-B and B-A are the same pair.
        const auto k = (selected & batch).count();
        if (k >= 2) penalty += k * (k - 1) / 2;
    }
    return penalty;
}
}  // namespace

// Choose a batch from the shortlist by minimizing review load, then overlap,
// then table spread. Return the selected team numbers in ascending table order.
std::vector<int> select_batch(const std::vector<Candidate>& candidates, std::size_t size,
                              const History& history) {
    if (size == 0 || candidates.size() < size || size > shortlist_limit) return {};

    // 'auto' without '&' makes a copy so we can reorder the input locally.
    // Each request gets its own random generator, even when judges call in parallel.
    auto shortlist = candidates;
    std::mt19937 rng(std::random_device{}());
    std::shuffle(shortlist.begin(), shortlist.end(), rng);

    // Put teams with fewer reviews first. A stable sort preserves the shuffle among ties.
    // This gives high table numbers a fair chance at the shortlist cutoff.
    std::stable_sort(shortlist.begin(), shortlist.end(), [](const Candidate& a, const Candidate& b) {
        return review_load(a) < review_load(b);
    });
    if (shortlist.size() > shortlist_limit) shortlist.resize(shortlist_limit);

    // Sort the shortlisted teams by table number to establish the visit order.
    // Every combination below will have its lowest table first and highest last.
    std::sort(shortlist.begin(), shortlist.end(), [](const Candidate& a, const Candidate& b) {
        return a.table_number < b.table_number;
    });
    const auto previous = relevant_history(shortlist, history);

    // Tuples compare left to right. A shorter walk can only win when both
    // the total review load and the repeated-pair penalty are tied.
    using Score = std::tuple<int, std::size_t, int>;
    Score best_score{};
    std::size_t ties = 0;
    std::vector<int> best;
    std::vector<std::size_t> current;  // Shortlist indices, not team numbers.
    TeamSet selected;

    // Explore every way to finish the current batch using indices from start onward.
    // Score each complete batch and keep one of the best results, breaking ties randomly.
    // [&] lets the lambda use the local variables above by reference.
    // std::function gives the lambda a name it can call recursively.
    std::function<void(std::size_t, int)> search = [&](std::size_t start, int load) {
        if (current.size() == size) {
            const int spread = shortlist[current.back()].table_number
                             - shortlist[current.front()].table_number;
            const Score score{load, overlap_score(selected, previous), spread};

            if (ties == 0 || score < best_score) {
                best_score = score;
                ties = 1;
            } else if (score == best_score) {
                // On the kth tie, keep the new batch with probability 1/k.
                // This samples uniformly without storing every tied combination.
                ++ties;
                if (std::uniform_int_distribution<std::size_t>(1, ties)(rng) != 1) return;
            } else {
                return;
            }

            best.clear();
            for (auto i : current) best.push_back(shortlist[i].team_number);
            return;
        }

        // Leave enough candidates to fill all remaining positions. Starting
        // at i + 1 visits each combination once and prevents duplicate teams.
        const auto needed = size - current.size();
        for (std::size_t i = start; i + needed <= shortlist.size(); ++i) {
            current.push_back(i);
            selected.set(i);
            search(i + 1, load + review_load(shortlist[i]));

            // Backtracking undoes this choice before trying the next team.
            // 'load' is passed by value, so it needs no explicit undo.
            selected.reset(i);
            current.pop_back();
        }
    };

    search(0, 0);
    return best;
}
}  // namespace judging
