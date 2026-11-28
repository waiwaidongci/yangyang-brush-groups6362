import json

from sqlalchemy import func, select

from migrations.bootstrap import bootstrap
from src.config.database import Session
from src.constants.workflow import Role
from src.domain.project import SPEC, demo_rows
from src.domain.fixtures import DEMO_TRIALS
from src.models.account import Account
from src.models.calibration import TrialRecord
from src.models.dataset import Dataset
from src.services.catalog import add_dataset
from src.utils.security import hash_password
from src.utils.time import utc_stamp


def seed():
    with Session.begin() as session:
        owner = None
        for role in Role:
            email = f'{role.value}@demo.local'
            account = session.scalar(select(Account).where(Account.email == email))
            if account is None:
                account = Account(email=email, role=role, password_hash=hash_password('Demo-2611!'))
                session.add(account)
                session.flush()
            if role == Role.ADMIN:
                owner = account.id
        name = SPEC['dataset_name']
        dataset = session.scalar(select(Dataset).where(Dataset.name == name))
        if not dataset:
            dataset = add_dataset(session, name, demo_rows(), owner)
        if not session.scalar(select(TrialRecord.id).where(TrialRecord.dataset_id == dataset.id).limit(1)):
            created_at = utc_stamp()
            for trial in DEMO_TRIALS:
                session.add(TrialRecord(dataset_id=dataset.id, created_by=owner,
                                        created_at=created_at, **trial))
        return {'accounts': session.scalar(select(func.count()).select_from(Account)),
                'datasets': session.scalar(select(func.count()).select_from(Dataset)),
                'demo_rows': len(dataset.rows), 'checksum': dataset.checksum}


if __name__ == '__main__':
    bootstrap()
    print(json.dumps(seed(), ensure_ascii=False))
