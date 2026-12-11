# Economic search for large-scale vehicle routing under strict cold-chain constraints

## Abstract

Refrigerated delivery routes determine both transportation expenditure and the value of the goods delivered. A routing method that screens moves by distance can overlook changes in product age and refrigeration duration, especially under hard time windows and minimum delivery quality. We develop DynMaskCO-CC, a time-limited search for static single-depot delivery. Under fixed travel times and quality normalized at dispatch, we show that a latest-departure schedule jointly minimizes every delivery age and the refrigeration duration for a fixed visit sequence. The resulting exact route evaluator supports reuse of unchanged prices in granular local search and economic regret reinsertion after spatial group removal. In common-start 60 s experiments on 30 independent 500-customer instances and eight 1,000-customer instances, the full objective reduced mean instance-level economic loss by 13.16% and 21.60% relative to distance-only optimization. The two search changes together added 899.89 and 2,331.62 model monetary units (U), respectively, over the original local evaluator and short restart. Across five seeds, the method reduced average instance-level loss by 3.99% and 4.34% relative to strict cached adaptive large neighborhood search. A 30 s cold-start comparison reversed the mean ranking on the 1,000-customer geometric panel. These results quantify the economic value of strict move evaluation and the conditions under which additional search time improves delivery plans.

**Keywords:** Vehicle routing with time windows, perishable products, cold-chain logistics, economic objective, route-cost evaluation, spatial restart

## 1. Introduction

Delivery planners in a cold chain assign a fixed set of orders to refrigerated vehicles and determine their visit sequences and dispatch times. Shorter routes can lower mileage expenditure, while timely handovers can preserve the value of products whose quality degrades during transport. When every order must be delivered and a consignee can reject a delivery below its quality threshold, route quality has both an economic and a feasibility dimension. Work on grocery distribution and cooperative refrigerated transport shows that changes in routing can affect food quality as well as conventional operating costs (Fikar & Braekers, 2022, Stellingwerf et al., 2021).

The timing of a route determines two different costs. Refrigeration runs from dispatch to depot return, whereas degradation for an individual order accumulates until its service is completed. A change in one visit can change the latest feasible departure as well as the waiting time experienced by several other orders. The economic effect therefore depends on which orders move earlier or later, their masses and unit values, and the change in vehicle duration. A route that uses more distance may deliver high-value orders sooner and incur a lower total modelled loss.

The same coupling makes search expensive. A cross-route move can change the return time, the quality of customers whose relative order is preserved, and the latest feasible dispatch of both routes. Hard time windows and delivery-quality floors restrict what can be accepted during reconstruction. On hundreds of orders, the search must allocate a limited number of seconds between calculating these effects accurately and exploring assignments beyond the immediate neighborhood.

The modelling and routing literature provides the basis for addressing these costs. Ahmadi Javid et al. (2023) integrate storage temperature, routing and minimum quality, and Deng et al. (2023) optimize transport, refrigeration, degradation and departure in a cold-chain pickup-and-delivery model. Huang et al. (2024) incorporate time and quality satisfaction into fresh-product routing with a tailored adaptive large neighborhood search (ALNS). Efficient move evaluation and related removal are established techniques in vehicle routing (Vidal et al., 2013, Shaw, 1998, Ropke & Pisinger, 2006).

We study a narrower computational question that arises in fixed-temperature, delivery-only operation. Given a short budget and a strict evaluator for a monetary objective, what benefit comes from reusing exact route evaluations and revisiting assignments of nearby orders together? The model admits an exact linear-time schedule for a fixed visit sequence. This permits a single economic evaluation rule for construction, local improvement and reconstruction, together with a controlled comparison that holds the initial fleet, random seed, hard constraints and charged budget fixed.

The first contribution is a route evaluation result under explicit dispatch-age assumptions. A latest-departure schedule attains the best economic cost for a fixed order and provides a direct test of that order's quality feasibility. The second is a problem-specific time-limited search that combines strict cost reuse with spatial group restart and economic regret reinsertion. The third is a computational assessment that isolates objective and search effects, quantifies performance against strict economic baselines, and establishes the sensitivity of the gains to dispatch deadlines and vehicle activation costs.

## 2. Related work

### 2.1. Economic and quality criteria in perishable distribution

Quality-aware routing ranges from bi-objective mileage and quality models to integrated food distribution and cold-chain cost models (Guerriero et al., 2025). Fikar and Braekers (2022) study the trade-off between distance and food-quality losses in grocery delivery. Ahmadi Javid et al. (2023) include hard quality and delivery requirements while optimizing storage temperature and routes. Deng et al. (2023) price transportation, refrigeration and decay jointly and optimize vehicle departure times in a branch-and-price framework. Their pickup-and-delivery age accounting can make degradation and refrigeration favor different departure times. Our fixed-temperature delivery model measures elapsed product age from the departure of the transporting vehicle. This structure gives a common monotone direction for the costs and a closed evaluation procedure for each visit sequence.

Huang et al. (2024) use customer time and quality satisfaction to design ALNS operators for fresh-product delivery. We enforce quality at service completion and price the retained fraction of order value. The comparison in Table 1 identifies the problem feature or algorithmic precedent relevant to each cited study.

**Table 1. Relationship to selected cold-chain and vehicle-routing studies.**

| Study | Problem or evaluation feature | Search or scheduling mechanism |
|---|---|---|
| Fikar and Braekers (2022) | E-grocery distance and food-quality loss trade-off | Bi-objective delivery optimization |
| Ahmadi Javid et al. (2023) | Hard minimum quality and warehouse temperature | Integrated optimization and variable neighborhood search |
| Deng et al. (2023) | Joint transport, cooling and decay costs with time windows | Departure optimization, route columns and branch-and-price |
| Huang et al. (2024) | Time and quality satisfaction in fresh-product delivery | Problem-specific adaptive removal and insertion |
| Vidal et al. (2013) | Time-constrained routing with shared subsequences | Efficient incremental move evaluation |
| Shaw (1998) and Ropke and Pisinger (2006) | Related customers in routing neighborhoods | Related removal and adaptive large neighborhood search |
| This study | Hard quality and weighted delivery age with independent vehicle schedules | Exact dispatch-based route pricing, price reuse and spatial restart under a deadline |

Hülagü et al. (2026) provide exact results for an alternative quality model involving more route attributes. We use their instance fields and define a separate economic projection and exact reference for the objective in Section 3.

### 2.2. Route evaluation and reconstruction

