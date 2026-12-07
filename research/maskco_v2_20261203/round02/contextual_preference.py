"""State descriptors and online ranking for the contextual economic preference model."""

from directed_features import _order_metrics, prepare_features


def base_context(task, order):
    """Describe the unedited order before any strict route evaluation."""
    order = tuple(order)
    rows = task.ins["nodes"]
    model = task.model
    routing = model.c["routing"]
    statistics = _order_metrics(
        order, rows, task.ins["distance"], routing["speed_km_per_min"],
        model.price * model.rate, model.max_age,
    )
    mass_in_vehicles = sum(rows[i][3] for i in order) / routing["capacity_kg"]
    mean_window = sum(rows[i][5] - rows[i][4] for i in order) / len(order)
    depot_window = rows[0][5] - rows[0][4]
    return (*statistics, float(len(order)), mass_in_vehicles, mean_window / max(1.0, depot_window))


def score_orders(model, task, base_order, orders):
    """Score a nonempty pool of edited orders in linear time in the candidate count."""
    context = base_context(task, base_order)
    score_order = prepare_features(task, base_order)
    rows = []
    for order in orders:
        distance, economy, directed = score_order(order)
        rows.append((distance, economy, *directed, *context))
    return model.predict(rows)
