import ai.timefold.solver.core.api.domain.entity.PlanningEntity;
import ai.timefold.solver.core.api.domain.lookup.PlanningId;
import ai.timefold.solver.core.api.domain.solution.*;
import ai.timefold.solver.core.api.domain.valuerange.ValueRangeProvider;
import ai.timefold.solver.core.api.domain.variable.PlanningListVariable;
import ai.timefold.solver.core.api.score.buildin.hardsoftlong.HardSoftLongScore;
import ai.timefold.solver.core.api.score.calculator.EasyScoreCalculator;
import ai.timefold.solver.core.api.solver.SolverFactory;
import ai.timefold.solver.core.config.solver.SolverConfig;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.graphhopper.jsprit.core.algorithm.VehicleRoutingAlgorithm;
import com.graphhopper.jsprit.core.algorithm.box.Jsprit;
import com.graphhopper.jsprit.core.algorithm.listener.IterationEndsListener;
import com.graphhopper.jsprit.core.algorithm.termination.TimeTermination;
import com.graphhopper.jsprit.core.problem.Location;
import com.graphhopper.jsprit.core.problem.VehicleRoutingProblem;
import com.graphhopper.jsprit.core.problem.job.Service;
import com.graphhopper.jsprit.core.problem.solution.VehicleRoutingProblemSolution;
import com.graphhopper.jsprit.core.problem.solution.route.VehicleRoute;
import com.graphhopper.jsprit.core.problem.solution.route.activity.TimeWindow;
import com.graphhopper.jsprit.core.problem.solution.route.activity.TourActivity;
import com.graphhopper.jsprit.core.problem.vehicle.VehicleImpl;
import com.graphhopper.jsprit.core.problem.vehicle.VehicleTypeImpl;
import com.graphhopper.jsprit.core.util.FastVehicleRoutingTransportCostsMatrix;
import com.graphhopper.jsprit.core.util.Solutions;
import java.io.*;
import java.nio.file.Path;
import java.time.Duration;
import java.util.*;

public class RichRouting {
    public static class Input {
        public int fleet, n;
        public double rate, minimum, price, cold, rateKm, massLimit, volumeLimit;
        public double[][] nodes;
        public double[] volume;
        public int[][] seed;
        double[][] minutes, km;

        void loadMatrices(String path) throws IOException {
            minutes = new double[n + 1][n + 1];
            km = new double[n + 1][n + 1];
            try (var in = new DataInputStream(new BufferedInputStream(new FileInputStream(path)))) {
                for (double[][] matrix : new double[][][]{minutes, km})
                    for (double[] row : matrix)
                        for (int j = 0; j <= n; j++) row[j] = in.readDouble();
            }
        }

        double innerCost(int from, int to) {
            double duration = minutes[from][to] + nodes[to][6];
            return km[from][to] * rateKm + cold * duration + nodes[to][3] * price * rate * duration;
        }
    }

    record Score(double hard, double loss) {}

    static Score route(Input d, List<Integer> route) {
        if (route.isEmpty()) return new Score(0, 0);
        double late = d.nodes[0][5], hard = 0;
        int next = 0;
        for (int k = route.size() - 1; k >= 0; k--) {
            int i = route.get(k);
            late = Math.min(d.nodes[i][5], late - d.minutes[i][next] - d.nodes[i][6]);
            hard += Math.max(0, d.nodes[i][4] - late - 1e-7);
            next = i;
        }
        double start = late - d.minutes[0][next];
        hard += Math.max(0, d.nodes[0][4] - start - 1e-7);
        double at = Math.max(start, d.nodes[0][4]), km = 0, mass = 0, volume = 0, qualityLoss = 0;
        int prev = 0;
        for (int i : route) {
            at = Math.max(at + d.minutes[prev][i], d.nodes[i][4]);
            hard += Math.max(0, at - d.nodes[i][5] - 1e-7);
            at += d.nodes[i][6];
            km += d.km[prev][i];
            mass += d.nodes[i][3];
            volume += d.volume[i];
            double loss = d.rate * (at - start);
            hard += 100 * Math.max(0, loss - (1 - d.minimum) - 1e-7);
            qualityLoss += loss * d.nodes[i][3] * d.price;
            prev = i;
        }
        at += d.minutes[prev][0];
        km += d.km[prev][0];
        hard += Math.max(0, at - d.nodes[0][5] - 1e-7);
        hard += 100 * Math.max(0, (mass - d.massLimit) / d.massLimit - 1e-9);
        if (d.volumeLimit > 0) hard += 100 * Math.max(0, (volume - d.volumeLimit) / d.volumeLimit - 1e-9);
        return new Score(hard, km * d.rateKm + qualityLoss + d.cold * (at - start));
    }

