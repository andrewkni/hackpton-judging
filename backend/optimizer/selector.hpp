#pragma once

#include <cstddef>
#include <vector>

namespace judging {
struct Candidate {
    int team_number;
    int table_number;
    int submitted;
    int pending;
};

// Each previous batch contains stable team numbers, even if a team moved tables.
using History = std::vector<std::vector<int>>;

// Return team numbers in visit order, or an empty vector for a short batch.
std::vector<int> select_batch(const std::vector<Candidate>& candidates, std::size_t size,
                              const History& history = {});
}
