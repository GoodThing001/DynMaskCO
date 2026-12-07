"""Cheap directional scores for customer orders proposed to economic Split."""

from typing import NamedTuple


class _OrderMetrics(NamedTuple):
    distance_km: float
    pair_exposure_U: float
    triple_exposure_U: float
    peak_exposure_U: float
    window_lateness_min: float
    minimum_window_slack_min: float
    age_overage_min: float
    incompatible_pairs: int
    slack_weighted_exposure: float


def _order_metrics(order, rows, distance, speed, decay_value, max_age):
    """Summarize consecutive pairs/triples without choosing vehicle cuts."""
    travel_km = distance[0][order[0]] + distance[order[-1]][0]
    pair_exposure = triple_exposure = peak_exposure = 0.0
    lateness = age_overage = weighted_exposure = 0.0
    minimum_slack = min(rows[i][5] - rows[i][4] for i in order)
    incompatible_pairs = 0
    earlier_pair_age = None

    for left, right in zip(order, order[1:]):
        left_row, right_row = rows[left], rows[right]
        link_km = distance[left][right]
        link_minutes = link_km / speed
        travel_km += link_km

        left_depot_minutes = distance[0][left] / speed
        right_depot_minutes = distance[0][right] / speed
        pair_age = left_depot_minutes + left_row[6] + link_minutes + right_row[6]
        singleton_age = right_depot_minutes + right_row[6]
        sensitivity = decay_value * right_row[3]  # U per minute of this delivery's age
        exposure = sensitivity * max(0.0, pair_age - singleton_age)
        pair_exposure += exposure
        peak_exposure = max(peak_exposure, exposure)
        if earlier_pair_age is not None:
            # Extra no-wait age at the third stop relative to starting at the middle stop.
            triple_exposure += sensitivity * max(
                0.0, earlier_pair_age - left_depot_minutes - left_row[6]
            )
        earlier_pair_age = pair_age

        # Earliest starts allow waiting at ready times, without solving a full route schedule.
        earliest_left = max(rows[0][4] + left_depot_minutes, left_row[4])
        earliest_right = max(earliest_left + left_row[6] + link_minutes, right_row[4])
        slack = right_row[5] - earliest_right
        minimum_slack = min(minimum_slack, slack)
        lateness += max(0.0, -slack)
        age_overage += max(0.0, pair_age - max_age)
        incompatible_pairs += int(slack < 0.0 or pair_age > max_age)
        weighted_exposure += exposure / (1.0 + max(0.0, slack))

    return _OrderMetrics(
        travel_km, pair_exposure, triple_exposure, peak_exposure, lateness,
        minimum_slack, age_overage, incompatible_pairs, weighted_exposure,
    )


def prepare_features(task, base_order):
    """Prepare one scorer for a fixed nonempty bundle and its unedited order."""
    model = task.model
    rows = task.ins["nodes"]
    distance = task.ins["distance"]
    speed = model.c["routing"]["speed_km_per_min"]
    distance_price = model.c["money"]["distance_U_per_km"]
    travel_price = distance_price + model.cold / speed
    decay_value = model.price * model.rate
    bundle_parameters = rows, distance, speed, decay_value, model.max_age
    base_order = tuple(base_order)
    base = _order_metrics(base_order, *bundle_parameters)
    base_arcs = set(zip(base_order, base_order[1:]))

    def score(order):
        order = tuple(order)
        current = _order_metrics(order, *bundle_parameters)
        changes = tuple(float(new - old) for new, old in zip(current, base))
        distance_change = changes[0]
        # Relative travel/quality cost in U. Each pair is a local proxy, not a
        # route schedule. Fixed service time cancels across orders of the bundle.
        proxy_change = travel_price * distance_change + changes[1]
        introduced_arcs = sum(arc not in base_arcs for arc in zip(order, order[1:]))
        return distance_price * distance_change, proxy_change, (*changes, float(introduced_arcs))

    return score


def features(task, base_order, order):
    """Return distance cost, economic proxy cost (U, lower is better), and features.

    All three outputs describe an edit relative to the unedited order. The first
    nine regressors follow _OrderMetrics; the last counts introduced directed
    customer arcs. Split still chooses cuts and checks every hard constraint.
    """
    return prepare_features(task, base_order)(order)
