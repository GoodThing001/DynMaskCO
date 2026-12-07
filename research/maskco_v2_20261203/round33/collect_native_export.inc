EXPORTED const char* collect_repair(const double* nodes, const double* distances, const double* params,
        const double* heat, const int* group, const int* initial, unsigned seed, int regret,
        const int* focal_indices, int* current, int* best, int* rebuilt, long long* stats) {
    CollectTrace trace;
    trace.focal_indices = focal_indices;
    trace.output << std::setprecision(17);
    collect_trace = &trace;
    std::copy(initial, initial + 201, current);
    std::copy(initial, initial + 201, best);
    repair_batch(nodes, distances, params, heat, group, 40, current, best,
                 seed, 20., 1.5, 0, regret, 32, stats);
    collect_trace = nullptr;
    pack(trace.reconstructed, rebuilt);
    thread_local std::string result;
    result = trace.complete ? trace.output.str() : "[]";
    return result.c_str();
}
