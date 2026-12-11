    // Each Economy instance belongs to one immutable instance and one repair batch.
    struct RouteHash {
        std::size_t operator()(const Route& route) const noexcept {
            std::size_t hash = 0;
            for (int customer : route) {
                hash = hash * 131 + static_cast<std::size_t>(customer);
            }
            return hash;
        }
    };
    std::unordered_map<Route, double, RouteHash> scores;

    double value(const Route& route) {
        ++calls;
        if (route.size() < 4) return uncached_value(route);
        const auto found = scores.find(route);
        if (found != scores.end()) return found->second;
        const double result = uncached_value(route);
        if (scores.size() < 8192) scores.emplace(route, result);
        return result;
    }

    double uncached_value(const Route& route) {
