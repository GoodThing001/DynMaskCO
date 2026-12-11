// Used with the existing strict scorer and fleet encoding.
EXPORTED void granular_reuse(const double* nodes, const double* dist, const double* params,
                             const int* peers, int width, const int* order, const int* parent,
                             double seconds, int* answer, long long* telemetry) {
    Economy economy{nodes, dist, params};
    const auto deadline = Clock::now() + std::chrono::duration<double>(seconds);
    Solution routes = unpack(parent);
    std::array<int, customers + 1> owner{}, index{};
    std::vector<double> scores;
    for (int r = 0; r < int(routes.size()); ++r) {
        scores.push_back(economy.value(routes[r]));
        for (int k = 0; k < int(routes[r].size()); ++k) {
            owner[routes[r][k]] = r;
            index[routes[r][k]] = k;
        }
    }

    long long queries = 0;
    Route p, q, removed, best_p, best_q;
    for (int t = 0; t < customers && Clock::now() < deadline; ++t) {
        const int x = order[t], a = owner[x], i = index[x];
        const Route& source = routes[a];
        double best = eps, removed_value = 0.;
        int destination = a;
        bool priced_removal = false;
        for (int s = 0; s < width && Clock::now() < deadline; ++s) {
            const int y = peers[width * x + s], b = owner[y], j = index[y];
            const Route& target = routes[b];
            auto test = [&](const Route& candidate, double value) {
                ++queries;
                if (!std::isfinite(value)) return;
                const double gain = value + (a == b ? 0. : economy.value(q))
                                     - scores[a] - (a == b ? 0. : scores[b]);
                if (gain > best && Clock::now() < deadline) {
                    best = gain;
                    best_p = candidate;
                    if (a != b) best_q = q;
                    destination = b;
                }
            };
            if (a == b) {
                if (i == j) continue;
                p = source;
                std::reverse(p.begin() + std::min(i,j), p.begin() + std::max(i,j) + 1);
                test(p, economy.value(p));
                p = source;
                p.erase(p.begin() + i);
                p.insert(p.begin() + j, x);
                test(p, economy.value(p));
                continue;
            }
            if (!priced_removal) {
                removed = source;
                removed.erase(removed.begin() + i);
                removed_value = economy.value(removed);
                priced_removal = true;
            }
            q = target;
            q.insert(q.begin() + j, x);
            test(removed, removed_value);
            std::swap(q[j], q[j+1]);
            test(removed, removed_value);

            p = source;
            q = target;
            std::swap(p[i], q[j]);
            test(p, economy.value(p));

            p.assign(source.begin(), source.begin() + i + 1);
            q.assign(target.begin(), target.begin() + j + 1);
            p.insert(p.end(), target.begin() + j + 1, target.end());
            q.insert(q.end(), source.begin() + i + 1, source.end());
            test(p, economy.value(p));

            p.assign(source.begin(), source.begin() + i);
            q.assign(target.begin(), target.begin() + j);
            p.insert(p.end(), target.begin() + j, target.end());
            q.insert(q.end(), source.begin() + i, source.end());
            test(p, economy.value(p));
        }
        if (best > eps) {
            routes[a] = std::move(best_p);
            if (a != destination) routes[destination] = std::move(best_q);
            routes.erase(std::remove_if(routes.begin(), routes.end(), [](const Route& r) { return r.empty(); }), routes.end());
            pack(routes, answer);
            telemetry[0] = 1;
            telemetry[1] = queries;
            return;
        }
    }
    telemetry[0] = 0;
    telemetry[1] = queries;
}
