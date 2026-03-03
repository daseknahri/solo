from datetime import date, datetime, time
from enum import Enum

from sqlalchemy import JSON, Boolean, Date, DateTime, Enum as SQLEnum, Float, ForeignKey, Integer, String, Text, Time, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class AttendanceStatus(str, Enum):
    PRESENT = "present"
    ABSENT = "absent"
    LATE = "late"
    EXCUSED = "excused"


class ProgressItemType(str, Enum):
    LESSON = "lesson"
    ACTIVITY = "activity"
    EXERCISE = "exercise"


class WorkflowUnitType(str, Enum):
    CHAPTER = "chapter"
    EXERCISE_SERIES = "exercise_series"
    EXAM = "exam"
    EXAM_CORRECTION = "exam_correction"


class WorkflowUnitStatus(str, Enum):
    ACTIVE = "active"
    CLOSED = "closed"


class WorkflowChecklistItemKind(str, Enum):
    CHAPTER = "chapter"
    SECTION = "section"
    SUBSECTION = "subsection"
    PROPERTY = "property"
    DEFINITION = "definition"
    EXAMPLE = "example"
    EXERCISE = "exercise"
    SUPERVISION = "supervision"
    CORRECTION = "correction"
    OTHER = "other"


class UserRole(str, Enum):
    OWNER = "owner"
    TEACHER = "teacher"


class Classroom(Base):
    __tablename__ = "classes"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    subject: Mapped[str | None] = mapped_column(String(255), nullable=True)
    level: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    students: Mapped[list["Student"]] = relationship(back_populates="classroom", cascade="all, delete-orphan")
    sessions: Mapped[list["ClassSession"]] = relationship(back_populates="classroom", cascade="all, delete-orphan")
    exams: Mapped[list["Exam"]] = relationship(back_populates="classroom", cascade="all, delete-orphan")
    workflow_units: Mapped[list["WorkflowUnit"]] = relationship(back_populates="classroom", cascade="all, delete-orphan")
    access_entries: Mapped[list["ClassAccess"]] = relationship(back_populates="classroom", cascade="all, delete-orphan")
    archive_state: Mapped["ClassArchiveState | None"] = relationship(
        back_populates="classroom",
        cascade="all, delete-orphan",
        uselist=False,
    )


class Student(Base):
    __tablename__ = "students"
    __table_args__ = (UniqueConstraint("class_id", "student_code", name="uq_class_student_code"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), index=True)
    student_code: Mapped[str] = mapped_column(String(64), index=True)
    external_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    full_name: Mapped[str] = mapped_column(String(255))
    birth_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    classroom: Mapped["Classroom"] = relationship(back_populates="students")
    attendance_records: Mapped[list["AttendanceRecord"]] = relationship(back_populates="student", cascade="all, delete-orphan")
    exam_results: Mapped[list["ExamResult"]] = relationship(back_populates="student", cascade="all, delete-orphan")


class ClassSession(Base):
    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), index=True)
    unit_id: Mapped[int | None] = mapped_column(ForeignKey("workflow_units.id", ondelete="SET NULL"), index=True, nullable=True)
    session_date: Mapped[date] = mapped_column(Date)
    start_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    end_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    classroom: Mapped["Classroom"] = relationship(back_populates="sessions")
    unit: Mapped["WorkflowUnit | None"] = relationship(back_populates="sessions")
    attendance_records: Mapped[list["AttendanceRecord"]] = relationship(back_populates="session", cascade="all, delete-orphan")
    uploads: Mapped[list["SessionUpload"]] = relationship(back_populates="session", cascade="all, delete-orphan")
    progress_items: Mapped[list["ProgressItem"]] = relationship(back_populates="session", cascade="all, delete-orphan")
    workflow_actions: Mapped[list["WorkflowSessionChecklistAction"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
    )


class AttendanceRecord(Base):
    __tablename__ = "attendance_records"
    __table_args__ = (UniqueConstraint("session_id", "student_id", name="uq_session_student_attendance"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    status: Mapped[AttendanceStatus] = mapped_column(SQLEnum(AttendanceStatus), default=AttendanceStatus.PRESENT)
    minutes_late: Mapped[int] = mapped_column(Integer, default=0)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)

    session: Mapped["ClassSession"] = relationship(back_populates="attendance_records")
    student: Mapped["Student"] = relationship(back_populates="attendance_records")


class SessionUpload(Base):
    __tablename__ = "session_uploads"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    file_path: Mapped[str] = mapped_column(String(500))
    ocr_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    reviewed: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    session: Mapped["ClassSession"] = relationship(back_populates="uploads")


class ProgressItem(Base):
    __tablename__ = "progress_items"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    item_type: Mapped[ProgressItemType] = mapped_column(SQLEnum(ProgressItemType))
    heading: Mapped[str] = mapped_column(String(500))
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    position: Mapped[int] = mapped_column(Integer, default=0)

    session: Mapped["ClassSession"] = relationship(back_populates="progress_items")


class WorkflowUnit(Base):
    __tablename__ = "workflow_units"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), index=True)
    unit_type: Mapped[WorkflowUnitType] = mapped_column(SQLEnum(WorkflowUnitType), index=True)
    status: Mapped[WorkflowUnitStatus] = mapped_column(SQLEnum(WorkflowUnitStatus), default=WorkflowUnitStatus.ACTIVE, index=True)
    title: Mapped[str] = mapped_column(String(255))
    planned_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    document_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    document_path: Mapped[str | None] = mapped_column(String(600), nullable=True)
    order_index: Mapped[int] = mapped_column(Integer, default=0)
    created_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    classroom: Mapped["Classroom"] = relationship(back_populates="workflow_units")
    checklist_items: Mapped[list["WorkflowChecklistItem"]] = relationship(
        back_populates="unit",
        cascade="all, delete-orphan",
        order_by="WorkflowChecklistItem.position.asc()",
    )
    sessions: Mapped[list["ClassSession"]] = relationship(back_populates="unit")


