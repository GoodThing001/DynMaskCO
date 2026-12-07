#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <limits>
#include <numeric>
#include <random>
#include <vector>

namespace {
using Route = std::vector<int>;
using Solution = std::vector<Route>;
using Clock = std::chrono::steady_clock;
constexpr double eps = 1e-7;
constexpr double bad = -std::numeric_limits<double>::infinity();
constexpr int customers = 100;

struct Economy {
    const double *nodes, *dist, *p;
    long long calls = 0;
    int stride = 101;
    double node(int i, int k) const { return nodes[7 * i + k]; }
    double arc(int i, int j) const { return dist[stride * i + j]; }
    double value(const Route& route) {
        ++calls;
        if (route.empty()) return 0.;
        double mass = 0, distance = 0, prefix = 0, depart = node(0, 5);
        int prev = 0;
        for (int i : route) {
            mass += node(i, 3);
            double link = arc(prev, i);
            distance += link;
            prefix += link / p[0];
            depart = std::min(depart, node(i, 5) - prefix);
            prefix += node(i, 6);
            prev = i;
        }
        if (mass > p[6] + eps) return bad;
        distance += arc(prev, 0);
        depart = std::min(depart, node(0, 5) - prefix - arc(prev, 0) / p[0]);
        if (depart < node(0, 4) - eps) return bad;
        double at = depart, revenue = 0;
        prev = 0;
        for (int i : route) {
            at = std::max(at + arc(prev, i) / p[0], node(i, 4));
            if (at > node(i, 5) + eps) return bad;
            at += node(i, 6);
            double quality = 1 - p[1] * (at - depart);
            if (quality < p[2] - eps) return bad;
            revenue += p[3] * node(i, 3) * quality;
            prev = i;
        }
        at += arc(prev, 0) / p[0];
        if (at > node(0, 5) + eps) return bad;
        return revenue - p[4] * distance - p[5] * (at - depart);
    }
    double total(const Solution& routes) {
        double sum = 0;
        for (const Route& r : routes) sum += value(r);
        return sum;
    }
};

}

// Longest path on the acyclic graph of feasible consecutive route segments.
extern "C" __declspec(dllexport) double split_order_sized(const double* nodes, const double* dist, const double* p,
                            const int* order, int n, int stride, int prune, int* previous, long long* calls) {
    Economy economy{nodes, dist, p};
    economy.stride = stride;
    std::vector<double> best(n+1, bad);
    best[0] = 0.;
    for (int start=0;start<n;++start) {
        if (!std::isfinite(best[start])) continue;
        Route segment;
        segment.reserve(n-start);
        for (int stop=start;stop<n;++stop) {
            segment.push_back(order[stop]);
            double utility = economy.value(segment);
            if (prune && !std::isfinite(utility)) break;
            double value = best[start] + utility;
            if (value>best[stop+1]+eps) {
                best[stop+1]=value;
                previous[stop+1]=start;
            }
        }
    }
    *calls=economy.calls;
    return best[n];
}