Fast scheduling on a fixed visit sequence is a classical component of VRPTW search. Savelsbergh (1992) studies route duration, and Kok et al. (2011) optimize departures in a time-dependent setting. Vidal et al. (2013) use sequence summaries to accelerate move evaluation, and Kool et al. (2022) report route-level caching in a competition solver. Our reuse concerns unchanged full prices, a repeated source-route deletion and cached insertion alternatives. A modified sequence is evaluated in full under the cold-chain objective.

Related removal exploits similarities among nearby or otherwise related customers (Shaw, 1998, Ropke & Pisinger, 2006). Spatial decomposition can also define smaller routing subproblems (Santini et al., 2023). Here a single spatial group is drawn from the best complete fleet of the current search stage, and affected customers can reenter any feasible route. The restart is triggered when a bounded granular call produces no improvement. This control lets the search reconsider the cross-route assignment of nearby orders while preserving an incumbent that is immediately dispatchable.

## 3. Model and exact route evaluation

### 3.1. Orders, schedules and constraints

All customer orders are known before dispatch, each order is served once, and vehicles begin and end at a common depot. Road travel times are fixed during a run and may be asymmetric. Deliveries reduce the onboard load, so the largest weight and volume on a route occur at dispatch. The applicable fleet limit is an instance parameter. Table 2 summarizes notation and units.

**Table 2. Notation.**

| Symbol | Definition | Unit |
|---|---|---|
| N, n, 0 | Customer set, cardinality, depot node | — |
| i, j, r, h | Customer or arc indices, ordered route, route size | — |
| mᵢ, vᵢ, pᵢ | Order mass, volume and nominal unit value | kg, volume unit, U/kg |
| M, V, K | Vehicle weight and volume limits, fleet limit | kg, volume unit, vehicles |
| aᵢ, bᵢ, sᵢ | Earliest and latest service start and service duration | min |
| a₀, b₀ | Depot opening and latest vehicle return | min |
| dᵢⱼ, tᵢⱼ | Billing distance and travel time from i to j | km, min |
| Dᵣ, Sᵢ, Cᵢ, Rᵣ | Dispatch, service start, service completion and return | min |
| qᵢ, q̲, k | Quality at service completion, minimum quality and decay rate | fraction, fraction, min⁻¹ |
| ℓᵣ, c_d, c_e | Route length, distance rate and cooling rate | km, U/km, U/(vehicle min) |
| cᵣ, wᵢ, U, L | Route loss, economic time weight, net benefit and total loss | U, U/min, U, U |
| ℛ, aᵢᵣ, xᵣ | Feasible route set, customer–route incidence, route selection | — |

Consider a sequence \(r=(0,i_1,\ldots,i_h,0)\), with \(i_0=i_{h+1}=0\). Route schedules satisfy the following relations, where waiting before service is permitted and \(C_{i_0}=D_r\).

$$
a_0\le D_r\le b_0,\quad S_{i_j}\ge C_{i_{j-1}}+t_{i_{j-1},i_j},\quad a_{i_j}\le S_{i_j}\le b_{i_j}.
$$

$$
C_{i_j}=S_{i_j}+s_{i_j},\quad R_r=C_{i_h}+t_{i_h,0}\le b_0\qquad (j=1,\ldots,h).
$$

$$
\sum_{i\in r}m_i\le M,\quad \sum_{i\in r}v_i\le V\text{ where applicable},\quad q_i=1-k(C_i-D_r)\ge\underline q\quad(i\in r).
$$

The economic loss of servicing the route comprises distance expenditure, refrigeration expenditure and depreciation of the nominal order value. Its distance is the sum of billing distances, including depot arcs. The loss and the fleet's net benefit are

$$
\ell_r=\sum_{j=0}^{h}d_{i_j,i_{j+1}},\quad c_r=c_d\ell_r+c_e(R_r-D_r)+\sum_{i\in r}p_im_i(1-q_i).
$$

$$
L=\sum_{r}c_r,\qquad U=\sum_{i\in N}p_im_i-L.
$$

Complete coverage makes nominal order value constant across fleets. A quality loss reduction or an expenditure reduction of 1 U therefore increases net benefit by 1 U.

### 3.2. Latest-departure evaluation

**Proposition 1 (economic optimality of latest departure).** For a fixed visit sequence with fixed nonnegative travel and service times, independent vehicle schedules, constant temperature, the same normalized quality at dispatch and nonnegative economic coefficients, the earliest-service schedule of the latest time-window-feasible departure minimizes all delivery ages and the refrigerated duration jointly. If the sequence admits a schedule that also satisfies quality, this schedule is economically optimal and meets quality.

**Proof.** Compute the latest service-start bounds by backward propagation. For the final customer, set \(B_h=\min(b_{i_h},b_0-s_{i_h}-t_{i_h,0})\). For preceding customers, set \(B_j=\min(b_{i_j}, B_{j+1}-s_{i_j}-t_{i_j,i_{j+1}})\). Time feasibility requires \(B_j\ge a_{i_j}\) for every customer and the departure below to satisfy \(D^*\ge a_0\).

$$
D^*=\min\{b_0,\ B_1-t_{0,i_1}\}.
$$

At any fixed departure D, setting each service start to the maximum of its opening time and earliest arrival gives the earliest possible service completion and return. Induction through the forward recursions yields \(C_{i_j}(D)=\max(D+A_j,F_j)\), where \(A_j\) is the no-wait elapsed time to service completion and \(F_j\) is a constant induced by the lower time-window bounds. Consequently, the delivery age is \(\max(A_j,F_j-D)\), which is nonincreasing in D. Adding the final return arc gives the same monotonicity for \(R_r(D)-D\). For any schedule with a feasible departure, its earliest-service counterpart is weakly better in these quantities, and moving forward to \(D^*\) is also weakly better. Distance is fixed. Monotone quality loss and nonnegative cooling and item-value coefficients give the cost result. ∎

**Corollary 1 (sequence infeasibility).** If the earliest schedule from (D^*) violates a customer’s minimum quality, every schedule of that sequence violates a quality requirement. Its best achievable age at the offending customer already exceeds the admissible age. Thus an exact route test uses a backward time pass and a forward quality and cost pass, each linear in the number of visits.

### 3.3. Weighted delivery age and fleet selection

For the linear retention law, the depreciation term is a weighted sum of delivery ages. The economic time weight \(w_i=kp_im_i\) represents the value lost for an additional minute in transit under the model.

$$
c_r=c_d\ell_r+c_e(R_r-D_r)+\sum_{i\in r}w_i(C_i-D_r),\qquad w_i=kp_im_i.
$$

