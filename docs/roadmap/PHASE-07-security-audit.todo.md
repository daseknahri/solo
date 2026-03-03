# Phase 07 - Security, Permissions, and Audit

## Objective
Harden access control and ensure traceability for all critical actions.

## TODO
- [x] Finalize access control model (owner + teacher).
- [x] Restrict class data access to authorized users only.
- [x] Protect file uploads against invalid MIME and extension patterns (MVP baseline).
- [ ] Encrypt sensitive data at rest where required.
- [x] Add audit logs for create/edit/import/export/delete actions (core flows).
- [x] Log AI extraction edits (before/after + user + timestamp).
- [x] Add rate limiting on upload and export endpoints.
- [x] Add session/token expiry and secure refresh flow.
- [x] Add privacy controls for student data export.
- [x] Run dependency vulnerability scans in CI.
- [x] Add security tests for access violations.

## Deliverables
- Enforced owner/teacher access boundaries.
- Audit trail for compliance and troubleshooting.
- Security baseline suitable for production pilot.

## Exit Tests
- [ ] Unauthorized users cannot read/write protected class data.
- [ ] Every critical mutation appears in audit logs.
- [ ] Security scans have no high-severity unresolved issues.