class WorkflowChecklistItem(Base):
    __tablename__ = "workflow_checklist_items"
    __table_args__ = (
        UniqueConstraint("unit_id", "parent_item_id", "position", name="uq_workflow_item_position"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    unit_id: Mapped[int] = mapped_column(ForeignKey("workflow_units.id", ondelete="CASCADE"), index=True)
    parent_item_id: Mapped[int | None] = mapped_column(
        ForeignKey("workflow_checklist_items.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    item_kind: Mapped[WorkflowChecklistItemKind] = mapped_column(SQLEnum(WorkflowChecklistItemKind), default=WorkflowChecklistItemKind.OTHER)
    title: Mapped[str] = mapped_column(String(500))
    position: Mapped[int] = mapped_column(Integer, default=0)
    depth: Mapped[int] = mapped_column(Integer, default=0)
    is_completed: Mapped[bool] = mapped_column(Boolean, default=False)
    completed_session_id: Mapped[int | None] = mapped_column(ForeignKey("sessions.id", ondelete="SET NULL"), index=True, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    unit: Mapped["WorkflowUnit"] = relationship(back_populates="checklist_items")
    parent: Mapped["WorkflowChecklistItem | None"] = relationship(remote_side=[id], back_populates="children")
    children: Mapped[list["WorkflowChecklistItem"]] = relationship(back_populates="parent", cascade="all, delete-orphan")
    actions: Mapped[list["WorkflowSessionChecklistAction"]] = relationship(back_populates="item", cascade="all, delete-orphan")


class WorkflowSessionChecklistAction(Base):
    __tablename__ = "workflow_session_checklist_actions"
    __table_args__ = (UniqueConstraint("session_id", "item_id", name="uq_workflow_session_item_action"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("workflow_checklist_items.id", ondelete="CASCADE"), index=True)
    checked: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    session: Mapped["ClassSession"] = relationship(back_populates="workflow_actions")
    item: Mapped["WorkflowChecklistItem"] = relationship(back_populates="actions")


class Exam(Base):
    __tablename__ = "exams"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(255))
    exam_date: Mapped[date] = mapped_column(Date)
    max_score: Mapped[float] = mapped_column(Float)
    weight: Mapped[float] = mapped_column(Float, default=1.0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    classroom: Mapped["Classroom"] = relationship(back_populates="exams")
    results: Mapped[list["ExamResult"]] = relationship(back_populates="exam", cascade="all, delete-orphan")
    archive_state: Mapped["ExamArchiveState | None"] = relationship(
        back_populates="exam",
        cascade="all, delete-orphan",
        uselist=False,
    )


class ExamResult(Base):
    __tablename__ = "exam_results"
    __table_args__ = (UniqueConstraint("exam_id", "student_id", name="uq_exam_student_result"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    score: Mapped[float] = mapped_column(Float)
    note: Mapped[str | None] = mapped_column(String(100), nullable=True)
    teacher_comment: Mapped[str | None] = mapped_column(Text, nullable=True)

    exam: Mapped["Exam"] = relationship(back_populates="results")
    student: Mapped["Student"] = relationship(back_populates="exam_results")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(255))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[UserRole] = mapped_column(SQLEnum(UserRole))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    failed_login_attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    tokens: Mapped[list["AuthToken"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    class_access_entries: Mapped[list["ClassAccess"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class AuthToken(Base):
    __tablename__ = "auth_tokens"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    user: Mapped["User"] = relationship(back_populates="tokens")


class ClassAccess(Base):
    __tablename__ = "class_access"
    __table_args__ = (UniqueConstraint("class_id", "user_id", name="uq_class_access_user"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    classroom: Mapped["Classroom"] = relationship(back_populates="access_entries")
    user: Mapped["User"] = relationship(back_populates="class_access_entries")


class ClassArchiveState(Base):
    __tablename__ = "class_archive_state"
    __table_args__ = (UniqueConstraint("class_id", name="uq_class_archive_state_class"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), index=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    classroom: Mapped["Classroom"] = relationship(back_populates="archive_state")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True)
    action: Mapped[str] = mapped_column(String(120), index=True)
    entity_type: Mapped[str] = mapped_column(String(120), index=True)
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    class_id: Mapped[int | None] = mapped_column(ForeignKey("classes.id", ondelete="SET NULL"), index=True, nullable=True)
    details: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class ExportArtifact(Base):
    __tablename__ = "export_artifacts"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), index=True)
    export_type: Mapped[str] = mapped_column(String(120), index=True)
    file_name: Mapped[str] = mapped_column(String(255))
    file_path: Mapped[str] = mapped_column(String(600))
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    created_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class ExamArchiveState(Base):
    __tablename__ = "exam_archive_state"
    __table_args__ = (UniqueConstraint("exam_id", name="uq_exam_archive_state_exam"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), index=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    exam: Mapped["Exam"] = relationship(back_populates="archive_state")
