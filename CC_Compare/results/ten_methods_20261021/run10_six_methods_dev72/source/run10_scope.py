"""Task-level allowlists. Fail before instance/teacher/checkpoint I/O by default.

This protects supported extension APIs, not arbitrary Python or frozen low-level
readers. It cannot erase prior access and is not an operating-system sandbox.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re


class ScopeViolation(ValueError):pass


def identity(case,fold,role):
    if not isinstance(case,str) or not re.fullmatch(r'(?:r|rc|c)\d{3}',case.lower()):
        raise ScopeViolation('explicit original case identifier required')
    if type(fold) is not int or fold not in range(4) or role not in ('train','validation'):
        raise ScopeViolation('only explicit fold0..3 train/validation roles; formal test disabled')
    return (fold,role,case.lower())


@dataclass(frozen=True)
class Scope:
    scope_id:str
    allowed:frozenset
    operations:frozenset=frozenset()
    artifacts:tuple=()

    @classmethod
    def from_dict(cls,data):
        if data.get('schema')!='static-profit-scope-v1' or data.get('status')!='ACTIVE_ACCESS_POLICY':
            raise ScopeViolation('an explicit active ACCESS policy is required; experiment drafts are not executable')
        allowed=frozenset(identity(r['case'],r['fold'],r['role']) for r in data['allowed'])
        if not allowed:raise ScopeViolation('empty task scope')
        operations=frozenset(data.get('operations',[]))
        if not operations<=frozenset(('initialize','search','train','infer','warmup')):
            raise ScopeViolation('unknown operation')
        artifacts=[]
        for row in data.get('artifacts',[]):
            kind=row['kind'];tasks=frozenset(identity(r['case'],r['fold'],r['role']) for r in row['tasks'])
            if kind not in ('teachers','checkpoint') or not re.fullmatch('[0-9a-f]{64}',row['sha256']):
                raise ScopeViolation('artifact kind/hash missing')
            if kind=='teachers' and not tasks<=allowed:raise ScopeViolation('teacher artifact widens task scope')
            if any(role!='train' or fold not in {x[0] for x in allowed} for fold,role,case in tasks):
                raise ScopeViolation('artifact provenance must be explicitly same-fold train')
            artifacts.append((str(Path(row['path']).resolve()),kind,row['sha256'],tasks))
        return cls(data['scope_id'],allowed,operations,tuple(artifacts))


_ACTIVE=ContextVar('static_profit_task_scope',default=None)
_ENV_CACHE={}


def current_scope():
    scope=_ACTIVE.get()
    if scope is not None:return scope
    name=os.environ.get('STATIC_PROFIT_SCOPE_FILE')
    if not name:raise ScopeViolation('No task allowlist: use the scoped launcher or explicit restricted_scope')
    path=Path(name).resolve()
    # Read policy on every call; edits cannot silently reuse a cached permission.
    raw=path.read_bytes();key=(str(path),hashlib.sha256(raw).hexdigest())
    if key not in _ENV_CACHE:_ENV_CACHE[key]=Scope.from_dict(json.loads(raw))
    return _ENV_CACHE[key]


@contextmanager
def restricted_scope(scope):
    old=_ACTIVE.get()
    if old is None and os.environ.get('STATIC_PROFIT_SCOPE_FILE'):old=current_scope()
    if old is not None and (not scope.allowed<=old.allowed or not scope.operations<=old.operations or not set(scope.artifacts)<=set(old.artifacts)):
        raise ScopeViolation('nested scope cannot widen task/artifact/operation permissions')
    token=_ACTIVE.set(scope)
    try:yield scope
    finally:_ACTIVE.reset(token)


def require_case(case,fold,role):
    item=identity(case,fold,role)
    if item not in current_scope().allowed:raise ScopeViolation('task-scope rejected before data read: '+str(item))
    return item


def require_operation(operation):
    if operation not in current_scope().operations:
        raise ScopeViolation('operation not authorized by task policy: '+operation)


def require_teacher_request(fold,cases):
    cases=tuple(cases)
    if not cases:raise ScopeViolation('explicit teacher case list required')
    for case in cases:require_case(case,fold,'train')
    return cases


def artifact_json(path,kind):
    # Canonicalize path metadata, but never read artifact contents before permission.
    path=Path(path);canonical=str(path.resolve());scope=current_scope()
    matches=[r for r in scope.artifacts if r[0]==canonical and r[1]==kind]
    if len(matches)!=1:raise ScopeViolation('artifact not explicitly authorized before read: '+kind)
    _,_,expected,tasks=matches[0]
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=expected:raise ScopeViolation('authorized artifact SHA mismatch')
    data=json.loads(raw)
    records=data if kind=='teachers' else data['metadata']['training_tasks']
    observed=set()
    for row in records:
        row=row['task'] if kind=='teachers' else row
        item=identity(row['case'],row['fold'],row['role']);observed.add(item)
        if item not in tasks:raise ScopeViolation('artifact metadata exceeds declared provenance')
        if kind=='teachers':require_case(row['case'],row['fold'],row['role'])
    if not observed or observed!=set(tasks):raise ScopeViolation('artifact provenance is incomplete/mismatched')
    return data


def checkpoint_metadata(path):
    record=artifact_json(Path(path)/'checkpoint.json','checkpoint')
    from profit_core import fold_definition
    for row in record['metadata']['training_tasks']:
        if row['case'] not in fold_definition(row['fold'])['train']:
            raise ScopeViolation('checkpoint provenance contradicts frozen split')
    task=record['metadata']['task']
    if identity(task['case'],task['fold'],task['role']) not in {
        identity(r['case'],r['fold'],r['role']) for r in record['metadata']['training_tasks']}:
        raise ScopeViolation('checkpoint primary training identity mismatch')
    # Prevent checkpoint-controlled traversal before weight files are read.
    if set(record['files'])!={'weights.npz','optimizer.npz'}:
        raise ScopeViolation('undeclared checkpoint weight filenames')
    return record


def warmup_case(fold,cases):
    require_operation('warmup')
    candidates=tuple(cases)
    for case in candidates:
        if identity(case,fold,'train') in current_scope().allowed:
            require_case(case,fold,'train');return case
    raise ScopeViolation('no task-authorized train warmup instance')