    static Score score(Input d, List<List<Integer>> routes) {
        double hard = 0, loss = 0;
        for (var visits : routes) {
            Score s = route(d, visits);
            hard += s.hard;
            loss += s.loss;
        }
        return new Score(hard, loss);
    }

    public static class Customer {
        @PlanningId public int id;
        public Customer() {}
        Customer(int id) { this.id = id; }
    }

    @PlanningEntity
    public static class Vehicle {
        @PlanningId public int id;
        @PlanningListVariable(valueRangeProviderRefs = "customers")
        public List<Customer> visits = new ArrayList<>();
        public Vehicle() {}
        Vehicle(int id) { this.id = id; }
    }

    @PlanningSolution
    public static class Plan {
        public Input input;
        @ProblemFactCollectionProperty @ValueRangeProvider(id="customers") public List<Customer> customers;
        @PlanningEntityCollectionProperty public List<Vehicle> vehicles;
        @PlanningScore public HardSoftLongScore score;
        public Plan() {}

        List<List<Integer>> routes() {
            return vehicles.stream().filter(v -> !v.visits.isEmpty())
                    .map(v -> v.visits.stream().map(c -> c.id).toList()).toList();
        }
    }

    public static class Calculator implements EasyScoreCalculator<Plan, HardSoftLongScore> {
        @Override public HardSoftLongScore calculateScore(Plan p) {
            Score score = score(p.input, p.routes());
            return HardSoftLongScore.of(-(long)Math.ceil(1000 * score.hard), -Math.round(1000 * score.loss));
        }
    }

    static final ObjectMapper OUTPUT = new ObjectMapper();
    static double best = Double.POSITIVE_INFINITY;

    static void offer(Input d, List<List<Integer>> routes) {
        if (routes.stream().mapToInt(List::size).sum() != d.n) return;
        Score score = score(d, routes);
        if (score.hard > 1e-8 || score.loss >= best - 1e-7) return;
        best = score.loss;
        try {
            System.out.println("ROUTES " + OUTPUT.writeValueAsString(routes));
            System.out.flush();
        } catch (IOException e) { throw new UncheckedIOException(e); }
    }

    static void timefold(Input d, Duration time, long seed) {
        var plan = new Plan();
        plan.input = d;
        plan.customers = new ArrayList<>();
        plan.vehicles = new ArrayList<>();
        for (int i = 1; i <= d.n; i++) plan.customers.add(new Customer(i));
        for (int i = 0; i < d.fleet; i++) plan.vehicles.add(new Vehicle(i));
        for (int r = 0; r < d.seed.length; r++)
            for (int i : d.seed[r]) plan.vehicles.get(r).visits.add(plan.customers.get(i - 1));
        var cfg = new SolverConfig().withSolutionClass(Plan.class).withEntityClasses(Vehicle.class)
                .withEasyScoreCalculatorClass(Calculator.class).withRandomSeed(seed)
                .withTerminationSpentLimit(time);
        var solver = SolverFactory.<Plan>create(cfg).buildSolver();
        solver.addEventListener(e -> offer(d, e.getNewBestSolution().routes()));
        offer(d, solver.solve(plan).routes());
    }

    static List<List<Integer>> jspritRoutes(VehicleRoutingProblemSolution s) {
        return s.getRoutes().stream().map(r -> r.getActivities().stream()
                .map(x -> Integer.parseInt(((TourActivity.JobActivity)x).getJob().getId())).toList()).toList();
    }

