from __future__ import annotations

from datetime import datetime, time
from pathlib import Path
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import config as app_config
from ..config import MAX_SCREENSHOT_UPLOAD_BYTES, UPLOADS_DIR
from ..database import get_db
from ..models import (
    AttendanceRecord,
    AttendanceStatus,
    ClassSession,
    Student,
    User,
    WorkflowChecklistItem,
    WorkflowChecklistItemKind,
    WorkflowSessionChecklistAction,
    WorkflowUnit,
    WorkflowUnitStatus,
    WorkflowUnitType,
)
from ..schemas import (
    WorkflowCalendarEventOut,
    WorkflowChecklistItemOut,
    WorkflowSessionEndIn,
    WorkflowSessionOut,
    WorkflowSessionStartIn,
    WorkflowToggleItemIn,
    WorkflowUnitOut,
    WorkflowWorkspaceOut,
)
from ..security import ensure_class_access, ensure_class_writable, get_current_user, require_teacher
from ..services.audit import log_audit
from ..services.rate_limit import enforce_rate_limit
from ..services.upload_validation import read_validated_upload
from ..services.workflow import extract_text_from_document, generate_unit_checklist


ALLOWED_WORKFLOW_DOC_EXTENSIONS = {".pdf"}
ALLOWED_WORKFLOW_DOC_MIME_TYPES = {
    "application/pdf",
}

router = APIRouter(prefix="/workflow", tags=["workflow"], dependencies=[Depends(require_teacher)])


def _ensure_active_unit(db: Session, class_id: int) -> WorkflowUnit:
    unit = db.scalar(
        select(WorkflowUnit)
        .where(WorkflowUnit.class_id == class_id, WorkflowUnit.status == WorkflowUnitStatus.ACTIVE)
        .order_by(WorkflowUnit.id.desc())
    )
    if unit is None:
        raise HTTPException(status_code=404, detail="No active unit found. Start a unit first.")
    return unit


def _upsert_session_action(db: Session, *, session_id: int, item_id: int, checked: bool) -> None:
    row = db.scalar(
        select(WorkflowSessionChecklistAction).where(
            WorkflowSessionChecklistAction.session_id == session_id,
            WorkflowSessionChecklistAction.item_id == item_id,
        )
    )
    if row is None:
        db.add(WorkflowSessionChecklistAction(session_id=session_id, item_id=item_id, checked=checked))
    else:
        row.checked = checked


def _refresh_item_completion(db: Session, item_id: int) -> None:
    item = db.get(WorkflowChecklistItem, item_id)
    if item is None:
        return
    latest = db.scalar(
        select(WorkflowSessionChecklistAction)
        .join(ClassSession, ClassSession.id == WorkflowSessionChecklistAction.session_id)
        .where(WorkflowSessionChecklistAction.item_id == item_id)
        .order_by(
            ClassSession.session_date.desc(),
            ClassSession.end_time.desc().nulls_last(),
            ClassSession.start_time.desc().nulls_last(),
            WorkflowSessionChecklistAction.updated_at.desc(),
            WorkflowSessionChecklistAction.id.desc(),
        )
    )
    if latest and latest.checked:
        item.is_completed = True
        item.completed_session_id = latest.session_id
        item.completed_at = latest.updated_at
    else:
        item.is_completed = False
        item.completed_session_id = None
        item.completed_at = None


def _descendant_ids(db: Session, root_item_id: int) -> list[int]:
    result: list[int] = []
    frontier = [root_item_id]
    while frontier:
        rows = db.scalars(select(WorkflowChecklistItem.id).where(WorkflowChecklistItem.parent_item_id.in_(frontier))).all()
        if not rows:
            break
        result.extend(rows)
        frontier = rows
    return result


