from io import BytesIO
import os
import sys
from tempfile import NamedTemporaryFile
import types
import uuid

from openpyxl import Workbook, load_workbook
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


def _build_roster_file(rows: list[tuple[str, str]]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(("student_code", "full_name"))
    for row in rows:
        sheet.append(row)
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def _build_exam_file(rows: list[tuple[str, str, float, str, str]]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(("student_code", "full_name", "score", "note", "teacher_comment"))
    for row in rows:
        sheet.append(row)
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def _build_notescc_exam_file(rows: list[tuple[str, str, float]]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "NotesCC"
    for idx, (code, name, score) in enumerate(rows, start=18):
        sheet.cell(idx, 3).value = code
        sheet.cell(idx, 4).value = name
        sheet.cell(idx, 7).value = score
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def _build_notescc_list_file(rows: list[tuple[str, str, str, str]]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "NotesCC"
    sheet.cell(16, 2).value = "ID"
    sheet.cell(16, 3).value = "student_code"
    sheet.cell(16, 4).value = "name"
    sheet.cell(16, 6).value = "birth_date"
    for idx, (external_id, code, name, birth_date) in enumerate(rows, start=18):
        sheet.cell(idx, 2).value = external_id
        sheet.cell(idx, 3).value = code
        sheet.cell(idx, 4).value = name
        sheet.cell(idx, 6).value = birth_date
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def _build_exam_list_file(rows: list[tuple[str, str, str, float, float, float, float]]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(("id", "name", "birth_date", "note_1", "note_2", "note_3", "note"))
    for row in rows:
        sheet.append(row)
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def _build_pdf_file(lines: list[str]) -> bytes:
    output = BytesIO()
    pdf = canvas.Canvas(output, pagesize=A4)
    _, page_height = A4
    y = page_height - 48
    for line in lines:
        pdf.drawString(42, y, line)
        y -= 18
        if y < 48:
            pdf.showPage()
            y = page_height - 48
    pdf.save()
    return output.getvalue()


def _auth_headers(client) -> dict[str, str]:
    owner_payload = {"email": "owner@app.local", "password": "OwnerPass123", "full_name": "Owner"}
    bootstrap_resp = client.post("/auth/bootstrap-owner", json=owner_payload)
    assert bootstrap_resp.status_code in (201, 400)
    login_resp = client.post("/auth/login", json={"email": owner_payload["email"], "password": owner_payload["password"]})
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _login_headers(client, email: str, password: str) -> dict[str, str]:
    login_resp = client.post("/auth/login", json={"email": email, "password": password})
    assert login_resp.status_code == 200
    return {"Authorization": f"Bearer {login_resp.json()['access_token']}"}


def _create_teacher_and_login(client, owner_headers: dict[str, str]) -> tuple[int, dict[str, str]]:
    email = f"teacher_{uuid.uuid4().hex[:8]}@app.local"
    password = "TeacherPass123"
    create_resp = client.post(
        "/auth/users",
        headers=owner_headers,
        json={"email": email, "password": password, "full_name": "Teacher", "role": "teacher"},
    )
    assert create_resp.status_code == 201
    teacher_id = create_resp.json()["id"]
    login_resp = client.post("/auth/login", json={"email": email, "password": password})
    assert login_resp.status_code == 200
    return teacher_id, {"Authorization": f"Bearer {login_resp.json()['access_token']}"}


def test_heuristic_extract_supports_compact_numbered_and_french_keywords():
    from app.services.extraction import _heuristic_extract

    raw_text = (
        "Chapitre2: Calcul litteral - Identites remarquables\n"
        "1.Developpement par la distributivite\n"
        "Propriete: Developper un produit.\n"
        "Exemples: Calculs de demonstration.\n"
        "Application: Developper et simplifier.\n"
        "2.Developpement a l'aide des identites remarquables\n"
        "Exercice 1: Resoudre l'equation.\n"
    )
    extracted = _heuristic_extract(raw_text)
    assert any(item.startswith("Chapitre2") for item in extracted["lesson_headings"])
    assert "1.Developpement par la distributivite" in extracted["lesson_headings"]
    assert any("2.Developpement" in item for item in extracted["lesson_headings"])
    assert len(extracted["activities"]) >= 2
    assert len(extracted["exercises"]) >= 1


def test_extract_structured_progress_falls_back_when_openai_returns_empty(monkeypatch):
    from app.services import extraction

    def fake_openai(raw_text, image_path=None):
        return (
            {
                "confidence": 0.92,
                "lesson_headings": [],
                "activities": [],
                "exercises": [],
                "raw_text": raw_text,
                "provider": "openai",
                "model": "gpt-fake",
                "fallback_reason": None,
            },
            None,
        )

    monkeypatch.setattr(extraction, "_openai_extract", fake_openai)
    parsed = extraction.extract_structured_progress(
        "1.Developpement par la distributivite\nExercice 1: factoriser"
    )
    assert parsed["provider"] == "heuristic"
    assert parsed["fallback_reason"] == "openai_empty_result"
    assert parsed["lesson_headings"]
    assert parsed["exercises"]


def test_resolve_raw_text_uses_best_ocr_candidate(monkeypatch):
    from PIL import Image
    from app.services import extraction

    with NamedTemporaryFile(suffix=".png", delete=False) as temp:
        temp_path = temp.name
    try:
        image = Image.new("RGB", (120, 40), color="white")
        image.save(temp_path)

        fake_module = types.SimpleNamespace()
        fake_module.Output = types.SimpleNamespace(DICT="dict")

        def fake_image_to_string(_image, lang=None, config=""):
            if config == "--psm 4":
                return "1.Developpement par la distributivite\nExercice 1: factoriser"
            return "blurry noise"

        def fake_image_to_data(_image, lang=None, config="", output_type=None):
            if config == "--psm 4":
                return {"conf": ["88", "84"], "text": ["1.Developpement", "Exercice"]}
            return {"conf": ["12"], "text": ["noise"]}

        fake_module.image_to_string = fake_image_to_string
        fake_module.image_to_data = fake_image_to_data
        monkeypatch.setitem(sys.modules, "pytesseract", fake_module)

        text = extraction.resolve_raw_text(temp_path, None)
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)

    assert "1.Developpement" in text
    assert "Exercice 1" in text


def test_sanitize_result_reclassifies_and_cleans_lines():
    from app.services.extraction import _sanitize_result

    parsed = _sanitize_result(
        {
            "confidence": 0.8,
            "lesson_headings": ["  1.2 Equations  ", "• Exercice 2 page 44"],
            "activities": ["\u25aa Propriete: distributivite"],
            "exercises": [],
        },
        "raw",
        provider="openai",
        model="gpt-fake",
    )
    assert "1.2 Equations" in parsed["lesson_headings"]
    assert any("Exercice 2 page 44" in row for row in parsed["exercises"])
    assert any("Propriete: distributivite" in row for row in parsed["activities"])


def test_extract_structured_progress_augments_openai_with_heuristic(monkeypatch):
    from app.services import extraction

    def fake_openai(raw_text, image_path=None):
        return (
            {
                "confidence": 0.61,
                "lesson_headings": ["Chapitre 2: Calcul litteral"],
                "activities": [],
                "exercises": [],
                "raw_text": raw_text,
                "provider": "openai",
                "model": "gpt-fake",
                "fallback_reason": None,
            },
            None,
        )

    monkeypatch.setattr(extraction, "_openai_extract", fake_openai)
    raw_text = (
        "1.1 Developpement par la distributivite\n"
        "Propriete: k(a+b)=ka+kb\n"
        "Exercice 1: simplifier\n"
    )
    parsed = extraction.extract_structured_progress(raw_text)
    assert parsed["provider"] == "openai"
    assert any("1.1" in row for row in parsed["lesson_headings"])
    assert any("Propriete" in row for row in parsed["activities"])
    assert any("Exercice 1" in row for row in parsed["exercises"])
    assert parsed["fallback_reason"] == "openai_augmented_with_heuristic"


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_workflow_unit_session_lifecycle(client):
    headers = _auth_headers(client)
    class_resp = client.post("/classes", json={"name": "Workflow 2APIC", "subject": "Math", "level": "2APIC"}, headers=headers)
    assert class_resp.status_code == 201
    class_id = class_resp.json()["id"]

    roster = _build_roster_file([("STD001", "Alice"), ("STD002", "Bob")])
    import_resp = client.post(
        f"/classes/{class_id}/students/import",
        headers=headers,
        files={"file": ("students.xlsx", roster, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert import_resp.status_code == 200
    students = client.get(f"/classes/{class_id}/students", headers=headers).json()
    assert len(students) == 2

    source_text_lines = [
        "Chapitre 1: Calcul litteral",
        "1.1 Developpement",
        "Propriete: distributivite",
        "Exemples: simplifier",
        "2. Identites remarquables",
        "Definition: (a+b)^2",
    ]
    source_pdf = _build_pdf_file(source_text_lines)
    start_unit_resp = client.post(
        f"/workflow/classes/{class_id}/units/start",
        headers=headers,
        data={"unit_type": "chapter", "title": "Chapitre 1", "planned_hours": "6"},
        files={"file": ("chapter.pdf", source_pdf, "application/pdf")},
    )
    assert start_unit_resp.status_code == 201
    unit = start_unit_resp.json()
    assert unit["status"] == "active"
    assert unit["unit_type"] == "chapter"
    assert unit["progress_total"] >= 1

    workspace_resp = client.get(f"/workflow/classes/{class_id}", headers=headers)
    assert workspace_resp.status_code == 200
    workspace = workspace_resp.json()
    assert workspace["active_unit"]["id"] == unit["id"]
    assert workspace["active_session"] is None

    absent_ids = [students[0]["id"]]
    start_session_resp = client.post(
        f"/workflow/classes/{class_id}/sessions/start",
        headers=headers,
        json={"absent_student_ids": absent_ids},
    )
    assert start_session_resp.status_code == 201
    session = start_session_resp.json()
    session_id = session["id"]
    assert session["absent_count"] == 1
    assert sorted(session["absent_student_ids"]) == sorted(absent_ids)

    item_id = workspace["active_unit"]["checklist"][0]["id"]
    toggle_resp = client.post(
        f"/workflow/classes/{class_id}/sessions/{session_id}/items/{item_id}/toggle",
        headers=headers,
        json={"checked": True},
    )
    assert toggle_resp.status_code == 200
    assert toggle_resp.json()["is_completed"] is True

    end_session_resp = client.post(
        f"/workflow/classes/{class_id}/sessions/{session_id}/end",
        headers=headers,
        json={
            "session_date": "2026-03-03",
            "start_time": "08:00:00",
            "end_time": "10:00:00",
            "absent_student_ids": absent_ids,
            "note": "Session complete",
        },
    )
    assert end_session_resp.status_code == 200
    assert end_session_resp.json()["end_time"] == "10:00:00"

    # Past sessions remain editable.
    edit_past_resp = client.post(
        f"/workflow/classes/{class_id}/sessions/{session_id}/end",
        headers=headers,
        json={"note": "Session edited after save", "end_time": "10:30:00"},
    )
    assert edit_past_resp.status_code == 200
    assert edit_past_resp.json()["end_time"] == "10:30:00"

    # Multiple sessions on same day are allowed.
    second_session_resp = client.post(
        f"/workflow/classes/{class_id}/sessions/start",
        headers=headers,
        json={"absent_student_ids": []},
    )
    assert second_session_resp.status_code == 201

    calendar_resp = client.get(f"/workflow/classes/{class_id}/calendar", headers=headers)
    assert calendar_resp.status_code == 200
    events = calendar_resp.json()
    assert len(events) >= 1
    assert events[0]["class_id"] == class_id
    session_event = next((row for row in events if row["session_id"] == session_id), None)
    assert session_event is not None
    assert sorted(session_event["absent_student_ids"]) == sorted(absent_ids)

    close_unit_resp = client.post(f"/workflow/classes/{class_id}/units/{unit['id']}/close", headers=headers)
    assert close_unit_resp.status_code == 409  # second session still open

    # End second session then close unit.
    second_id = second_session_resp.json()["id"]
    close_open_resp = client.post(
        f"/workflow/classes/{class_id}/sessions/{second_id}/end",
        headers=headers,
        json={"end_time": "11:00:00"},
    )
    assert close_open_resp.status_code == 200
    close_unit_resp = client.post(f"/workflow/classes/{class_id}/units/{unit['id']}/close", headers=headers)
    assert close_unit_resp.status_code == 200
    assert close_unit_resp.json()["status"] == "closed"

    exam_correction_resp = client.post(
        f"/workflow/classes/{class_id}/units/start",
        headers=headers,
        data={"unit_type": "exam_correction", "title": "Correction CC1"},
    )
    assert exam_correction_resp.status_code == 201
    assert exam_correction_resp.json()["unit_type"] == "exam_correction"


def test_workflow_start_unit_from_pdf_generates_todo_tree(client, monkeypatch):
    from app.services import workflow as workflow_service

    monkeypatch.setattr(workflow_service, "OPENAI_API_KEY", "")
    monkeypatch.setattr(
        workflow_service,
        "_ocr_pdf_pages",
        lambda _source, *, max_pages: [
            "Chapitre 2 : Calcul litteral - Identites remarquables",
            "1. Developpement",
            "1.1 Developpement par la distributivite",
            "Propriete : k(a+b)=ka+kb",
            "Exemple : developper des expressions",
            "2. Identites remarquables",
            "2.1 (a+b)^2",
        ],
    )
    headers = _auth_headers(client)
    class_resp = client.post("/classes", json={"name": "Workflow PDF 2APIC", "subject": "Math"}, headers=headers)
    assert class_resp.status_code == 201
    class_id = class_resp.json()["id"]

    pdf_bytes = _build_pdf_file(
        [
            "Chapitre 2 : Calcul litteral - Identites remarquables",
            "1. Developpement",
            "1.1 Developpement par la distributivite",
            "Propriete : k(a+b)=ka+kb",
            "Exemple : developper des expressions",
            "2. Identites remarquables",
            "2.1 (a+b)^2",
        ]
    )
    start_unit_resp = client.post(
        f"/workflow/classes/{class_id}/units/start",
        headers=headers,
        data={"unit_type": "chapter", "title": "Chapitre 2", "planned_hours": "6"},
        files={"file": ("chapter.pdf", pdf_bytes, "application/pdf")},
    )
    assert start_unit_resp.status_code == 201
    unit = start_unit_resp.json()
    assert unit["unit_type"] == "chapter"
    assert unit["progress_total"] >= 4
    checklist = unit["checklist"]
    assert checklist

    def flatten(nodes):
        output = []
        for node in nodes:
            output.append(node)
            output.extend(flatten(node.get("children", [])))
        return output

    flat = flatten(checklist)
    titles = [str(node.get("title", "")).lower() for node in flat]
    assert any("chapitre 2" in title for title in titles)
    assert any("1.1" in title or "distributivite" in title for title in titles)
    assert any(int(node.get("depth", 0)) > 0 for node in flat)


def test_workflow_start_unit_rejects_non_pdf_document(client):
    headers = _auth_headers(client)
    class_resp = client.post("/classes", json={"name": "Workflow PDF Strict", "subject": "Math"}, headers=headers)
    assert class_resp.status_code == 201
    class_id = class_resp.json()["id"]

    text_content = b"Chapitre 1\n1.1 Developpement"
    start_unit_resp = client.post(
        f"/workflow/classes/{class_id}/units/start",
        headers=headers,
        data={"unit_type": "chapter", "title": "Chapitre 1"},
        files={"file": ("chapter.txt", text_content, "text/plain")},
    )
    assert start_unit_resp.status_code == 400
    assert "Only PDF documents are supported" in str(start_unit_resp.json().get("detail", ""))


def test_classes_students_sessions_and_extraction(client):
    headers = _auth_headers(client)
    class_resp = client.post("/classes", json={"name": "2APIC-3", "subject": "Math", "level": "2APIC"}, headers=headers)
    assert class_resp.status_code == 201
    class_id = class_resp.json()["id"]

    roster = _build_roster_file([("STD001", "Alice"), ("STD002", "Bob")])
    import_resp = client.post(
        f"/classes/{class_id}/students/import",
        headers=headers,
        files={"file": ("students.xlsx", roster, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert import_resp.status_code == 200
    assert import_resp.json()["created"] == 2

    students = client.get(f"/classes/{class_id}/students", headers=headers).json()
    assert len(students) == 2

    session_resp = client.post(
        f"/classes/{class_id}/sessions",
        headers=headers,
        json={"session_date": "2026-03-02", "start_time": "08:00:00", "end_time": "09:00:00", "note": "chapter progress"},
    )
    assert session_resp.status_code == 201
    session_id = session_resp.json()["id"]

    attendance_payload = [
        {"student_id": students[0]["id"], "status": "present", "minutes_late": 0},
        {"student_id": students[1]["id"], "status": "late", "minutes_late": 10},
    ]
    attendance_resp = client.put(f"/sessions/{session_id}/attendance", json=attendance_payload, headers=headers)
    assert attendance_resp.status_code == 200
    assert len(attendance_resp.json()) == 2
    attendance_summary_resp = client.get(f"/classes/{class_id}/attendance-summary", headers=headers)
    assert attendance_summary_resp.status_code == 200
    assert attendance_summary_resp.json()["total_sessions"] == 1
    student_profile_resp = client.get(f"/classes/{class_id}/students/{students[0]['id']}/profile", headers=headers)
    assert student_profile_resp.status_code == 200
    profile = student_profile_resp.json()
    assert profile["student"]["student_code"] == students[0]["student_code"]
    assert profile["attendance"]["total_rows"] == 1
    student_profile_pdf_resp = client.get(
        f"/classes/{class_id}/students/{students[0]['id']}/reports/profile.pdf",
        headers=headers,
    )
    assert student_profile_pdf_resp.status_code == 200
    assert student_profile_pdf_resp.content.startswith(b"%PDF")
    dashboard_resp = client.get(f"/classes/{class_id}/dashboard", headers=headers)
    assert dashboard_resp.status_code == 200
    assert dashboard_resp.json()["counts"]["students"] == 2
    assert "attendance_trend" in dashboard_resp.json()
    assert "extraction_metrics" in dashboard_resp.json()
    assert "exam_trend" in dashboard_resp.json()

    upload_resp = client.post(
        f"/sessions/{session_id}/uploads",
        headers=headers,
        files={"file": ("board.jpg", b"fake-image", "image/jpeg")},
        data={"raw_text": "1 Algebra\n1.1 Equations\nActivity: Solve by substitution\nExercise 1 page 20"},
    )
    assert upload_resp.status_code == 201
    extraction = upload_resp.json()
    assert extraction["lesson_headings"] == ["1 Algebra", "1.1 Equations"]
    assert len(extraction["activities"]) == 1
    assert len(extraction["exercises"]) == 1
    assert extraction["provider"] in {"heuristic", "openai"}

    confirm_payload = {
        "items": [
            {"item_type": "lesson", "heading": "1 Algebra", "position": 1},
            {"item_type": "lesson", "heading": "1.1 Equations", "position": 2},
            {
                "item_type": "activity",
                "heading": "Activity: Solve by substitution",
                "content": "Activity: Solve by substitution",
                "position": 3,
            },
            {
                "item_type": "exercise",
                "heading": "Exercise 1 page 20",
                "content": "Exercise 1 page 20",
                "position": 4,
            },
        ]
    }
    confirm_resp = client.post(f"/sessions/{session_id}/confirm-extraction", json=confirm_payload, headers=headers)
    assert confirm_resp.status_code == 200
    assert len(confirm_resp.json()) == 4

    class_audit_resp = client.get(f"/classes/{class_id}/audit-logs", headers=headers)
    assert class_audit_resp.status_code == 200
    extraction_entries = [row for row in class_audit_resp.json()["items"] if row["action"] == "extraction.confirm"]
    assert extraction_entries
    extraction_details = extraction_entries[0]["details"] or {}
    assert "before_items" in extraction_details
    assert "after_items" in extraction_details

    update_resp = client.put(
        f"/sessions/{session_id}",
        headers=headers,
        json={"note": "updated chapter progress"},
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["note"] == "updated chapter progress"

    session_detail_resp = client.get(f"/sessions/{session_id}", headers=headers)
    assert session_detail_resp.status_code == 200
    session_detail = session_detail_resp.json()
    assert session_detail["session"]["note"] == "updated chapter progress"
    assert len(session_detail["attendance"]) == 2
    assert len(session_detail["progress_items"]) == 4

    timeline_resp = client.get(f"/classes/{class_id}/timeline", headers=headers)
    assert timeline_resp.status_code == 200
    assert timeline_resp.json()["sessions"][0]["session_id"] == session_id
    timeline_filtered_resp = client.get(
        f"/classes/{class_id}/timeline?note_query=updated&has_progress=true",
        headers=headers,
    )
    assert timeline_filtered_resp.status_code == 200
    assert len(timeline_filtered_resp.json()["sessions"]) == 1
    timeline_reviewed_resp = client.get(
        f"/classes/{class_id}/timeline?has_reviewed_upload=true",
        headers=headers,
    )
    assert timeline_reviewed_resp.status_code == 200
    assert len(timeline_reviewed_resp.json()["sessions"]) == 1

    attendance_csv_resp = client.get(f"/classes/{class_id}/attendance-export.csv", headers=headers)
    assert attendance_csv_resp.status_code == 200
    assert "text/csv" in attendance_csv_resp.headers["content-type"]
    text = attendance_csv_resp.text
    assert "session_date,session_id,student_code,full_name,status,minutes_late,comment" in text
    assert "STD001" in text

    dashboard_after_extraction = client.get(f"/classes/{class_id}/dashboard", headers=headers)
    assert dashboard_after_extraction.status_code == 200
    metrics = dashboard_after_extraction.json()["extraction_metrics"]
    assert metrics["sample_size"] >= 1
    assert isinstance(metrics["average_confidence"], float)


def test_quick_submit_session_flow(client):
    headers = _auth_headers(client)
    class_resp = client.post("/classes", json={"name": "Quick Submit Class", "subject": "Math"}, headers=headers)
    assert class_resp.status_code == 201
    class_id = class_resp.json()["id"]

    roster = _build_roster_file([("STD701", "Meryem"), ("STD702", "Omar")])
    import_resp = client.post(
        f"/classes/{class_id}/students/import",
        headers=headers,
        files={"file": ("students.xlsx", roster, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert import_resp.status_code == 200

    students = client.get(f"/classes/{class_id}/students", headers=headers).json()
    absent_id = students[0]["id"]
    quick_submit_resp = client.post(
        f"/classes/{class_id}/quick-submit",
        headers=headers,
        files={"file": ("board.jpg", b"fake-image", "image/jpeg")},
        data={
            "absent_student_ids": f"[{absent_id}]",
            "raw_text": "1 Geometry\n1.1 Triangles\nActivity: classify triangles\nExercise 1 page 44",
        },
    )
    assert quick_submit_resp.status_code == 201
    payload = quick_submit_resp.json()
    assert payload["class_id"] == class_id
    assert payload["absent_students"] == 1
    assert payload["lesson_headings_count"] == 2
    assert payload["activities_count"] == 1
    assert payload["exercises_count"] == 1
    assert payload["provider"] in {"heuristic", "openai"}

    session_id = payload["session_id"]
    detail_resp = client.get(f"/sessions/{session_id}", headers=headers)
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert len(detail["attendance"]) == 2
    absent_rows = [row for row in detail["attendance"] if row["status"] == "absent"]
    present_rows = [row for row in detail["attendance"] if row["status"] == "present"]
    assert len(absent_rows) == 1
    assert len(present_rows) == 1
    assert len(detail["progress_items"]) == 4
    assert len(detail["uploads"]) == 1
    assert detail["uploads"][0]["reviewed"] is True


def test_quick_submit_rejects_unknown_absent_student(client):
    headers = _auth_headers(client)
    class_resp = client.post("/classes", json={"name": "Quick Submit Validation"}, headers=headers)
    assert class_resp.status_code == 201
    class_id = class_resp.json()["id"]

    roster = _build_roster_file([("STD801", "Yasmin")])
    import_resp = client.post(
        f"/classes/{class_id}/students/import",
        headers=headers,
        files={"file": ("students.xlsx", roster, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert import_resp.status_code == 200

    invalid_absent_resp = client.post(
        f"/classes/{class_id}/quick-submit",
        headers=headers,
        files={"file": ("board.jpg", b"fake-image", "image/jpeg")},
        data={
            "absent_student_ids": "[999999]",
            "raw_text": "1 Numbers",
        },
    )
    assert invalid_absent_resp.status_code == 400
    assert "Unknown student ids" in str(invalid_absent_resp.json()["detail"])


def test_class_archive_restore_and_write_lock(client):
    headers = _auth_headers(client)
    class_resp = client.post("/classes", json={"name": "Archive Class", "subject": "Math"}, headers=headers)
    assert class_resp.status_code == 201
    class_id = class_resp.json()["id"]

    list_before = client.get("/classes", headers=headers)
    assert list_before.status_code == 200
    assert any(item["id"] == class_id for item in list_before.json())

    archive_resp = client.post(f"/classes/{class_id}/archive", headers=headers)
    assert archive_resp.status_code == 200
    assert archive_resp.json()["is_archived"] is True

    list_after_archive = client.get("/classes", headers=headers)
    assert list_after_archive.status_code == 200
    assert all(item["id"] != class_id for item in list_after_archive.json())

    list_with_archived = client.get("/classes?include_archived=true", headers=headers)
    assert list_with_archived.status_code == 200
    archived_row = next(item for item in list_with_archived.json() if item["id"] == class_id)
    assert archived_row["is_archived"] is True

    blocked_session_resp = client.post(
        f"/classes/{class_id}/sessions",
        headers=headers,
        json={"session_date": "2026-03-02"},
    )
    assert blocked_session_resp.status_code == 409

    restore_resp = client.post(f"/classes/{class_id}/restore", headers=headers)
    assert restore_resp.status_code == 200
    assert restore_resp.json()["is_archived"] is False

    create_session_after_restore = client.post(
        f"/classes/{class_id}/sessions",
        headers=headers,
        json={"session_date": "2026-03-02"},
    )
    assert create_session_after_restore.status_code == 201


def test_exam_excel_flow_and_exports(client):
    headers = _auth_headers(client)
    class_resp = client.post("/classes", json={"name": "2APIC-3"}, headers=headers)
    class_id = class_resp.json()["id"]
    roster = _build_roster_file([("STD010", "Nora"), ("STD011", "Youssef")])
    client.post(
        f"/classes/{class_id}/students/import",
        headers=headers,
        files={"file": ("students.xlsx", roster, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )

    exam_resp = client.post(
        f"/classes/{class_id}/exams",
        headers=headers,
        json={"title": "CC1", "exam_date": "2026-03-02", "max_score": 20, "weight": 1},
    )
    assert exam_resp.status_code == 201
    exam_id = exam_resp.json()["id"]

    template_resp = client.get(f"/exams/{exam_id}/template", headers=headers)
    assert template_resp.status_code == 200
    workbook = load_workbook(filename=BytesIO(template_resp.content), data_only=True)
    sheet = workbook.active
    assert sheet.max_row == 3

    results_file = _build_exam_file(
        [
            ("STD010", "Nora", 18, "A", "Good"),
            ("STD011", "Youssef", 16.5, "B+", "Can improve speed"),
        ]
    )
    import_resp = client.post(
        f"/exams/{exam_id}/results/import",
        headers=headers,
        files={"file": ("results.xlsx", results_file, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert import_resp.status_code == 200
    assert import_resp.json()["imported"] == 2

    results_resp = client.get(f"/exams/{exam_id}/results", headers=headers)
    assert results_resp.status_code == 200
    assert len(results_resp.json()) == 2
    results_csv_resp = client.get(f"/exams/{exam_id}/results.csv", headers=headers)
    assert results_csv_resp.status_code == 200
    assert "text/csv" in results_csv_resp.headers["content-type"]
    assert "student_code,full_name,score,max_score,note,teacher_comment" in results_csv_resp.text
    assert "STD010" in results_csv_resp.text
    results_xlsx_resp = client.get(f"/exams/{exam_id}/results.xlsx", headers=headers)
    assert results_xlsx_resp.status_code == 200
    export_wb = load_workbook(filename=BytesIO(results_xlsx_resp.content), data_only=True)
    export_sheet = export_wb.active
    assert export_sheet.cell(1, 1).value == "student_code"
    assert export_sheet.cell(2, 1).value == "STD010"
    students = client.get(f"/classes/{class_id}/students", headers=headers).json()
    nora = next(student for student in students if student["student_code"] == "STD010")
    nora_profile = client.get(f"/classes/{class_id}/students/{nora['id']}/profile", headers=headers)
    assert nora_profile.status_code == 200
    assert nora_profile.json()["exams"]["count"] == 1
    assert float(nora_profile.json()["exams"]["results"][0]["score"]) == 18.0
    exam_summary_resp = client.get(f"/classes/{class_id}/exam-summary", headers=headers)
    assert exam_summary_resp.status_code == 200
    assert exam_summary_resp.json()["exams"][0]["average_score"] == 17.25
    exam_dashboard = client.get(f"/classes/{class_id}/dashboard", headers=headers)
    assert exam_dashboard.status_code == 200
    assert len(exam_dashboard.json()["exam_trend"]) >= 1

    export_excel_resp = client.get(f"/classes/{class_id}/reports/official-notes.xlsx", headers=headers)
    assert export_excel_resp.status_code == 200
    export_pdf_resp = client.get(f"/classes/{class_id}/reports/full.pdf", headers=headers)
    assert export_pdf_resp.status_code == 200
    assert export_pdf_resp.content.startswith(b"%PDF")


def test_import_students_from_notescc_list_format(client):
    headers = _auth_headers(client)
    class_resp = client.post("/classes", json={"name": "NotesCC List Class"}, headers=headers)
    assert class_resp.status_code == 201
    class_id = class_resp.json()["id"]

    roster = _build_notescc_list_file(
        [
            ("10934196", "A161027646", "Ismail", "23-03-2011"),
            ("10851611", "A166022053", "Adam", "28-08-2010"),
        ]
    )
    import_resp = client.post(
        f"/classes/{class_id}/students/import",
        headers=headers,
        files={"file": ("list_notescc.xlsx", roster, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert import_resp.status_code == 200
    assert import_resp.json()["created"] == 2

    students = client.get(f"/classes/{class_id}/students", headers=headers).json()
    assert len(students) == 2
    ismail = next(row for row in students if row["student_code"] == "A161027646")
    assert ismail["external_id"] == "10934196"
    assert ismail["birth_date"] == "2011-03-23"


def test_exam_import_from_id_name_birthdate_notes_layout(client):
    headers = _auth_headers(client)
    class_resp = client.post("/classes", json={"name": "Exam Notes Layout"}, headers=headers)
    assert class_resp.status_code == 201
    class_id = class_resp.json()["id"]

    roster = _build_notescc_list_file(
        [
            ("2001", "STD2001", "Sara", "14-08-2012"),
            ("2002", "STD2002", "Omar", "01-03-2012"),
        ]
    )
    import_resp = client.post(
        f"/classes/{class_id}/students/import",
        headers=headers,
        files={"file": ("students_layout.xlsx", roster, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert import_resp.status_code == 200

    exam_resp = client.post(
        f"/classes/{class_id}/exams",
        headers=headers,
        json={"title": "CC Layout", "exam_date": "2026-03-09", "max_score": 20, "weight": 1},
    )
    assert exam_resp.status_code == 201
    exam_id = exam_resp.json()["id"]

    results_file = _build_exam_list_file(
        [
            ("STD2001", "Sara", "2012-08-14", 12, 14, 16, 15.5),
            ("STD2002", "Omar", "2012-03-01", 10, 11, 13, 12.0),
        ]
    )
    import_exam_resp = client.post(
        f"/exams/{exam_id}/results/import",
        headers=headers,
        files={"file": ("results_layout.xlsx", results_file, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert import_exam_resp.status_code == 200
    assert import_exam_resp.json()["imported"] == 2

    results_resp = client.get(f"/exams/{exam_id}/results", headers=headers)
    assert results_resp.status_code == 200
    result_map = {row["student_code"]: float(row["score"]) for row in results_resp.json()}
    assert result_map["STD2001"] == 15.5
    assert result_map["STD2002"] == 12.0


def test_exam_update_archive_restore(client):
    headers = _auth_headers(client)
    class_resp = client.post("/classes", json={"name": "Exam Archive Class"}, headers=headers)
    assert class_resp.status_code == 201
    class_id = class_resp.json()["id"]

    roster = _build_roster_file([("STD300", "Rita"), ("STD301", "Amine")])
    roster_resp = client.post(
        f"/classes/{class_id}/students/import",
        headers=headers,
        files={"file": ("students.xlsx", roster, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert roster_resp.status_code == 200

    exam_resp = client.post(
        f"/classes/{class_id}/exams",
        headers=headers,
        json={"title": "CC-Archive", "exam_date": "2026-03-05", "max_score": 20, "weight": 1},
    )
    assert exam_resp.status_code == 201
    exam_id = exam_resp.json()["id"]

    update_resp = client.put(
        f"/exams/{exam_id}",
        headers=headers,
        json={"title": "CC-Archive-Updated", "max_score": 25, "weight": 2},
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["title"] == "CC-Archive-Updated"
    assert float(update_resp.json()["max_score"]) == 25.0
    assert float(update_resp.json()["weight"]) == 2.0

    archive_resp = client.post(f"/exams/{exam_id}/archive", headers=headers)
    assert archive_resp.status_code == 200
    assert archive_resp.json()["is_archived"] is True

    list_default = client.get(f"/classes/{class_id}/exams", headers=headers)
    assert list_default.status_code == 200
    assert all(exam["id"] != exam_id for exam in list_default.json())

    list_all = client.get(f"/classes/{class_id}/exams?include_archived=true", headers=headers)
    assert list_all.status_code == 200
    archived_row = next(exam for exam in list_all.json() if exam["id"] == exam_id)
    assert archived_row["is_archived"] is True

    results_file = _build_exam_file(
        [
            ("STD300", "Rita", 18, "A", ""),
            ("STD301", "Amine", 19, "A+", ""),
        ]
    )
    import_blocked_resp = client.post(
        f"/exams/{exam_id}/results/import",
        headers=headers,
        files={"file": ("results.xlsx", results_file, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert import_blocked_resp.status_code == 409

    restore_resp = client.post(f"/exams/{exam_id}/restore", headers=headers)
    assert restore_resp.status_code == 200
    assert restore_resp.json()["is_archived"] is False

    import_ok_resp = client.post(
        f"/exams/{exam_id}/results/import",
        headers=headers,
        files={"file": ("results.xlsx", results_file, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert import_ok_resp.status_code == 200
    assert import_ok_resp.json()["imported"] == 2


def test_import_notescc_exam_format_and_template_export(client):
    headers = _auth_headers(client)
    class_resp = client.post("/classes", json={"name": "2APIC-3", "subject": "Math"}, headers=headers)
    class_id = class_resp.json()["id"]
    roster = _build_roster_file([("STD100", "Amina"), ("STD101", "Salim")])
    client.post(
        f"/classes/{class_id}/students/import",
        headers=headers,
        files={"file": ("students.xlsx", roster, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )

    exam_resp = client.post(
        f"/classes/{class_id}/exams",
        headers=headers,
        json={"title": "CC1", "exam_date": "2026-03-03", "max_score": 20, "weight": 1},
    )
    exam_id = exam_resp.json()["id"]

    notescc_file = _build_notescc_exam_file([("STD100", "Amina", 14), ("STD101", "Salim", 17.5)])
    import_resp = client.post(
        f"/exams/{exam_id}/results/import",
        headers=headers,
        files={"file": ("notescc.xlsx", notescc_file, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert import_resp.status_code == 200
    assert import_resp.json()["imported"] == 2

    template_wb = Workbook()
    template_sheet = template_wb.active
    template_sheet.title = "NotesCC"
    with NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
        template_wb.save(tmp.name)
        template_path = tmp.name
    os.environ["PRINCIPAL_EXPORT_TEMPLATE"] = template_path
    try:
        notescc_template_resp = client.get(f"/exams/{exam_id}/template?format=notescc", headers=headers)
        assert notescc_template_resp.status_code == 200
        notescc_wb = load_workbook(filename=BytesIO(notescc_template_resp.content), data_only=True)
        assert "NotesCC" in notescc_wb.sheetnames

        export_resp = client.get(f"/classes/{class_id}/reports/official-notes.xlsx", headers=headers)
        assert export_resp.status_code == 200
        out_wb = load_workbook(filename=BytesIO(export_resp.content), data_only=True)
        out_sheet = out_wb["NotesCC"]
        assert out_sheet["I9"].value == "2APIC-3"
        assert out_sheet["O11"].value == "Math"
        # Row ordering is by student full name asc -> Amina first.
        assert out_sheet.cell(18, 3).value == "STD100"
        assert float(out_sheet.cell(18, 7).value) == 14.0
    finally:
        os.environ.pop("PRINCIPAL_EXPORT_TEMPLATE", None)
        try:
            os.remove(template_path)
        except OSError:
            pass


def test_export_history_and_audit_logs(client):
    headers = _auth_headers(client)
    class_resp = client.post("/classes", json={"name": "Audit Export Class", "subject": "Math"}, headers=headers)
    assert class_resp.status_code == 201
    class_id = class_resp.json()["id"]

    roster = _build_roster_file([("STD200", "Ilyas"), ("STD201", "Nisrine")])
    import_resp = client.post(
        f"/classes/{class_id}/students/import",
        headers=headers,
        files={"file": ("students.xlsx", roster, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert import_resp.status_code == 200

    exam_resp = client.post(
        f"/classes/{class_id}/exams",
        headers=headers,
        json={"title": "CC-Audit", "exam_date": "2026-03-04", "max_score": 20, "weight": 1},
    )
    assert exam_resp.status_code == 201
    exam_id = exam_resp.json()["id"]

    results_file = _build_exam_file(
        [
            ("STD200", "Ilyas", 13.5, "C+", ""),
            ("STD201", "Nisrine", 17.0, "A-", ""),
        ]
    )
    import_exam_resp = client.post(
        f"/exams/{exam_id}/results/import",
        headers=headers,
        files={"file": ("results.xlsx", results_file, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert import_exam_resp.status_code == 200

    pdf_export = client.get(f"/classes/{class_id}/reports/full.pdf", headers=headers)
    assert pdf_export.status_code == 200
    assert pdf_export.content.startswith(b"%PDF")
    notes_export = client.get(f"/classes/{class_id}/reports/official-notes.xlsx", headers=headers)
    assert notes_export.status_code == 200

    history_resp = client.get(f"/classes/{class_id}/exports/history", headers=headers)
    assert history_resp.status_code == 200
    history = history_resp.json()["items"]
    assert len(history) >= 2
    first_id = history[0]["id"]
    assert any(item["export_type"] == "class_full_pdf" for item in history)
    assert any(item["export_type"] == "official_notes_xlsx" for item in history)

    download_resp = client.get(f"/exports/{first_id}/download", headers=headers)
    assert download_resp.status_code == 200

    class_audit_resp = client.get(f"/classes/{class_id}/audit-logs", headers=headers)
    assert class_audit_resp.status_code == 200
    actions = [item["action"] for item in class_audit_resp.json()["items"]]
    assert "report.export" in actions
    assert "students.import" in actions

    owner_audit_resp = client.get("/audit/logs?action=report.export", headers=headers)
    assert owner_audit_resp.status_code == 200
    assert owner_audit_resp.json()["count"] >= 1


def test_masked_export_privacy_mode(client):
    headers = _auth_headers(client)
    class_resp = client.post("/classes", json={"name": "Privacy Class", "subject": "Math"}, headers=headers)
    assert class_resp.status_code == 201
    class_id = class_resp.json()["id"]

    roster = _build_roster_file([("STD500", "Alice Privacy"), ("STD501", "Bob Privacy")])
    import_resp = client.post(
        f"/classes/{class_id}/students/import",
        headers=headers,
        files={"file": ("students.xlsx", roster, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert import_resp.status_code == 200

    students = client.get(f"/classes/{class_id}/students", headers=headers).json()
    session_resp = client.post(
        f"/classes/{class_id}/sessions",
        headers=headers,
        json={"session_date": "2026-03-08", "note": "privacy test"},
    )
    assert session_resp.status_code == 201
    session_id = session_resp.json()["id"]

    attendance_payload = [
        {"student_id": students[0]["id"], "status": "present", "minutes_late": 0, "comment": "present"},
        {"student_id": students[1]["id"], "status": "absent", "minutes_late": 0, "comment": "absent"},
    ]
    attendance_resp = client.put(f"/sessions/{session_id}/attendance", json=attendance_payload, headers=headers)
    assert attendance_resp.status_code == 200

    masked_csv = client.get(f"/classes/{class_id}/attendance-export.csv?mask_personal_data=true", headers=headers)
    assert masked_csv.status_code == 200
    assert "Alice Privacy" not in masked_csv.text
    assert "Bob Privacy" not in masked_csv.text
    assert "STD500" not in masked_csv.text
    assert "STD501" not in masked_csv.text
    assert "ANON001" in masked_csv.text or "ANON002" in masked_csv.text

    exam_resp = client.post(
        f"/classes/{class_id}/exams",
        headers=headers,
        json={"title": "CC-Privacy", "exam_date": "2026-03-08", "max_score": 20, "weight": 1},
    )
    assert exam_resp.status_code == 201
    exam_id = exam_resp.json()["id"]
    results_file = _build_exam_file(
        [
            ("STD500", "Alice Privacy", 14, "B", ""),
            ("STD501", "Bob Privacy", 16, "A", ""),
        ]
    )
    import_exam_resp = client.post(
        f"/exams/{exam_id}/results/import",
        headers=headers,
        files={"file": ("results.xlsx", results_file, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert import_exam_resp.status_code == 200

    masked_notes = client.get(f"/classes/{class_id}/reports/official-notes.xlsx?mask_personal_data=true", headers=headers)
    assert masked_notes.status_code == 200
    wb = load_workbook(filename=BytesIO(masked_notes.content), data_only=True)
    if "NotesCC" in wb.sheetnames:
        sheet = wb["NotesCC"]
        assert str(sheet.cell(18, 3).value).startswith("ANON")
        assert str(sheet.cell(18, 4).value).startswith("Student")
    else:
        sheet = wb.active
        assert str(sheet.cell(3, 1).value).startswith("ANON")
        assert str(sheet.cell(3, 2).value).startswith("Student")

    history_resp = client.get(f"/classes/{class_id}/exports/history", headers=headers)
    assert history_resp.status_code == 200
    export_types = {item["export_type"] for item in history_resp.json()["items"]}
    assert "official_notes_xlsx_masked" in export_types


def test_upload_validation_rejects_invalid_file_types(client):
    headers = _auth_headers(client)
    class_resp = client.post("/classes", json={"name": "Upload Validation"}, headers=headers)
    assert class_resp.status_code == 201
    class_id = class_resp.json()["id"]

    invalid_roster_resp = client.post(
        f"/classes/{class_id}/students/import",
        headers=headers,
        files={"file": ("students.txt", b"not-an-excel", "text/plain")},
    )
    assert invalid_roster_resp.status_code == 400

    roster = _build_roster_file([("STD900", "Sara")])
    roster_resp = client.post(
        f"/classes/{class_id}/students/import",
        headers=headers,
        files={"file": ("students.xlsx", roster, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert roster_resp.status_code == 200

    session_resp = client.post(
        f"/classes/{class_id}/sessions",
        headers=headers,
        json={"session_date": "2026-03-06"},
    )
    assert session_resp.status_code == 201
    session_id = session_resp.json()["id"]

    invalid_image_resp = client.post(
        f"/sessions/{session_id}/uploads",
        headers=headers,
        files={"file": ("board.txt", b"plain text", "text/plain")},
        data={"raw_text": "1 Algebra"},
    )
    assert invalid_image_resp.status_code == 400

    exam_resp = client.post(
        f"/classes/{class_id}/exams",
        headers=headers,
        json={"title": "CC-Upload", "exam_date": "2026-03-06", "max_score": 20, "weight": 1},
    )
    assert exam_resp.status_code == 201
    exam_id = exam_resp.json()["id"]

    invalid_exam_import_resp = client.post(
        f"/exams/{exam_id}/results/import",
        headers=headers,
        files={"file": ("results.csv", b"code,score", "text/csv")},
    )
    assert invalid_exam_import_resp.status_code == 400


def test_owner_audit_csv_and_teacher_forbidden(client):
    owner_headers = _auth_headers(client)
    _ = client.post("/classes", json={"name": "Owner Audit Class"}, headers=owner_headers)

    owner_csv = client.get("/audit/logs.csv?limit=20", headers=owner_headers)
    assert owner_csv.status_code == 200
    assert "text/csv" in owner_csv.headers["content-type"]
    assert "id,created_at,user_id,action,entity_type,entity_id,class_id,details" in owner_csv.text

    owner_future_json = client.get("/audit/logs?date_from=2100-01-01&limit=20", headers=owner_headers)
    assert owner_future_json.status_code == 200
    assert owner_future_json.json()["count"] == 0

    owner_future_csv = client.get("/audit/logs.csv?date_from=2100-01-01&limit=20", headers=owner_headers)
    assert owner_future_csv.status_code == 200
    csv_lines = [line for line in owner_future_csv.text.strip().splitlines() if line.strip()]
    assert len(csv_lines) == 1
    assert csv_lines[0].startswith("id,created_at,user_id,action,entity_type,entity_id,class_id,details")

    _, teacher_headers = _create_teacher_and_login(client, owner_headers)
    teacher_json_forbidden = client.get("/audit/logs", headers=teacher_headers)
    assert teacher_json_forbidden.status_code == 403
    teacher_csv_forbidden = client.get("/audit/logs.csv", headers=teacher_headers)
    assert teacher_csv_forbidden.status_code == 403


def test_owner_ops_status_and_teacher_forbidden(client):
    owner_headers = _auth_headers(client)
    owner_resp = client.get("/ops/status", headers=owner_headers)
    assert owner_resp.status_code == 200
    payload = owner_resp.json()
    assert payload["status"] == "ok"
    assert "uptime_seconds" in payload
    assert "storage" in payload
    assert "backups" in payload
    assert "alerts" in payload
    assert "enabled" in payload["alerts"]

    _, teacher_headers = _create_teacher_and_login(client, owner_headers)
    teacher_resp = client.get("/ops/status", headers=teacher_headers)
    assert teacher_resp.status_code == 403


def test_rate_limiting_upload_and_export(client):
    from app import config as app_config
    from app.services.rate_limit import reset_rate_limits

    headers = _auth_headers(client)
    class_resp = client.post("/classes", json={"name": "Rate Limit Class"}, headers=headers)
    assert class_resp.status_code == 201
    class_id = class_resp.json()["id"]

    roster = _build_roster_file([("STD950", "Nawal")])
    roster_resp = client.post(
        f"/classes/{class_id}/students/import",
        headers=headers,
        files={"file": ("students.xlsx", roster, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert roster_resp.status_code == 200

    session_resp = client.post(
        f"/classes/{class_id}/sessions",
        headers=headers,
        json={"session_date": "2026-03-07"},
    )
    assert session_resp.status_code == 201
    session_id = session_resp.json()["id"]

    old_upload_count = app_config.UPLOAD_RATE_LIMIT_COUNT
    old_upload_window = app_config.UPLOAD_RATE_LIMIT_WINDOW_SECONDS
    old_export_count = app_config.EXPORT_RATE_LIMIT_COUNT
    old_export_window = app_config.EXPORT_RATE_LIMIT_WINDOW_SECONDS
    try:
        app_config.UPLOAD_RATE_LIMIT_COUNT = 2
        app_config.UPLOAD_RATE_LIMIT_WINDOW_SECONDS = 60
        reset_rate_limits()

        upload1 = client.post(
            f"/sessions/{session_id}/uploads",
            headers=headers,
            files={"file": ("board.jpg", b"fake-image", "image/jpeg")},
            data={"raw_text": "1 Algebra"},
        )
        assert upload1.status_code == 201
        upload2 = client.post(
            f"/sessions/{session_id}/uploads",
            headers=headers,
            files={"file": ("board.jpg", b"fake-image", "image/jpeg")},
            data={"raw_text": "1 Algebra"},
        )
        assert upload2.status_code == 201
        upload3 = client.post(
            f"/sessions/{session_id}/uploads",
            headers=headers,
            files={"file": ("board.jpg", b"fake-image", "image/jpeg")},
            data={"raw_text": "1 Algebra"},
        )
        assert upload3.status_code == 429

        app_config.EXPORT_RATE_LIMIT_COUNT = 1
        app_config.EXPORT_RATE_LIMIT_WINDOW_SECONDS = 60
        reset_rate_limits()
        export1 = client.get(f"/classes/{class_id}/attendance-export.csv", headers=headers)
        assert export1.status_code == 200
        export2 = client.get(f"/classes/{class_id}/attendance-export.csv", headers=headers)
        assert export2.status_code == 429
    finally:
        app_config.UPLOAD_RATE_LIMIT_COUNT = old_upload_count
        app_config.UPLOAD_RATE_LIMIT_WINDOW_SECONDS = old_upload_window
        app_config.EXPORT_RATE_LIMIT_COUNT = old_export_count
        app_config.EXPORT_RATE_LIMIT_WINDOW_SECONDS = old_export_window
        reset_rate_limits()


def test_requires_authentication(client):
    unauthorized = client.get("/classes")
    assert unauthorized.status_code == 401


def test_auth_refresh_rotates_token(client):
    old_headers = _auth_headers(client)
    old_token = old_headers["Authorization"].split(" ", maxsplit=1)[1]
    old_headers = {"Authorization": f"Bearer {old_token}"}

    refresh_resp = client.post("/auth/refresh", headers=old_headers)
    assert refresh_resp.status_code == 200
    new_token = refresh_resp.json()["access_token"]
    assert new_token != old_token

    old_me = client.get("/auth/me", headers=old_headers)
    assert old_me.status_code == 401
    new_me = client.get("/auth/me", headers={"Authorization": f"Bearer {new_token}"})
    assert new_me.status_code == 200


def test_login_lockout_and_owner_unlock(client):
    from app import config as app_config

    owner_headers = _auth_headers(client)
    email = f"locked_{uuid.uuid4().hex[:8]}@app.local"
    password = "TeacherPass123"
    create_resp = client.post(
        "/auth/users",
        headers=owner_headers,
        json={"email": email, "password": password, "full_name": "Lockout Teacher", "role": "teacher"},
    )
    assert create_resp.status_code == 201
    teacher_id = create_resp.json()["id"]

    old_max = app_config.MAX_FAILED_LOGIN_ATTEMPTS
    old_minutes = app_config.LOGIN_LOCKOUT_MINUTES
    try:
        app_config.MAX_FAILED_LOGIN_ATTEMPTS = 2
        app_config.LOGIN_LOCKOUT_MINUTES = 5

        bad1 = client.post("/auth/login", json={"email": email, "password": "wrong-1"})
        assert bad1.status_code == 401
        bad2 = client.post("/auth/login", json={"email": email, "password": "wrong-2"})
        assert bad2.status_code == 401

        locked_login = client.post("/auth/login", json={"email": email, "password": password})
        assert locked_login.status_code == 423

        users_resp = client.get("/auth/users", headers=owner_headers)
        assert users_resp.status_code == 200
        locked_row = next(row for row in users_resp.json() if row["id"] == teacher_id)
        assert locked_row["locked_until"] is not None

        unlock_resp = client.post(f"/auth/users/{teacher_id}/unlock", headers=owner_headers)
        assert unlock_resp.status_code == 200
        assert unlock_resp.json()["locked_until"] is None
        assert int(unlock_resp.json()["failed_login_attempts"]) == 0

        ok_login = client.post("/auth/login", json={"email": email, "password": password})
        assert ok_login.status_code == 200
        assert "access_token" in ok_login.json()
    finally:
        app_config.MAX_FAILED_LOGIN_ATTEMPTS = old_max
        app_config.LOGIN_LOCKOUT_MINUTES = old_minutes


def test_teacher_class_isolation_and_assignment(client):
    owner_headers = _auth_headers(client)
    teacher_id, teacher_headers = _create_teacher_and_login(client, owner_headers)

    owner_class_resp = client.post("/classes", headers=owner_headers, json={"name": "Owner Class"})
    assert owner_class_resp.status_code == 201
    owner_class_id = owner_class_resp.json()["id"]

    teacher_list_before = client.get("/classes", headers=teacher_headers)
    assert teacher_list_before.status_code == 200
    assert all(row["id"] != owner_class_id for row in teacher_list_before.json())

    forbidden_get = client.get(f"/classes/{owner_class_id}", headers=teacher_headers)
    assert forbidden_get.status_code == 403

    assigned_class_resp = client.post(
        "/classes",
        headers=owner_headers,
        json={"name": "Assigned Class", "teacher_user_id": teacher_id},
    )
    assert assigned_class_resp.status_code == 201
    assigned_class_id = assigned_class_resp.json()["id"]

    teacher_list_after = client.get("/classes", headers=teacher_headers)
    assert teacher_list_after.status_code == 200
    ids_after = {row["id"] for row in teacher_list_after.json()}
    assert assigned_class_id in ids_after
    assert owner_class_id not in ids_after

    owner_view_teacher_classes = client.get(f"/classes/by-teacher/{teacher_id}", headers=owner_headers)
    assert owner_view_teacher_classes.status_code == 200
    owner_view_ids = {row["id"] for row in owner_view_teacher_classes.json()}
    assert assigned_class_id in owner_view_ids
    assert owner_class_id not in owner_view_ids

    owner_overview = client.get("/classes/owner-overview", headers=owner_headers)
    assert owner_overview.status_code == 200
    overview_payload = owner_overview.json()
    assert overview_payload["counts"]["teachers"] >= 1
    teacher_overview_rows = [row for row in overview_payload["teachers"] if row["teacher_id"] == teacher_id]
    assert teacher_overview_rows
    assert teacher_overview_rows[0]["assigned_classes"] >= 1

    teacher_forbidden_owner_view = client.get(f"/classes/by-teacher/{teacher_id}", headers=teacher_headers)
    assert teacher_forbidden_owner_view.status_code == 403
    teacher_forbidden_owner_overview = client.get("/classes/owner-overview", headers=teacher_headers)
    assert teacher_forbidden_owner_overview.status_code == 403

    assign_resp = client.post(f"/classes/{owner_class_id}/assign-teacher/{teacher_id}", headers=owner_headers)
    assert assign_resp.status_code == 204

    class_teachers_owner = client.get(f"/classes/{owner_class_id}/teachers", headers=owner_headers)
    assert class_teachers_owner.status_code == 200
    teacher_ids = {row["id"] for row in class_teachers_owner.json()}
    assert teacher_id in teacher_ids

    class_teachers_teacher_forbidden = client.get(f"/classes/{owner_class_id}/teachers", headers=teacher_headers)
    assert class_teachers_teacher_forbidden.status_code == 403

    teacher_get_after_assign = client.get(f"/classes/{owner_class_id}", headers=teacher_headers)
    assert teacher_get_after_assign.status_code == 200

    unassign_resp = client.delete(f"/classes/{owner_class_id}/assign-teacher/{teacher_id}", headers=owner_headers)
    assert unassign_resp.status_code == 204

    owner_view_after_unassign = client.get(f"/classes/by-teacher/{teacher_id}", headers=owner_headers)
    assert owner_view_after_unassign.status_code == 200
    owner_view_after_ids = {row["id"] for row in owner_view_after_unassign.json()}
    assert assigned_class_id in owner_view_after_ids
    assert owner_class_id not in owner_view_after_ids

    teacher_get_after_unassign = client.get(f"/classes/{owner_class_id}", headers=teacher_headers)
    assert teacher_get_after_unassign.status_code == 403


def test_owner_teacher_status_reset_and_password_change(client):
    owner_headers = _auth_headers(client)
    owner_me = client.get("/auth/me", headers=owner_headers)
    assert owner_me.status_code == 200
    owner_id = owner_me.json()["id"]

    deactivate_owner_resp = client.patch(
        f"/auth/users/{owner_id}/status",
        headers=owner_headers,
        json={"is_active": False},
    )
    assert deactivate_owner_resp.status_code == 400

    email = f"teacher_{uuid.uuid4().hex[:8]}@app.local"
    password = "TeacherPass123"
    create_resp = client.post(
        "/auth/users",
        headers=owner_headers,
        json={"email": email, "password": password, "full_name": "Teacher Status", "role": "teacher"},
    )
    assert create_resp.status_code == 201
    teacher_id = create_resp.json()["id"]

    teacher_headers = _login_headers(client, email, password)
    me_resp = client.get("/auth/me", headers=teacher_headers)
    assert me_resp.status_code == 200

    deactivate_resp = client.patch(
        f"/auth/users/{teacher_id}/status",
        headers=owner_headers,
        json={"is_active": False},
    )
    assert deactivate_resp.status_code == 200
    assert deactivate_resp.json()["is_active"] is False

    stale_token_resp = client.get("/auth/me", headers=teacher_headers)
    assert stale_token_resp.status_code == 401
    inactive_login_resp = client.post("/auth/login", json={"email": email, "password": password})
    assert inactive_login_resp.status_code == 403

    reactivate_resp = client.patch(
        f"/auth/users/{teacher_id}/status",
        headers=owner_headers,
        json={"is_active": True},
    )
    assert reactivate_resp.status_code == 200
    assert reactivate_resp.json()["is_active"] is True
    _ = _login_headers(client, email, password)

    reset_resp = client.post(
        f"/auth/users/{teacher_id}/reset-password",
        headers=owner_headers,
        json={"new_password": "TeacherPass456"},
    )
    assert reset_resp.status_code == 200
    old_login_after_reset = client.post("/auth/login", json={"email": email, "password": password})
    assert old_login_after_reset.status_code == 401

    teacher_headers_new = _login_headers(client, email, "TeacherPass456")
    change_password_resp = client.post(
        "/auth/change-password",
        headers=teacher_headers_new,
        json={"current_password": "TeacherPass456", "new_password": "TeacherPass789"},
    )
    assert change_password_resp.status_code == 200

    stale_after_change = client.get("/auth/me", headers=teacher_headers_new)
    assert stale_after_change.status_code == 401
    final_login = client.post("/auth/login", json={"email": email, "password": "TeacherPass789"})
    assert final_login.status_code == 200


def test_owner_send_invite_requires_smtp_config(client):
    owner_headers = _auth_headers(client)
    create_resp = client.post(
        "/auth/users",
        headers=owner_headers,
        json={
            "email": f"teacher_{uuid.uuid4().hex[:8]}@app.local",
            "password": "TeacherPass123",
            "full_name": "Invite Teacher",
            "role": "teacher",
        },
    )
    assert create_resp.status_code == 201
    teacher_id = create_resp.json()["id"]

    invite_resp = client.post(
        f"/auth/users/{teacher_id}/send-invite",
        headers=owner_headers,
        json={"temporary_password": "TeacherPass123", "app_url": "http://127.0.0.1:8000/app"},
    )
    assert invite_resp.status_code == 400
    assert "SMTP is not configured." in str(invite_resp.json()["detail"])


def test_owner_send_invite_success_with_mocked_mailer(client, monkeypatch):
    owner_headers = _auth_headers(client)
    create_resp = client.post(
        "/auth/users",
        headers=owner_headers,
        json={
            "email": f"teacher_{uuid.uuid4().hex[:8]}@app.local",
            "password": "TeacherPass123",
            "full_name": "Invite Teacher",
            "role": "teacher",
        },
    )
    assert create_resp.status_code == 201
    teacher_id = create_resp.json()["id"]
    teacher_email = create_resp.json()["email"]

    sent_payload: dict[str, str] = {}

    def fake_send_email(*, to_email: str, subject: str, body_text: str) -> None:
        sent_payload["to_email"] = to_email
        sent_payload["subject"] = subject
        sent_payload["body_text"] = body_text

    monkeypatch.setattr("app.routers.auth.smtp_is_configured", lambda: True)
    monkeypatch.setattr("app.routers.auth.send_email", fake_send_email)

    invite_resp = client.post(
        f"/auth/users/{teacher_id}/send-invite",
        headers=owner_headers,
        json={"temporary_password": "TeacherPass123", "app_url": "http://127.0.0.1:8000/app"},
    )
    assert invite_resp.status_code == 200
    payload = invite_resp.json()
    assert payload["sent"] is True
    assert payload["to_email"] == teacher_email
    assert payload["app_url"] == "http://127.0.0.1:8000/app"
    assert payload["included_temporary_password"] is True
    assert sent_payload["to_email"] == teacher_email
    assert "Teacher Platform Login Details" in sent_payload["subject"]
    assert "Temporary password: TeacherPass123" in sent_payload["body_text"]
