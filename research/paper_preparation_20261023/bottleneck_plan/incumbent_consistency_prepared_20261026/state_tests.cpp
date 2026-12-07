// State-only checks of the actual HiGHS storage and caller fragments.
#include <cmath>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>
#include <sched.h>

const double kHighsInf = std::numeric_limits<double>::infinity();
enum class ObjSense { kMinimize = 1, kMaximize = -1 };
struct Options { double mip_feasibility_tolerance = 1e-6; };
struct Model { ObjSense sense_ = ObjSense::kMinimize; };
struct NativeState {
  Options options;
  Model model;
  Options* options_mip_ = &options;
  Model* orig_model_ = &model;
  std::vector<double> solution_ = {10., 1.};
  double solution_objective_ = 10.;
  double row_violation_ = 1e-8, bound_violation_ = 0., integrality_violation_ = 0.;
};
struct Solution { std::vector<double> col_value; };
struct Harness {
  NativeState mipsolver;
  double upper_bound = 10.;
  bool patched = true;
  std::vector<double> candidate = {12., 2.};
  double candidate_row = 2e-8;
  int transform_calls = 0;

  double transformNewIntegerFeasibleSolution(const std::vector<double>& sol,
                                             bool possibly_store_as_new_incumbent) {
    ++transform_calls;
    Solution solution{sol};
    const double mipsolver_objective_value = sol.at(0);
    const double row_violation_ = candidate_row;
    const double bound_violation_ = 0.;
    const double integrality_violation_ = 0.;
    // A controlled already-feasible post-transform candidate; no postsolve or LP.
    if (possibly_store_as_new_incumbent) {
      if (patched) {
      // if (!allow_try_again)
      //   printf("repaired solution with value %g\n",
      //   mipsolver_objective_value);
      const bool current_feasible =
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
      }

      } else {
      // if (!allow_try_again)
      //   printf("repaired solution with value %g\n",
      //   mipsolver_objective_value);
      // store
      mipsolver.row_violation_ = row_violation_;
      mipsolver.bound_violation_ = bound_violation_;
      mipsolver.integrality_violation_ = integrality_violation_;
      mipsolver.solution_ = std::move(solution.col_value);
      mipsolver.solution_objective_ = mipsolver_objective_value;

      }
    }
    return (int)mipsolver.orig_model_->sense_ * mipsolver_objective_value;
  }

  bool attempt(double solobj, bool callback = false) {
    const std::vector<double>& sol = candidate;
    const bool execute_mip_solution_callback = callback;
  const bool possibly_store_as_new_incumbent = solobj < upper_bound;
  const bool get_transformed_solution =
      possibly_store_as_new_incumbent || execute_mip_solution_callback;
  // Get the transformed objective and solution if required
  const double transformed_solobj =
      get_transformed_solution ? transformNewIntegerFeasibleSolution(
                                     sol, possibly_store_as_new_incumbent)
                               : 0;

  if (possibly_store_as_new_incumbent) {
    // #1463 use pre-computed transformed_solobj
    solobj = transformed_solobj;
    //    solobj = transformNewIntegerFeasibleSolution(sol);

    if (solobj >= upper_bound) return false;

    double prev_upper_bound = upper_bound;

    upper_bound = solobj;
      (void)prev_upper_bound;
    }
    return true;
  }

  bool coherent() const {
    return mipsolver.solution_.at(0) == mipsolver.solution_objective_ &&
      (int)mipsolver.model.sense_ * mipsolver.solution_objective_ == upper_bound;
  }
};

void require(bool value, const char* message) {
  if (!value) throw std::runtime_error(message);
}

int main() {
  cpu_set_t affinity;
  CPU_ZERO(&affinity);
  if (sched_getaffinity(0, sizeof(affinity), &affinity) != 0 ||
      CPU_COUNT(&affinity) != 1 || !CPU_ISSET(1, &affinity))
    throw std::runtime_error("single CPU1 affinity required");
  int passed = 0;
  auto check = [&](const char* name, auto test) {
    try { test(); ++passed; std::cout << "PASS " << name << '\n'; }
    catch (const std::exception& e) {
      std::cerr << "FAIL " << name << ": " << e.what() << '\n';
      throw;
    }
  };
  check("original_order_reproduces_inconsistency", [] {
    Harness h; h.patched = false;
    require(!h.attempt(9.), "caller must reject worsened candidate");
    require(h.upper_bound == 10. && h.mipsolver.solution_objective_ == 12., "original divergence");
    require(!h.coherent(), "original state must expose defect");
  });
  check("patched_worse_retains_vector_objective_bound_and_metrics", [] {
    Harness h; const auto saved = h.mipsolver.solution_;
    require(!h.attempt(9.), "caller rejects");
    require(h.coherent() && h.mipsolver.solution_ == saved, "best solution preserved");
    require(h.mipsolver.row_violation_ == 1e-8, "old metrics preserved");
  });
  check("equal_original_objective_keeps_stable_incumbent", [] {
    Harness h; h.candidate = {10., 99.};
    require(!h.attempt(9.), "equality rejected by original caller");
    require(h.coherent() && h.mipsolver.solution_[1] == 1., "stable tie");
  });
  check("better_candidate_updates_all_saved_fields", [] {
    Harness h; h.candidate = {8., 2.};
    require(h.attempt(9.), "candidate accepted");
    require(h.coherent() && h.upper_bound == 8. && h.mipsolver.solution_[1] == 2., "new incumbent");
    require(h.mipsolver.row_violation_ == h.candidate_row, "new metrics stored atomically");
  });
  check("noncompetitive_reduced_candidate_does_not_transform", [] {
    Harness h; h.candidate = {8., 2.};
    h.attempt(11.);
    require(h.transform_calls == 0 && h.coherent(), "unchanged caller behavior");
  });
  check("callback_only_does_not_store", [] {
    Harness h; h.candidate = {8., 2.}; h.attempt(11., true);
    require(h.transform_calls == 1 && h.coherent() && h.mipsolver.solution_objective_ == 10., "callback path");
  });
  check("absent_incumbent_accepts_feasible_candidate", [] {
    Harness h; h.upper_bound = kHighsInf; h.mipsolver.solution_objective_ = kHighsInf;
    h.mipsolver.solution_.clear(); h.candidate = {12., 2.};
    require(h.attempt(9.) && h.coherent() && h.upper_bound == 12., "initial feasible incumbent");
  });
  check("invalid_old_incumbent_does_not_block_feasible_candidate", [] {
    Harness h; h.upper_bound = kHighsInf; h.mipsolver.row_violation_ = 1.;
    require(h.attempt(9.) && h.coherent() && h.upper_bound == 12., "feasible replacement");
  });
  check("objective_direction_is_respected", [] {
    Harness h; h.mipsolver.model.sense_ = ObjSense::kMaximize; h.upper_bound = -10.;
    h.candidate = {12., 2.}; require(h.attempt(-11.) && h.coherent(), "maximization direction");
    h.candidate = {11., 3.}; require(!h.attempt(-13.) && h.coherent(), "worse original value rejected");
  });
  check("repeated_candidates_never_lose_best_saved_state", [] {
    Harness h;
    for (double value : {12., 10., 8., 9., 7., 11.}) {
      h.candidate = {value, value + 100.}; h.attempt(h.upper_bound - 1.);
      require(h.coherent(), "coherence after every transition");
    }
    require(h.upper_bound == 7., "minimum retained");
  });
  std::cout << "{\"status\":\"PASS\",\"tests\":" << passed
            << ",\"solver_calls\":0,\"route_evaluations\":0,\"full_HiGHS_runtime_tested\":false}\n";
}