def _refresh_ancestors_completion(db: Session, item_id: int, session_id: int) -> None:
    current = db.get(WorkflowChecklistItem, item_id)
    while current is not None and current.parent_item_id is not None:
        parent = db.get(WorkflowChecklistItem, current.parent_item_id)
        if parent is None:
            return
        children = db.scalars(
            select(WorkflowChecklistItem).where(WorkflowChecklistItem.parent_item_id == parent.id).order_by(WorkflowChecklistItem.position.asc())
        ).all()
        all_done = bool(children) and all(child.is_completed for child in children)
        _upsert_session_action(db, session_id=session_id, item_id=parent.id, checked=all_done)
        if all_done:
            parent.is_completed = True
            parent.completed_session_id = session_id
            parent.completed_at = datetime.utcnow()
        else:
            parent.is_completed = False
            parent.completed_session_id = None
            parent.completed_at = None
        current = parent


def _serialize_checklist(items: list[WorkflowChecklistItem]) -> list[WorkflowChecklistItemOut]:
    by_parent: dict[int | None, list[WorkflowChecklistItem]] = {}
    for item in items:
        by_parent.setdefault(item.parent_item_id, []).append(item)
    for rows in by_parent.values():
        rows.sort(key=lambda value: value.position)

    def to_node(row: WorkflowChecklistItem) -> WorkflowChecklistItemOut:
        return WorkflowChecklistItemOut(
            id=row.id,
            unit_id=row.unit_id,
            parent_item_id=row.parent_item_id,
            item_kind=row.item_kind,
            title=row.title,
            position=row.position,
            depth=row.depth,
            is_completed=row.is_completed,
            completed_session_id=row.completed_session_id,
            completed_at=row.completed_at,
            children=[to_node(child) for child in by_parent.get(row.id, [])],
        )

    return [to_node(root) for root in by_parent.get(None, [])]


def _serialize_unit(db: Session, unit: WorkflowUnit) -> WorkflowUnitOut:
    items = db.scalars(
        select(WorkflowChecklistItem).where(WorkflowChecklistItem.unit_id == unit.id).order_by(WorkflowChecklistItem.position.asc())
    ).all()
    progress_total = len(items)
    progress_done = sum(1 for item in items if item.is_completed)
    return WorkflowUnitOut(
        id=unit.id,
        class_id=unit.class_id,
        unit_type=unit.unit_type,
        status=unit.status,
        title=unit.title,
        planned_hours=unit.planned_hours,
        document_name=unit.document_name,
        created_at=unit.created_at,
        closed_at=unit.closed_at,
        progress_total=progress_total,
        progress_done=progress_done,
        checklist=_serialize_checklist(items),
    )


def _serialize_session(db: Session, session: ClassSession) -> WorkflowSessionOut:
    absent_ids = db.scalars(
        select(AttendanceRecord.student_id).where(
            AttendanceRecord.session_id == session.id,
            AttendanceRecord.status == AttendanceStatus.ABSENT,
        )
    ).all()
    absent_count = len(absent_ids)
    checked_items_count = int(
        db.scalar(
            select(func.count(WorkflowSessionChecklistAction.id)).where(
                WorkflowSessionChecklistAction.session_id == session.id,
                WorkflowSessionChecklistAction.checked.is_(True),
            )
        )
        or 0
    )
    return WorkflowSessionOut(
        id=session.id,
        class_id=session.class_id,
        unit_id=session.unit_id,
        session_date=session.session_date,
        start_time=session.start_time,
        end_time=session.end_time,
        note=session.note,
        absent_count=absent_count,
        absent_student_ids=sorted(int(value) for value in absent_ids),
        checked_items_count=checked_items_count,
    )


