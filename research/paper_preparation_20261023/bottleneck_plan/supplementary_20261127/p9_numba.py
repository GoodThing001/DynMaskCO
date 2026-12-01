"""Accelerate the identical exhaustive enumeration for ten-customer certificates."""
import math

import numpy as np
from numba import njit

EPS = 1e-7


@njit
def score(order, length, rows, distance, speed, rate, minimum, price, travel_cost, cold):
    prefix = 0.
    previous = 0
    latest = rows[0,5]
    for k in range(length):
        customer = order[k]
        prefix += distance[previous,customer]/speed
        latest = min(latest,rows[customer,5]-prefix)
        prefix += rows[customer,6]
        previous = customer
    departure = min(latest,rows[0,5]-prefix-distance[previous,0]/speed)
    if departure < rows[0,4]-EPS:
        return -math.inf
    time = departure
    previous = 0
    mileage = 0.
    value = 0.
    for k in range(length):
        customer = order[k]
        arc = distance[previous,customer]
        mileage += arc
        start = max(time+arc/speed,rows[customer,4])
        if start > rows[customer,5]+EPS:
            return -math.inf
        time = start + rows[customer,6]
        quality = 1-rate*(time-departure)
        if quality < minimum-EPS:
            return -math.inf
        value += price*rows[customer,3]*quality
        previous = customer
    back = distance[previous,0]
    time += back/speed
    mileage += back
    if time > rows[0,5]+EPS:
        return -math.inf
    return value - mileage*travel_cost - cold*(time-departure)


@njit
def enumerate_prefix(mask,last,length,mass,age,order,customers,rows,distance,settings,best,orders):
    speed,capacity,rate,minimum,price,travel_cost,cold = settings
    calls=0
    for bit in range(len(customers)):
        flag=1<<bit
        if mask & flag:
            continue
        customer=customers[bit]
        new_mass=mass+rows[customer,3]
        new_age=age+distance[last,customer]/speed+rows[customer,6]
        if new_mass > capacity+EPS or 1-rate*new_age < minimum-EPS:
            continue
        covered=mask|flag
        order[length]=customer
        value=score(order,length+1,rows,distance,speed,rate,minimum,price,travel_cost,cold)
        if value>best[covered]:
            best[covered]=value
            orders[covered,:length+1]=order[:length+1]
        calls+=1+enumerate_prefix(covered,customer,length+1,new_mass,new_age,order,customers,
                                  rows,distance,settings,best,orders)
    return calls


def enumerate_compiled(model, customers):
    rows=np.asarray(model.ins["nodes"],dtype=float)
    distance=np.asarray(model.ins["distance"],dtype=float)
    settings=(model.c["routing"]["speed_km_per_min"],model.c["routing"]["capacity_kg"],
              model.rate,model.minimum,model.price,model.c["money"]["distance_U_per_km"],model.cold)
    best=np.full(1<<len(customers),-np.inf)
    orders=np.zeros((len(best),len(customers)),dtype=np.int64)
    calls=enumerate_prefix(0,0,0,0.,0.,np.empty(len(customers),dtype=np.int64),
                           np.asarray(customers,dtype=np.int64),rows,distance,settings,best,orders)
    route_best={}
    for mask in range(1,len(best)):
        if not np.isfinite(best[mask]):
            continue
        order=tuple(orders[mask,:mask.bit_count()].tolist())
        strict=model.route(order)
        if not strict.feasible or not math.isclose(strict.net_benefit,best[mask],rel_tol=0,abs_tol=1e-7):
            raise ValueError(f"Compiled route differs from strict evaluator {order}")
        route_best[mask]=strict.net_benefit,order
    return route_best,calls
