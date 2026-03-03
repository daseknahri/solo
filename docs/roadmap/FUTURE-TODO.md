# Future TODO (Post-MVP)

Prioritized backlog for the next iterations after current testing.

## P0 - Stability and Operations

- [x] Add daily database backup and restore script.
- [x] Add structured application logs (JSON) and rotation.
- [x] Add uptime monitoring dashboard (owner `/ops/status` + UI panel).
- [x] Add alerting for API failures and slow responses.
- [x] Add production `.env` checklist and secret rotation plan.

## P1 - Teacher UX Improvements

- [x] Add mobile-first UI polish for workflow session actions.
- [x] Add in-app confirmation modal before destructive actions.
- [x] Add pagination/search for large student and session lists.
- [x] Add class dashboard cards (attendance trend, extraction trend, exam trend) in teacher UI.
- [x] Add session detail view in UI (view attendance + extracted headings/activities/exercises).
- [x] Add one-time owner bootstrap from UI login page.
- [x] Add past workflow session edit prefill (time/note/absences) from calendar selection.
- [x] Split exam operations into a dedicated `Exams & Notes` teacher panel (no hidden legacy dependency).
- [x] Add inline selected exam management (save changes + archive/restore) in teacher UI.
- [x] Group workflow calendar timeline by date with per-day totals.
- [x] Add exam results preview (count/average/top score + searchable per-student list) in teacher UI.
- [x] Add per-exam results export (CSV + XLSX) endpoints and UI download buttons.
- [x] Add exam-results sorting and incremental paging ("Show more") for large classes.
- [x] Add exam-result row drilldown to student profile with direct profile PDF download.
- [x] Enforce PDF-only unit document input for checklist generation (chapter/exercise series).

## P1 - AI Extraction Quality

- [x] Add screenshot pre-processing (denoise/contrast) before OCR.
- [x] Add hybrid OpenAI + heuristic post-processing (cleanup, reclassification, merge when AI misses items).
- [ ] Add per-item confidence (not just global confidence).
- [ ] Add manual correction UI for extracted items before final save.
- [ ] Add "AI wrong" feedback capture linked to upload ID.
- [ ] Build benchmark dataset of real classroom screenshots and expected JSON.

## P1 - Data and Security

- [ ] Add migration tool/versioning for schema changes.
- [ ] Add optional 2FA for owner account.
- [x] Add account lockout policy after repeated failed logins.
- [ ] Add configurable data retention policy for uploads/exports.

## P2 - Integration and Automation

- [ ] Add scheduled weekly export package per class.
- [ ] Add email delivery option for PDF/Excel reports.
- [ ] Add webhook/API integration for school information systems.
- [ ] Add CSV import adapter for schools that cannot provide Excel.

## P2 - QA and Release

- [ ] Add browser E2E tests (Playwright) for full teacher flow.
- [ ] Add load test scenario for classes with 50-60 students.
- [ ] Add release checklist automation in CI.
- [ ] Add smoke-test script run after every deployment.

## Ready-To-Test Checklist (Now)

- [ ] Open app and verify `/health` is `ok`.
- [ ] First run only: create owner from Login card bootstrap section.
- [ ] Login as owner account.
- [ ] Create teacher account from `Owner Control`.
- [ ] Copy/send invitation text (email + temp password).
- [ ] Create a class and assign teacher (during create or with assign button).
- [ ] Login as teacher and confirm assigned class visibility only.
- [ ] Create class and import student Excel.
- [ ] Start workflow unit (chapter/exercise/exam/exam correction) with uploaded doc when required.
- [ ] Start session, mark absences, check todo items, end session.
- [ ] Edit a saved session from calendar and verify changes persist.
- [ ] Create exam and import exam Excel.
- [ ] Export official notes Excel and full PDF report.