For example, suppose two feasible orders can exchange handover times without changing route distance or duration, and the two handovers occur 20 min apart. With time weights 3 and 1 U/min, allocating the earlier handover to the larger weight saves 40 U. The argument applies to the economic part of a feasible sequence change. In a general move, dispatch, other customers' ages and refrigeration duration can change simultaneously, so the evaluator recomputes the affected sequences. Section 5.3 measures the benefit of this objective on complete route fleets.

Let ℛ contain the feasible visit sequences with their optimal schedule from Proposition 1, and let \(a_{ir}=1\) if route r covers customer i. Selecting routes solves the following set-partitioning problem.

$$
\min\ L=\sum_{r\in\mathcal{R}}c_rx_r.
$$

$$
\sum_{r\in\mathcal{R}}a_{ir}x_r=1\quad(i\in N),\qquad \sum_{r\in\mathcal{R}}x_r\le K,\qquad x_r\in\{0,1\}.
$$

For the same customer subset, it suffices to retain the feasible sequence with lowest cost when forming the exact small-instance reference. Large-instance search manipulates explicit route sequences and evaluates them with the same objective.

### 3.4. Calibration and vehicle activation

In the geometric panels the reference temperature is 275 K, the zero-order decay rate is 3.08 × 10⁻⁶ s⁻¹ (1.848 × 10⁻⁴ min⁻¹), and the minimum retention is 0.80. The reference distance rate is 1 U/km, the cooling rate is 0.0972 U/(vehicle min), and the nominal unit value is 5/3 U/kg. The cooling rate uses the heat-transfer and refrigeration cost parameters of the Solomon-derived dataset and a temperature difference of 18 K. The retention rate and nominal-to-distance cost ratio are based on published profiles (Stellingwerf et al., 2021, Hülagü et al., 2026, Liu et al., 2020). Operating panels use their registered time, distance and fleet mappings.

The main model uses a zero fixed dispatch charge. To quantify the cost exposure of an existing plan, let f be a charge per dispatched vehicle, and let Δv be the difference in the number of vehicles used by DynMaskCO-CC and a comparator. For their saved fleets the net benefit difference becomes \(\Delta U(f)=\Delta U(0)-f\Delta v\). Section 6 reports this fixed-fleet comparison.

## 4. Time-limited economic search

### 4.1. Independent construction

For the geometric implementation, process customers in increasing order of \(b_i-t_{0i}\), then in decreasing depot distance and stable customer index. The insertion pre-ranking uses extra distance. At construction step j, price the best min(12, j) existing positions when j customers have been placed and also consider a single-customer route. For each priced candidate, calculate its feasible economic change using Section 3.2 and use the best feasible change. Existing route prices are retained for calculating differences. The operating adaptation ranks candidate gaps with directed road times, prices them with the panel's billing distances and travel times, and applies the registered fleet-limit recovery when needed. The proposed method begins with original order data.

**Algorithm 1. Independent economic construction for geometric panels.**

```text
S ← empty fleet
for customer i in urgency order:
    enumerate existing route gaps and rank by additional distance
    candidates ← singleton i and up to min(12, customers placed) ranked gaps
    evaluate each candidate with the strict route evaluator
    apply the feasible candidate with the largest net benefit gain
return S
```

### 4.2. Granular improvement and route-cost reuse

A granular call visits customers in a seeded random order and examines the first 16 nearest neighbors, excluding the customer and depot. Moves include reversal and relocation within a route and insertion, exchange and tail reconnection between routes. The call returns the best evaluated improvement at the first customer for which it finds a positive move within its time allowance. An affected new sequence is priced using the backward and forward passes, including service quality and return feasibility.

**Proposition 2 (exact route-cost reuse).** On a fixed instance with fixed resource limits and prices, an unchanged sequence under the same scheduling rule has the same feasibility and route price. For a complete, feasible move, the affected-route net benefit change is

$$
\Delta U=\sum_{r\in\mathcal{A}_{\mathrm{before}}}c_r-\sum_{r\in\mathcal{A}_{\mathrm{after}}}c_r.
$$

**Proof.** The depot conditions, data and ordered visits uniquely determine the earliest schedule at the latest departure, its constraints and every cost term. In the total fleet cost difference, identical unchanged route occurrences cancel, while nominal fleet order value is fixed by equal coverage. Empty routes contribute zero. Feasibility of the new affected routes and the fleet-wide checks for coverage and vehicle count complete the equivalence. ∎

The local kernel prices every current route at the beginning of a call. For a selected source customer, it also prices the removal sequence once and reuses it for the destination candidates with that same source deletion. After an accepted move, the next call builds the current-route values from the updated fleet. During regret repair, each pending customer retains the two best feasible insertion positions per route. After an insertion the affected route's entries are recalculated for all remaining customers, and a newly opened route supplies new entries. Full route and fleet verification uses the same coefficients and tolerances. The proposition is an identity over real arithmetic. Independent replay of logged fleets checks numerical agreement separately.

### 4.3. Spatial group restart and economic regret

When a local call finds no improvement before its subdeadline, the search restarts from the best fleet of the stage. The 500- and 1,000-customer recipe samples an anchor uniformly and removes it and its 17 nearest customers. The geometric neighbor order uses Euclidean distance and the road version uses directed travel time. Group members can originate on several routes and can be reinserted into any eligible route.

For a pending customer, \(g_1\) and \(g_2\) are the best and second-best feasible net benefit changes. A permitted new vehicle is included among the choices. Select the customer with largest regret \(g_1-g_2\), and insert it in its best position. The frozen single-option priority is \(g_1\). A completed repair may replace the current fleet even if it is worse, while the independently maintained incumbent preserves the best feasible solution. Repair timeouts and incomplete coverage leave the incumbent intact.

**Algorithm 2. Strict economic regret repair.**

```text
P ← best positions for each pending customer on each current route
while pending customers remain and time is available:
    combine route positions and permitted singleton to obtain the top two gains
    choose customer by best-minus-second gain, or best gain for a sole option
    if no feasible customer insertion is available: return failure
    insert the chosen customer in its best position
    reprice the affected or new route for the remaining customers
return the repaired fleet if service coverage is complete
```

At 100 customers, the geometric recipe uses a short spatial restart, with an anchor and a uniform draw of 3–9 nearest neighbors. In the 60 s runs, a first phase uses the independent economic constructor and a second phase uses an independent strict nearest-neighbor constructor. The cutoff for the first phase is 30 s and both phases share the absolute 60 s deadline. The best accepted fleet across phases is returned. The larger geometric instances use one economic start. The choice of restart size and opening policy was based on separate development cases (Appendix A).

