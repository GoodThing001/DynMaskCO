// Reuse the existing exact granular move and admit one complete fleet per batch.
EXPORTED void granular_descent(const double* nodes, const double* dist, const double* params,
                               const int* peers, int width, const int* order, const int* parent,
                               unsigned seed, int max_moves, double seconds, int* answer,
                               long long* telemetry) {
    using Buffer = std::array<int, 2 * customers + 1>;
    const auto deadline = Clock::now() + std::chrono::duration<double>(seconds);
    std::array<int, customers> visit;
    std::copy_n(order, customers, visit.begin());
    std::mt19937 rng(seed);
    Buffer states[2]{};
    const int* current = parent;
    long long queries = 0, moves = 0;
    for (; moves < max_moves; ++moves) {
        const double remaining = std::chrono::duration<double>(deadline - Clock::now()).count();
        if (remaining <= 0.) break;
        Buffer& candidate = states[moves % 2];
        long long counters[2]{};
        granular_step(nodes, dist, params, peers, width, visit.data(), current, remaining,
                      candidate.data(), counters);
        queries += counters[1];
        if (!counters[0]) break;
        current = candidate.data();
        std::shuffle(visit.begin(), visit.end(), rng);
    }
    if (moves) {
        const int* stop = std::find(current, current + 2 * customers + 1, -1);
        std::copy(current, stop + 1, answer);
    }
    telemetry[0] = moves;
    telemetry[1] = queries;
}
