"""Generate the cost-preserving comparison kernel from Round35's exact source."""

from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / 'round35/pilot01/native/regret.cpp'


def generate(output):
    code = BASE.read_text(encoding='utf-8')
    changes = {
        'Route cached_route;': 'bool valid = false;',
        'cached_route = route;': 'valid = true;',
        'if (proxy->cached_route != route) proxy->prepare(e, route);':
            'if (!proxy->valid) proxy->prepare(e, route);',
        'auto& r = routes[best.route];':
            'if (e.physical) (*e.cache)[best.route].valid = false;\n        auto& r = routes[best.route];',
        '    std::vector<FixedDeparture> prefix_cache(e.physical ? customers : 0);\n    e.cache = &prefix_cache;\n': '',
        '    if (regret) {\n        Route pending=mask;':
            '    std::vector<FixedDeparture> prefix_cache(e.physical ? rebuilt.size() + mask.size() : 0);\n'
            '    e.cache = &prefix_cache;\n    if (regret) {\n        Route pending=mask;',
        '''        const auto end = std::lower_bound(wait.begin() + pos + 1, wait.end(), threshold) - wait.begin() - 1;
        const double mass_delay = threshold * (mass[end] - mass[pos]) - (mass_wait[end] - mass_wait[pos]);''':
            '''        double mass_delay = 0.;
        if (wait.back() == 0.) {
            mass_delay = std::max(0., threshold) * (mass.back() - mass[pos]);
        } else {
            const auto end = std::lower_bound(wait.begin() + pos + 1, wait.end(), threshold) - wait.begin() - 1;
            mass_delay = threshold * (mass[end] - mass[pos]) - (mass_wait[end] - mass_wait[pos]);
        }''',
    }
    for old, new in changes.items():
        if code.count(old) != 1:
            raise ValueError(f'Frozen cost experiment boundary was changed: {old}')
        code = code.replace(old, new)
    output.write_text(code, encoding='utf-8')
