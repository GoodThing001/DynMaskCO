"""Necessary feasibility bounds for exchanges of two feasible route tails."""
from sys import float_info

EPS = 1e-7


class FeasibilityFilter:
    """Reject impossible exchanges without replacing the strict route oracle."""

    def __init__(self, task):
        self.nodes = task.ins['nodes']
        self.distance = task.ins['distance']
        model = task.model
        self.speed = model.c['routing']['speed_km_per_min']
        capacity = model.c['routing']['capacity_kg']
        count = len(self.nodes)-1
        if not 1 <= count <= 100 or self.speed <= 0 or model.rate <= 0:
            raise ValueError('The filter requires the frozen positive-rate, <=100-customer model')
        unit = float_info.epsilon
        mass_rounding = 256*unit*max(1., 2*capacity+2*EPS)
        max_window = max(abs(row[k]) for row in self.nodes for k in (4, 5))
        max_travel = max(map(max, self.distance))/self.speed
        max_service = max(row[6] for row in self.nodes)
        time_rounding = 1024*unit*(1.+max_window+100*(max_travel+max_service))
        self.time_rounding = time_rounding
        self.earliest_departure = self.nodes[0][4]-EPS
        self.latest_return = self.nodes[0][5]+EPS
        self.capacity_limit = capacity+EPS+mass_rounding
        self.age_limit = (1.-model.minimum+EPS+64*unit)/model.rate+time_rounding
        self.duration_limit = self.nodes[0][5]-self.nodes[0][4]+2*EPS+time_rounding

    def prepare(self, routes):
        """Build independent prefix and suffix sums inside the search window."""
        self.routes = routes
        self.summaries = []
        nodes, distance, speed = self.nodes, self.distance, self.speed
        for route in routes:
            prefix_mass, prefix_time = [0.], [0.]
            prefix_earliest = [self.earliest_departure]
            previous = 0
            for customer in route:
                prefix_mass.append(prefix_mass[-1]+nodes[customer][3])
                prefix_time.append(prefix_time[-1]+distance[previous][customer]/speed+nodes[customer][6])
                prefix_earliest.append(max(prefix_earliest[-1]+distance[previous][customer]/speed,nodes[customer][4])+nodes[customer][6])
                previous = customer
            suffix_mass = [0.]*(len(route)+1)
            suffix_time = [0.]*(len(route)+1)
            suffix_latest = [self.latest_return]*(len(route)+1)
            for position in range(len(route)-1, -1, -1):
                customer = route[position]
                arc = distance[customer][route[position+1]]/speed if position+1 < len(route) else 0.
                suffix_mass[position] = nodes[customer][3]+suffix_mass[position+1]
                suffix_time[position] = nodes[customer][6]+arc+suffix_time[position+1]
                next_customer = route[position+1] if position+1 < len(route) else 0
                suffix_latest[position] = min(nodes[customer][5]+EPS,
                    suffix_latest[position+1]-nodes[customer][6]-distance[customer][next_customer]/speed)
            self.summaries.append((prefix_mass, suffix_mass, prefix_time, suffix_time,prefix_earliest,suffix_latest))

    def _age_and_last(self, i, j, a, b):
        prefix, suffix = self.routes[i], self.routes[j]
        age = self.summaries[i][2][a]
        previous = prefix[a-1] if a else 0
        if b < len(suffix):
            age += self.distance[previous][suffix[b]]/self.speed+self.summaries[j][3][b]
            return age, suffix[-1]
        return age, previous

    def _window_impossible(self, i, j, a, b):
        prefix,suffix=self.routes[i],self.routes[j]
        previous=prefix[a-1] if a else 0
        earliest=self.summaries[i][4][a]
        if b < len(suffix):
            earliest+=self.distance[previous][suffix[b]]/self.speed
            latest=self.summaries[j][5][b]
        else:
            earliest+=self.distance[previous][0]/self.speed
            latest=self.latest_return
        return earliest > latest+self.time_rounding

    def rejection(self, i, j, a, b):
        """Return a violated necessary condition, or None to call the oracle."""
        left, right = self.summaries[i], self.summaries[j]
        if (left[0][a]+right[1][b] > self.capacity_limit or
                right[0][b]+left[1][a] > self.capacity_limit):
            return 'CAPACITY'
        age_left, last_left = self._age_and_last(i, j, a, b)
        age_right, last_right = self._age_and_last(j, i, b, a)
        if age_left > self.age_limit or age_right > self.age_limit:
            return 'QUALITY_AGE'
        duration_left = age_left+self.distance[last_left][0]/self.speed
        duration_right = age_right+self.distance[last_right][0]/self.speed
        if duration_left > self.duration_limit or duration_right > self.duration_limit:
            return 'DEPOT_DURATION'
        if self._window_impossible(i,j,a,b) or self._window_impossible(j,i,b,a):
            return 'TIME_WINDOW'
        return None
