"""Continuous-time MILP for the locked fixed-skeleton local domain."""
from dataclasses import dataclass
import math
import numpy as np
from scipy.optimize import Bounds, LinearConstraint
from scipy.sparse import csc_array

EPS = 1e-7


class Algebra:
    def __init__(self):
        self.names, self.lower, self.upper, self.cost, self.integer = [], [], [], [], []
        self.ri, self.ci, self.values, self.rowlo, self.rowhi, self.tags = [], [], [], [], [], []
        self.ms = []

    def variable(self, name, lower, upper, cost=0., integer=False):
        if not all(math.isfinite(v) for v in (lower, upper, cost)) or lower > upper:
            raise ValueError('invalid finite variable bounds: ' + str(name))
        index = len(self.names)
        self.names.append(name)
        self.lower.append(float(lower)); self.upper.append(float(upper))
        self.cost.append(float(cost)); self.integer.append(int(integer))
        return index

    def row(self, terms, lower=-math.inf, upper=math.inf, tag=''):
        number = len(self.rowlo)
        for index, value in terms.items():
            if value:
                self.ri.append(number); self.ci.append(index); self.values.append(float(value))
        self.rowlo.append(float(lower)); self.rowhi.append(float(upper)); self.tags.append(tag)

    def le_if(self, terms, upper, switch, tag=''):
        maximum = math.fsum(v * (self.upper[i] if v >= 0 else self.lower[i]) for i, v in terms.items())
        margin = 32 * np.finfo(float).eps * max(1., abs(maximum), abs(upper))
        big_m = max(0., maximum-upper) + margin
        linked = dict(terms); linked[switch] = linked.get(switch, 0.) + big_m
        self.row(linked, upper=upper+big_m, tag=tag)
        self.ms.append(dict(tag=tag, M=big_m, box_max=maximum, active_upper=upper))

    def eq_if(self, terms, value, switch, tag=''):
        self.le_if(terms, value, switch, tag + ':upper')
        self.le_if({i:-v for i,v in terms.items()}, -value, switch, tag + ':lower')

    def materialize(self):
        self.A = csc_array((np.asarray(self.values),
            (np.asarray(self.ri, dtype=np.int32), np.asarray(self.ci, dtype=np.int32))),
            shape=(len(self.rowlo), len(self.names)))
        self.bounds = Bounds(np.asarray(self.lower), np.asarray(self.upper))
        self.constraints = LinearConstraint(self.A, np.asarray(self.rowlo), np.asarray(self.rowhi))
        self.c = np.asarray(self.cost)
        self.integrality = np.asarray(self.integer, dtype=np.uint8)
        return self

    def violations(self, vector):
        vector = np.asarray(vector)
        residual = np.asarray(self.A @ vector)
        rv = np.maximum(np.asarray(self.rowlo)-residual, residual-np.asarray(self.rowhi))
        bv = np.maximum(np.asarray(self.lower)-vector, vector-np.asarray(self.upper))
        mask = np.asarray(self.integer, dtype=bool)
        iv = np.abs(vector[mask]-np.rint(vector[mask]))
        row_index = int(np.argmax(rv)) if len(rv) else None
        return dict(row=max(0., float(np.max(rv, initial=0.))),
            bounds=max(0., float(np.max(bv, initial=0.))),
            integer=float(np.max(iv, initial=0.)),
            worst_row=None if row_index is None else self.tags[row_index])


def skeletons(before, removed):
    removed = set(removed)
    return [(index, tuple(i for i in route if i not in removed))
            for index, route in enumerate(before) if any(i not in removed for i in route)]


def slot_members(chains, removed, total_customers):
    fixed = [tuple(chain)+tuple(sorted(removed)) for _,chain in chains]
    return fixed + [tuple(sorted(removed))] * min(len(removed), total_customers-len(chains))


def complete_arcs(members):
    # -1 is the returning depot; 0 is the departing depot.
    return [(0,i) for i in members] + [(i,-1) for i in members] + [
        (i,j) for i in members for j in members if i != j]


def structural_membership(before, removed, routes, total_customers):
    if not routes or len(routes)>total_customers or any(not r for r in routes):
        raise ValueError('invalid complete routes')
    if any(type(i) is not int for r in routes for i in r):
        raise ValueError('customer IDs must be integers')
    if sorted(i for route in routes for i in route) != list(range(1,total_customers+1)):
        raise ValueError('full original customer coverage required')
    rset = set(removed)
    expected = sorted(chain for _,chain in skeletons(before, removed))
    projected = [tuple(i for i in route if i not in rset) for route in routes]
    if sorted(p for p in projected if p) != expected:
        raise ValueError('retained route assignment/order changed')
    return True


