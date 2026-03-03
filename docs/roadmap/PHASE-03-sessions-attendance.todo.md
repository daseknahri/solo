# Phase 03 - Session Logging and Attendance

## Objective
Allow teacher to log each class hour and track per-student attendance.

## TODO
- [ ] Create DB models: `Session`, `AttendanceRecord`, `SessionUpload`.
- [ ] Support session metadata: date, start/end time, notes, teacher ID.
- [ ] Add attendance statuses: `present`, `absent`, `late`, `excused`.
- [ ] Support bulk attendance entry for full class.
- [ ] Add attendance edit window and change audit trail.
- [ ] Implement screenshot upload endpoint for session records.
- [ ] Store file metadata: hash, size, MIME, upload timestamp.
- [ ] Build UI: session creation form with attendance grid.
- [ ] Build UI: quick attendance actions (all present, mark absentees).
- [ ] Build UI: session timeline/history per class.
- [ ] Add API and UI tests for attendance integrity.

## Deliverables
- Session creation and listing.
- Per-session attendance tracking with edits.
- Screenshot attachments linked to sessions.

## Exit Tests
- [ ] Teacher can submit attendance and edit before lock deadline.
- [ ] Attendance percentages are computed correctly per student.
- [ ] Session uploads are retrievable and linked to the right session.