    static void jsprit(Input d, Duration time, long seed) {
        var matrix = FastVehicleRoutingTransportCostsMatrix.Builder.newInstance(d.n + 1, false);
        var problem = VehicleRoutingProblem.Builder.newInstance();
        problem.setFleetSize(VehicleRoutingProblem.FleetSize.FINITE);
        for (int i = 0; i <= d.n; i++)
            for (int j = 0; j <= d.n; j++) {
                matrix.addTransportTime(i, j, d.minutes[i][j]);
                matrix.addTransportDistance(i, j, d.innerCost(i, j));
            }
        problem.setRoutingCost(matrix.build());
        var builder = VehicleTypeImpl.Builder.newInstance("cold_truck")
                .addCapacityDimension(0, (int)Math.floor(d.massLimit * 1000 + 1e-7)).setCostPerDistance(1);
        if (d.volumeLimit > 0) builder.addCapacityDimension(1, (int)Math.floor(d.volumeLimit * 1000000 + 1e-7));
        var vehicleType = builder.build();
        var vehicles = new ArrayList<VehicleImpl>();
        var services = new ArrayList<Service>();
        for (int v = 0; v < d.fleet; v++) {
            var vehicle = VehicleImpl.Builder.newInstance("truck" + v).setType(vehicleType)
                    .setStartLocation(Location.newInstance(0)).setEarliestStart(d.nodes[0][4])
                    .setLatestArrival(d.nodes[0][5]).build();
            vehicles.add(vehicle);
            problem.addVehicle(vehicle);
        }
        for (int i = 1; i <= d.n; i++) {
            var service = Service.Builder.newInstance(Integer.toString(i)).setLocation(Location.newInstance(i))
                    .setServiceTime(d.nodes[i][6]).setTimeWindow(TimeWindow.newInstance(d.nodes[i][4], d.nodes[i][5]))
                    .addSizeDimension(0, (int)Math.ceil(d.nodes[i][3] * 1000 - 1e-7));
            if (d.volumeLimit > 0) service.addSizeDimension(1, (int)Math.ceil(d.volume[i] * 1000000 - 1e-7));
            var job = service.build();
            services.add(job);
            problem.addJob(job);
        }
        var vrp = problem.build();
        var builderJsprit = Jsprit.Builder.newInstance(vrp).setRandom(new Random(seed))
                .setProperty(Jsprit.Parameter.THREADS, "1").setProperty(Jsprit.Parameter.ITERATIONS, "1000000")
                .setObjectiveFunction(s -> {
                    Score score = score(d, jspritRoutes(s));
                    return score.loss + 1e7 * score.hard + 1e9 * s.getUnassignedJobs().size();
                });
        VehicleRoutingAlgorithm algorithm = builderJsprit.buildAlgorithm();
        if (d.seed.length > 0) {
            var initial = new ArrayList<VehicleRoute>();
            for (int v = 0; v < d.seed.length; v++) {
                var route = VehicleRoute.Builder.newInstance(vehicles.get(v)).setJobActivityFactory(vrp.getJobActivityFactory());
                for (int i : d.seed[v]) route.addService(services.get(i - 1));
                initial.add(route.build());
            }
            List<List<Integer>> seeded = Arrays.stream(d.seed).map(r -> Arrays.stream(r).boxed().toList()).toList();
            algorithm.addInitialSolution(new VehicleRoutingProblemSolution(initial, score(d, seeded).loss));
        }
        algorithm.setPrematureAlgorithmTermination(new TimeTermination(time.toMillis()));
        algorithm.addListener((IterationEndsListener)(i, p, sols) -> {
            var s = Solutions.bestOf(sols);
            if (s != null) offer(d, jspritRoutes(s));
        });
        var s=Solutions.bestOf(algorithm.searchSolutions());
        if (s != null) offer(d, jspritRoutes(s));
    }

    public static void main(String[] args) throws IOException {
        Input input = OUTPUT.readValue(Path.of(args[1]).toFile(), Input.class);
        input.loadMatrices(args[2]);
        Duration time = Duration.ofMillis(Long.parseLong(args[3]));
        long seed = Long.parseLong(args[4]);
        if (args[0].equals("Timefold")) timefold(input, time, seed);
        else if (args[0].equals("jsprit")) jsprit(input, time, seed);
        else throw new IllegalArgumentException(args[0]);
    }
}
