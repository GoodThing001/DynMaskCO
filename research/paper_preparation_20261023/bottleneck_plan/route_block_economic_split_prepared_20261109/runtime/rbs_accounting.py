"""One request per route interface; underlying computation is a separate statistic."""
from unittest.mock import patch


def instrument(task,quota,meter,stack):
    import profit_core as core
    cached,direct,evaluate,audit=task.route,task.model.route,task.evaluate,core.independent_audit
    task.last_evaluation=None
    def route(r,*a,**kw):
        quota.route();meter.count['route_requests']+=1;before=cached.cache_info().misses
        try:
            with meter.timing('route_oracle_inclusive_s'):return cached(r,*a,**kw)
        finally:
            key='cache_miss' if cached.cache_info().misses>before else 'cache_hit'
            meter.count[key]+=1;quota.operations[key]+=1
            if key=='cache_miss':
                meter.count['strict_actual_computation_attempts']+=1
                quota.operations['strict_actual_computation_attempts']+=1
    def direct_route(*a,**kw):
        quota.route();meter.count['direct_model_requests']+=1
        meter.count['strict_actual_computation_attempts']+=1
        quota.operations['strict_actual_computation_attempts']+=1
        with meter.timing('direct_model_s'):return direct(*a,**kw)
    def evaluation(r,*,audit=False):
        with meter.timing('evaluation_with_audit_s' if audit else 'evaluation_s'):result=evaluate(r,audit=audit)
        task.last_evaluation=result;return result
    def independent(model,scores,*a,**kw):
        meter.count['independent_route_requests']+=len(scores)
        def started_routes():
            for score in scores:
                quota.independent_route();meter.count['online_independent_routes']+=1
                quota.operations['independent_computation_attempts']+=1
                yield score
        with meter.timing('online_independent_audit_s'):return audit(model,started_routes(),*a,**kw)
    stack.enter_context(patch.object(task,'route',route));stack.enter_context(patch.object(task.model,'route',direct_route))
    stack.enter_context(patch.object(task,'evaluate',evaluation));stack.enter_context(patch.object(core,'independent_audit',independent))
    return cached
