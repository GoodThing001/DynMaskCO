"""Copy and patch isolated source, then extract real C++ storage/caller branches."""
import difflib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REVIEW = HERE.parent / 'p06_endpoint_review_20261026'


def save(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(text)


def main():
    original = (REVIEW/'source_222cce7/src/mip/HighsMipSolverData.cpp').read_text(encoding='utf-8')
    old = '''      // store
      mipsolver.row_violation_ = row_violation_;
      mipsolver.bound_violation_ = bound_violation_;
      mipsolver.integrality_violation_ = integrality_violation_;
      mipsolver.solution_ = std::move(solution.col_value);
      mipsolver.solution_objective_ = mipsolver_objective_value;'''
    new = '''      const bool current_feasible =
          mipsolver.solution_objective_ != kHighsInf &&
          mipsolver.bound_violation_ <=
              mipsolver.options_mip_->mip_feasibility_tolerance &&
          mipsolver.integrality_violation_ <=
              mipsolver.options_mip_->mip_feasibility_tolerance &&
          mipsolver.row_violation_ <=
              mipsolver.options_mip_->mip_feasibility_tolerance;
      const int sense = (int)mipsolver.orig_model_->sense_;
      if (!current_feasible ||
          sense * mipsolver_objective_value <
              sense * mipsolver.solution_objective_) {
        mipsolver.row_violation_ = row_violation_;
        mipsolver.bound_violation_ = bound_violation_;
        mipsolver.integrality_violation_ = integrality_violation_;
        mipsolver.solution_ = std::move(solution.col_value);
        mipsolver.solution_objective_ = mipsolver_objective_value;
      }'''
    assert original.count(old) == 1
    patched = original.replace(old, new, 1)
    draft = (REVIEW/'native_storage_guard_DRAFT.patch').read_text(encoding='utf-8')
    actual = ''.join(difflib.unified_diff(original.splitlines(keepends=True), patched.splitlines(keepends=True),
        fromfile='a/src/mip/HighsMipSolverData.cpp', tofile='b/src/mip/HighsMipSolverData.cpp', n=7))
    assert actual == draft
    save(HERE/'source_original/HighsMipSolverData.cpp', original)
    save(HERE/'source_patched/HighsMipSolverData.cpp', patched)
    save(HERE/'native_storage_guard.patch', actual)
    save(HERE/'LICENSE_HiGHS.txt', (REVIEW/'source_222cce7/LICENSE.txt').read_text(encoding='utf-8'))

    def storage(source):
        start = source.index('    if (feasible) {', source.index('  if (possibly_store_as_new_incumbent) {', source.index('double HighsMipSolverData::transformNewIntegerFeasibleSolution(')))
        begin = start + len('    if (feasible) {\n')
        end = source.index('    } else {', begin)
        return source[begin:end]
    start = original.index('  const bool possibly_store_as_new_incumbent', original.index('bool HighsMipSolverData::addIncumbent('))
    end = original.index('    upper_bound = solobj;', start) + len('    upper_bound = solobj;')
    caller = original[start:end]
    patched_function = patched.index('bool HighsMipSolverData::addIncumbent(')
    patched_start = patched.index('  const bool possibly_store_as_new_incumbent', patched_function)
    patched_end = patched.index('    upper_bound = solobj;', patched_function) + len('    upper_bound = solobj;')
    assert caller == patched[patched_start:patched_end]
    template = (HERE/'state_tests_template.cpp').read_text(encoding='utf-8')
    compiled = template.replace('/* ORIGINAL_STORAGE */', storage(original)).replace('/* PATCHED_STORAGE */', storage(patched)).replace('/* ORIGINAL_CALLER */', caller)
    save(HERE/'state_tests.cpp', compiled)
    record = dict(status='ISOLATED_SOURCE_PATCH_AND_FRAGMENT_EXTRACTION_PREPARED', source_revision='222cce7',
        isolated_original='source_original/HighsMipSolverData.cpp', isolated_patched='source_patched/HighsMipSolverData.cpp',
        patch_matches_approved_draft=True, shared_environment_modified=False,
        original_storage_fragment=storage(original), patched_storage_fragment=storage(patched),
        caller_fragment=caller, caller_unchanged=True,
        test_scope='real source fragments compiled with state containers; no full HiGHS runtime or model',
        solver_calls=0, route_evaluations=0)
    save(HERE/'source_preparation.json', json.dumps(record, indent=2))
    print(json.dumps({key:value for key,value in record.items() if not key.endswith('_fragment')}))


if __name__ == '__main__':
    main()