@dataclass
class LocalModel:
    algebra: Algebra
    chains: list
    members: list
    z: dict
    y: dict
    ranks: dict
    arcs: dict
    starts: dict
    ages: dict
    departure: dict
    returned: dict
    nominal: float
    numeric_envelope: dict

    def decode(self, vector):
        vector = np.asarray(vector)
        ints = np.asarray(self.algebra.integer, dtype=bool)
        if np.max(np.abs(vector[ints]-np.rint(vector[ints])), initial=0.) > 1e-6:
            raise ValueError('returned endpoint is not integral')
        routes = []
        for k, members in enumerate(self.members):
            enabled = vector[self.z[k]] > .5
            chosen = [(i,j) for (slot,i,j),column in self.arcs.items()
                      if slot == k and vector[column] > .5]
            if not enabled:
                if chosen or any(vector[self.y[k,i]] > .5 for i in members):
                    raise ValueError('inactive route contains customers/arcs')
                continue
            successor = {}
            for i,j in chosen:
                if i in successor: raise ValueError('multiple successors')
                successor[i] = j
            cursor = 0; route = []; seen = set()
            while True:
                if cursor not in successor: raise ValueError('broken endpoint path')
                node = successor[cursor]
                if node == -1: break
                if node in seen or node not in members: raise ValueError('cycle/unknown customer')
                seen.add(node); route.append(int(node)); cursor = node
            if len(chosen) != len(route)+1: raise ValueError('disconnected selected arcs')
            assigned = {i for i in members if vector[self.y[k,i]] > .5}
            if assigned != seen or not route: raise ValueError('endpoint assignment mismatch')
            routes.append(route)
        return routes

    def embed(self, before, removed, routes, results):
        structural_membership(before, removed, routes, 100)
        lookup = {chain:k for k,(_,chain) in enumerate(self.chains)}
        used = set(); vector = np.zeros(len(self.algebra.names))
        next_new = len(self.chains); rset = set(removed)
        for route,result in zip(routes,results):
            projected = tuple(i for i in route if i not in rset)
            if projected:
                k = lookup[projected]
            else:
                k = next_new; next_new += 1
            if k in used or k >= len(self.members): raise ValueError('baseline slot mismatch')
            used.add(k); vector[self.z[k]] = 1
            vector[self.departure[k]], vector[self.returned[k]] = result.departure, result.returned
            for number,stop in enumerate(result.stops,1):
                i = stop['customer']
                vector[self.y[k,i]] = 1; vector[self.ranks[k,i]] = number
                vector[self.starts[i]] = stop['start']
                vector[self.ages[i]] = stop['completion']-result.departure
            for i,j in zip((0,)+tuple(route), tuple(route)+(-1,)):
                vector[self.arcs[k,i,j]] = 1
        return vector


