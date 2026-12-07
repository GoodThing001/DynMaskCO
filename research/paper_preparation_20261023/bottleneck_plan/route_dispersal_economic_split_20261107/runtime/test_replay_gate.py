"""Artificial 608-trigger gate aggregation with zero model or instance access."""
from phase_a_replay import summarize


def test_gate():
    rows = []
    for index in range(38):
        case = ('rc' if index < 15 else 'r') + str(101 + index)
        geo = 'RC' if index < 15 else 'R'
        for seed in (8200, 8201):
            for ordinal in range(1, 9):
                for arm in ('M', 'J'):
                    rows.append(dict(case=case, geometry=geo, seed=seed,
                        ordinal=ordinal, arm=arm, accepted=True, truncated=False,
                        improvement_U=12. if arm == 'M' and geo == 'RC' else 1.,
                        depot_saving_km=12. if arm == 'M' and geo == 'RC' else 0.))
    result = summarize(rows)
    assert result['decision'] == 'PROCEED_STAGE_B'
    assert result['by_geometry']['RC']['M_ge5_cases'] == 15
    rows[0]['improvement_U'] = 0.
    assert summarize(rows)['opportunities'] == 1216
    try:
        summarize(rows[:-1])
    except ValueError as exc:
        assert 'paired replay opportunity count' in str(exc)
    else:
        raise AssertionError('incomplete replay must not pass')


if __name__ == '__main__':
    test_gate()
    print('PASS_DISPERSAL_REPLAY_GATE')
