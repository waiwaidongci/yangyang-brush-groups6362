from pydantic import BaseModel, ConfigDict, Field


class TrialCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    line: int = Field(ge=1, le=2)
    baseline_id: str = Field(min_length=1, max_length=64)
    co_mod_ids: list[str] = Field(min_length=1, max_length=50)
    banned_ids: list[str] = Field(min_length=1, max_length=50)
    min_gap: float = Field(ge=0, le=1000, allow_inf_nan=False)
