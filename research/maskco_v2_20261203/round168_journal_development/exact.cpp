#include <algorithm>
#include <chrono>
#include <cmath>
#include <limits>
#include <vector>

#ifdef _WIN32
#define API extern "C" __declspec(dllexport)
#else
#define API extern "C"
#endif

using Clock = std::chrono::steady_clock;
constexpr double inf = std::numeric_limits<double>::infinity();
constexpr double eps = 1e-7;

struct Enumeration {
    int n, stride;
    const double *node, *km, *travel, *parameters;
    Clock::time_point stop;
    bool complete = true;
    long long visited = 0;
    std::vector<double> best, shortest;
    std::vector<int> orders, route;

    double a(int i) const { return node[5*i+2]; }
    double b(int i) const { return node[5*i+3]; }
    double s(int i) const { return node[5*i+4]; }
    double leg(int i, int j) const { return travel[i*stride+j]; }

    void visit(int mask, int last, double earliest, double latest, double prefix,
               double mass, double volume, double distance) {
        if ((++visited & 1023) == 0 && Clock::now() >= stop) {
            complete = false;
            return;
        }
        if (mask) {
            double back = s(last)+leg(last,0);
            double departure = std::min(latest,b(0)-prefix-back);
            if (departure >= a(0)-eps && earliest+back <= b(0)+eps) {
                double t=departure, losses=0.;
                int prev=0;
                for (int i:route) {
                    t=std::max(a(i),t+s(prev)+leg(prev,i));
                    const double age=t+s(i)-departure;
                    if (1.-parameters[4]*age<parameters[5]-eps) {
                        losses=inf;
                        break;
                    }
                    losses+=node[5*i]*parameters[3]*parameters[4]*age;
                    prev=i;
                }
                losses+=parameters[2]*(t+back-departure)+parameters[1]*(distance+km[last*stride]);
                if (losses<best[mask]) {
                    best[mask]=losses;
                    std::copy(route.begin(),route.end(),orders.begin()+mask*n);
                }
            }
        }
        for (int i=1;i<=n && complete;++i) {
            int bit=1<<(i-1);
            if (mask&bit) continue;
            const double load=mass+node[5*i], space=volume+node[5*i+1];
            const double arc=s(last)+leg(last,i), e=std::max(a(i),earliest+arc);
            const double length=prefix+arc, l=std::min(latest,b(i)-length);
            if (load>parameters[0]+eps || space>parameters[6]+eps || e>b(i)+eps
                || l<a(0)-eps || e+s(i)+shortest[i*stride]>b(0)+eps
                || 1.-parameters[4]*(length+s(i))<parameters[5]-eps) continue;
            route.push_back(i);
            visit(mask|bit,i,e,l,length,load,space,distance+km[last*stride+i]);
            route.pop_back();
        }
    }
};

API int certify(int n,int fleet,const double* node,const double* km,const double* travel,
                const double* parameters,double seconds,int* output,double* loss,long long* visits) {
    const auto stop=Clock::now()+std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(seconds));
    int size=1<<n, stride=n+1;
    Enumeration state{n,stride,node,km,travel,parameters,stop,true,0,
                      std::vector<double>(size,inf),std::vector<double>(travel,travel+stride*stride),
                      std::vector<int>(size*n),{}};
    for (int i=0;i<stride;++i)
        for (int j=0;j<stride;++j)
            for (int k=0;k<stride;++k)
                state.shortest[j*stride+k]=std::min(state.shortest[j*stride+k],
                    state.shortest[j*stride+i]+state.shortest[i*stride+k]);
    state.visit(0,0,state.a(0),state.b(0),0.,0.,0.,0.);
    *visits=state.visited;
    if (!state.complete) return 0;
    // When every customer may use its own vehicle, the same layer covers all subproblems.
    const bool unlimited=fleet>=n;
    int layers=unlimited ? 1 : fleet;
    std::vector<double> cost((layers+1)*size,inf);
    std::vector<int> chosen((layers+1)*size);
    cost[0]=0;
    long long examined=0;
    for (int k=1;k<=layers;++k) {
        const int prior=unlimited?k:k-1;
        cost[k*size]=0;
        for (int mask=1;mask<size;++mask) {
            if ((++examined & 1023)==0 && Clock::now()>=stop) return 0;
            int first=mask&-mask, other=mask^first;
            for (int subset=other;;subset=(subset-1)&other) {
                int use=subset|first;
                const double value=state.best[use]+cost[prior*size+(mask^use)];
                if ((++examined & 4095)==0 && Clock::now()>=stop) return 0;
                if (value<cost[k*size+mask]) {
                    cost[k*size+mask]=value;
                    chosen[k*size+mask]=use;
                }
                if (!subset) break;
            }
        }
    }
    int mask=size-1,k=layers,slot=0;
    *loss=cost[k*size+mask];
    if (!std::isfinite(*loss)) return -1;
    while (mask) {
        int use=chosen[k*size+mask], length=0;
        for (int bits=use;bits;bits &= bits-1) ++length;
        for (int i=0;i<length;++i) output[slot++]=state.orders[use*n+i];
        output[slot++]=0;
        mask^=use;
        if (!unlimited) --k;
    }
    output[slot]=-1;
    return 1;
}
