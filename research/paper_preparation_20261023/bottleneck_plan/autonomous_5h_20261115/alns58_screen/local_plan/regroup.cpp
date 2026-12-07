#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <limits>
#include <unordered_map>
#include <vector>

using Clock = std::chrono::steady_clock;
constexpr int N = 13;
constexpr double inf = std::numeric_limits<double>::infinity();
constexpr double eps = 1e-7;

struct Label {
    double t = 0, latest = 0, release = -inf, mass = 0, dist = 0, age = 0;
    std::array<double,N> e{}, w{};
    std::array<int,N> order{};
    int size = 0;
};

struct Column {
    double u = -inf;
    std::array<int,N> route{};
    int size = 0;
};

struct Cover {
    double u = -inf;
    std::array<int,4> masks{};
};

class Solver {
    const double *dist, *nodes, *p;
    const int *clients;
    const int n, full, max_vehicles, max_size, attempt_cap;
    const bool use_dominance;
    const Clock::time_point deadline, generation_end;
    std::array<int,N> after{};
    std::vector<Column> columns;
    std::unordered_map<int,std::vector<Label>> labels;
    std::array<std::vector<int>,N> choices;
    std::array<std::vector<Cover>,5> memo;
    std::array<std::vector<unsigned char>,5> known;
    int attempts = 0, pruned = 0, dominated = 0;
    bool stopped = false;