def build_model(context, task):
    nodes, dist = task.ins['nodes'], task.ins['distance']
    config = task.c; model = task.model; n = 100
    chains = skeletons(context['before_routes'], context['removed'])
    members = slot_members(chains, context['removed'], n)
    speed = config['routing']['speed_km_per_min']
    capacity = config['routing']['capacity_kg']
    cd = config['money']['distance_U_per_km']
    # Conservative forward-error envelopes for <=100 visits and binary64
    # coefficients. These enlarge only the offline MILP, never the evaluator.
    unit = np.finfo(float).eps
    scale_t = max(1., max(abs(row[j]) for row in nodes for j in (4,5,6)),
                  max(max(row) for row in dist)/speed)
    eta_t = 4096*unit*scale_t
    eta_m = 4096*unit*max(capacity, math.fsum(row[3] for row in nodes))
    eta_q = 4096*unit*max(1., model.rate*scale_t)
    a = Algebra(); starts={}; ages={}; z={}; y={}; ranks={}; arcs={}; departure={}; returned={}
    age_cap = (1-model.minimum+EPS+eta_q)/model.rate
    for i in range(1,n+1):
        starts[i] = a.variable(('start',i), nodes[i][4], nodes[i][5]+EPS+eta_t)
        ages[i] = a.variable(('age',i), 0, age_cap, model.price*nodes[i][3]*model.rate)
    for k, group in enumerate(members):
        fixed = k < len(chains)
        z[k] = a.variable(('enabled',k), int(fixed),1,integer=True)
        dlo = nodes[0][4]-EPS-eta_t; dhi=nodes[0][5]
        ehi = nodes[0][5]+EPS+eta_t
        departure[k] = a.variable(('departure',k), min(0.,dlo), max(0.,dhi), -model.cold)
        returned[k] = a.variable(('return',k), min(0.,dlo), max(0.,ehi), model.cold)
        a.row({departure[k]:1,z[k]:-dlo},lower=0,tag=f'departure_lo/{k}')
        a.row({departure[k]:1,z[k]:-dhi},upper=0,tag=f'departure_hi/{k}')
        a.row({returned[k]:1,z[k]:-ehi},upper=0,tag=f'return_hi/{k}')
        a.row({returned[k]:1,z[k]:-dlo},lower=0,tag=f'return_lo/{k}')
        a.row({returned[k]:1,departure[k]:-1},lower=0,tag=f'duration/{k}')
        fixed_members = set(chains[k][1]) if fixed else set()
        for i in group:
            y[k,i] = a.variable(('assigned',k,i),int(i in fixed_members),1,integer=True)
            ranks[k,i] = a.variable(('rank',k,i),0,len(group))
            a.row({ranks[k,i]:1,y[k,i]:-1},lower=0,tag=f'rank_lo/{k}/{i}')
            a.row({ranks[k,i]:1,y[k,i]:-len(group)},upper=0,tag=f'rank_hi/{k}/{i}')
            a.eq_if({ages[i]:1,starts[i]:-1,departure[k]:1},nodes[i][6],y[k,i],f'age/{k}/{i}')
        for i,j in complete_arcs(group):
            arc = arcs[k,i,j] = a.variable(('arc',k,i,j),0,1,cd*dist[0 if i==0 else i][0 if j==-1 else j],True)
            if i == 0:
                a.le_if({departure[k]:1,starts[j]:-1},-dist[0][j]/speed+eta_t,arc,f'time_out/{k}/{j}')
            elif j == -1:
                a.le_if({starts[i]:1,returned[k]:-1},-nodes[i][6]-dist[i][0]/speed+eta_t,arc,f'time_return/{k}/{i}')
            else:
                a.le_if({starts[i]:1,starts[j]:-1},-nodes[i][6]-dist[i][j]/speed+eta_t,arc,f'time/{k}/{i}/{j}')
                mtz = len(group)+1
                a.row({ranks[k,i]:1,ranks[k,j]:-1,arc:mtz},upper=mtz-1,tag=f'mtz/{k}/{i}/{j}')
        a.row({**{arcs[k,0,i]:1 for i in group},z[k]:-1},lower=0,upper=0,tag=f'out/{k}')
        a.row({**{arcs[k,i,-1]:1 for i in group},z[k]:-1},lower=0,upper=0,tag=f'in/{k}')
        for i in group:
            incoming = {arcs[k,0,i]:1,**{arcs[k,j,i]:1 for j in group if j!=i},y[k,i]:-1}
            outgoing = {arcs[k,i,-1]:1,**{arcs[k,i,j]:1 for j in group if j!=i},y[k,i]:-1}
            a.row(incoming,lower=0,upper=0,tag=f'flow_in/{k}/{i}')
            a.row(outgoing,lower=0,upper=0,tag=f'flow_out/{k}/{i}')
        a.row({**{y[k,i]:nodes[i][3] for i in group},z[k]:-(capacity+EPS+eta_m)},upper=0,tag=f'capacity/{k}')
        if fixed:
            chain = chains[k][1]
            for i,j in zip(chain,chain[1:]):
                a.row({ranks[k,j]:1,ranks[k,i]:-1},lower=1,tag=f'skeleton_order/{k}/{i}/{j}')
    for i in sorted(context['removed']):
        a.row({y[k,i]:1 for k in range(len(members))},lower=1,upper=1,tag=f'assignment/{i}')
    a.row({column:1 for column in z.values()},upper=n,tag='vehicles')
    a.materialize()
    return LocalModel(a,chains,members,z,y,ranks,arcs,starts,ages,departure,returned,
        model.price*sum(row[3] for row in nodes),
        dict(time=eta_t,mass=eta_m,quality=eta_q,unit_roundoff_bound=unit,
             envelope_operation_factor=4096,certified_upper_bound=False))
