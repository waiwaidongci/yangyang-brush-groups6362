"""两条植毛线共用一对毛料、用途失配权重的核算。

每条试装记录给出基准束、可共模束、禁共模束和最小差值。按当批原尺度
（当批台账的均值与总体标准差标准化）计算混合距离，要求每个可共模束
比每个禁共模束至少近最小差值，得到关于（毛料权重, 用途权重）的线性
不等式。全部记录与原权重上下限的交集即完整可行范围（凸多边形）。
两线合算无解时给出条数最少的冲突记录；签发取范围内离原权重最近的一对。
"""
import hashlib
import json
from itertools import combinations

from .clustering import MixedData, mismatch_pair, numeric_cost
from .project import SETTINGS

_GAMMA = next(item for item in SETTINGS if item[0] == 'category_weight')
ANCHOR_WEIGHT = float(_GAMMA[2])  # 原权重：过去毛料与用途共用的失配权重
WEIGHT_MIN = float(_GAMMA[3])  # 原权重下限
WEIGHT_MAX = float(_GAMMA[4])  # 原权重上限
LINES = (1, 2)
EPS = 1e-9


def validate_trial(rows, line, baseline_id, co_mod_ids, banned_ids, min_gap):
    if line not in LINES:
        raise ValueError('线别须为 1 或 2（两条植毛线）')
    ids = {row['id'] for row in rows}
    if baseline_id not in ids:
        raise ValueError(f'基准束不在当批台账：{baseline_id}')
    for label, values in (('可共模束', co_mod_ids), ('禁共模束', banned_ids)):
        if len(set(values)) != len(values):
            raise ValueError(f'{label}存在重复编号')
        missing = [value for value in values if value not in ids]
        if missing:
            raise ValueError(f'{label}不在当批台账：' + '、'.join(missing))
    if baseline_id in co_mod_ids or baseline_id in banned_ids:
        raise ValueError('基准束不能同时列为可共模束或禁共模束')
    if set(co_mod_ids) & set(banned_ids):
        raise ValueError('可共模束与禁共模束不能重叠')
    return {'line': line, 'baseline_id': baseline_id, 'co_mod_ids': list(co_mod_ids),
            'banned_ids': list(banned_ids), 'min_gap': float(min_gap)}


def halfplanes(data, index_of, record):
    """把一条试装记录转成线性不等式 am·毛料权重 + au·用途权重 ≤ b。"""
    base = data.points[index_of[record['baseline_id']]]
    planes = []
    for co_id in record['co_mod_ids']:
        co = data.points[index_of[co_id]]
        co_material, co_use = mismatch_pair(base, co)
        co_numeric = numeric_cost(base, co)
        for banned_id in record['banned_ids']:
            banned = data.points[index_of[banned_id]]
            banned_material, banned_use = mismatch_pair(base, banned)
            planes.append(((co_material - banned_material, co_use - banned_use),
                           numeric_cost(base, banned) - co_numeric - record['min_gap']))
    return planes


def clip_halfplane(polygon, plane):
    (am, au), bound = plane
    if abs(am) <= EPS and abs(au) <= EPS:
        return polygon if bound >= -EPS else []

    def offset(point):
        return am * point[0] + au * point[1] - bound

    clipped = []
    for index, current in enumerate(polygon):
        following = polygon[(index + 1) % len(polygon)]
        head, tail = offset(current), offset(following)
        if head <= EPS:
            clipped.append(current)
        if (head <= EPS) != (tail <= EPS):
            ratio = head / (head - tail)
            clipped.append((current[0] + ratio * (following[0] - current[0]),
                            current[1] + ratio * (following[1] - current[1])))
    deduped = []
    for point in clipped:
        if not deduped or abs(point[0] - deduped[-1][0]) > EPS or abs(point[1] - deduped[-1][1]) > EPS:
            deduped.append(point)
    if (len(deduped) > 1 and abs(deduped[0][0] - deduped[-1][0]) <= EPS
            and abs(deduped[0][1] - deduped[-1][1]) <= EPS):
        deduped.pop()
    return deduped


