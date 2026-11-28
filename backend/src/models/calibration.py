from sqlalchemy import JSON, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from src.config.database import Base


class TrialRecord(Base):
    """一条首件试装记录：基准束、可共模束、禁共模束和最小差值。"""

    __tablename__ = 'trial_records'

    id: Mapped[int] = mapped_column(primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey('datasets.id'), index=True)
    line: Mapped[int] = mapped_column(Integer)
    baseline_id: Mapped[str] = mapped_column(String(64))
    co_mod_ids: Mapped[list] = mapped_column(JSON)
    banned_ids: Mapped[list] = mapped_column(JSON)
    min_gap: Mapped[float] = mapped_column(Float)
    created_by: Mapped[int] = mapped_column(ForeignKey('accounts.id'))
    created_at: Mapped[str] = mapped_column(String(32))


class WeightAssessment(Base):
    """一次两线共用权重核算；迟到试装记录会让旧结果失效并重算出新版本。"""

    __tablename__ = 'weight_assessments'

    id: Mapped[int] = mapped_column(primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey('datasets.id'), index=True)
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), index=True)
    record_count: Mapped[int] = mapped_column(Integer)
    records_checksum: Mapped[str] = mapped_column(String(64))
    result: Mapped[dict] = mapped_column(JSON)
    created_by: Mapped[int] = mapped_column(ForeignKey('accounts.id'))
    created_at: Mapped[str] = mapped_column(String(32))


class WeightIssuance(Base):
    """一次权重签发；每次核算最多签发一次，重试不重复签发。"""

    __tablename__ = 'weight_issuances'

    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey('weight_assessments.id'), unique=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey('datasets.id'), index=True)
    material_weight: Mapped[float] = mapped_column(Float)
    use_weight: Mapped[float] = mapped_column(Float)
    created_by: Mapped[int] = mapped_column(ForeignKey('accounts.id'))
    created_at: Mapped[str] = mapped_column(String(32))
