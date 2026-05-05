from pydantic import BaseModel, ConfigDict


class LookupRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str


class TumorTypeRead(LookupRead):
    is_active: bool
    description: str | None = None


class WhoGradeRead(LookupRead):
    numeric_grade: int | None = None
    description: str | None = None


class ModalityRead(LookupRead):
    pass


class StudyArmRead(LookupRead):
    ai_visible: bool
    description: str | None = None


class AssignmentStatusRead(LookupRead):
    pass
