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

// Input is eligible teams in table order. Return team numbers in visit order.
std::vector<int> select_batch(const std::vector<Candidate>& candidates, std::size_t size);
}
