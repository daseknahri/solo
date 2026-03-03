# Phase 05 - Exams and Notes Excel Workflow

## Objective
Support exam creation and both directions of Excel workflow (template download + filled upload).

## TODO
- [ ] Create DB models: `Exam`, `ExamResult`.
- [ ] Add exam fields: title, date, max_score, coefficient/weight.
- [x] Build API: create/update/archive exams by class.
- [ ] Build API: download exam template populated from class roster.
- [ ] Include stable row key (`student_code`) in template.
- [ ] Build filled Excel import parser for scores/notes/comments.
- [ ] Validate import: unknown students, duplicates, score out of range, missing values.
- [ ] Provide import report with row-level error reasons.
- [ ] Build UI: exam list and exam details grid.
- [ ] Build UI: upload filled exam file and preview validation.
- [ ] Persist and version exam submissions.
- [ ] Build API: export official notes Excel format.
- [ ] Add tests for parser robustness and template compatibility.

## Deliverables
- Full exam management and Excel workflow.
- Official notes export generated from saved database results.
- Import validation report for teacher correction.

## Exit Tests
- [ ] Teacher can download template, fill it offline, and re-import successfully.
- [ ] Invalid rows are rejected while valid rows are imported.
- [ ] Exported official notes file matches required format exactly.
