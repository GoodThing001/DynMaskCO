"""Dimensionless array and archived-interface tests; no instance or oracle I/O."""
import ast
from dataclasses import replace
import inspect
from pathlib import Path
import sys
import textwrap
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'static_profit'))
import numpy as np
import action_calibration_search as old
import action_calibration_vectorized as new


class Fields:
    def __init__(self):
        self.values = {i: {3: float(i + 1), 4: float(i / 8),
                          5: float(5 - i / 8), 6: float(i / 16)} for i in range(8)}
    def __getitem__(self, key):
        return self.values[key]


def fixture(dtype=np.float32):
    """Opaque field/distance lookup doubles, with no coordinates or instance file."""
    rows = Fields()
    dist = np.arange(64, dtype=np.float64).reshape(8, 8) / 16
    task = SimpleNamespace(ins=dict(nodes=rows, distance=dist),
        c=dict(routing=dict(speed_km_per_min=2.0), money=dict(distance_U_per_km=.75)),
        model=SimpleNamespace(price=1.25, rate=.03125))
    routes = [(1, 2, 3), (4,)]
    edges = np.array([(0,0,0,1,9),(0,1,1,2,9),(0,2,2,3,9),(0,3,3,0,9),
                      (1,0,0,4,5),(1,1,4,0,5)], dtype=np.int64)
    heat = (np.arange(64).reshape(8, 8) / 32).astype(dtype)
    problem = new.ProblemArrays(np.array([rows[i][3] for i in range(8)]),
        np.array([rows[i][6] for i in range(8)]), np.array([rows[i][4] for i in range(8)]),
        np.array([rows[i][5] for i in range(8)]), dist, 2.0, .75, 1.25, .03125)
    return task, routes, edges, heat, problem


def parameters():
    return dict(deployable_full_data_ranker=False, models=[dict(target_case=case, arm=arm,
        training_cases=[c for c in old.CASES if c != case],
        coefficients=[0 if arm=='A' else .5, -.25, .125, -.0625, .03125],
        scales=[.5, 2, .25, 4, .125]) for case in old.CASES for arm in old.ARMS[1:]])


def scalar_features(task, routes, customer, edges, heat):
    return old.features(task, routes, customer, edges, heat, old.summaries(task, routes))