def feasible_polygon(planes, low=WEIGHT_MIN, high=WEIGHT_MAX):
    """原权重上下限与全部不等式的交集；为空返回 None。"""
    polygon = [(low, low), (high, low), (high, high), (low, high)]
    for plane in planes:
        polygon = clip_halfplane(polygon, plane)
        if not polygon:
            return None
    return polygon


def closest_on_segment(point, start, end):
    span = (end[0] - start[0], end[1] - start[1])
    length2 = span[0] ** 2 + span[1] ** 2
    ratio = 0.0
    if length2:
        ratio = max(0.0, min(1.0, ((point[0] - start[0]) * span[0]
                                   + (point[1] - start[1]) * span[1]) / length2))
    return (start[0] + ratio * span[0], start[1] + ratio * span[1])


def closest_to_anchor(planes, polygon):
    """可行范围内离原权重最近的一对；原权重已在范围内时取原权重。"""
    anchor = (ANCHOR_WEIGHT, ANCHOR_WEIGHT)
    if all(am * anchor[0] + au * anchor[1] <= bound + EPS for (am, au), bound in planes):
        return anchor
    best = None
    for index, start in enumerate(polygon):
        candidate = closest_on_segment(anchor, start, polygon[(index + 1) % len(polygon)])
        distance2 = (candidate[0] - anchor[0]) ** 2 + (candidate[1] - anchor[1]) ** 2
        if best is None or distance2 < best[0]:
            best = (distance2, candidate)
    return best[1]


def minimal_conflicts(items):
    """两线合算无解时条数最少的冲突记录。二维凸集按 Helly 定理，最少冲突不超过 3 条。"""
    for size in range(1, min(3, len(items)) + 1):
        for combo in combinations(items, size):
            planes = [plane for _, record_planes in combo for plane in record_planes]
            if feasible_polygon(planes) is None:
                return [record for record, _ in combo]
    return [record for record, _ in items]


def records_checksum(records):
    payload = [{key: record[key] for key in
                ('id', 'line', 'baseline_id', 'co_mod_ids', 'banned_ids', 'min_gap')}
               for record in records]
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()
    return hashlib.sha256(encoded).hexdigest()


def solve(rows, records):
    """按当批原尺度核算两线共用权重的完整可行范围。"""
    data = MixedData.from_rows(rows)
    index_of = {row['id']: index for index, row in enumerate(rows)}
    items = [(record, halfplanes(data, index_of, record)) for record in records]
    planes = [plane for _, record_planes in items for plane in record_planes]
    polygon = feasible_polygon(planes)
    report = {
        'feasible': polygon is not None,
        'bounds': {'min': WEIGHT_MIN, 'max': WEIGHT_MAX},
        'anchor': {'material_weight': ANCHOR_WEIGHT, 'use_weight': ANCHOR_WEIGHT},
        'record_count': len(records),
        'constraint_count': len(planes),
        'lines': [{'line': line,
                   'records': sum(record['line'] == line for record in records),
                   'constraints': sum(len(record_planes) for record, record_planes in items
                                      if record['line'] == line)}
                  for line in LINES],
        'region': None,
        'suggested': None,
        'conflicts': [],
    }
    if polygon is None:
        report['conflicts'] = [
            {'record_id': record['id'], 'line': record['line'], 'baseline_id': record['baseline_id']}
            for record in minimal_conflicts(items)]
    else:
        material_axis = [point[0] for point in polygon]
        use_axis = [point[1] for point in polygon]
        report['region'] = {
            'vertices': [[round(point[0], 8), round(point[1], 8)] for point in polygon],
            'material_weight_range': [round(min(material_axis), 8), round(max(material_axis), 8)],
            'use_weight_range': [round(min(use_axis), 8), round(max(use_axis), 8)],
        }
        material, use = closest_to_anchor(planes, polygon)
        report['suggested'] = {'material_weight': round(material, 8), 'use_weight': round(use, 8)}
    return report
