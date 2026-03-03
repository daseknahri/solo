# UI Smoke Test Checklist (Teacher Workflow)

Date: 2026-03-03

## Login + Setup

- [ ] Open `http://127.0.0.1:8000/app/`.
- [ ] If first run only: create owner from "First setup only: create owner account".
- [ ] Login as owner.
- [ ] Create a teacher account from Owner Control.
- [ ] Logout and login as teacher.

## Teacher Class Setup

- [ ] Create class.
- [ ] Import roster Excel with columns `id, name, birth_date`.
- [ ] Confirm students appear in class list.

## Workflow Unit + Session

- [ ] Start unit with `chapter` and upload document.
- [ ] Confirm todo list appears.
- [ ] Mark absent students.
- [ ] Start session.
- [ ] Check/uncheck several todo items.
- [ ] End session with date/start/end/note.
- [ ] Confirm session appears in calendar timeline.

## Past Session Edit

- [ ] Click saved session from calendar.
- [ ] Confirm date/time/note fields are prefilled.
- [ ] Confirm absent students are prefilled.
- [ ] Change note/time/absence and click `Save Edit`.
- [ ] Confirm updated values appear in calendar details.

## Unit Close + Reports

- [ ] Close active unit.
- [ ] Confirm it moves to Closed Units and can expand/collapse.
- [ ] Download closed unit document.
- [ ] Download class full PDF report and official notes Excel from class/export flow.
