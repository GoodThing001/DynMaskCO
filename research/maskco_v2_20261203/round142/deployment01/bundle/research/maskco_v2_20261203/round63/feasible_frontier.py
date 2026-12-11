"""Use segment feasibility to avoid pricing impossible directed tail combinations."""

import argparse
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'round62'))
from segment_frontier import STRICT_EPS, np, pack
import segment_frontier
from jit_alns import _route_value
from numba import njit

OPEN, CLOSE, LENGTH, LOAD, SLACK = range(5)
TIME_EPS = 1e-7


@njit
def clock_profiles(nodes, travel, order, offsets):
    data = np.empty((2,len(order),5))
    for r in range(len(offsets)-1):
        a,b = offsets[r],offsets[r+1]
        for cut in range(a+1,b):
            for side in range(2):
                start,end = (a,cut) if side==0 else (cut,b)
                elapsed = load = 0.
                opening,closing,slack = -np.inf,np.inf,np.inf
                for p in range(start,end):
                    node = order[p]
                    if p>start:
                        elapsed += travel[order[p-1],node]
                    opening = max(opening,nodes[node,4]-elapsed)
                    local_close = nodes[node,5]-elapsed
                    closing = min(closing,local_close)
                    slack = min(slack,local_close-opening)
                    elapsed += nodes[node,6]
                    load += nodes[node,3]
                data[side,cut,OPEN] = opening
                data[side,cut,CLOSE] = closing
                data[side,cut,LENGTH] = elapsed
                data[side,cut,LOAD] = load
                data[side,cut,SLACK] = slack
    return data


@njit(inline='always')
def possible(part, k, l, head_start, connection, return_time,
             depot_open, depot_close, rate, minimum, capacity):
    if (part[0,k,LOAD]+part[1,l,LOAD]>capacity or part[0,k,SLACK]<-TIME_EPS
            or part[1,l,SLACK]<-TIME_EPS):
        return False
    head_span,tail_span = part[0,k,LENGTH],part[1,l,LENGTH]
    shift = head_start+head_span+connection
    to_finish = shift+tail_span
    departure = min(depot_close,part[0,k,CLOSE]-head_start,part[1,l,CLOSE]-shift,depot_close-to_finish-return_time)
    if departure<depot_open-TIME_EPS:
        return False
    tail_anchor = max(departure,part[0,k,OPEN]-head_start)
    finish = to_finish+max(tail_anchor,part[1,l,OPEN]-shift)
    return (tail_anchor+shift<=part[1,l,CLOSE]+TIME_EPS
            and finish+return_time<=depot_close+TIME_EPS
            and 1.-rate*(finish-departure)>=minimum-STRICT_EPS-1e-9)


@njit
def screened_scores(nodes, distances, params, order, offsets, references):
    speed,rate,minimum = params[:3]
    travel = distances/speed
    part = clock_profiles(nodes,travel,order,offsets)
    cuts = offsets[1:]-offsets[:-1]-1
    total = (cuts.sum()**2-(cuts*cuts).sum())//2
    moves = np.empty((total,4),dtype=np.int32)
    scores = np.full(total,-np.inf)
    merged = np.empty(len(order),dtype=np.int32)
    capacity = params[6]+STRICT_EPS+max(1.,params[6])*1e-10
    depot_open,depot_close = nodes[0,4],nodes[0,5]
    p = 0
    for i in range(len(references)):
        a,b = offsets[i],offsets[i+1]
        head_left,return_left = travel[0,order[a]],travel[order[b-1],0]
        for j in range(i+1,len(references)):
            c,d = offsets[j],offsets[j+1]
            head_right,return_right = travel[0,order[c]],travel[order[d-1],0]
            for k in range(a+1,b):
                x,y = order[k-1],order[k]
                for l in range(c+1,d):
                    moves[p,0],moves[p,1],moves[p,2],moves[p,3] = i,j,k-a,l-c
                    if (possible(part,k,l,head_left,travel[x,order[l]],return_right,
                                 depot_open,depot_close,rate,minimum,capacity)
                        and possible(part,l,k,head_right,travel[order[l-1],y],return_left,
                                     depot_open,depot_close,rate,minimum,capacity)):
                        left,right = k-a,l-c
                        merged[:left] = order[a:k]
                        merged[left:left+d-l] = order[l:d]
                        source = _route_value(nodes,distances,params,merged,left+d-l)
                        merged[:right] = order[c:l]
                        merged[right:right+b-k] = order[k:b]
                        destination = _route_value(nodes,distances,params,merged,right+b-k)
                        scores[p] = source+destination-references[i]-references[j]
                    p += 1
    return moves,scores


def screened(task, routes):
    return screened_scores(*pack(task,routes))


def proposals(task, routes, method):
    if method!='tail_economic':
        raise ValueError('The feasibility pre-screen supports economic priority')
    moves,scores = screened(task,routes)
    for index in np.argsort(-scores,kind='stable'):
        i,j,k,l = map(int,moves[index])
        changed = list(routes)
        changed[i] = routes[i][:k]+routes[j][l:]
        changed[j] = routes[j][:l]+routes[i][k:]
        yield tuple(node for route in changed for node in route)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--cpu',type=int,required=True)
    args = parser.parse_args()
    with patch.object(segment_frontier,'profiled',screened):
        segment_frontier.benchmark(args.output,args.cpu)
