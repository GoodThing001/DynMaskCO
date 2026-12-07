"""Artificial interface acceptance; no numerical modules, datasets or networking."""
import argparse,datetime as dt,json,sys,time,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser();p.add_argument('--record',required=True);p.add_argument('--test',action='append');a=p.parse_args()
    sys.path.insert(0,str(ROOT/'tests'));start=time.perf_counter()
    class Result(unittest.TextTestResult):
        def __init__(self,*args,**kwargs):super().__init__(*args,**kwargs);self.records=[]
        def addSuccess(self,test):super().addSuccess(test);self.records.append(dict(test=test.id(),status='PASS'))
        def addFailure(self,test,error):super().addFailure(test,error);self.records.append(dict(test=test.id(),status='FAIL',error=self._exc_info_to_string(error,test)))
        def addError(self,test,error):super().addError(test,error);self.records.append(dict(test=test.id(),status='ERROR',error=self._exc_info_to_string(error,test)))
    loader=unittest.defaultTestLoader
    suite=loader.loadTestsFromNames(a.test) if a.test else loader.discover(str(ROOT/'tests'),pattern='test_*.py')
    result=unittest.TextTestRunner(verbosity=2,resultclass=Result).run(suite)
    record=dict(status='LOCAL_ACCEPTANCE' if result.wasSuccessful() else 'NOT_COMPLETE',tests_run=result.testsRun,
        records=result.records,elapsed_s=time.perf_counter()-start,closed_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
        real_instances=0,real_route_evaluations=0,weights_loaded=0,backbone_forwards=0,remote_connections=0,
        active_scope_created=False,remote_qualification='PENDING')
    with Path(a.record).open('x',encoding='utf-8') as f:json.dump(record,f,ensure_ascii=False,indent=2);f.write('\n')
    return 0 if result.wasSuccessful() else 1

if __name__=='__main__':raise SystemExit(main())
