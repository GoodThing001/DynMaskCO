"""Economic Split with incremental strict segment pricing for isothermal delivery."""

from bisect import bisect_right
from math import inf


# Same feasibility and improvement tolerance as publication_model_v1 and replay.
EPS = 1e-7


def segment_values(task, order):
    """Yield feasible arcs as (start, stop, U) in the reference DP's scan order."""
    rows = task.ins["nodes"]
    distance = task.ins["distance"]
    model = task.model
    routing = model.c["routing"]
    speed = routing["speed_km_per_min"]
    capacity = routing["capacity_kg"]
    distance_price = model.c["money"]["distance_U_per_km"]
    depot_ready, depot_due = rows[0][4:6]

    for start in range(len(order)):
        previous = 0
        completion_prefix = route_distance = mass = mass_completion = 0.0
        latest_start = depot_due
        waiting_bound = -inf
        waiting_bounds = []
        mass_prefix = [0.0]
        mass_waiting_prefix = [0.0]

        for index in range(start, len(order)):
            customer = order[index]
            _, _, _, demand, ready, due, service = rows[customer]
            mass += demand
            if mass > capacity + EPS:
                break  # Nonnegative demands.

            travel_distance = distance[previous][customer]
            route_distance += travel_distance
            start_prefix = completion_prefix + travel_distance / speed
            completion_prefix = start_prefix + service
            previous = customer

            latest_start = min(latest_start, due - start_prefix)
            waiting_bound = max(waiting_bound, ready - start_prefix)
            if latest_start < depot_ready - EPS or start_prefix + waiting_bound > due + EPS:
                break  # A later stop cannot change an earlier prefix or relax an earlier window.

            waiting_bounds.append(waiting_bound)
            mass_prefix.append(mass)
            mass_waiting_prefix.append(mass_waiting_prefix[-1] + demand * waiting_bound)
            mass_completion += demand * completion_prefix

            return_distance = distance[customer][0]
            return_prefix = completion_prefix + return_distance / speed
            departure = min(latest_start, depot_due - return_prefix)
            waiting = max(0.0, waiting_bound - departure)
            if departure < depot_ready - EPS or return_prefix + max(departure, waiting_bound) > depot_due + EPS:
                continue
            last_age = completion_prefix + waiting
            if 1.0 - model.rate * last_age < model.minimum - EPS:
                continue

            # Only customers whose running waiting bound exceeds the departure incur wait.
            unshifted = bisect_right(waiting_bounds, departure)
            waiting_mass = mass - mass_prefix[unshifted]
            waiting_weight = mass_waiting_prefix[-1] - mass_waiting_prefix[unshifted]
            mass_age = mass_completion + (waiting_weight - departure * waiting_mass)
            revenue = model.price * (mass - model.rate * mass_age)
            net = revenue - distance_price * (route_distance + return_distance) - model.cold * (return_prefix + waiting)
            yield start, index + 1, net


def split(task, order):
    """Return exact economic value and continuous vehicle cuts for an ordered customer set."""
    order = tuple(order)
    best = [0.0] + [-inf] * len(order)
    previous = [-1] * (len(order) + 1)
    for start, stop, net in segment_values(task, order):
        value = best[start] + net
        if value > best[stop] + EPS:
            best[stop] = value
            previous[stop] = start

    routes = []
    stop = len(order)
    while stop:
        start = previous[stop]
        if start < 0:
            raise ValueError("No strict partition for relocation order")
        routes.append(order[start:stop])
        stop = start
    return best[-1], tuple(reversed(routes))