@router.post("/classes/{class_id}/units/start", response_model=WorkflowUnitOut, status_code=status.HTTP_201_CREATED)
def start_unit(
    class_id: int,
    unit_type: WorkflowUnitType = Form(...),
    title: str = Form(...),
    planned_hours: float | None = Form(default=None),
    file: UploadFile | None = File(default=None),
    source_text: str | None = Form(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> WorkflowUnitOut:
    _ = ensure_class_writable(db, class_id, current_user)
    if db.scalar(
        select(WorkflowUnit.id).where(
            WorkflowUnit.class_id == class_id,
            WorkflowUnit.status == WorkflowUnitStatus.ACTIVE,
        )
    ):
        raise HTTPException(status_code=409, detail="An active unit already exists. Close it first.")
    if unit_type in {WorkflowUnitType.CHAPTER, WorkflowUnitType.EXERCISE_SERIES} and file is None:
        raise HTTPException(status_code=400, detail="Document file is required for chapter or exercise series.")
    if file is not None and Path(file.filename or "").suffix.lower() != ".pdf":
        raise HTTPException(status_code=400, detail="Only PDF documents are supported for checklist generation.")

    enforce_rate_limit(
        scope="upload",
        user_id=current_user.id,
        limit=app_config.UPLOAD_RATE_LIMIT_COUNT,
        window_seconds=app_config.UPLOAD_RATE_LIMIT_WINDOW_SECONDS,
        resource_id=class_id,
    )

    order_index = int(
        db.scalar(select(func.coalesce(func.max(WorkflowUnit.order_index), 0)).where(WorkflowUnit.class_id == class_id)) or 0
    ) + 1
    unit = WorkflowUnit(
        class_id=class_id,
        unit_type=unit_type,
        status=WorkflowUnitStatus.ACTIVE,
        title=title.strip(),
        planned_hours=planned_hours,
        order_index=order_index,
        created_by_user_id=current_user.id,
    )
    db.add(unit)
    db.flush()

    extracted_text = source_text or ""
    if file is not None:
        UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        workflow_dir = UPLOADS_DIR / "workflow"
        workflow_dir.mkdir(parents=True, exist_ok=True)
        content, extension = read_validated_upload(
            file,
            max_bytes=max(MAX_SCREENSHOT_UPLOAD_BYTES, app_config.MAX_EXCEL_UPLOAD_BYTES),
            allowed_extensions=ALLOWED_WORKFLOW_DOC_EXTENSIONS,
            allowed_mime_types=ALLOWED_WORKFLOW_DOC_MIME_TYPES,
            purpose="document",
        )
        file_name = f"{uuid.uuid4().hex}{extension}"
        target = workflow_dir / file_name
        with target.open("wb") as handle:
            handle.write(content)
        unit.document_name = file.filename
        unit.document_path = str(target)
        extracted_text = extract_text_from_document(str(target), source_text)

    generated = generate_unit_checklist(unit_type=unit_type, title=unit.title, source_text=extracted_text)
    nodes = generated.get("items") or []
    position_counter = 1

    def create_items(children: list[dict], *, parent_id: int | None, depth: int) -> None:
        nonlocal position_counter
        for child in children:
            raw_kind = str(child.get("kind", WorkflowChecklistItemKind.OTHER.value)).strip().lower()
            kind_values = {kind.value for kind in WorkflowChecklistItemKind}
            item_kind = WorkflowChecklistItemKind(raw_kind if raw_kind in kind_values else WorkflowChecklistItemKind.OTHER.value)
            row = WorkflowChecklistItem(
                unit_id=unit.id,
                parent_item_id=parent_id,
                item_kind=item_kind,
                title=str(child.get("title", "")).strip()[:500],
                position=position_counter,
                depth=depth,
            )
            position_counter += 1
            db.add(row)
            db.flush()
            nested = child.get("children")
            if isinstance(nested, list) and nested:
                create_items(nested, parent_id=row.id, depth=depth + 1)

    create_items(nodes, parent_id=None, depth=0)

    log_audit(
        db,
        user=current_user,
        action="workflow.unit.start",
        entity_type="workflow_unit",
        entity_id=unit.id,
        class_id=class_id,
        details={
            "unit_type": unit_type.value,
            "title": unit.title,
            "planned_hours": planned_hours,
            "generation_source": generated.get("source"),
        },
    )
    db.commit()
    db.refresh(unit)
    return _serialize_unit(db, unit)


@router.get("/classes/{class_id}", response_model=WorkflowWorkspaceOut)
def get_class_workflow(
    class_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> WorkflowWorkspaceOut:
    _ = ensure_class_access(db, class_id, current_user)
    units = db.scalars(
        select(WorkflowUnit).where(WorkflowUnit.class_id == class_id).order_by(WorkflowUnit.order_index.desc(), WorkflowUnit.id.desc())
    ).all()
    active_unit = next((unit for unit in units if unit.status == WorkflowUnitStatus.ACTIVE), None)
    closed_units = [unit for unit in units if unit.status == WorkflowUnitStatus.CLOSED]

    active_session = db.scalar(
        select(ClassSession)
        .where(
            ClassSession.class_id == class_id,
            ClassSession.unit_id.is_not(None),
            ClassSession.end_time.is_(None),
        )
        .order_by(ClassSession.id.desc())
    )
    recent_sessions = db.scalars(
        select(ClassSession)
        .where(ClassSession.class_id == class_id, ClassSession.unit_id.is_not(None))
        .order_by(ClassSession.session_date.desc(), ClassSession.id.desc())
        .limit(20)
    ).all()
    return WorkflowWorkspaceOut(
        class_id=class_id,
        active_unit=_serialize_unit(db, active_unit) if active_unit else None,
        closed_units=[_serialize_unit(db, unit) for unit in closed_units],
        active_session=_serialize_session(db, active_session) if active_session else None,
        recent_sessions=[_serialize_session(db, session) for session in recent_sessions],
    )


@router.post("/classes/{class_id}/sessions/start", response_model=WorkflowSessionOut, status_code=status.HTTP_201_CREATED)
def start_workflow_session(
    class_id: int,
    payload: WorkflowSessionStartIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> WorkflowSessionOut:
    _ = ensure_class_writable(db, class_id, current_user)
    unit = _ensure_active_unit(db, class_id)
    open_existing = db.scalar(
        select(ClassSession).where(
            ClassSession.class_id == class_id,
            ClassSession.unit_id == unit.id,
            ClassSession.end_time.is_(None),
        )
    )
    if open_existing is not None:
        raise HTTPException(status_code=409, detail=f"Session #{open_existing.id} is already open for this unit.")

    students = db.scalars(select(Student).where(Student.class_id == class_id).order_by(Student.id.asc())).all()
    if not students:
        raise HTTPException(status_code=400, detail="Class has no students.")
    student_ids = {student.id for student in students}
    absent_ids = sorted(set(int(value) for value in payload.absent_student_ids))
    unknown_ids = sorted(set(absent_ids) - student_ids)
    if unknown_ids:
        raise HTTPException(status_code=400, detail=f"Unknown student ids: {unknown_ids}")

    now = datetime.now()
    session = ClassSession(
        class_id=class_id,
        unit_id=unit.id,
        session_date=now.date(),
        start_time=now.replace(second=0, microsecond=0).time(),
        end_time=None,
        note=f"Workflow session for {unit.title}",
    )
    db.add(session)
    db.flush()

    absent_set = set(absent_ids)
    for student in students:
        db.add(
            AttendanceRecord(
                session_id=session.id,
                student_id=student.id,
                status=AttendanceStatus.ABSENT if student.id in absent_set else AttendanceStatus.PRESENT,
                minutes_late=0,
                comment=None,
            )
        )

    log_audit(
        db,
        user=current_user,
        action="workflow.session.start",
        entity_type="session",
        entity_id=session.id,
        class_id=class_id,
        details={"unit_id": unit.id, "absent_count": len(absent_set)},
    )
    db.commit()
    db.refresh(session)
    return _serialize_session(db, session)


@router.post("/classes/{class_id}/sessions/{session_id}/items/{item_id}/toggle", response_model=WorkflowChecklistItemOut)
def toggle_workflow_item(
    class_id: int,
    session_id: int,
    item_id: int,
    payload: WorkflowToggleItemIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> WorkflowChecklistItemOut:
    _ = ensure_class_writable(db, class_id, current_user)
    session = db.get(ClassSession, session_id)
    if session is None or session.class_id != class_id or session.unit_id is None:
        raise HTTPException(status_code=404, detail="Workflow session not found.")
    item = db.get(WorkflowChecklistItem, item_id)
    if item is None or item.unit_id != session.unit_id:
        raise HTTPException(status_code=404, detail="Checklist item not found for this session.")

    target_ids = [item.id]
    descendant_ids = _descendant_ids(db, item.id)
    if descendant_ids:
        target_ids.extend(descendant_ids)

    for target_id in target_ids:
        _upsert_session_action(db, session_id=session.id, item_id=target_id, checked=payload.checked)
        _refresh_item_completion(db, target_id)
    if payload.checked:
        item.is_completed = True
        item.completed_session_id = session.id
        item.completed_at = datetime.utcnow()
    else:
        item.is_completed = False
        item.completed_session_id = None
        item.completed_at = None
    _refresh_ancestors_completion(db, item.id, session.id)

    log_audit(
        db,
        user=current_user,
        action="workflow.item.toggle",
        entity_type="workflow_item",
        entity_id=item.id,
        class_id=class_id,
        details={"session_id": session.id, "checked": payload.checked, "affected_items": target_ids},
    )
    db.commit()
    db.refresh(item)
    return WorkflowChecklistItemOut(
        id=item.id,
        unit_id=item.unit_id,
        parent_item_id=item.parent_item_id,
        item_kind=item.item_kind,
        title=item.title,
        position=item.position,
        depth=item.depth,
        is_completed=item.is_completed,
        completed_session_id=item.completed_session_id,
        completed_at=item.completed_at,
        children=[],
    )


@router.post("/classes/{class_id}/sessions/{session_id}/end", response_model=WorkflowSessionOut)
def end_workflow_session(
    class_id: int,
    session_id: int,
    payload: WorkflowSessionEndIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> WorkflowSessionOut:
    _ = ensure_class_writable(db, class_id, current_user)
    session = db.get(ClassSession, session_id)
    if session is None or session.class_id != class_id or session.unit_id is None:
        raise HTTPException(status_code=404, detail="Workflow session not found.")

    now = datetime.now()
    session.session_date = payload.session_date or session.session_date
    session.start_time = payload.start_time or session.start_time or now.replace(second=0, microsecond=0).time()
    session.end_time = payload.end_time or now.replace(second=0, microsecond=0).time()
    if payload.note is not None:
        session.note = payload.note

    if payload.absent_student_ids is not None:
        students = db.scalars(select(Student).where(Student.class_id == class_id).order_by(Student.id.asc())).all()
        student_ids = {student.id for student in students}
        absent_ids = sorted(set(int(value) for value in payload.absent_student_ids))
        unknown_ids = sorted(set(absent_ids) - student_ids)
        if unknown_ids:
            raise HTTPException(status_code=400, detail=f"Unknown student ids: {unknown_ids}")
        absent_set = set(absent_ids)
        existing_rows = db.scalars(select(AttendanceRecord).where(AttendanceRecord.session_id == session.id)).all()
        by_student = {row.student_id: row for row in existing_rows}
        for student in students:
            row = by_student.get(student.id)
            status_value = AttendanceStatus.ABSENT if student.id in absent_set else AttendanceStatus.PRESENT
            if row is None:
                db.add(
                    AttendanceRecord(
                        session_id=session.id,
                        student_id=student.id,
                        status=status_value,
                        minutes_late=0,
                    )
                )
            else:
                row.status = status_value
                row.minutes_late = 0
                row.comment = None

    log_audit(
        db,
        user=current_user,
        action="workflow.session.end",
        entity_type="session",
        entity_id=session.id,
        class_id=class_id,
        details={
            "session_date": session.session_date.isoformat(),
            "start_time": session.start_time.isoformat() if session.start_time else None,
            "end_time": session.end_time.isoformat() if session.end_time else None,
        },
    )
    db.commit()
    db.refresh(session)
    return _serialize_session(db, session)


@router.post("/classes/{class_id}/units/{unit_id}/close", response_model=WorkflowUnitOut)
def close_workflow_unit(
    class_id: int,
    unit_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> WorkflowUnitOut:
    _ = ensure_class_writable(db, class_id, current_user)
    unit = db.get(WorkflowUnit, unit_id)
    if unit is None or unit.class_id != class_id:
        raise HTTPException(status_code=404, detail="Unit not found.")
    open_session = db.scalar(
        select(ClassSession).where(
            ClassSession.class_id == class_id,
            ClassSession.unit_id == unit.id,
            ClassSession.end_time.is_(None),
        )
    )
    if open_session is not None:
        raise HTTPException(status_code=409, detail=f"Session #{open_session.id} is still open. End it first.")
    unit.status = WorkflowUnitStatus.CLOSED
    unit.closed_at = datetime.utcnow()

    log_audit(
        db,
        user=current_user,
        action="workflow.unit.close",
        entity_type="workflow_unit",
        entity_id=unit.id,
        class_id=class_id,
        details={"title": unit.title, "unit_type": unit.unit_type.value},
    )
    db.commit()
    db.refresh(unit)
    return _serialize_unit(db, unit)


@router.get("/classes/{class_id}/calendar", response_model=list[WorkflowCalendarEventOut])
def get_workflow_calendar(
    class_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[WorkflowCalendarEventOut]:
    _ = ensure_class_access(db, class_id, current_user)
    sessions = db.scalars(
        select(ClassSession)
        .where(ClassSession.class_id == class_id, ClassSession.unit_id.is_not(None))
        .order_by(ClassSession.session_date.desc(), ClassSession.id.desc())
        .limit(180)
    ).all()
    if not sessions:
        return []
    unit_ids = {session.unit_id for session in sessions if session.unit_id is not None}
    units = db.scalars(select(WorkflowUnit).where(WorkflowUnit.id.in_(unit_ids))).all()
    unit_by_id = {unit.id: unit for unit in units}

    events: list[WorkflowCalendarEventOut] = []
    for session in sessions:
        absent_ids = db.scalars(
            select(AttendanceRecord.student_id).where(
                AttendanceRecord.session_id == session.id,
                AttendanceRecord.status == AttendanceStatus.ABSENT,
            )
        ).all()
        absent_count = len(absent_ids)
        checked_rows = db.execute(
            select(WorkflowChecklistItem.title)
            .join(WorkflowSessionChecklistAction, WorkflowSessionChecklistAction.item_id == WorkflowChecklistItem.id)
            .where(
                WorkflowSessionChecklistAction.session_id == session.id,
                WorkflowSessionChecklistAction.checked.is_(True),
            )
            .order_by(WorkflowChecklistItem.position.asc())
        ).all()
        checked_items = [row.title for row in checked_rows]
        unit = unit_by_id.get(session.unit_id)
        events.append(
            WorkflowCalendarEventOut(
                session_id=session.id,
                class_id=class_id,
                unit_id=session.unit_id,
                unit_title=unit.title if unit else None,
                unit_type=unit.unit_type if unit else None,
                session_date=session.session_date,
                start_time=session.start_time,
                end_time=session.end_time,
                absent_count=absent_count,
                absent_student_ids=sorted(int(value) for value in absent_ids),
                checked_items_count=len(checked_items),
                checked_items=checked_items,
                note=session.note,
            )
        )
    return events


@router.get("/units/{unit_id}/document")
def download_workflow_unit_document(
    unit_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FileResponse:
    unit = db.get(WorkflowUnit, unit_id)
    if unit is None:
        raise HTTPException(status_code=404, detail="Unit not found.")
    _ = ensure_class_access(db, unit.class_id, current_user)
    if not unit.document_path:
        raise HTTPException(status_code=404, detail="No document attached to this unit.")
    file_path = Path(unit.document_path)
    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(status_code=404, detail="Document file not found on server.")
    filename = unit.document_name or file_path.name
    return FileResponse(path=str(file_path), filename=filename)