### 4.4. Timing, state and computational cost

The two search states are the current feasible fleet S and the best fleet B of the stage. Apply one bounded local call to S. If it finds no improvement, remove a group from B and attempt economic regret repair. Fully evaluate and accept a complete feasible candidate before the stage deadline, update S, and update B only on improvement. The maximum time allowed per local call and per repair in the geometric recipe is 0.25 s, truncated by the remaining time. The search accepts stages based on their measured end time, and a final independent replay verifies the reported fleet. Figure 1 shows the construction, local improvement, restart and return logic.

![Construction, strict route pricing, improvement and spatial restart](figures/01_search_workflow.png)

**Figure 1.** Frozen workflow from original orders to a verified feasible incumbent. The two opening phases apply to the 100-customer geometric recipe.

Let H bound the length of a route at the relevant stage, b be the granular neighbor width, g the number removed, m the maximum number of routes during repair, and P the construction shortlist cap (12). Building the dense Euclidean matrix costs O(n²) and sorting neighbors costs O(n² log n). At construction step j there are O(j) gaps because the number of routes is at most j. Sorting the gaps at all stages costs O(n² log n), and pricing the selected insertions and singletons costs O(nP(H+1)). The working storage for the current gaps and routes is O(n).

A complete granular call initializes base prices in O(n) and visits at most nb customer–neighbor pairs. A constant number of candidates per pair have an O(H) strict recalculation, giving O(n+nbH) time. If a current route would otherwise be priced k times in one call, reuse saves k−1 such evaluations. For a deletion repeated over d examined destinations, reuse saves d−1 deletion prices. Candidate count and route length still determine the worst-case order. The route-price savings are distinct from the observed increase in iterations when both factorial changes are active.

Initializing the insertion tables costs O(g(n+m)(H+1)). Updating one modified or newly added route considers up to H+1 gaps for each remaining customer at O(H+1) per gap. A two-route update would double this bound. In the frozen repair each insertion changes one route or adds one route, and whole-repair invalidation and merging cost O(g²(H+1)²+g²m). The cached insertion entries require O(gm) working storage. This is separate from the O(n²) input and full neighbor arrays, or from O(nb) if only a retained shortlist is stored. These bounds apply to complete operations and describe the possible workload before time limits intervene.

## 5. Computational study

### 5.1. Instances, baselines and protocol

The 60 s comparison uses 17 panels and 141 scenarios. The 100-, 500- and 1,000-customer XLTW panels use source-order prefixes of the same eight XLTW-Test mothers. A separate 500-customer panel uses 30 additional mothers. XLTW-Test is a public collection of VRPTW geometries (CVRPLib, 2026). We use the geometries to build cold-chain instances and score them with the economic model in Section 3. The 56 Solomon-derived instances use the source geometry, masses, windows and service times released with the quality-constrained benchmark (Hülagü et al., 2026). Routific contributes an anonymized delivery sample (Routific, 2026). The Athens panel uses nine pharmaceutical delivery days with published distance and most-likely traffic matrices (Vrani et al., 2025).

**Table 3. Input and constraint policies by instance source.**

| Panel family | Customers and registered cases | Travel and billing | Fleet and capacity |
|---|---|---|---|
| XLTW-Test prefixes | 100, 500, 1,000, eight cases at each size | Euclidean distance and fixed speed | K=n, 20 t |
| Independent XLTW-Test | 500, 30 cases | Euclidean distance and fixed speed | K=n, 20 t |
| Cold-chain Solomon | 100, 56 cases in six classes | Published scaled geometry, fixed speed | K=n, 20 t |
| Routific geometric | 100, 500, 1,000, with 4, 4 and 3 cases | Euclidean projection and fixed speed | K=n, 20 t |
| Routific directed road | 100, 500, 1,000, with 4, 4 and 3 cases | Published directed travel times, registered geometric billing distances | Source fleet limits, 20 t |
| Athens directed road | 63–84, nine days | Published road distances and most-likely travel times | Four vehicles, 745 kg each, source volume limits |

The main archive contains 22 configurations, including DynMaskCO-CC and 21 external configurations. These are 3,102 configuration–scenario records. The strongest objective-aligned reference is strict cached ALNS, which uses the same full objective and exact cached reinsertion. ALNS+ augments its neighborhood. Other configurations include NDS-Econ with economic repair, economic OR-Tools, PyVRP variants using proxy objectives, additional classical solvers and frozen neural adaptations. Some candidates optimize a proxy and have their returned routes recomputed by the common evaluator. The complete configuration matrix specifies the objective adapter, full feasibility, loss components and first-feasible time for each configuration. Method-level conclusions use the objective-aligned comparisons and specify where a proxy configuration is the panel leader. PyVRP is referenced as a software framework (Wouda et al., 2024).

The fixed-search protocol charges instance-specific construction and improvement to the 60 s limit, permits generic libraries to load before timing, and independently replays saved routes and acceptance timestamps. The main geometric and matched road reruns use single CPU threads on the Intel Xeon Platinum 8455C host. Additional archived configurations retain the clock and hardware identity of their receipts. Five external engine adapters run a common strict constructor separately within their charged budgets and retain its feasible incumbent when the engine delivers no better verified fleet. Seconds are compared within the same clock and hardware protocol. The supplemental suite comprises 2,947 logical cells, 2,491 new runs or certificate cells, 114 shared references to full-objective endpoints and 342 historical seed endpoints. Common-start factors share a physical core, seed, charged construction time and initial fleet within a block. The hard-deadline experiment uses a cold worker process and measures receipt by the parent.

We count each registered scenario in the feasibility denominator. Paired net benefit, win–tie–loss counts and relative loss reductions use common-feasible records. A tie is an absolute net benefit difference of at most 0.01 U. Multiple seeds are aggregated within mothers before cross-mother comparisons. The objective ablation divides mother-level mean paired differences by the corresponding mean comparator losses. The multiseed baseline comparison first computes the loss ratios for each run pair and then averages within mothers. We use 10,000 mother-level bootstrap draws for descriptive 95% intervals, with strata where registered. Repeated prefixes and seeds retain the original mother identity. We follow the distinction between development and evaluation cases emphasized by Accorsi et al. (2022).

### 5.2. Main 60 s comparison

