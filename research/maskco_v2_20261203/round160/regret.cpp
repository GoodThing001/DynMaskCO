// Appended to the frozen repair source. Cache the two best priced slots per unchanged route.
struct ExactSlot {
    double gain = -std::numeric_limits<double>::infinity();
    int route = -1, pos = -1;
};
struct ExactTwo {
    ExactSlot first, second;
    void push(ExactSlot s) {
        if (!std::isfinite(s.gain)) return;
        auto better = [](const ExactSlot& a, const ExactSlot& b) {
            if (a.gain != b.gain) return a.gain > b.gain;
            return std::pair<int,int>(a.route,a.pos) < std::pair<int,int>(b.route,b.pos);
        };
        if (better(s,first)) { second=first; first=s; }
        else if (better(s,second)) second=s;
    }
};
EXPORTED int repair_exact_cached(const double* nodes,const double* dist,const double* p,
                                  const int* buffer,const int* removed,int n,bool regret,
                                  double seconds,int* answer,long long* prices) {
    const auto stop=Clock::now()+std::chrono::duration<double>(seconds);
    Economy e{nodes,dist,p};
    Solution routes=unpack(buffer);
    if (routes.size()==1 && routes.front().empty()) routes.clear();
    std::vector<double> values,mass;
    std::vector<bool> pending(n,true);
    std::vector<ExactSlot> singleton(n);
    std::vector<std::vector<ExactTwo>> per(n);
    auto score_slots=[&](int i,int r) {
        ExactTwo pair;
        const int customer=removed[i];
        if (mass[r]+e.node(customer,3)>p[6]+eps) return pair;
        Route work=routes[r];
        for (int j=0;j<=int(routes[r].size());++j) {
            work.insert(work.begin()+j,customer);
            pair.push({e.value(work)-values[r],r,j});
            work.erase(work.begin()+j);
        }
        return pair;
    };
    for (const auto& r:routes) {
        values.push_back(e.value(r));
        mass.push_back(0.);
        for (int u:r) mass.back()+=e.node(u,3);
    }
    if (regret) {
        for (int i=0;i<n;++i) {
            singleton[i]={e.value(Route{removed[i]}),-1,0};
            for (int r=0;r<int(routes.size());++r) per[i].push_back(score_slots(i,r));
            if (Clock::now()>=stop) return 0;
        }
    }
    for (int step=0;step<n;++step) {
        int winner=-1;
        double priority=-std::numeric_limits<double>::infinity();
        ExactSlot chosen;
        for (int i=0;i<n;++i) {
            if (!pending[i]) continue;
            ExactTwo pair;
            for (int r=0;r<int(routes.size());++r) {
                const auto s=regret?per[i][r]:score_slots(i,r);
                pair.push(s.first); pair.push(s.second);
            }
            pair.push({regret?singleton[i].gain:e.value(Route{removed[i]}),int(routes.size()),0});
            if (pair.first.route<0) return -1;
            const double val=regret && std::isfinite(pair.second.gain)?pair.first.gain-pair.second.gain:pair.first.gain;
            if (winner<0 || val>priority) { winner=i; priority=val; chosen=pair.first; }
            if (!regret) break;
            if (Clock::now()>=stop) return 0;
        }
        pending[winner]=false;
        const int r=chosen.route, u=removed[winner];
        const bool added=r==int(routes.size());
        if (added) {
            routes.push_back({u}); values.push_back(chosen.gain); mass.push_back(e.node(u,3));
        } else {
            routes[r].insert(routes[r].begin()+chosen.pos,u);
            values[r]=e.value(routes[r]); mass[r]+=e.node(u,3);
        }
        if (regret) for (int i=0;i<n;++i) {
            if (!pending[i]) continue;
            const auto option=score_slots(i,r);
            if (added) per[i].push_back(option);
            else per[i][r]=option;
        }
        if (Clock::now()>=stop) return 0;
    }
    pack(routes,answer);
    *prices=e.calls;
    return 1;
}
