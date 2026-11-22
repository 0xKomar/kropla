#include <cmath>
#include <cstdint>
#include <functional>
#include <queue>
#include <utility>
#include <vector>

namespace {
struct Offset { int row, col; };
// Clockwise from north, identical to terrain.D8 including the order of slope ties.
constexpr Offset neighbors[] = {{-1, 0}, {-1, 1}, {0, 1}, {1, 1},
                                {1, 0}, {1, -1}, {0, -1}, {-1, -1}};
using Entry = std::pair<double, int>;
}

// The caller supplies a writable float64 copy of the elevation array.
extern "C" int terrain_flow_v1(double *height, std::int64_t *receiver, double *accumulation,
                                int rows, int cols, double cell, double epsilon) noexcept {
    try {
        const int count = rows * cols;
        // Flat indices break elevation ties in the Python heap's (row, col) order.
        std::priority_queue<Entry, std::vector<Entry>, std::greater<Entry>> queue;
        std::vector<bool> seen(count, false);
        std::vector<int> order;
        order.reserve(count);
        for (int i = 0; i < count; ++i) {
            if (std::isnan(height[i])) height[i] = -1e9;
            const int row = i / cols, col = i % cols;
            if (row == 0 || col == 0 || row == rows - 1 || col == cols - 1) {
                queue.emplace(height[i], i);
                seen[i] = true;
            }
        }
        while (!queue.empty()) {
            const auto [level, i] = queue.top();
            queue.pop();
            order.push_back(i);
            for (const auto &delta : neighbors) {
                const int row = i / cols + delta.row, col = i % cols + delta.col;
                if (row < 0 || col < 0 || row >= rows || col >= cols) continue;
                const int j = row * cols + col;
                if (seen[j]) continue;
                seen[j] = true;
                if (height[j] <= level) height[j] = level + epsilon;
                queue.emplace(height[j], j);
            }
        }
        const double diagonal = std::sqrt(2.0) * cell;
        for (int i = 0; i < count; ++i) {
            double best = 0.0;
            receiver[i] = -1;
            accumulation[i] = 1.0;
            for (const auto &delta : neighbors) {
                const int row = i / cols + delta.row, col = i % cols + delta.col;
                const bool inside = row >= 0 && col >= 0 && row < rows && col < cols;
                const int j = inside ? row * cols + col : -1;
                const double downstream = inside ? height[j] : -1e12;
                const double distance = delta.row && delta.col ? diagonal : cell;
                const double slope = (height[i] - downstream) / distance;
                if (slope > best) {
                    best = slope;
                    receiver[i] = j;
                }
            }
        }
        // Flood pops in ascending elevation. Every receiver is strictly lower.
        for (auto it = order.rbegin(); it != order.rend(); ++it) {
            const int i = *it;
            if (receiver[i] >= 0) accumulation[receiver[i]] += accumulation[i];
        }
        return 0;
    } catch (...) {
        // Do not propagate a C++ allocation exception across the C ABI.
        return -1;
    }
}