DynMaskCO-CC returned feasible fleets for all 132 known-feasible scenarios and 132/141 scenarios overall (93.62%). Nine Solomon-derived scenarios have a mandatory single-customer conflict under the applied time and quality model. Of the 131 cases jointly feasible with strict cached ALNS, DynMaskCO-CC won 115, tied five and lost 11, with a mean paired advantage of 731.35 U. Because panels differ in monetary scale, Table 4 presents the effects separately. It ranks external configurations by the count of strictly feasible scenarios and then by mean net benefit on that configuration's feasible scenarios.

**Table 4. Full panel summary for the 60 s comparison.**

<!-- main-results -->
| Panel | V2 ok | V2 mean U | Best external | Ext. ok | Ext. mean U | ΔU | W/T/L | Δloss % | First s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| XLTW 100 | 8/8 | 94,906.26 | Strict cached ALNS | 8/8 | 94,780.03 | +126.23 | 7/0/1 | +1.01 | 0.096 |
| XLTW 500 | 8/8 | 487,947.23 | Strict cached ALNS | 8/8 | 486,283.42 | +1,663.81 | 8/0/0 | +4.17 | 0.998 |
| XLTW 1,000 | 8/8 | 989,470.86 | Strict cached ALNS | 8/8 | 985,367.85 | +4,103.01 | 8/0/0 | +4.69 | 2.994 |
| Independent XLTW 500 | 30/30 | 372,317.18 | Strict cached ALNS | 30/30 | 370,830.43 | +1,486.75 | 30/0/0 | +3.60 | 0.910 |
| Solomon C1 | 5/9 | 277,363.79 | Strict cached ALNS | 5/9 | 277,387.16 | −23.38 | 2/1/2 | −0.10 | 0.086 |
| Solomon C2 | 4/8 | 276,343.40 | Strict cached ALNS | 4/8 | 276,315.35 | +28.04 | 3/0/1 | +0.11 | 0.087 |
| Solomon R1 | 12/12 | 222,954.99 | Strict cached ALNS | 12/12 | 222,932.53 | +22.46 | 9/2/1 | +0.11 | 0.096 |
| Solomon R2 | 11/11 | 223,057.39 | Strict cached ALNS | 11/11 | 223,020.47 | +36.92 | 11/0/0 | +0.18 | 0.078 |
| Solomon RC1 | 8/8 | 261,505.72 | Strict cached ALNS | 8/8 | 261,495.84 | +9.88 | 4/1/3 | +0.04 | 0.075 |
| Solomon RC2 | 7/8 | 261,299.84 | Strict cached ALNS | 7/8 | 261,272.29 | +27.55 | 6/1/0 | +0.11 | 0.074 |
| Routific geometric 100 | 4/4 | 3,150.69 | Economic OR-Tools | 4/4 | 3,162.61 | −11.92 | 0/0/4 | −3.76 | 0.410 |
| Routific geometric 500 | 4/4 | 16,231.76 | Strict cached ALNS | 4/4 | 16,009.40 | +222.36 | 4/0/0 | +12.88 | 3.614 |
| Routific geometric 1,000 | 3/3 | 27,312.72 | PyVRP (legacy) | 3/3 | 27,136.44 | +176.28 | 3/0/0 | +8.72 | 10.656 |
| Routific road 100 | 4/4 | 3,072.90 | Economic OR-Tools | 4/4 | 3,084.91 | −12.01 | 2/0/2 | −3.11 | 0.020 |
| Routific road 500 | 4/4 | 15,935.45 | Strict cached ALNS | 4/4 | 15,804.47 | +130.98 | 4/0/0 | +7.20 | 0.236 |
| Routific road 1,000 | 3/3 | 26,990.71 | Strict cached ALNS | 3/3 | 26,752.65 | +238.06 | 3/0/0 | +8.19 | 0.836 |
| Athens, four vehicles | 9/9 | 1,728.06 | PyVRP (legacy) | 9/9 | 1,732.25 | −4.19 | 5/0/4 | −1.09 | 0.374 |

The “ok” columns give the strictly feasible count over the registered count. The mean U columns use each method's feasible scenarios. ΔU, wins/ties/losses (W/T/L) and Δloss use common-feasible scenarios. Δloss averages per-scenario percentage loss reductions relative to the external configuration. “First s” reports the mean charged time to DynMaskCO-CC's first strictly feasible fleet.

The 100-, 500- and 1,000-customer XLTW prefixes gain 126.23, 1,663.81 and 4,103.01 U, respectively, over strict cached ALNS, and the separate 500-customer panel gains 1,486.75 U. DynMaskCO-CC's mean lead extends to the larger Routific panels under the projected and directed-time formulations. Its mean trails the best external configuration on Solomon C1, both 100-customer Routific panels and the four-vehicle Athens panel. In Athens, DynMaskCO-CC leads on five of nine days and falls behind PyVRP on mean net benefit by 4.19 U.

### 5.3. Economic objective ablation

The four objective arms use the same economic initial fleet, three seeds per mother and the same 60 s charged budget. The arms differ in the terms included during search, and each terminal fleet is evaluated under the complete economic objective. Quality feasibility stays active in all four arms. Table 5 reports the resulting cost components.

**Table 5. Mean 60 s endpoints under the full evaluation objective (U).**

<!-- objective-results -->
| Size | Search objective | Feasible | Net benefit | Total loss | Depreciation | Cooling | Mileage |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 500 | Full | 90/90 | 372,212.97 | 60,930.40 | 29,434.45 | 3,937.05 | 27,558.91 |
| 500 | No depreciation | 90/90 | 361,114.17 | 72,029.20 | 45,327.49 | 3,749.16 | 22,952.56 |
| 500 | No cooling | 90/90 | 372,165.22 | 60,978.15 | 29,226.21 | 4,059.76 | 27,692.19 |
| 500 | Distance only | 90/90 | 360,152.42 | 72,990.95 | 45,988.18 | 3,999.46 | 23,003.31 |
| 1,000 | Full | 24/24 | 989,316.17 | 131,624.14 | 67,877.80 | 8,228.26 | 55,518.08 |
| 1,000 | No depreciation | 24/24 | 955,067.16 | 165,873.15 | 114,594.95 | 7,991.97 | 43,286.23 |
| 1,000 | No cooling | 24/24 | 988,927.36 | 132,012.96 | 67,325.18 | 8,592.08 | 56,095.69 |
| 1,000 | Distance only | 24/24 | 946,956.57 | 173,983.75 | 121,580.92 | 9,127.55 | 43,275.28 |

