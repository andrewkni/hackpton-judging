from routers import judges


def upload(rehearsal, contents):
    return rehearsal.owner.post(rehearsal.base + "/judges/import", files={"file": ("judges.csv", contents, "text/csv")})


def test_import_header_priority_optional_email_and_duplicates(rehearsal):
    contents = (
        "\ufeffRoster export\r\n"
        "Name, Judge Name ,Email Address,EMAIL\r\n"
        'ignored,"Lee, Jordan",ignored,User@example.com\r\n'
        "ignored,Duplicate,ignored,user@example.com\r\n"
        "ignored,No email\r\n"
        ",,,\r\n"
    )
    result = upload(rehearsal, contents.encode())
    assert result.json() == {"imported": 2, "skipped": 1}
    roster = rehearsal.owner.get(rehearsal.base + "/judges").json()
    emails = {row["name"]: row["email"] for row in roster}
    assert emails["Lee, Jordan"] == "user@example.com"
    assert emails["No email"] is None
    assert "Duplicate" not in emails
    assert upload(rehearsal, b"Name\nSolo").json() == {"imported": 1, "skipped": 0}


def test_import_rejects_invalid_files_before_saving(rehearsal, monkeypatch):
    path = rehearsal.base + "/judges"
    before = rehearsal.owner.get(path).json()
    invalid = upload(rehearsal, b"Name,Email\nValid,\nInvalid,bad")
    assert invalid.status_code == 422
    assert invalid.json()["detail"] == "Row 3 needs a valid judge name and email (if provided)."
    for contents in (b"Email\nuser@example.com", b"Name\n", b"Name\nA\x00", b"Name\n\xff", b'Name\n"unterminated'):
        assert upload(rehearsal, contents).status_code == 422

    monkeypatch.setattr(judges, "MAX_CSV_ROWS", 2)
    assert upload(rehearsal, b"Name\nOne\nTwo").status_code == 422
    monkeypatch.setattr(judges, "MAX_CSV_BYTES", 6)
    assert upload(rehearsal, b"Name\nOne").status_code == 413
    assert rehearsal.owner.get(path).json() == before
