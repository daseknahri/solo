# Phase 02 - Classes and Student Roster Import

## Objective
Implement class lifecycle and student list import from Excel as the system source of truth.

## TODO
- [ ] Create DB models: `Class`, `Student`, `ClassEnrollment`.
- [ ] Add unique identifiers for students (`student_code` required).
- [ ] Build API: create/update/archive class.
- [ ] Build API: list/search classes and students.
- [ ] Implement Excel parser for roster import.
- [ ] Implement import validation: required columns, duplicates, invalid codes.
- [ ] Implement import modes: replace roster vs append new students.
- [ ] Store import report (success/fail rows + reason).
- [ ] Build UI: class creation + roster upload.
- [ ] Build UI: student table with pagination/search.
- [ ] Add tests for import edge cases and idempotency.

## Deliverables
- Class management endpoints and UI.
- Reliable roster Excel import with validation report.
- Persisted audit record for each import.

## Exit Tests
- [ ] Teacher can create a class and upload roster successfully.
- [ ] Duplicate or malformed rows are rejected with explicit reasons.
- [ ] Imported roster appears in class details immediately.