Against distance-only search, the full objective gains 12,060.54 U at 500 customers and 42,359.61 U at 1,000. Mean instance-level losses fall by 13.16% and 21.60%. Gains principally come from reductions of 16,553.73 and 53,703.11 U in quality depreciation, accompanied by increases of 4,555.60 and 12,242.80 U in mileage. Figure 2 shows the component costs for all four arms, including the cooling term.

Removing quality loss from the search objective reduces the net benefit by 11,098.80 U and 34,249.01 U. The Holm-adjusted p value for the 1,000-customer comparison is 0.1172. Removing the cooling term reduces average net benefit by 47.75 and 388.82 U, with both 95% intervals crossing zero. The paired full-versus-distance comparison provides the strongest evidence on objective design. The cooling effect on selected routes has greater sampling uncertainty.

![Distance, refrigeration and quality depreciation under the four optimization objectives](figures/02_objective_ablation.png)

**Figure 2.** Mean endpoint cost components under common full evaluation. For each arm, 90 runs contribute at 500 customers and 24 at 1,000 customers. Three seeds are averaged within each mother.

### 5.4. Search-factor ablation

Table 6 identifies exactly which operations change. The R factor toggles price reuse in the granular kernel. Cached strict regret reinsertion is shared by all four arms. The S factor changes the restart group from an anchor plus 3–9 nearby customers to an anchor plus 17 neighbors. Both settings continue to remove and repair customers when a local call fails to improve. The 456 logical endpoints contain 114 per arm from three seeds on 38 mothers.

**Table 6. Common-start factorial treatment definitions.**

| Arm | Granular route pricing | Restart groups | Repair |
|---|---|---|---|
| R0S0 | Original granular step | Anchor + 3–9 neighbors | Strict cached regret |
| R1S0 | Granular step with price reuse | Anchor + 3–9 neighbors | Strict cached regret |
| R0S1 | Original granular step | Anchor + 17 neighbors | Strict cached regret |
| R1S1 | Granular step with price reuse | Anchor + 17 neighbors | Strict cached regret |

Table 7 reports the two main effects, the difference-in-differences interaction, and the full-versus-original contrast. The main effects average the paired differences over the two levels of the other factor. The larger group contributes more than granular price reuse at both sizes. The interaction is negative at 500 customers and inconclusive at 1,000. Mean granular passes increase from 2,992.71 to 6,697.32 at 500 customers and from 2,752.42 to 4,705.67 at 1,000 when comparing the two complete combinations. Both factors can change the number of calls and the cost of moves along the search trajectory.

**Table 7. Mother-level factorial effects on net benefit (U).**

<!-- factor-results -->
| Contrast | 500 mean | 500 95% interval | 1,000 mean | 1,000 95% interval |
| --- | --- | --- | --- | --- |
| Pricing reuse | +95.88 | [72.63, 121.78] | +605.93 | [385.99, 807.25] |
| Spatial restart | +804.01 | [624.95, 989.52] | +1,725.70 | [1,210.48, 2,289.64] |
| Interaction | −47.01 | [−78.36, −18.51] | +91.18 | [−158.24, 322.26] |
| Both changes | +899.89 | [707.65, 1,097.38] | +2,331.62 | [1,623.08, 3,047.31] |

![Net benefit effects and 95% intervals for the two factors](figures/03_search_factors.png)

**Figure 3.** Factor and interaction contrasts in 30 independent 500-customer mothers and eight 1,000-customer mothers. Intervals are mother-level 95% bootstrap intervals. Each mother combines three seeds.

### 5.5. Sensitivity to economic parameters

The sensitivity experiment perturbs each of the distance, refrigeration and depreciation rates by ±20% and includes two alternative decay profiles. Both methods replan under the same perturbation. The mean advantage of DynMaskCO-CC over strict cached ALNS is positive in all nine scenarios at both sizes, and all 18 descriptive 95% intervals have positive lower bounds. The mean advantage ranges from 933.32 to 1,721.07 U at 500 customers and from 2,943.31 to 4,716.29 U at 1,000.

Under faster decay, 62 base-plan endpoints across both methods and sizes fail a quality requirement when re-evaluated. For DynMaskCO-CC, mean replanning benefit on the jointly feasible base-plan subset is negative at both sizes in that scenario. Relative ranking between solvers and the benefit of replacing a feasible plan answer different operational questions.

### 5.6. Random seeds and exact reference values

With five seeds aggregated within each mother, DynMaskCO-CC outperforms strict cached ALNS on all 30 independent 500-customer and all eight XLTW 1,000-customer mothers. The mean gains are 1,539.58 U (95% interval 1,241.71–1,854.69 U) and 4,033.20 U (2,437.06–5,879.03 U), respectively, corresponding to mean instance-level economic loss reductions of 3.99% and 4.34%. Against ALNS+, the corresponding gains are 2,076.11 and 9,304.60 U, with the same mother-level win counts. Single-run losses against strict cached ALNS occur in 3/150 and 2/40 comparisons. A separate diagnostic panel selected for earlier adverse outcomes records 20/55 losses and a mean advantage of 4.60 U (95% interval −6.22 to 13.04 U).

The small-instance evaluation uses 24 original prefixes at 10, 15 and 20 customers. The exact procedure enumerates feasible ordered routes, keeps the least-cost order for each customer subset, and solves the resulting subset partition by dynamic programming subject to the applicable fleet cap. It certifies 20 optima. Four time-limited exact runs retain an assignment-relaxation bound. Across the 60 DynMaskCO-CC runs on certified prefixes, 57 reach the optimum. By size the counts are 24/24, 17/18 and 16/18. The mean gaps are 0, 4.91 and 1.42 U and the worst gaps are 0, 88.35 and 12.79 U, respectively. Strict cached ALNS reaches the optimum in all 18 certified 20-customer runs. Its registered ten-customer removal reconstructs the entire ten-customer instance from scratch at each restart.

### 5.7. Constraint intensity and infeasibility witnesses

The test changes weight capacity and window width individually by 10% in either direction and changes minimum retention to 0.75 or 0.85. Each arm delivers a feasible fleet in all 160 admissible runs. The other 16 cells refer to four scenarios that have a mandatory-customer time conflict. The 21 scale–constraint combinations all have positive paired mean advantages on their common-feasible sets. The 1,000-customer tighter-window result of +2,367.40 U represents one remaining feasible mother.