class VectorizedTests(unittest.TestCase):
    def test_all_five_columns_bitwise(self):
        for dtype in (np.float32, np.float64):
            task, routes, edges, heat, problem = fixture(dtype)
            expected = scalar_features(task, routes, 5, edges, heat)
            actual = new.features(problem, 5, edges, heat, new.pack_summaries(old.summaries(task, routes)))
            np.testing.assert_array_equal(actual, expected)
            self.assertEqual(actual.dtype, np.dtype('float64'))

    def test_empty_and_single_position(self):
        task, routes, edges, heat, problem = fixture()
        packed = new.pack_summaries(old.summaries(task, routes))
        for part in (edges[:0], edges[[2]]):
            actual = new.features(problem, 5, part, heat, packed)
            np.testing.assert_array_equal(actual, scalar_features(task, routes, 5, part, heat))

    def test_decimal_arithmetic_preserves_operation_order(self):
        task,routes,edges,heat,_=fixture()
        task.ins['distance']=task.ins['distance']*.13+.07
        task.c['routing']['speed_km_per_min']=.37
        task.c['money']['distance_U_per_km']=1.23
        task.model.price,task.model.rate=1.6666666666667,.000217
        for row in task.ins['nodes'].values.values():
            row[3]=row[3]*.19+.07
            row[4]=row[4]*.13+.11
            row[5]=row[5]*.17+.09
            row[6]=row[6]*.23+.03
        rows=task.ins['nodes']
        problem=new.ProblemArrays(np.array([rows[i][3] for i in range(8)]),
            np.array([rows[i][6] for i in range(8)]),np.array([rows[i][4] for i in range(8)]),
            np.array([rows[i][5] for i in range(8)]),task.ins['distance'],.37,1.23,task.model.price,task.model.rate)
        actual=new.features(problem,5,edges,heat,new.pack_summaries(old.summaries(task,routes)))
        np.testing.assert_array_equal(actual,scalar_features(task,routes,5,edges,heat))

    def test_repeated_unsorted_ragged_route_positions(self):
        task, routes, edges, heat, problem = fixture()
        part = edges[[5,0,3,5,1,4]]
        actual = new.features(problem,5,part,heat,new.pack_summaries(old.summaries(task,routes)))
        np.testing.assert_array_equal(actual,scalar_features(task,routes,5,part,heat))

    def test_float32_H_not_promoted_before_subtraction(self):
        task, routes, edges, heat, problem = fixture()
        heat[0,5], heat[5,1], heat[0,1] = np.float32(2**24), np.float32(1), np.float32(2**24)
        x = new.features(problem,5,edges,heat,new.pack_summaries(old.summaries(task,routes)))
        self.assertEqual(x[0,0],0.0)
        np.testing.assert_array_equal(x,scalar_features(task,routes,5,edges,heat))

    def test_scores_and_total_order_all_twelve_models(self):
        raw=parameters();prepared=new.prepare_models(raw)
        task,routes,edges,heat,problem=fixture()
        x=scalar_features(task,routes,5,edges,heat)
        y=new.features(problem,5,edges,heat,new.pack_summaries(old.summaries(task,routes)))
        for original in raw['models']:
            identity=(original['target_case'],original['arm'])
            expected=(x/np.asarray(original['scales']))@np.asarray(original['coefficients'])
            actual=new.scores(prepared[identity],y)
            np.testing.assert_array_equal(actual,expected)
            np.testing.assert_array_equal(new.order(edges,actual),np.lexsort((edges[:,1],edges[:,0],-expected)))

    def test_equal_priority_route_position_tie_order(self):
        _,_,edges,_,_=fixture()
        edges=edges[[5,2,0,4,1,3]]
        priority=np.zeros(len(edges))
        ranked=new.order(edges,priority)
        self.assertEqual([(int(r),int(p)) for r,p in edges[ranked,:2]],
                         [(0,0),(0,1),(0,2),(0,3),(1,0),(1,1)])

    def test_near_tie_and_duplicate_stability(self):
        edges=np.array([(1,0,0,1,0),(0,1,1,2,0),(0,0,0,1,0),(0,0,0,1,0)])
        priority=np.array([1.,np.nextafter(1.,2.),1.,1.])
        self.assertEqual(new.order(edges,priority).tolist(),[1,2,3,0])

    def test_top8_and_regret2_insertion_decisions(self):
        task,routes,edges,heat,problem=fixture()
        part=np.concatenate((edges,edges[[0,1,4,5]]))
        model=new.prepare_models(parameters())['r101','C']
        summary=new.pack_summaries(old.summaries(task,routes))
        decisions=[]
        # Use fixed action responses, never a route evaluator or a search entry.
        response={(0,0):(False,None),(0,1):(True,5.),(0,2):(True,5.),
                  (0,3):(True,3.),(1,0):(True,4.),(1,1):(False,None)}
        for compute in (lambda i:scalar_features(task,routes,i,part,heat),
                        lambda i:new.features(problem,i,part,heat,summary)):
            customer_choices=[]
            for customer in (5,6):
                priority=new.scores(model,compute(customer))
                ranked=part[new.order(part,priority)][:8]
                choices=[(response[int(r),int(p)][1],int(r),int(p)) for r,p,*_ in ranked
                         if response[int(r),int(p)][0]]
                choices.append((2.,len(routes),0))  # fixed singleton response
                choices.sort(key=lambda c:(-c[0],c[1],c[2]))
                best=choices[0]
                customer_choices.append((best[0]-choices[1][0],-customer,customer,best))
            decisions.append(max(customer_choices))
        self.assertEqual(decisions[0],decisions[1])
        self.assertEqual(decisions[0][2],5)

    def test_singleton_only_and_no_shortlist(self):
        # Empty existing-position pools retain the original singleton decision.
        task,routes,edges,heat,problem=fixture()
        model=new.prepare_models(parameters())['r101','A']
        x=new.features(problem,5,edges[:0],heat,new.pack_summaries(old.summaries(task,routes)))
        self.assertEqual(new.scores(model,x).shape,(0,))
        self.assertEqual(new.order(edges[:0],new.scores(model,x)).shape,(0,))
        choices=[(2.,len(routes),0)]
        self.assertEqual(max([(2.,-5,5,choices[0])])[-1],(2.,2,0))

    def test_prepared_parameters_do_not_alias_or_change_mapping(self):
        raw=parameters();prepared=new.prepare_models(raw)
        for (case,arm),model in prepared.items():
            self.assertEqual(set(model.training_cases),set(old.CASES)-{case})
            self.assertEqual(model.target_case,case)
            self.assertEqual(model.arm,arm)
            self.assertFalse(model.coefficients.flags.writeable)
            self.assertFalse(model.scales.flags.writeable)
        raw['models'][0]['coefficients'][1]=999
        self.assertEqual(prepared['r101','C'].coefficients[1],-.25)

    def test_B_delegates_to_original_factory(self):
        marker=object()
        with patch.object(old,'index_class',return_value=marker) as factory:
            self.assertIs(new.index_class('original','B',None,'meter'),marker)
            factory.assert_called_once_with('original','B',None,'meter')

    def test_exact_inspection_singleton_and_tie_body_unchanged(self):
        base=old.index_class(object,'C',None,old.Meter())
        model=new.prepare_models(parameters())['r101','C']
        revised=new.index_class(object,'C',model,old.Meter())
        def suffix(function):
            node=ast.parse(textwrap.dedent(inspect.getsource(function))).body[0]
            start=next(i for i,n in enumerate(node.body) if isinstance(n,ast.Assign)
                and any(isinstance(t,ast.Name) and t.id=='choices' for t in n.targets))
            return ast.dump(ast.Module(body=node.body[start:],type_ignores=[]),include_attributes=False)
        self.assertEqual(suffix(base.options),suffix(revised.options))

    def test_no_per_position_loop_or_parameter_conversion_in_hot_path(self):
        feature_tree=ast.parse(textwrap.dedent(inspect.getsource(new.features)))
        self.assertFalse(any(isinstance(n,(ast.For,ast.While,ast.ListComp,ast.GeneratorExp)) for n in ast.walk(feature_tree)))
        source=inspect.getsource(new.scores)
        self.assertNotIn('asarray',source)
        self.assertNotIn('array(',source)
        np.testing.assert_array_equal(new.pack_summaries([(list([0.,1.,2.]),[3.,1.,0.]),([0.],[0.])])[0],
                                     np.array([[0.,1.,2.],[0.,0.,0.]]))


if __name__=='__main__':
    unittest.main()
