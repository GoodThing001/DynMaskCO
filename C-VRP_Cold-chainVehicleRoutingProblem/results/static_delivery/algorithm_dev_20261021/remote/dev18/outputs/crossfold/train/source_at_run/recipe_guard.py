"""Recipe identity includes TRAINING precision, not merely inference precision."""
from profit_core import fold_definition


def validate_fixed_training_arguments(arguments,fold):
    expected=dict(command='train',fold=fold,role='train',variant='maskco_base',profile='maskco_256',
        backend='cuda',steps=1440,seed=1000,matmul_precision='default',sample_order='shuffled')
    for key,value in expected.items():
        if arguments.get(key)!=value:raise ValueError('Fixed training recipe mismatch: '+key)
    if arguments.get('variants') is not None or arguments.get('checkpoint_root') is not None:
        raise ValueError('one base model from scratch required')
    if arguments['cases'].split(',')!=fold_definition(fold)['train'] or not arguments.get('teacher_file'):
        raise ValueError('explicit complete current-fold train teachers required')

