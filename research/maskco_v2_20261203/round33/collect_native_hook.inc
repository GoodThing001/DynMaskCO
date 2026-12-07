struct CollectTrace {
    std::ostringstream output;
    const int* focal_indices;
    int step = 0;
    bool complete = false;
    Solution reconstructed;
};

thread_local CollectTrace* collect_trace = nullptr;

template <typename Sequence>
void collect_list(std::ostream& out, const Sequence& sequence) {
    out << '[';
    bool comma = false;
    for (const auto& item : sequence) {
        if (comma) out << ',';
        out << item;
        comma = true;
    }
    out << ']';
}

void collect_value(std::ostream& out, double value) {
    if (std::isfinite(value)) out << value;
    else out << "null";
}

void collect_step(Economy& economy, const Solution& routes, const std::vector<double>& values,
                  const Route& mask, const Route& pending, int winner, Move chosen,
                  const double* heat, bool regret) {
    if (!collect_trace) return;
    auto& trace = *collect_trace;
    int step = trace.step++;
    int last = int(mask.size()) - 1;
    int stage = step == 0 ? 0 : step == int(mask.size()) / 2 ? 1 : step == last ? 2 : -1;
    if (stage < 0) return;
    int customer = regret ? pending[trace.focal_indices[stage] % pending.size()] : winner;
    Economy exact{economy.nodes, economy.dist, economy.p};
    Solution replay = routes;
    auto suggestion = choose_slot(exact, heat, replay, values, customer, regret);

    auto& out = trace.output;
    out << (stage ? ',' : '[') << "{\"stage_index\":" << stage << ",\"step_index\":" << step
        << ",\"customer\":" << customer << ",\"actual_selected_customer\":" << winner
        << ",\"actual_route_index\":" << chosen.route << ",\"actual_position\":" << chosen.pos
        << ",\"actual_delta_U\":";
    collect_value(out, chosen.gain);
    out << ",\"native_focal_choice\":{\"route_index\":" << suggestion.best.route
        << ",\"position\":" << suggestion.best.pos << ",\"gain_U\":";
    collect_value(out, suggestion.best.gain);
    out << ",\"regret_U\":";
    collect_value(out, suggestion.regret);
    out << "},\"removed_order\":";
    collect_list(out, mask);
    out << ",\"pending\":";
    collect_list(out, pending);
    out << ",\"partial_routes\":[";
    for (size_t r = 0; r < routes.size(); ++r) {
        if (r) out << ',';
        collect_list(out, routes[r]);
    }
    out << "],\"native_route_values_U\":";
    collect_list(out, values);
    out << ",\"native_singleton_U\":";
    collect_value(out, exact.value(Route{customer}));
    out << ",\"native_slots\":[";
    bool comma = false;
    for (size_t r = 0; r < routes.size(); ++r) {
        const auto& route = routes[r];
        double mass = exact.node(customer, 3);
        for (int node : route) mass += exact.node(node, 3);
        if (mass > exact.p[6] + eps) continue;
        for (size_t pos = 0; pos <= route.size(); ++pos) {
            if (comma) out << ',';
            int a = pos ? route[pos-1] : 0;
            int b = pos < route.size() ? route[pos] : 0;
            Route after = route;
            after.insert(after.begin() + pos, customer);
            out << "{\"route_index\":" << r << ",\"position\":" << pos
                << ",\"predecessor\":" << a << ",\"successor\":" << b << ",\"gain_U\":";
            collect_value(out, exact.value(after) - values[r]);
            out << '}';
            comma = true;
        }
    }
    out << "]}";
    if (stage == 2) {
        out << ']';
        trace.complete = true;
    }
}
