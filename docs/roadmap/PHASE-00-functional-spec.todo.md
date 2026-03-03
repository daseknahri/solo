# Phase 00 - Functional Spec and UX Flows

## Objective
Freeze MVP scope, user flows, and data contracts before implementation.

## TODO
- [ ] Confirm access model: teacher users + single owner account.
- [ ] Write user stories for class setup, sessions, attendance, exams, exports.
- [ ] Define mandatory fields for class, student, session, attendance, exam, grade.
- [ ] Specify upload constraints (file types, max size, number of screenshots/session).
- [ ] Define AI review rule: teacher must validate/edit before save.
- [ ] Define Excel import contract for student roster.
- [ ] Define Excel import/export contract for exam notes.
- [ ] Draft wireframes: class list, class detail, session form, exam form, export center.
- [ ] Draft error states: bad Excel format, OCR low confidence, duplicate student IDs.
- [ ] Align PDF structure with school expectations.

## Deliverables
- Signed functional spec document.
- Approved wireframes.
- Data contract v1 (JSON + Excel columns).

## Exit Tests
- [ ] Every MVP feature maps to at least one user story.
- [ ] Every screen has defined inputs, outputs, and failure states.
- [ ] Excel templates are validated against a real sample file.
