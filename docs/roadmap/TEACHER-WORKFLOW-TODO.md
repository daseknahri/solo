# Teacher Workflow TODO

Status: Completed (MVP)
Owner: Codex + User
Last Updated: 2026-03-03

## Goal
Build a simple teacher-first workflow:
- Select class
- Start a unit (chapter / exercise series / exam)
- AI generates checklist todo
- Start session (attendance at start)
- Check boxes during session
- End session (set date/start/end time if needed)
- Save into calendar timeline with absences + checked items

## Phase 1 - Backend Data + API
- [x] Add workflow models: unit, checklist item, session checklist action
- [x] Add schema compatibility (new tables via metadata create)
- [x] Add workflow router endpoints:
  - [x] start unit with file upload + AI parsing
  - [x] get class workflow workspace
  - [x] toggle checklist item
  - [x] start session
  - [x] end session with editable date/time
  - [x] close unit
  - [x] calendar feed
- [x] Register new router in main app

## Phase 2 - AI Unit Parsing
- [x] Add PDF text extraction helper (pypdf)
- [x] Add OpenAI parser for chapter checklist tree
- [x] Add OpenAI parser for exercise checklist
- [x] Add exam template item ("Supervision")
- [x] Add deterministic fallback parser
- [x] Improve chapter hierarchy quality for noisy PDFs

## Phase 3 - Teacher UI (Simple Workflow)
- [x] Add class workflow sidebar/dropdown UX polish
- [x] Add "Start New Unit" panel (type + title + planned hours + upload)
- [x] Render active unit checklist with parent-child check logic
- [x] Add "Start Session" panel with attendance
- [x] Add "End Session" modal with editable date/start/end
- [x] Add collapsed closed units list with dropdown details
- [x] Add calendar timeline view in same page

## Phase 4 - Validation
- [x] Add backend tests for full workflow lifecycle
- [x] Add UI smoke test checklist
- [x] Run full test suite

## Notes Found During Build
- Keep existing quick-submit flow untouched for compatibility.
- New workflow is additive and teacher-focused.
- If no active session exists, checklist toggles are rejected to preserve session history integrity.
- Attendance in workflow uses present/absent only.
- New unit type added: `exam_correction`.
- Past sessions can be edited by calling end-session save again.
- Multiple sessions on the same day are allowed.
- Workflow calendar/session payload now includes `absent_student_ids` for accurate past-session edit prefill.
- OpenAI extraction now sends image + OCR text together to improve low-OCR screenshot extraction quality.
- Added one-time owner bootstrap UI in login screen for first deployment setup.