    double d(int a, int b) const { return dist[a*101+b]; }
    bool timeout() {
        if (Clock::now() >= deadline) stopped = true;
        return stopped;
    }
    static double weighted_age(const Label& label, double depart) {
        double sum = label.age;
        for (int i=0; i<label.size; ++i)
            sum += label.w[i] * std::max(0.,label.e[i]-depart);
        return sum;
    }
    bool dominates(const Label& a,const Label& b) const {
        constexpr double margin=1e-6;
        if (a.t>b.t-margin || a.latest<b.latest+margin ||
            a.t+a.release>b.t+b.release-margin)
            return false;
        const double lo=nodes[1], hi=b.latest;
        auto lower = [&](double depart) {return weighted_age(a,depart) < weighted_age(b,depart)-margin;};
        if (!lower(lo) || !lower(hi)) return false;
        for (const Label* s : {&a,&b}) {
            for (int i=0;i<s->size;++i)
                if (s->e[i]>lo && s->e[i]<hi && !lower(s->e[i])) return false;
        }
        return true;
    }
    void save_column(int mask,int last,const Label& child) {
        const double ret=d(last,0);
        const double total=child.t+ret/p[0];
        const double depart=std::min(child.latest,nodes[2]-total);
        const double returned=std::max(depart,child.release)+total;
        const double end_age=child.t+std::max(0.,child.release-depart);
        if (depart<nodes[1]-eps || returned>nodes[2]+eps ||
            1-p[1]*end_age<p[2]-eps) return;
        const double u=p[3]*(child.mass-p[1]*weighted_age(child,depart))
                       -p[4]*(child.dist+ret)-p[5]*(returned-depart);
        if (u>columns[mask].u) columns[mask]={u,child.order,child.size};
    }
    void expand(int mask,int remaining,int last,const Label& label) {
        while (remaining && !stopped) {
            if (attempts>=attempt_cap || ((attempts&127)==0 && Clock::now()>=generation_end)) {
                stopped=true;
                return;
            }
            const int bit=remaining&-remaining;
            remaining^=bit;
            const int i=__builtin_ctz(static_cast<unsigned>(bit)), c=clients[i];
            const double* node=nodes+4*c;
            ++attempts;
            Label child=label;
            const double arc=d(last,c);
            const double t_before=label.t+arc/p[0];
            child.latest=std::min(label.latest,node[2]-t_before);
            child.release=std::max(label.release,node[1]-t_before);
            child.t=t_before+node[3];
            child.mass+=node[0];
            child.dist+=arc;
            if (child.mass>p[6]+eps || child.latest<nodes[1]-eps ||
                child.release>node[2]-t_before+1e-6 ||
                1-p[1]*(child.t+std::max(0.,child.release-child.latest))<p[2]-1e-6) {
                ++pruned;
                continue;
            }
            child.age+=node[0]*child.t;
            child.e[label.size]=child.release;
            child.w[label.size]=node[0];
            child.order[label.size]=c;
            ++child.size;
            const int next=mask|bit;
            if (use_dominance && child.size>2 && child.size<max_size) {
                auto& frontier=labels[n*next+i];
                if (std::any_of(frontier.begin(),frontier.end(),[&](const Label& old){
                    return dominates(old,child);})) {
                    ++dominated;
                    continue;
                }
                if (frontier.size()<12) frontier.push_back(child);
            }
            save_column(next,c,child);
            const int allowed=full^next;
            int following=allowed;
            for (int j=next;j;j&=j-1)
                following&=after[__builtin_ctz(static_cast<unsigned>(j))];
            if (child.size<max_size && following) expand(next,following,c,child);
        }
    }
    Cover partition(int rem,int k) {
        if (timeout()) return {};
        if (!rem || !k) return !rem && !k ? Cover{0.,{}} : Cover{};
        if (__builtin_popcount(static_cast<unsigned>(rem))<k) return {};
        if (k==1) return {columns[rem].u,{rem}};
        if (known[k][rem]) return memo[k][rem];
        Cover best;
        const int anchor=__builtin_ctz(static_cast<unsigned>(rem));
        for (const int mask:choices[anchor]) {
            if ((mask&rem)!=mask) continue;
            const Cover rest=partition(rem^mask,k-1);
            const double u=columns[mask].u+rest.u;
            if (u>best.u) {
                best.u=u;
                best.masks=rest.masks;
                best.masks[k-1]=mask;
            }
            if (stopped) break;
        }
        if (!stopped) {
            known[k][rem]=1;
            memo[k][rem]=best;
        }
        return best;
    }
public:
    Solver(const double* dd,const double* nn,const double* params,const int* seq,
           const int* lengths,const double* source_scores,int groups,int size,int maxv,int cap,bool dominance,double seconds)
        : dist(dd),nodes(nn),p(params),clients(seq),n(size),full((1<<size)-1),max_vehicles(maxv),
          max_size(std::min(size,10)),attempt_cap(cap),use_dominance(dominance),
          deadline(Clock::now()+std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(seconds))),
          generation_end(deadline-std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(.25*seconds))),
          columns(1<<size) {
        int pos=0;
        for (int i=0;i<groups;++i) {
            int chain=0;
            Column original;
            original.u=source_scores[i];
            original.size=lengths[i];
            for (int j=0;j<lengths[i];++j) {
                chain|=1<<pos;
                original.route[j]=clients[pos];
                after[pos++]=full^chain;
            }
            columns[chain]=original;
        }
    }
    double solve(int min_vehicles,int* out,int* counts) {
        Label init;
        init.latest=nodes[2];
        expand(0,full,0,init);
        const bool truncated_generation=stopped;
        if (Clock::now()<deadline) stopped=false;
        for (int mask=1; mask<=full && !stopped; ++mask)
            if (columns[mask].u>-inf)
                choices[__builtin_ctz(static_cast<unsigned>(mask))].push_back(mask);
        for (int k=2;k<=max_vehicles;++k) {
            memo[k].resize(full+1);
            known[k].resize(full+1);
        }
        Cover best;
        int best_n=0;
        for (int k=min_vehicles; k<=max_vehicles && !stopped; ++k) {
            const auto trial=partition(full,k);
            if (trial.u>best.u) {
                best=trial;
                best_n=k;
            }
        }
        out[0]=best_n;
        int pos=1;
        for (int k=0;k<best_n;++k) {
            const Column& c=columns[best.masks[k]];
            out[pos++]=c.size;
            for(int i=0;i<c.size;++i) out[pos++]=c.route[i];
        }
        counts[0]=attempts; counts[1]=pruned; counts[2]=dominated;
        counts[3]=stopped || truncated_generation;
        return best.u;
    }
};

extern "C" double regroup(const double* dist,const double* nodes,const double* params,const int* clients,
    const int* lengths,const double* source_scores,int groups,int n,int minimum,int maximum,int cap,int dominance,double seconds,
    int* routes,int* counts) {
    return Solver(dist,nodes,params,clients,lengths,source_scores,groups,n,maximum,cap,dominance,seconds)
           .solve(minimum,routes,counts);
}