These certificates concern Euclidean distances with a shared fixed speed. For customer i, direct inbound and return travel are lower bounds on travel along any route containing i, by the triangle inequality and nonnegative intervening service times. A necessary singleton test is therefore that the earliest reachable service start must meet its window and allow a return by depot closing. Equivalently, an upper bound on departure given by \(b_i-t_{0i}\) or \(b_0-t_{0i}-s_i-t_{i0}\) must be at least \(a_0\). These departure conflicts are sufficient to reject the four scenarios. In addition, direct travel plus service gives a lower bound on the attainable onboard age in the geometric setting. Directed road panels are independently evaluated using their full matrices and source fleet limits. The singleton rejection argument requires valid travel lower bounds.

### 5.8. End-to-end delivery under a hard deadline

The main 60 s clock measures the first feasible incumbent within a solver's charged work. Operational delivery also depends on process startup, instance loading, model preparation and parent receipt. In the cold-start study, median startup and read times are 11.35 s for DynMaskCO-CC and 11.07 s for strict cached ALNS. The parent receives a verified fleet before cutoff in all 76 runs across both methods and both deadlines, and all 76 workers are terminated by the deadline mechanism. Table 8 reports the paired differences at the two deadlines.

**Table 8. Mean net benefit difference versus strict cached ALNS under matched end-to-end deadlines (U).**

<!-- deadline-results -->
| Panel | Mothers | 30 s | 60 s |
| --- | --- | --- | --- |
| XLTW 100 | 4 | +197.02 | +225.30 |
| Independent XLTW 500 | 6 | +1,075.82 | +1,487.91 |
| XLTW 1,000 | 6 | −1,395.70 | +1,456.53 |
| Routific geometric 1,000 | 3 | +368.66 | +367.02 |

The mean difference on XLTW 1,000 changes from −1,395.70 U at 30 s to +1,456.53 U at 60 s. The latter 95% interval spans −273.04 to +3,304.90 U and the mean instance-level relative loss improvement is −0.374%. Absolute and percentage effects weight case-level losses differently. On the Routific geometric 1,000 panel at the 60 s deadline, median first receipt is 20.69 s for DynMaskCO-CC and 14.85 s for strict cached ALNS. Figure 4 reports the cumulative first receipt under that deadline.

![Cumulative first feasible receipt at the 60 s hard deadline](figures/04_first_delivery.png)

**Figure 4.** Fraction of runs with a verified feasible fleet received by the parent at each elapsed wall-clock time. Each line denominator is the registered run count for its method and panel at the 60 s deadline.

## 6. Operational implications and limitations

Economic time weights provide a practical interpretation of early delivery. At the same unit value, a larger order loses more modelled value for each additional minute. A small high-value order can have the same economic time weight as a heavier lower-value one. The hard quality floor defines eligible plans. Within that feasible set, the time weights and cooling duration explain the willingness to incur additional mileage. This interpretation is supported by the measurable change in the cost components in Table 5.

Fleet activation can offset savings from faster handovers. The fixed-route comparison covers all 131 cases common-feasible with strict cached ALNS. On XLTW 1,000, DynMaskCO-CC uses 1.875 more vehicles on average. At 300 U per dispatch, its mean lead falls from 4,103.01 to 3,540.51 U and its win count from 8/8 to 7/8. At 600 U, the mean lead is 2,978.01 U and the win count is 5/8. One instance (n1888) uses seven extra vehicles and breaks even at 619.48 U per vehicle. On the independent 500-customer panel, mean vehicle use falls by 1.10. A 300 U fee raises the mean advantage from 1,486.75 to 1,816.75 U and lowers wins from 30/30 to 27/30. The mean and the frequency of improvement describe different aspects of cost exposure. The comparisons attach a fee to saved routes, so they describe the economics of those plans with the vehicles already selected.

The experiments quantify modelled U under constant-temperature decay and the recorded road and cost mappings. They use published operating geometries and matrices with modelled cold-chain parameters. Field-level estimates of spoilage savings or electricity expenditure would require matched product quality, power and billing records. The approach assumes independent vehicles, fixed travel times and quality normalized at dispatch. Shared loading queues, time-dependent travel, temperature decisions and pre-dispatch exposure require different timing models. The same computational framework also has a practical clock constraint. In a short operational window, publishing the first verified fleet promptly and improving the incumbent after publication are distinct performance objectives.

## 7. Conclusions

The proposed economic search combines a linear-time evaluator for fixed visit sequences, repeated-price reuse in granular search and spatially grouped reconstruction. In separate 500- and 1,000-customer panels, common-start experiments show that the economic objective changes route decisions and reduces total loss relative to distance optimization. The factorial results quantify improvements from both search changes, with greater gains from spatial restart. Multi-seed comparisons against strict cached ALNS support economic gains at both sizes. The hard-deadline and operating panels delimit this advantage, especially at 30 s on 1,000-customer XLTW instances and on selected 100-customer and tight-fleet panels.

## Data and code availability

Public instance sources are cited in Section 5.1. The accompanying evidence index maps the tables and figures to frozen inputs, configurations and run receipts. A standalone script recomputes the principal objective and factorial contrasts from those receipts. The original optimizer and comparator environments are documented in the reproducibility notes.

## Appendix A. Development choices

The data below were used to choose parameter configurations. The reported fixed-budget treatment effects use the registered comparison panels in Section 5.4.

**Table A.1. Development evidence for restart size and opening policies.**

| Candidate | Development protocol | Recorded outcome |
|---|---|---|
| Seven-customer spatial group | 32 matched 500-customer parent states, bounded replay | 0.82 U mean retained gain over parent |
| Eighteen-customer spatial group | Same matched parents and bounded replay | 6.24 U mean retained gain over parent |
| Eighteen-customer route-structured group | Same matched parents and bounded replay | 37.42 U mean retained gain over parent, concentrated in XLTW |
| Mixed frequency with price reuse | Eight mothers per size, 60 s, original short group with reuse as reference | +594.21 U at 500, +1,345.34 U at 1,000, 6/8 positive mothers at both sizes |
| Spatial 18 with price reuse | Same paired 60 s comparison | +715.43 U at 500 and +1,597.94 U at 1,000, with 7/8 and 8/8 positive mothers |
| Two openings at 100 customers | Eight mothers and two seeds, 16 paired development runs | Economic opening solely best nine times, nearest neighbor solely best six times, one tie |

The bounded group replay starts from matched states, permits at most 12 downstream moves and retains the parent if the candidate is worse. Its potential gain is therefore a different quantity from the 60 s online objective. In the mixed-frequency run, the algorithm uses a route-structured 18-customer group every fourth restart and the original short group otherwise. Spatial 18 achieved the largest observed two-size effect in the tested joint recipes. The 100-customer development stage retained the two-opening recipe after comparing two alternatives with three openings.

