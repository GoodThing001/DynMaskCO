"""Artificial Split-return boundary for the eight fixed dispersal opportunities."""
from types import SimpleNamespace
from unittest.mock import patch

from split_search import AfterBAccept, new_dispersal_ordinal


class Recorder:
    def __init__(self): self.events=[]
    def event(self,event): self.events.append(event)
    def progress(self,*args,**kwargs): pass


class Task:
    def route(self, route): return SimpleNamespace(feasible=True, net_benefit=1.)
    def evaluate(self,routes): return dict(net_benefit_U=10.)


class Clock:
    deadline=float('inf')
    events=[]
    def elapsed(self): return 1.
    def offer(self,*args): raise AssertionError('unchanged Split candidate must not be offered')


def hook(clock):
    return AfterBAccept('M',Task(),clock,Recorder(),expected=(1,2),bounds=None,
        distance=None,snapshot_consumption=lambda: {},serialize_heatmap=lambda _:None,now=lambda:1.)


def test_eight_then_ten():
    item=hook(Clock());routes=((1,2),);ordinals=[]
    answer=SimpleNamespace(cuts=(2,),routes=routes,value=10.,original_value=10.)
    with patch('split_search.economic_split',return_value=(routes,(1,2),answer)):
        for iteration in range(1,11):
            before=item.triggered
            returned=item.on_accept(routes,10.,source_routes=routes,removed=(),heatmap=None,iteration=iteration)
            ordinal=new_dispersal_ordinal(before,item.triggered)
            if ordinal is not None:ordinals.append(ordinal)
            assert returned==(routes,10.)
    assert ordinals==list(range(1,9))
    assert item.triggered==8 and len(item.events)==8
    assert all(event['status']=='COMPLETE' for event in item.events)
    assert new_dispersal_ordinal(8,8) is None


def test_budget_return():
    class Expired(Clock): deadline=0.
    item=hook(Expired());routes=((1,2),)
    before=item.triggered
    assert item.on_accept(routes,10.,source_routes=routes,removed=(),heatmap=None,iteration=1)==(routes,10.)
    assert new_dispersal_ordinal(before,item.triggered)==1
    assert item.events[0]['status']=='DEADLINE_WITH_INPUT_B_RETAINED'


if __name__=='__main__':
    test_eight_then_ten();test_budget_return()
    print('PASS_ATTEMPT02_EIGHT_TRIGGER_BOUNDARY')
