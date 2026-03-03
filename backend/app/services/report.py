from __future__ import annotations

from io import BytesIO

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import AttendanceRecord, ClassSession, Classroom, Exam, ExamResult, ProgressItem, Student


def _line(pdf: canvas.Canvas, text: str, x: int, y: int) -> int:
    pdf.drawString(x, y, text[:120])
    return y - 16


def build_class_pdf_report(db: Session, class_id: int, mask_personal_data: bool = False) -> bytes:
    classroom = db.get(Classroom, class_id)
    if classroom is None:
        raise ValueError("Class not found.")

    output = BytesIO()
    pdf = canvas.Canvas(output, pagesize=A4)
    _, height = A4
    x = 40
    y = height - 40

    y = _line(pdf, f"Class Report: {classroom.name}", x, y)
    y = _line(pdf, f"Subject: {classroom.subject or '-'} | Level: {classroom.level or '-'}", x, y)
    y = _line(pdf, f"Privacy mode: {'masked' if mask_personal_data else 'full'}", x, y)
    y = _line(pdf, "", x, y)

    students_count = db.scalar(select(func.count(Student.id)).where(Student.class_id == class_id))
    y = _line(pdf, f"Students: {students_count or 0}", x, y)

    y = _line(pdf, "", x, y)
    y = _line(pdf, "Sessions and Progress:", x, y)

    sessions = db.scalars(
        select(ClassSession).where(ClassSession.class_id == class_id).order_by(ClassSession.session_date.asc(), ClassSession.id.asc())
    ).all()
    for session in sessions:
        if y < 90:
            pdf.showPage()
            y = height - 40
        y = _line(pdf, f"- {session.session_date.isoformat()} ({session.start_time or '-'} to {session.end_time or '-'})", x, y)
        items = db.scalars(
            select(ProgressItem).where(ProgressItem.session_id == session.id).order_by(ProgressItem.position.asc(), ProgressItem.id.asc())
        ).all()
        for item in items:
            if y < 70:
                pdf.showPage()
                y = height - 40
            detail = item.heading if item.item_type.value == "lesson" else f"{item.heading}: {item.content or ''}"
            y = _line(pdf, f"  [{item.item_type.value}] {detail}", x, y)

    y = _line(pdf, "", x, y)
    y = _line(pdf, "Exam Summary:", x, y)
    exams = db.scalars(select(Exam).where(Exam.class_id == class_id).order_by(Exam.exam_date.asc())).all()
    for exam in exams:
        if y < 90:
            pdf.showPage()
            y = height - 40
        y = _line(pdf, f"- {exam.title} ({exam.exam_date.isoformat()}) max={exam.max_score}", x, y)
        results = db.scalars(select(ExamResult).where(ExamResult.exam_id == exam.id)).all()
        y = _line(pdf, f"  results count: {len(results)}", x, y)

    y = _line(pdf, "", x, y)
    y = _line(pdf, "Attendance Summary:", x, y)
    attendance_count = len(
        db.scalars(
            select(AttendanceRecord).join(ClassSession, AttendanceRecord.session_id == ClassSession.id).where(ClassSession.class_id == class_id)
        ).all()
    )
    y = _line(pdf, f"attendance rows: {attendance_count}", x, y)

    pdf.save()
    output.seek(0)
    return output.read()


def build_student_profile_pdf(
    db: Session,
    class_id: int,
    student_id: int,
    *,
    mask_personal_data: bool = False,
    masked_student_code: str | None = None,
    masked_full_name: str | None = None,
) -> bytes:
    classroom = db.get(Classroom, class_id)
    if classroom is None:
        raise ValueError("Class not found.")
    student = db.get(Student, student_id)
    if student is None or student.class_id != class_id:
        raise ValueError("Student not found in class.")

    attendance_rows = db.execute(
        select(
            ClassSession.session_date,
            AttendanceRecord.status,
            AttendanceRecord.minutes_late,
            AttendanceRecord.comment,
        )
        .join(ClassSession, AttendanceRecord.session_id == ClassSession.id)
        .where(
            AttendanceRecord.student_id == student_id,
            ClassSession.class_id == class_id,
        )
        .order_by(ClassSession.session_date.asc(), ClassSession.id.asc())
    ).all()
    attendance_counts = {"present": 0, "absent": 0, "late": 0, "excused": 0}
    for row in attendance_rows:
        attendance_counts[row.status.value] += 1

    exam_rows = db.execute(
        select(
            Exam.title,
            Exam.exam_date,
            Exam.max_score,
            ExamResult.score,
            ExamResult.note,
            ExamResult.teacher_comment,
        )
        .join(ExamResult, ExamResult.exam_id == Exam.id)
        .where(
            Exam.class_id == class_id,
            ExamResult.student_id == student_id,
        )
        .order_by(Exam.exam_date.asc(), Exam.id.asc())
    ).all()
    scores = [float(row.score) for row in exam_rows]
    average_score = round(sum(scores) / len(scores), 2) if scores else None

    output = BytesIO()
    pdf = canvas.Canvas(output, pagesize=A4)
    _, height = A4
    x = 40
    y = height - 40

    display_name = masked_full_name if mask_personal_data and masked_full_name else student.full_name
    display_code = masked_student_code if mask_personal_data and masked_student_code else student.student_code

    y = _line(pdf, f"Student Profile Report: {display_name}", x, y)
    y = _line(pdf, f"Class: {classroom.name}", x, y)
    y = _line(pdf, f"Student Code: {display_code}", x, y)
    y = _line(pdf, f"Privacy mode: {'masked' if mask_personal_data else 'full'}", x, y)
    y = _line(pdf, "", x, y)
    y = _line(
        pdf,
        (
            "Attendance totals -> "
            f"present:{attendance_counts['present']} absent:{attendance_counts['absent']} "
            f"late:{attendance_counts['late']} excused:{attendance_counts['excused']}"
        ),
        x,
        y,
    )
    y = _line(pdf, f"Attendance rows: {len(attendance_rows)}", x, y)
    y = _line(pdf, "", x, y)
    y = _line(pdf, "Attendance Details:", x, y)

    for row in attendance_rows:
        if y < 90:
            pdf.showPage()
            y = height - 40
        late = f" ({row.minutes_late}m late)" if row.status.value == "late" and row.minutes_late else ""
        comment = f" | {row.comment}" if row.comment else ""
        y = _line(pdf, f"- {row.session_date.isoformat()} | {row.status.value}{late}{comment}", x, y)

    if y < 90:
        pdf.showPage()
        y = height - 40
    y = _line(pdf, "", x, y)
    y = _line(pdf, f"Exam Summary: count={len(exam_rows)} average={average_score if average_score is not None else '-'}", x, y)
    for row in exam_rows:
        if y < 90:
            pdf.showPage()
            y = height - 40
        note = f" | note:{row.note}" if row.note else ""
        comment = f" | comment:{row.teacher_comment}" if row.teacher_comment else ""
        y = _line(
            pdf,
            f"- {row.exam_date.isoformat()} {row.title}: {row.score}/{row.max_score}{note}{comment}",
            x,
            y,
        )

    pdf.save()
    output.seek(0)
    return output.read()