## References

Accorsi, L., Lodi, A., & Vigo, D. (2022). Guidelines for the computational testing of machine learning approaches to vehicle routing problems. *Operations Research Letters, 50*(2), 229–234. [https://doi.org/10.1016/j.orl.2022.01.018](https://doi.org/10.1016/j.orl.2022.01.018)

Ahmadi Javid, A., Mansourfar, M., Lee, C.-G., & Liu, L. (2023). Optimal distribution of perishable foods with storage temperature control and quality requirements: An integrated vehicle routing problem. *Computers & Industrial Engineering, 182*, 109215. [https://doi.org/10.1016/j.cie.2023.109215](https://doi.org/10.1016/j.cie.2023.109215)

CVRPLib. (2026). *VRPTW Challenge: Instances and overview* [Data set]. [CVRPLib benchmark](https://galgos.inf.puc-rio.br/cvrplib/en/challenges/vrptw/overview)

Deng, F., Qin, H., Li, J., & Cheng, C. (2023). The pickup and delivery problem with time windows and incompatibility constraints in cold chain transportation. *Transportation Science, 57*(2), 444–462. [https://doi.org/10.1287/trsc.2022.1167](https://doi.org/10.1287/trsc.2022.1167)

Fikar, C., & Braekers, K. (2022). Bi-objective optimization of e-grocery deliveries considering food quality losses. *Computers & Industrial Engineering, 163*, 107848. [https://doi.org/10.1016/j.cie.2021.107848](https://doi.org/10.1016/j.cie.2021.107848)

Guerriero, F., Macrina, G., Mosca, V., & Scalzo, E. (2025). The vehicle routing problem and integrated challenges in the perishable product supply chain. *Computers & Industrial Engineering, 209*, 111428. [https://doi.org/10.1016/j.cie.2025.111428](https://doi.org/10.1016/j.cie.2025.111428)

Huang, M., Liu, M., & Kuang, H. (2024). Vehicle routing problem for fresh products distribution considering customer satisfaction through adaptive large neighborhood search. *Computers & Industrial Engineering, 190*, 110022. [https://doi.org/10.1016/j.cie.2024.110022](https://doi.org/10.1016/j.cie.2024.110022)

Hülagü, S., Ciancio, C., Dabia, S., & Dullaert, W. (2026). An exact algorithm for the vehicle routing problem with time windows and perishable products. *Transportation Science*. [https://doi.org/10.1287/trsc.2025.0262](https://doi.org/10.1287/trsc.2025.0262)

Kok, A. L., Hans, E. W., & Schutten, J. M. J. (2011). Optimizing departure times in vehicle routes. *European Journal of Operational Research, 210*(3), 579–587. [https://doi.org/10.1016/j.ejor.2010.10.017](https://doi.org/10.1016/j.ejor.2010.10.017)

Kool, W., Bliek, L., Numeroso, D., Zhang, Y., Catshoek, T., Tierney, K., Vidal, T., & Gromicho, J. (2022). The EURO Meets NeurIPS 2022 vehicle routing competition. *Proceedings of Machine Learning Research, 220*, 35–49. [Publisher record](https://proceedings.mlr.press/v220/kool23a.html)

Liu, G., Hu, J., Yang, Y., Xia, S., & Lim, M. K. (2020). Vehicle routing problem in cold chain logistics: A joint distribution model with carbon trading mechanisms. *Resources, Conservation and Recycling, 156*, 104715. [https://doi.org/10.1016/j.resconrec.2020.104715](https://doi.org/10.1016/j.resconrec.2020.104715)

Ropke, S., & Pisinger, D. (2006). An adaptive large neighborhood search heuristic for the pickup and delivery problem with time windows. *Transportation Science, 40*(4), 455–472. [https://doi.org/10.1287/trsc.1050.0135](https://doi.org/10.1287/trsc.1050.0135)

Routific. (2026). *Route Quality Benchmark, public benchmark dataset* [Data set]. [Pinned source](https://github.com/routific/route-quality-benchmark/tree/ab0f89e0b24c00d5888379c8bdf81e4626b3bf6c/datasets/public-benchmark)

Santini, A., Schneider, M., Vidal, T., & Vigo, D. (2023). Decomposition strategies for vehicle routing heuristics. *INFORMS Journal on Computing, 35*(3), 543–559. [https://doi.org/10.1287/ijoc.2023.1288](https://doi.org/10.1287/ijoc.2023.1288)

Savelsbergh, M. W. P. (1992). The vehicle routing problem with time windows: Minimizing route duration. *ORSA Journal on Computing, 4*(2), 146–154. [https://doi.org/10.1287/ijoc.4.2.146](https://doi.org/10.1287/ijoc.4.2.146)

Shaw, P. (1998). Using constraint programming and local search methods to solve vehicle routing problems. In M. Maher & J.-F. Puget (Eds.), *Principles and practice of constraint programming—CP98* (pp. 417–431). Springer. [https://doi.org/10.1007/3-540-49481-2_30](https://doi.org/10.1007/3-540-49481-2_30)

Stellingwerf, H. M., Groeneveld, L. H. C., Laporte, G., Kanellopoulos, A., Bloemhof, J. M., & Behdani, B. (2021). The quality-driven vehicle routing problem: Model and application to a case of cooperative logistics. *International Journal of Production Economics, 231*, 107849. [https://doi.org/10.1016/j.ijpe.2020.107849](https://doi.org/10.1016/j.ijpe.2020.107849)

Vidal, T., Crainic, T. G., Gendreau, M., & Prins, C. (2013). A hybrid genetic algorithm with adaptive diversity management for a large class of vehicle routing problems with time-windows. *Computers & Operations Research, 40*(1), 475–489. [https://doi.org/10.1016/j.cor.2012.07.018](https://doi.org/10.1016/j.cor.2012.07.018)

Vrani, A., Apostolidis, S. D., Kapoutsis, A. C., & Kosmatopoulos, E. B. (2025). Delivering data: A real-world dataset for last-mile delivery optimization. *Data in Brief, 61*, 111762. [https://doi.org/10.1016/j.dib.2025.111762](https://doi.org/10.1016/j.dib.2025.111762)

Wouda, N. A., Lan, L., & Kool, W. (2024). PyVRP: A high-performance VRP solver package. *INFORMS Journal on Computing, 36*(4), 943–955. [https://doi.org/10.1287/ijoc.2023.0055](https://doi.org/10.1287/ijoc.2023.0055)
