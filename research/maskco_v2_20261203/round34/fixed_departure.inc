struct FixedDeparture {
    double departure = 0;
    std::vector<double> completion, wait{0.}, mass{0.}, mass_wait{0.};

    void prepare(const Economy& e, const Route& route) {
        departure = e.node(0, 5);
        double prefix = 0.;
        int previous = 0;
        for (int customer : route) {
            prefix += e.arc(previous, customer) / e.p[0];
            departure = std::min(departure, e.node(customer, 5) - prefix);
            prefix += e.node(customer, 6);
            previous = customer;
        }
        departure = std::min(departure, e.node(0, 5) - prefix - e.arc(previous, 0) / e.p[0]);
        double at = departure;
        previous = 0;
        for (int customer : route) {
            const double arrival = at + e.arc(previous, customer) / e.p[0];
            const double start = std::max(arrival, e.node(customer, 4));
            at = start + e.node(customer, 6);
            const double load = e.node(customer, 3);
            completion.push_back(at);
            wait.push_back(wait.back() + (start - arrival));
            mass.push_back(mass.back() + load);
            mass_wait.push_back(mass_wait.back() + load * wait.back());
            previous = customer;
        }
    }

    double gain(const Economy& e, int customer, int pos, int a, int b, double detour) const {
        const double previous = pos ? completion[pos - 1] : departure;
        const double start = std::max(e.node(customer, 4), previous + e.arc(a, customer) / e.p[0]);
        const double completed = start + e.node(customer, 6);
        const double threshold = wait[pos] + (completed + e.arc(customer, b) / e.p[0]
                                               - (previous + e.arc(a, b) / e.p[0]));
        const auto end = std::lower_bound(wait.begin() + pos + 1, wait.end(), threshold) - wait.begin() - 1;
        const double mass_delay = threshold * (mass[end] - mass[pos]) - (mass_wait[end] - mass_wait[pos]);
        const double own = e.p[3] * e.p[1] * e.node(customer, 3) * (completed - departure);
        const double others = e.p[3] * e.p[1] * std::max(0., mass_delay);
        return e.p[3] * e.node(customer, 3) - e.p[4] * detour
               - e.p[5] * std::max(0., threshold - wait.back()) - own - others;
    }
};
