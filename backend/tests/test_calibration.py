"""两线共用失配权重核算的领域校验。

数值列取常量时标准化值为 0，混合距离只剩类别失配项，便于手工核对。
"""
from src.domain.calibration import (ANCHOR_WEIGHT, WEIGHT_MAX, WEIGHT_MIN, closest_to_anchor,
                                    feasible_polygon, minimal_conflicts, solve, validate_trial)


def make_rows():
    specs = [('A', 'X', 'P'), ('B', 'X', 'Q'), ('C', 'Y', 'P'),
             ('D', 'X', 'P'), ('E', 'Y', 'Q'), ('F', 'X', 'P')]
    return [{'id': key, 'bristle_length_mm': 20.0, 'bundle_diameter_mm': 3.0, 'bristle_count': 100,
             'material': material, 'process_use': use} for key, material, use in specs]


def record(key, line, baseline, co_mod, banned, gap):
    return {'id': key, 'line': line, 'baseline_id': baseline,
            'co_mod_ids': co_mod, 'banned_ids': banned, 'min_gap': gap}


def test_box_only_region_is_the_original_weight_bounds():
    polygon = feasible_polygon([])
    assert polygon == [(WEIGHT_MIN, WEIGHT_MIN), (WEIGHT_MAX, WEIGHT_MIN),
                       (WEIGHT_MAX, WEIGHT_MAX), (WEIGHT_MIN, WEIGHT_MAX)]


def test_planes_can_empty_the_region():
    assert feasible_polygon([((1.0, 0.0), 0.05)]) is None  # 毛料权重 ≤ 0.05，低于下限 0.1
    assert feasible_polygon([((-1.0, 0.0), -10.5)]) is None  # 毛料权重 ≥ 10.5，高于上限 10
    assert feasible_polygon([((0.0, 0.0), -0.1)]) is None  # 0 ≤ -0.1，记录自相矛盾
    assert feasible_polygon([((1.0, -1.0), -0.2), ((-1.0, 1.0), -0.2)]) is None  # 互相矛盾


def test_closest_pair_stays_at_anchor_when_feasible():
    polygon = feasible_polygon([((1.0, -1.0), 5.0)])
    assert closest_to_anchor([((1.0, -1.0), 5.0)], polygon) == (ANCHOR_WEIGHT, ANCHOR_WEIGHT)


def test_closest_pair_projects_onto_the_region():
    planes = [((1.0, -1.0), -0.2)]  # 用途权重 − 毛料权重 ≥ 0.2
    polygon = feasible_polygon(planes)
    material, use = closest_to_anchor(planes, polygon)
    assert (round(material, 8), round(use, 8)) == (ANCHOR_WEIGHT - 0.1, ANCHOR_WEIGHT + 0.1)


def test_solve_reports_full_region_and_suggested_pair():
    # 可共模束 B 只差用途、禁共模束 C 只差毛料，最小差值 0.2 → 毛料权重 − 用途权重 ≥ 0.2
    report = solve(make_rows(), [record(1, 1, 'A', ['B'], ['C'], 0.2)])
    assert report['feasible'] is True
    assert report['constraint_count'] == 1
    assert report['bounds'] == {'min': WEIGHT_MIN, 'max': WEIGHT_MAX}
    assert report['region']['material_weight_range'] == [round(WEIGHT_MIN + 0.2, 8), WEIGHT_MAX]
    assert report['region']['use_weight_range'] == [WEIGHT_MIN, round(WEIGHT_MAX - 0.2, 8)]
    assert len(report['region']['vertices']) == 3
    assert report['suggested'] == {'material_weight': ANCHOR_WEIGHT + 0.1,
                                   'use_weight': ANCHOR_WEIGHT - 0.1}


def test_solve_reports_minimum_conflicting_records():
    records = [record(1, 1, 'A', ['B'], ['C'], 0.2),  # 毛料权重 − 用途权重 ≥ 0.2
               record(2, 2, 'A', ['C'], ['B'], 0.2),  # 用途权重 − 毛料权重 ≥ 0.2
               record(3, 1, 'A', ['D'], ['E'], 0.0)]  # 与谁都不冲突
    report = solve(make_rows(), records)
    assert report['feasible'] is False
    assert report['region'] is None and report['suggested'] is None
    assert [item['record_id'] for item in report['conflicts']] == [1, 2]
    assert {item['line'] for item in report['conflicts']} == {1, 2}


def test_single_self_contradicting_record_is_the_minimum_conflict():
    # D 与 F 毛料、用途、尺寸全同：可共模束不可能比禁共模束更近 0.1
    report = solve(make_rows(), [record(7, 2, 'A', ['D'], ['F'], 0.1),
                                 record(8, 1, 'A', ['B'], ['C'], 0.2)])
    assert report['feasible'] is False
    assert [item['record_id'] for item in report['conflicts']] == [7]


def test_minimal_conflicts_returns_the_smallest_subset():
    items = [(record(1, 1, 'A', ['B'], ['C'], 0.2), [((1.0, -1.0), -0.2)]),
             (record(2, 2, 'A', ['C'], ['B'], 0.2), [((-1.0, 1.0), -0.2)]),
             (record(3, 1, 'A', ['D'], ['E'], 0.0), [((1.0, 1.0), 15.0)])]
    assert [item['id'] for item in minimal_conflicts(items)] == [1, 2]


def test_validate_trial_checks_the_batch_roster():
    rows = make_rows()
    checked = validate_trial(rows, 2, 'A', ['B'], ['C'], 0.1)
    assert checked['line'] == 2 and checked['min_gap'] == 0.1
    for payload, fragment in (
            ((3, 'A', ['B'], ['C'], 0.1), '线别'),
            (('1', 'A', ['B'], ['C'], 0.1), '线别'),
            ((2, 'ZZ', ['B'], ['C'], 0.1), '基准束不在当批台账'),
            ((2, 'A', ['B', 'B'], ['C'], 0.1), '重复'),
            ((2, 'A', ['ZZ'], ['C'], 0.1), '可共模束不在当批台账'),
            ((2, 'A', ['B'], ['ZZ'], 0.1), '禁共模束不在当批台账'),
            ((2, 'A', ['A'], ['C'], 0.1), '基准束不能同时'),
            ((2, 'A', ['B'], ['B'], 0.1), '不能重叠')):
        try:
            validate_trial(rows, *payload)
        except ValueError as error:
            assert fragment in str(error), (fragment, error)
        else:
            raise AssertionError(f'应当拒绝：{payload}')
