#include "selector.hpp"

namespace judging {
std::vector<int> select_batch(const std::vector<Candidate>& candidates, std::size_t size) {
    if (candidates.size() < size) return {};

    // Preserve the existing table-order policy until the optimizer is ready.
    std::vector<int> selected;
    selected.reserve(size);
    for (std::size_t i = 0; i < size; ++i) {
        selected.push_back(candidates[i].team_number);
    }
    return selected;
}
}
