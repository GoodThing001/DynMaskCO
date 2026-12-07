"""Bind exported, already admitted original customers to the strict evaluator."""

from functools import lru_cache


def install(core, access, inputs):
    original_factory = core.ProfitTask
    original_identity = access.identity
    base = getattr(core, "_v2_export_base", None)
    if base is None:
        raise ValueError("Capture the original strict ProfitTask class before installing source adapters")
    cases = inputs["cases"]
    if len(cases) != 10 or inputs["confirmation_days_used"] != 0:
        raise ValueError("Expected only ten already admitted development days")

    def identity(case, fold, role):
        if case in cases and (fold, role) == (0, "development"):
            return fold, role, case
        return original_identity(case, fold, role)

    class ExportedTask(base):
        def __init__(self, case):
            access.require_case(case, 0, "development")
            row = cases[case]
            if [node[0] for node in row["nodes"]] != list(range(101)) or len(set(row["source_node_ids"])) != 101:
                raise ValueError("Exported original customer membership differs")
            self.c = row["config"]
            self.condition = row["condition"]
            self.ins = dict(name=case, nodes=row["nodes"], distance=row["distance"], path="exported_original_development",
                            sha256=row["raw_sha256"], geometry_sha256=row["geometry"])
            self.model = core.PublicationModel(self.ins, self.c, self.condition["profile"], self.condition["minimum_quality"])
            self.fold, self.role = 0, "development"
            self.route = lru_cache(maxsize=30000)(self.model.route)
            self.source_node_ids = row["source_node_ids"]
            self.export = row

        def initial(self):
            return tuple(map(tuple, self.export["initial_routes"]))

        def identity(self):
            return self.export["identity"]

    access.identity = identity

    def factory(case, *, fold, role):
        if case in cases:
            if (fold, role) != (0, "development"):
                raise ValueError("Exported development case requested under a different data role")
            return ExportedTask(case)
        return original_factory(case, fold=fold, role=role)

    core.ProfitTask = factory
    return ExportedTask
