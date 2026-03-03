from datetime import date, datetime, time

from pydantic import BaseModel, Field

from .models import (
    AttendanceStatus,
    ProgressItemType,
    UserRole,
    WorkflowChecklistItemKind,
    WorkflowUnitStatus,
    WorkflowUnitType,
)


class ClassroomCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    subject: str | None = None
    level: str | None = None
    teacher_user_id: int | None = None


class ClassroomOut(BaseModel):
    id: int
    name: str
    subject: str | None
    level: str | None
    is_archived: bool = False

    model_config = {"from_attributes": True}


class StudentOut(BaseModel):
    id: int
    class_id: int
    student_code: str
    external_id: str | None
    full_name: str
    birth_date: date | None

    model_config = {"from_attributes": True}


class SessionCreate(BaseModel):
    session_date: date
    start_time: time | None = None
    end_time: time | None = None
    note: str | None = None


class SessionOut(BaseModel):
    id: int
    class_id: int
    session_date: date
    start_time: time | None
    end_time: time | None
    note: str | None

    model_config = {"from_attributes": True}


class SessionUpdate(BaseModel):
    session_date: date | None = None
    start_time: time | None = None
    end_time: time | None = None
    note: str | None = None


class AttendanceIn(BaseModel):
    student_id: int
    status: AttendanceStatus
    minutes_late: int = 0
    comment: str | None = None


class AttendanceOut(BaseModel):
    id: int
    session_id: int
    student_id: int
    status: AttendanceStatus
    minutes_late: int
    comment: str | None

    model_config = {"from_attributes": True}


class ProgressItemIn(BaseModel):
    item_type: ProgressItemType
    heading: str
    content: str | None = None
    position: int = 0


class ProgressItemOut(BaseModel):
    id: int
    session_id: int
    item_type: ProgressItemType
    heading: str
    content: str | None
    position: int

    model_config = {"from_attributes": True}


class ExtractionResponse(BaseModel):
    upload_id: int
    confidence: float
    lesson_headings: list[str]
    activities: list[str]
    exercises: list[str]
    raw_text: str
    provider: str
    model: str | None = None
    fallback_reason: str | None = None


class ConfirmExtractionIn(BaseModel):
    items: list[ProgressItemIn]


class QuickSubmitOut(BaseModel):
    session_id: int
    class_id: int
    session_date: date
    start_time: time | None
    end_time: time | None
    absent_students: int
    lesson_headings_count: int
    activities_count: int
    exercises_count: int
    provider: str
    model: str | None = None
    fallback_reason: str | None = None


class ExamCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    exam_date: date
    max_score: float = Field(gt=0)
    weight: float = Field(default=1.0, gt=0)


class ExamOut(BaseModel):
    id: int
    class_id: int
    title: str
    exam_date: date
    max_score: float
    weight: float
    is_archived: bool = False

    model_config = {"from_attributes": True}


class ExamUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    exam_date: date | None = None
    max_score: float | None = Field(default=None, gt=0)
    weight: float | None = Field(default=None, gt=0)


class ExamResultOut(BaseModel):
    student_id: int
    student_code: str
    full_name: str
    score: float
    note: str | None
    teacher_comment: str | None


class OwnerBootstrapIn(BaseModel):
    email: str
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=255)


class LoginIn(BaseModel):
    email: str
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: str


class UserCreate(BaseModel):
    email: str
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=255)
    role: UserRole = UserRole.TEACHER


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: UserRole
    is_active: bool
    failed_login_attempts: int = 0
    locked_until: datetime | None = None

    model_config = {"from_attributes": True}


class UserStatusUpdateIn(BaseModel):
    is_active: bool


class PasswordResetIn(BaseModel):
    new_password: str = Field(min_length=8, max_length=128)


class PasswordChangeIn(BaseModel):
    current_password: str = Field(min_length=8, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class InviteSendIn(BaseModel):
    temporary_password: str | None = Field(default=None, min_length=8, max_length=128)
    app_url: str | None = Field(default=None, max_length=500)


class InviteSendOut(BaseModel):
    sent: bool
    to_email: str
    app_url: str
    included_temporary_password: bool


class AuditLogOut(BaseModel):
    id: int
    user_id: int | None
    action: str
    entity_type: str
    entity_id: int | None
    class_id: int | None
    details: dict | None
    created_at: str


class ExportArtifactOut(BaseModel):
    id: int
    class_id: int
    export_type: str
    file_name: str
    file_size: int
    created_by_user_id: int | None
    created_at: str


class WorkflowSessionStartIn(BaseModel):
    absent_student_ids: list[int] = Field(default_factory=list)


class WorkflowSessionEndIn(BaseModel):
    session_date: date | None = None
    start_time: time | None = None
    end_time: time | None = None
    absent_student_ids: list[int] | None = None
    note: str | None = None


class WorkflowToggleItemIn(BaseModel):
    checked: bool


class WorkflowChecklistItemOut(BaseModel):
    id: int
    unit_id: int
    parent_item_id: int | None
    item_kind: WorkflowChecklistItemKind
    title: str
    position: int
    depth: int
    is_completed: bool
    completed_session_id: int | None
    completed_at: datetime | None
    children: list["WorkflowChecklistItemOut"] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class WorkflowUnitOut(BaseModel):
    id: int
    class_id: int
    unit_type: WorkflowUnitType
    status: WorkflowUnitStatus
    title: str
    planned_hours: float | None
    document_name: str | None
    created_at: datetime
    closed_at: datetime | None
    progress_total: int = 0
    progress_done: int = 0
    checklist: list[WorkflowChecklistItemOut] = Field(default_factory=list)


class WorkflowSessionOut(BaseModel):
    id: int
    class_id: int
    unit_id: int | None
    session_date: date
    start_time: time | None
    end_time: time | None
    note: str | None
    absent_count: int = 0
    absent_student_ids: list[int] = Field(default_factory=list)
    checked_items_count: int = 0

    model_config = {"from_attributes": True}


class WorkflowCalendarEventOut(BaseModel):
    session_id: int
    class_id: int
    unit_id: int | None
    unit_title: str | None
    unit_type: WorkflowUnitType | None
    session_date: date
    start_time: time | None
    end_time: time | None
    absent_count: int
    absent_student_ids: list[int] = Field(default_factory=list)
    checked_items_count: int
    checked_items: list[str] = Field(default_factory=list)
    note: str | None = None


class WorkflowWorkspaceOut(BaseModel):
    class_id: int
    active_unit: WorkflowUnitOut | None = None
    closed_units: list[WorkflowUnitOut] = Field(default_factory=list)
    active_session: WorkflowSessionOut | None = None
    recent_sessions: list[WorkflowSessionOut] = Field(default_factory=list)


WorkflowChecklistItemOut.model_rebuild()
