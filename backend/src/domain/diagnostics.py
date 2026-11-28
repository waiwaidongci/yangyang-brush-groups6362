from dataclasses import dataclass

from .clustering import group_members, mismatch_pair, numeric_cost
from .schema import CATEGORIES, DIMENSIONS


@dataclass(frozen=True)
class Member:
    index: int
    group: int
    alternative: int
    numeric_cost: float
    mismatch_fields: tuple[str, ...]
    categorical_cost: float
    distance: float
    alternative_distance: float
    margin: float
    boundary: bool

    @property
    def needs_review(self):
        return self.boundary or bool(self.mismatch_fields)


def assess_members(data, trial, weights, margin_threshold):
    members = []
    for index, (point, group) in enumerate(zip(data.points, trial.labels)):
        numeric = [numeric_cost(point, center) for center in trial.centers]
        distances = []
        for cost, center in zip(numeric, trial.centers):
            material, use = mismatch_pair(point, center)
            distances.append(cost + weights[0] * material + weights[1] * use)
        alternative = min((candidate for candidate in range(len(distances)) if candidate != group),
                          key=distances.__getitem__)
        assigned_dist, alternate_dist = distances[group], distances[alternative]
        denominator = max(assigned_dist, alternate_dist)
        margin = (alternate_dist - assigned_dist) / denominator if denominator else 0.0
        flags = mismatch_pair(point, trial.centers[group])
        mismatch_fields = tuple(key for key, flag in zip(CATEGORIES, flags) if flag)
        categorical = weights[0] * flags[0] + weights[1] * flags[1]
        members.append(Member(index, group, alternative, numeric[group], mismatch_fields,
                              categorical, assigned_dist, alternate_dist, margin,
                              margin <= margin_threshold))
    return members


def display_group_codes(rows, trial):
    groups = group_members(trial.labels, len(trial.centers))
    ordered = sorted(range(len(groups)), key=lambda group: rows[groups[group][0]]['id'])
    return {group: f'G{order:02d}' for order, group in enumerate(ordered, 1)}


def warnings_for(data, trial, trials, members):
    warnings = []
    constants = [DIMENSIONS[key][0] for key, scale in zip(DIMENSIONS, data.scale) if not scale]
    if constants:
        warnings.append('下列尺寸或根数列为常量，未贡献距离：' + '、'.join(constants) + '。')
    if not trial.converged:
        warnings.append('选中的起点未达到稳定分配，请核对备选组；可增加起点数或调整候选组数后重算。')
    if max(item.objective for item in trials) - trial.objective > 1e-8:
        warnings.append('不同起点产生了不同目标值，已采用最低目标值对应的分组。')
    sizes = group_members(trial.labels, len(trial.centers))
    if any(len(group) <= 2 for group in sizes):
        warnings.append('存在仅含 1–2 束的小组，请单独试装并核实是否需要独立备模。')
    if any(member.needs_review for member in members):
        warnings.append('先核对边界或类别失配刷束，再安排同组换模首件试装。')
    return warnings
