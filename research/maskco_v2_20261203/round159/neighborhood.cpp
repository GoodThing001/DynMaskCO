// Appended to the frozen size-adjusted repair source to reuse its exact route scorer.
EXPORTED void granular_step(const double* nodes, const double* dist, const double* params,
                            const int* peers, int width, const int* order, const int* parent,
                            double seconds, int* answer, long long* telemetry) {
    Economy e{nodes,dist,params};
    const auto deadline = Clock::now() + std::chrono::duration<double>(seconds);
    Solution routes = unpack(parent);
    std::array<int, customers + 1> owner{}, index{};
    std::vector<double> scores;
    for (int r = 0; r < int(routes.size()); ++r) {
        scores.push_back(e.value(routes[r]));
        for (int k = 0; k < int(routes[r].size()); ++k) {
            owner[routes[r][k]] = r;
            index[routes[r][k]] = k;
        }
    }
    long long queries = 0;
    for (int t = 0; t < customers && Clock::now() < deadline; ++t) {
        const int x = order[t], a = owner[x], i = index[x];
        const Route& A = routes[a];
        double best = eps;
        Route ra, rb;
        int dest = a;
        for (int s = 0; s < width && Clock::now() < deadline; ++s) {
            const int y = peers[width*x+s], b = owner[y], j = index[y];
            const Route& B = routes[b];
            auto test = [&](Route P, Route Q) {
                ++queries;
                const double gain = e.value(P) + (a == b ? 0. : e.value(Q))
                                    - scores[a] - (a == b ? 0. : scores[b]);
                if (gain > best && Clock::now() < deadline) {
                    best = gain;
                    ra = std::move(P);
                    rb = std::move(Q);
                    dest = b;
                }
            };
            if (a == b) {
                const auto lo = std::min(i,j), hi = std::max(i,j);
                Route P = A;
                if (lo == hi) continue;
                std::reverse(P.begin()+lo,P.begin()+hi+1);
                test(P,{});
                P = A;
                P.erase(P.begin()+i);
                P.insert(P.begin()+j,x);
                test(P,{});
                continue;
            }
            Route P = A, Q = B;
            P.erase(P.begin()+i);
            Q.insert(Q.begin()+j,x);
            test(P,Q);
            Q = B;
            Q.insert(Q.begin()+j+1,x);
            test(P,Q);

            P = A; Q = B;
            std::swap(P[i],Q[j]);
            test(P,Q);

            P.assign(A.begin(),A.begin()+i+1);
            Q.assign(B.begin(),B.begin()+j+1);
            P.insert(P.end(),B.begin()+j+1,B.end());
            Q.insert(Q.end(),A.begin()+i+1,A.end());
            test(P,Q);

            P.assign(A.begin(),A.begin()+i);
            Q.assign(B.begin(),B.begin()+j);
            P.insert(P.end(),B.begin()+j,B.end());
            Q.insert(Q.end(),A.begin()+i,A.end());
            test(P,Q);
        }
        if (best > eps) {
            routes[a] = std::move(ra);
            if (a != dest) routes[dest] = std::move(rb);
            routes.erase(std::remove_if(routes.begin(),routes.end(),
                                        [](const Route& r){return r.empty();}),routes.end());
            pack(routes,answer);
            telemetry[0] = 1;
            telemetry[1] = queries;
            return;
        }
    }
    telemetry[0] = 0;
    telemetry[1] = queries;
}
