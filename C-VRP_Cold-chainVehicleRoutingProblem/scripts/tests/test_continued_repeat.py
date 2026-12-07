"""Data-free continuation, checkpoint mapping and resource queue checks."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'static_profit'))
import continued_repeat as c
import fixed_repeat as f


class Continuation(unittest.TestCase):
    def test_checkpoint_mapping_and_original_default(self):
        out=Path('/new');self.assertEqual(f.checkpoint_directory({},out,2,1),out/'training/f2_r1/checkpoint')
        self.assertEqual(f.checkpoint_directory({'checkpoint_paths':{'f0_r0':'/old/final'}},out,0,0),Path('/old/final'))

    def test_search_scope_uses_inherited_metadata(self):
        plan={'folds':[{'validation':['mock_validation'],'train':['mock_train']}],
            'checkpoint_paths':{f'f0_r{r}':f'/old/{r}' for r in range(3)}}
        with patch.object(f,'read',return_value={'metadata':{'training_tasks':[]}}) as read,patch('profit_core.digest',return_value='sha'),patch('experiment_scope.Scope.from_dict',side_effect=lambda x:x):
            result=f.search_scope(plan,0,Path('/new'))
        self.assertEqual([str(call.args[0]) for call in read.call_args_list],[str(Path('/old')/str(r)/'checkpoint.json') for r in range(3)])
        self.assertEqual(len(result['artifacts']),3)

    def test_queue_cumulative_not_active_wall(self):
        now=[0.];snapshots=iter([{'admitted':False},{'admitted':False},{'admitted':True},{'admitted':False},{'admitted':True}])
        with patch.object(c.ResourceQueue,'record'):
            d='/unused'
            queue=c.ResourceQueue(d,now=lambda:now[0],sleep=lambda n:now.__setitem__(0,now[0]+n))
            queue.record=Mock();queue.admit('model',lambda:next(snapshots));self.assertEqual(queue.waited,120)
            now[0]+=1800;queue.admit('fold',lambda:next(snapshots));self.assertEqual(queue.waited,180)
            self.assertEqual(queue.record.call_args.args[0],'RESOURCE_ADMITTED')

    def test_queue_limit_blocks_even_newly_available_resource(self):
        now=[0.];calls=[0]
        def probe():calls[0]+=1;return {'admitted':calls[0]>2}
        with patch.object(c.ResourceQueue,'record'):
            d='/unused'
            queue=c.ResourceQueue(d,limit=120,now=lambda:now[0],sleep=lambda n:now.__setitem__(0,now[0]+n));queue.record=Mock()
            with self.assertRaises(c.WaitingResourceLimit):queue.admit('f2_r0',probe)
            self.assertEqual(queue.waited,120);self.assertEqual(queue.record.call_args.args[0],'WAITING_RESOURCE_LIMIT')

    def test_main_rejects_inherited_training_before_output_or_data(self):
        with patch.object(sys,'argv',['continued_repeat','--phase','train','--plan','mock','--out','forbidden','--fold','0','--repeat','0']),patch.object(c,'read',return_value={'execution_batch':'repeat03','status':'ACTIVE_ONE_SHOT_CONDITIONAL_EVALUATION','new_training_ids':['f2_r0']}),patch.object(c.Path,'mkdir') as mkdir,patch.object(c.staged,'prepare_or_train') as train:
            with self.assertRaisesRegex(ValueError,'inherited'):c.main()
            mkdir.assert_not_called();train.assert_not_called()

    def test_failed_new_model_stops_later_starts(self):
        specs=[dict(id=f'f2_r{r}',fold=2,repeat=r) for r in range(3)]
        plan={'training':specs,'new_training_ids':[s['id'] for s in specs]}
        with patch.object(c,'save'),patch('profit_core.verify_research_freeze'),patch.object(c,'verify_inherited'),patch.object(c,'ResourceQueue') as queue,patch.object(c.staged,'run_once',side_effect=RuntimeError('child failed')) as run:
            queue.return_value.admit.return_value={'compile_cpus':[1,2,3,4]}
            with self.assertRaisesRegex(RuntimeError,'child failed'):c.orchestrate(plan,Path('/plan'),Path('/out'))
            self.assertEqual(run.call_count,1);self.assertEqual(queue.return_value.admit.call_count,1)


if __name__=='__main__':unittest.main()
