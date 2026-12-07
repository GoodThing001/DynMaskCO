"""Artificial interface arrays only: no instances, physical evaluator, or binding."""
import copy
import unittest
from route_pool import (CONDITION,add_cost_evidence,archived_amounts,attach_costs,
                        decode_selection,encode_routes,exact_cover,lp_data,select_trace)

CASE='interface_fixture'
IDENT=CASE+'_1006_wall60_U'


def score(U=370.):
    return dict(net_benefit_U=U,equivalent_loss_cost_U=400.-U,
                independently_audited=True)


def fixture():
    def state(t,routes,U,audit=True):
        s=score(U);s['independently_audited']=audit
        return dict(elapsed_s=t,iteration=int(t*10),routes=routes,score=s)
    first=state(.1,[[1,2],[3,4]],370.)
    excluded=state(1.,[[1,3],[2,4]],375.,False)
    boundary=state(30.,[[2,1],[3,4]],368.)
    late=state(30.1,[[1,4],[2,3]],371.)
    return dict(id=IDENT,case=CASE,seed=1006,arm='U',regime='wall60',role='train',
        task=dict(case=CASE,fold=0,role='train',condition=dict(CONDITION)),
        history=[first,excluded,boundary,late],anytime={'60':dict(status='VALID',incumbent=late)},
        final=late['score'],routes=late['routes'])


def select(cell=None):
    return select_trace(cell or fixture(),expected_id=IDENT,case=CASE,seed=1006,n_customers=4)


def with_money():
    pool=select();index={};allowed={(CASE,tuple(c['route'])) for c in pool['columns']}
    for line,(route,revenue,quality) in enumerate([([1,2],190.,10.),([3,4],190.,10.),([2,1],188.,12.)],1):
        record=dict(tag=dict(case=CASE,state=0,route=line-1),route=route,revenue=revenue,
            quality_loss_value=quality,distance=4.,refrigeration_cost=1.,net_benefit=revenue-5.,min_quality=1.)
        add_cost_evidence(index,record,line_number=line,allowed_keys=allowed,
                          source_states=[dict(case=CASE,sources=['manual interface fixture'])])
    return attach_costs(pool,index,source_file='artificial interface records'),index


class RoutePoolInterfaceTests(unittest.TestCase):
    def test_cutoff_and_audit_filter(self):
        pool=select()
        self.assertEqual([s['history_index'] for s in pool['states']],[0,2])
        self.assertEqual([c['route'] for c in pool['columns']],[[1,2],[3,4],[2,1]])
        self.assertEqual(pool['B30']['history_index'],2)
        self.assertEqual(pool['B60']['elapsed_s'],30.1)

    def test_source_and_condition_isolation(self):
        for key,value in [('seed',1007),('case','another_fixture'),('arm','ER'),('regime','fixed32'),('role','validation')]:
            cell=fixture();cell[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):select(cell)
        cell=fixture();cell['task']['condition']['minimum_quality']=.85
        with self.assertRaises(ValueError):select(cell)

    def test_directed_identity_first_occurrence_and_stable_columns(self):
        pool=select()
        self.assertNotEqual(pool['columns'][0]['route'],pool['columns'][2]['route'])
        self.assertEqual(pool['columns'][1]['first_seen']['history_index'],0)
        self.assertEqual([s['history_index'] for s in pool['columns'][1]['occurrences']],[0,2])

    def test_CSC_coverage_binary_B30_and_vehicle_bound(self):
        pool,_=with_money();model=lp_data(pool)
        self.assertEqual(model['B30'],[0.,1.,1.])
        rows=[0.]*model['num_row']
        for j,x in enumerate(model['B30']):
            for k in range(model['start'][j],model['start'][j+1]):
                rows[model['index'][k]]+=x*model['value'][k]
        self.assertEqual(rows,[1.,1.,1.,1.,2.])
        self.assertEqual(model['row_upper'][-1],100.)
        self.assertEqual(model['sense'],1);self.assertEqual(model['offset'],0.)

    def test_B30_only_structural_control_requires_all_columns(self):
        pool,_=with_money()
        control=copy.deepcopy(pool)
        control['columns']=[c for c in pool['columns'] if c['route'] in pool['B30']['state']['routes']]
        for j,c in enumerate(control['columns']):c['column']=j
        self.assertEqual(encode_routes(control,pool['B30']['state']['routes']),[1.,1.])
        self.assertEqual(decode_selection(control,[1.,1.])['archived_amounts']['net_benefit_U'],368.)
        with self.assertRaises(ValueError):decode_selection(control,[1.,0.])

    def test_archived_loss_and_revenue_equivalence(self):
        pool,_=with_money();amount=archived_amounts(pool,pool['B30']['state']['routes'])
        self.assertEqual(amount['net_benefit_U'],368.)
        self.assertEqual(amount['equivalent_loss_cost_U'],32.)
        self.assertEqual(amount['quality_loss_value_U'],22.)
        self.assertEqual(amount['distance_cost_U'],8.)
        self.assertEqual(amount['refrigeration_cost_U'],2.)
        self.assertEqual(decode_selection(pool,[1.,1.,0.])['selected_columns'],[0,1])

    def test_missing_cost_stops_without_supplement(self):
        pool=select()
        with self.assertRaisesRegex(ValueError,'Missing archived'):attach_costs(pool,{},source_file='fixture')

    def test_conflicting_cost_stops_and_unlisted_route_cannot_expand_pool(self):
        pool,index=with_money();key=(CASE,(1,2));record=copy.deepcopy(index[key]['record'])
        allowed={(CASE,tuple(c['route'])) for c in pool['columns']}
        record['revenue']+=1.;record['net_benefit']+=1.
        with self.assertRaisesRegex(ValueError,'Conflicting'):
            add_cost_evidence(index,record,line_number=4,allowed_keys=allowed,
                              source_states=[dict(case=CASE,sources=['manual'])])
        record['route']=[1,4]
        add_cost_evidence(index,record,line_number=5,allowed_keys=allowed,source_states=[])
        self.assertNotIn((CASE,(1,4)),index)

    def test_decode_requires_finite_binary_exact_cover(self):
        pool,_=with_money()
        self.assertEqual(decode_selection(pool,[1.,1.,0.])['archived_amounts']['net_benefit_U'],370.)
        for vector in ([1.,1.],[1.,1.,1.],[.5,1.,0.],[float('nan'),1.,0.],[1.-5e-8,1.,0.]):
            with self.subTest(vector=vector),self.assertRaises(ValueError):decode_selection(pool,vector)
        with self.assertRaises(ValueError):exact_cover([[1,1],[2,3,4]],4)


if __name__=='__main__':unittest.main()
