# Phase 06 - Reporting and Administration Exports

## Objective
Generate complete class documentation for school submission on demand.

## TODO
- [ ] Define report template sections with owner requirements.
- [x] Build report query layer for class, sessions, attendance, exams.
- [x] Implement PDF generation service (PDF canvas-based).
- [ ] Include class summary page (period, teacher, totals).
- [ ] Include progress timeline with lesson headings + activities/exercises.
- [ ] Include attendance summary (per student and per session).
- [ ] Include exam summary table and statistics.
- [x] Add report generation endpoint.
- [ ] Add background report generation job.
- [x] Store generated report files with version metadata.
- [x] Add export center UI with generation history and download links.
- [x] Add owner/teacher access checks for sensitive report access.
- [x] Add tests for data correctness and endpoint behavior.

## Deliverables
- Downloadable full PDF report per class.
- Export center for both PDF and official notes Excel outputs.
- Versioned historical exports.

## Exit Tests
- [ ] Generated PDF contains all mandatory sections in correct order.
- [ ] Data in PDF/Excel matches source records exactly.
- [ ] Large classes generate reports without timeout failures.
