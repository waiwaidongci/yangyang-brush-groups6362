from fastapi import APIRouter, Response

from src.controllers.dependencies import Actor, Admin, Db, Writer
from src.schemas.calibration import TrialCreate
from src.services import calibration

router = APIRouter(prefix='/datasets')
assessments_router = APIRouter(prefix='/assessments')


@router.get('/{dataset_id}/trials')
def trials(dataset_id: int, session: Db, actor: Actor):
    return calibration.list_trials(session, dataset_id)


@router.post('/{dataset_id}/trials', status_code=201)
def add_trial(dataset_id: int, payload: TrialCreate, session: Db, actor: Writer):
    record, recomputed = calibration.add_trial(session, dataset_id, payload, actor)
    return {'record': calibration.record_info(record),
            'recomputed': calibration.assessment_info(session, recomputed) if recomputed else None}


@router.get('/{dataset_id}/assessment')
def current_assessment(dataset_id: int, session: Db, actor: Actor):
    return calibration.assessment_info(session, calibration.current_assessment(session, dataset_id))


@router.post('/{dataset_id}/assessment', status_code=201)
def compute_assessment(dataset_id: int, session: Db, actor: Writer):
    assessment = calibration.compute_assessment(session, dataset_id, actor)
    return calibration.assessment_info(session, assessment)


@router.get('/{dataset_id}/assessments')
def assessments(dataset_id: int, session: Db, actor: Actor):
    return [calibration.assessment_info(session, item)
            for item in calibration.assessment_history(session, dataset_id)]


@router.get('/{dataset_id}/issuance')
def issuance(dataset_id: int, session: Db, actor: Actor):
    found = calibration.latest_issuance(session, dataset_id)
    if found is None:
        raise LookupError('该台账还没有签发的权重')
    return calibration.issuance_info(found)


@assessments_router.post('/{assessment_id}/issue')
def issue(assessment_id: int, response: Response, session: Db, actor: Admin):
    issuance, created = calibration.issue(session, assessment_id, actor)
    response.status_code = 201 if created else 200
    return {**calibration.issuance_info(issuance), 'created': created}
