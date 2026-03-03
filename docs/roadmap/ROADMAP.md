# Teacher Progress App - Delivery Roadmap

## 1) Product Goal
Build a teacher-facing app (single-tenant, owned by one account owner) that tracks:
- Class progress by session/hour.
- Student attendance for each session.
- Exam grades/notes per student (Excel import/export workflow).
- School-ready exports (full PDF report and official notes Excel format).
- AI-assisted extraction from session screenshots (teacher validates before saving).

## 2) Scope Locked for MVP
- Class creation and student import from Excel.
- Session logging with screenshot upload.
- AI extraction:
  - Lessons: keep headings only.
  - Activities/Exercises: keep full content.
  - Support mixed chapter progress in one session.
  - Handle numbered or unnumbered headings.
- Attendance capture per student per session.
- Exam management:
  - Template download.
  - Filled Excel upload with validation.
  - Principal-ready Excel export.
- PDF report export on demand.

## 3) Technical Baseline
- Frontend: React + TypeScript.
- Backend: FastAPI + Python.
- Database: PostgreSQL.
- Storage: S3-compatible bucket for screenshots/exports.
- Background jobs: Celery + Redis (AI/OCR/report jobs).
- OCR/AI: vision model + strict JSON schema extraction.

Access model:
- Teacher-facing product only.
- One owner account manages configuration/templates.
- No separate admin/principal application roles.

## 4) Delivery Phases and Timeline
Assumption: 1 full-time developer + 1 QA + teacher feedback loop.

| Phase | Name | Duration | Depends On | Milestone |
|---|---|---:|---|---|
| 00 | Functional spec and UX flows | 2 days | - | Signed scope + wireframes |
| 01 | Project setup and architecture skeleton | 2 days | 00 | Running frontend/backend with auth shell |
| 02 | Core domain (classes/students/import) | 4 days | 01 | Class + roster import works |
| 03 | Sessions + attendance | 4 days | 02 | Hour/session log + attendance saved |
| 04 | AI extraction pipeline | 6 days | 03 | Screenshot to reviewed structured record |
| 05 | Exams + notes Excel workflow | 4 days | 02 | Template/export/import validated |
| 06 | Reporting (PDF + official notes Excel) | 4 days | 03,05 | Downloadable school reports |
| 07 | Security, audit, permissions | 2 days | 06 | Production-safe owner/teacher access controls |
| 08 | QA, UAT, deployment | 4 days | 07 | Release candidate in production |

Estimated MVP total: 28 working days.

## 5) Cross-Phase Rules
- No AI output is persisted without teacher confirmation.
- Every import/export action must be traceable (audit log).
- Every phase must ship tests (unit + API + one happy-path E2E).
- Data model migrations must be backward-safe.
- All exports must include class ID and generation timestamp.

## 6) Primary Risks and Mitigation
- OCR quality varies by screenshot quality.
  - Mitigation: pre-processing + confidence score + review UI.
- Excel files have inconsistent columns/names.
  - Mitigation: mapping layer + strict validation report.
- Large classes slow UI/forms.
  - Mitigation: virtualized tables + bulk operations.
- PDF formatting mismatch with school requirements.
  - Mitigation: freeze template early and validate with sample classes.

## 7) Definition of MVP Done
- Teacher can create class and import students from Excel.
- Teacher can log each session, track attendance, and upload screenshots.
- AI suggests extraction; teacher edits/confirms; data is saved.
- Teacher can manage exams and import/export notes via Excel.
- Teacher can generate full PDF report and official notes Excel export.
- Core test suite passes and app is deployed to a stable environment.
