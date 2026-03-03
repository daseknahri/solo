# Phase 04 - AI Extraction from Session Screenshots

## Objective
Convert screenshots into structured class-progress items with teacher review.

## TODO
- [ ] Define strict extraction schema (`lesson_headings`, `activities`, `exercises`).
- [ ] Add support for multiple chapter blocks in one session.
- [ ] Implement OCR pipeline with pre-processing.
- [ ] Implement AI extraction call with retry/backoff.
- [ ] Store raw OCR text and structured AI JSON.
- [ ] Add confidence score per extracted item.
- [ ] Implement heading detection for numbered and unnumbered titles.
- [ ] Ensure lessons store headings only (no full paragraph content).
- [ ] Ensure activities/exercises store full extracted content.
- [ ] Build review UI: side-by-side screenshot, OCR, suggested structure.
- [ ] Require teacher confirmation before persisting session progress.
- [ ] Add feedback flag: "AI wrong" for future prompt tuning.
- [ ] Add tests with representative screenshots and expected schema output.

## Deliverables
- End-to-end extraction pipeline (upload -> OCR -> AI -> review -> save).
- Reliable schema validation and failure handling.
- Teacher-controlled final save.

## Exit Tests
- [ ] Same screenshot always produces valid schema.
- [ ] Mixed chapter session is represented correctly in order.
- [ ] Teacher can correct extraction and save final version.

