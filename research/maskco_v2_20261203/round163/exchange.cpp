// Exchange two customers and choose independently priced positions in the receiving routes.
EXPORTED void swap_reinsert(const double* nodes, const double* dist, const double* params,
                            const int* peers, int width, const int* order, const int* parent,
                            double seconds, int* answer, long long* telemetry) {
    Economy economy{nodes, dist, params};
    const auto deadline = Clock::now() + std::chrono::duration<double>(seconds);
    Solution routes = unpack(parent);
    std::array<int, customers + 1> owner{}, offset{};
    std::vector<double> scores;
    for (int r = 0; r < int(routes.size()); ++r) {
        scores.push_back(economy.value(routes[r]));
        for (int j = 0; j < int(routes[r].size()); ++j) {
            owner[routes[r][j]] = r;
            offset[routes[r][j]] = j;
        }
    }
    auto insert = [&](Route route, int customer, Route& best) {
        double value = bad;
        for (int slot = 0; slot <= int(route.size()) && Clock::now() < deadline; ++slot) {
            route.insert(route.begin() + slot, customer);
            const double u = economy.value(route);
            if (u > value) {
                value = u;
                best = route;
            }
            route.erase(route.begin() + slot);
        }
        return value;
    };
    for (int t = 0; t < customers && Clock::now() < deadline; ++t) {
        const int x = order[t], a = owner[x];
        Route left = routes[a];
        left.erase(left.begin() + offset[x]);
        Route chosen_a, chosen_b;
        int chosen_dest = -1;
        double gain = eps;
        for (int p = 0; p < width && Clock::now() < deadline; ++p) {
            const int y = peers[x * width + p], b = owner[y];
            if (a == b) continue;
            Route right = routes[b], next_a, next_b;
            right.erase(right.begin() + offset[y]);
            const double value_a = insert(left, y, next_a);
            if (!std::isfinite(value_a)) continue;
            const double value_b = insert(std::move(right), x, next_b);
            const double delta = value_a + value_b - scores[a] - scores[b];
            if (delta > gain) {
                gain = delta;
                chosen_a = std::move(next_a);
                chosen_b = std::move(next_b);
                chosen_dest = b;
            }
        }
        if (chosen_dest >= 0) {
            routes[a] = std::move(chosen_a);
            routes[chosen_dest] = std::move(chosen_b);
            pack(routes, answer);
            telemetry[0] = 1;
            telemetry[1] = economy.calls;
            return;
        }
    }
    telemetry[0] = 0;
    telemetry[1] = economy.calls;
}
