EXPORTED double rebuild_probe(const double* nodes, const double* dist, const double* p,
        const double* heat, const int* parent, const int* mask, int count, int regret,
        int physical, int* answer, int* trace, long long* stats) {
    Economy e{nodes,dist,p};
    e.physical = physical != 0;
    e.trace = trace;
    Solution rebuilt = reconstruct(e, unpack(parent), Route(mask, mask + count), heat, regret != 0);
    pack(rebuilt, answer);
    stats[0] = e.calls;
    stats[1] = e.slot_probes;
    stats[2] = e.feasible_probes;
    stats[3] = e.steps;
    return e.total(rebuilt);
}

EXPORTED double proxy_probe(const double* nodes, const double* dist, const double* p,
        const int* order, int size, int customer, int position) {
    Economy e{nodes,dist,p};
    Route route(order, order + size);
    const int a = position ? route[position - 1] : 0;
    const int b = position < size ? route[position] : 0;
    const double detour = e.arc(a,customer) + e.arc(customer,b) - e.arc(a,b);
    FixedDeparture proxy;
    proxy.prepare(e, route);
    return proxy.gain(e, customer, position, a, b, detour);
}
