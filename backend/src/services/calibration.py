from fastapi import HTTPException
from sqlalchemy import func, select

from src.constants.workflow import AssessmentStatus
from src.domain.calibration import records_checksum, solve, validate_trial
from src.models.calibration import TrialRecord, WeightAssessment, WeightIssuance
from src.services.catalog import get_dataset
from src.utils.time import utc_stamp


def record_info(record):
    keys = ('id', 'dataset_id', 'line', 'baseline_id', 'co_mod_ids', 'banned_ids', 'min_gap', 'created_at')
    return {key: getattr(record, key) for key in keys}


def assessment_info(session, assessment):
    issuance_id = session.scalar(
        select(WeightIssuance.id).where(WeightIssuance.assessment_id == assessment.id))
    return {'id': assessment.id, 'dataset_id': assessment.dataset_id, 'version': assessment.version,
            'status': assessment.status, 'record_count': assessment.record_count,
            'records_checksum': assessment.records_checksum, 'created_at': assessment.created_at,
            'feasible': assessment.result['feasible'], 'result': assessment.result,
            'issuance_id': issuance_id}


def issuance_info(issuance):
    keys = ('id', 'assessment_id', 'dataset_id', 'material_weight', 'use_weight', 'created_at')
    return {key: getattr(issuance, key) for key in keys}


def trial_rows(session, dataset_id):
    statement = select(TrialRecord).where(TrialRecord.dataset_id == dataset_id).order_by(TrialRecord.id)
    return session.scalars(statement).all()


def list_trials(session, dataset_id):
    get_dataset(session, dataset_id)
    return [record_info(record) for record in trial_rows(session, dataset_id)]


def compute(session, dataset, actor):
    records = [{'id': record.id, 'line': record.line, 'baseline_id': record.baseline_id,
                'co_mod_ids': record.co_mod_ids, 'banned_ids': record.banned_ids,
                'min_gap': record.min_gap}
               for record in trial_rows(session, dataset.id)]
    if not records:
        raise ValueError('先录入试装记录，再核算共用权重')
    current = select(WeightAssessment).where(WeightAssessment.dataset_id == dataset.id,
                                             WeightAssessment.status == AssessmentStatus.CURRENT)
    for outdated in session.scalars(current):
        outdated.status = AssessmentStatus.STALE
    latest = session.scalar(select(func.coalesce(func.max(WeightAssessment.version), 0))
                            .where(WeightAssessment.dataset_id == dataset.id))
    assessment = WeightAssessment(dataset_id=dataset.id, version=latest + 1,
                                  status=AssessmentStatus.CURRENT, record_count=len(records),
                                  records_checksum=records_checksum(records),
                                  result=solve(dataset.rows, records),
                                  created_by=actor.id, created_at=utc_stamp())
    session.add(assessment)
    session.flush()
    return assessment


def add_trial(session, dataset_id, payload, actor):
    dataset = get_dataset(session, dataset_id)
    values = validate_trial(dataset.rows, payload.line, payload.baseline_id,
                            payload.co_mod_ids, payload.banned_ids, payload.min_gap)
    record = TrialRecord(dataset_id=dataset.id, created_by=actor.id, created_at=utc_stamp(), **values)
    session.add(record)
    session.flush()
    has_result = session.scalar(select(WeightAssessment.id).where(
        WeightAssessment.dataset_id == dataset.id,
        WeightAssessment.status == AssessmentStatus.CURRENT).limit(1))
    # 复核中迟到的试装记录让旧结果失效，立即按含新记录的全量台账重算。
    recomputed = compute(session, dataset, actor) if has_result else None
    session.commit()
    return record, recomputed


def compute_assessment(session, dataset_id, actor):
    dataset = get_dataset(session, dataset_id)
    assessment = compute(session, dataset, actor)
    session.commit()
    return assessment


def current_assessment(session, dataset_id):
    get_dataset(session, dataset_id)
    statement = (select(WeightAssessment)
                 .where(WeightAssessment.dataset_id == dataset_id,
                        WeightAssessment.status == AssessmentStatus.CURRENT)
                 .order_by(WeightAssessment.id.desc()).limit(1))
    assessment = session.scalar(statement)
    if assessment is None:
        raise LookupError('该台账还没有权重核算结果')
    return assessment


def assessment_history(session, dataset_id):
    get_dataset(session, dataset_id)
    statement = (select(WeightAssessment).where(WeightAssessment.dataset_id == dataset_id)
                 .order_by(WeightAssessment.id.desc()).limit(50))
    return session.scalars(statement).all()


def issue(session, assessment_id, actor):
    assessment = session.get(WeightAssessment, assessment_id)
    if assessment is None:
        raise LookupError('找不到权重核算')
    existing = session.scalar(
        select(WeightIssuance).where(WeightIssuance.assessment_id == assessment_id))
    if existing is not None:
        return existing, False
    if assessment.status != AssessmentStatus.CURRENT:
        raise HTTPException(409, '该核算结果已失效，请按最新核算签发')
    suggested = assessment.result.get('suggested')
    if not assessment.result['feasible'] or suggested is None:
        raise HTTPException(409, '两线试装记录合算无解，请先处理冲突记录再核算')
    issuance = WeightIssuance(assessment_id=assessment.id, dataset_id=assessment.dataset_id,
                              material_weight=suggested['material_weight'],
                              use_weight=suggested['use_weight'],
                              created_by=actor.id, created_at=utc_stamp())
    session.add(issuance)
    session.commit()
    return issuance, True


def latest_issuance(session, dataset_id):
    statement = (select(WeightIssuance).where(WeightIssuance.dataset_id == dataset_id)
                 .order_by(WeightIssuance.id.desc()).limit(1))
    return session.scalar(statement)
