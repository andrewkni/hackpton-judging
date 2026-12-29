from test_live import check_in, tables
from test_practice import rehearsal


def test_repeated_absences_and_correction_of_first_absence(rehearsal):
    r = rehearsal
    live = r.base + "/live"
    clients = [r.judge(r.alice), check_in(r, "Second")[1], check_in(r, "Third")[1]]
    assert r.issue(r.brad).is_success
    assert r.owner.post(live + "/start").is_success
    sixth = next(t for t in r.owner.get(r.base + "/teams").json() if t["table_number"] == 6)
    assert r.owner.post(live + "/teams/" + sixth["id"] + "/pause", json={"paused": True}).is_success
    logs = []
    for index, client in enumerate(clients):
        batch = client.post(live + "/judge/batch").json()["attempt"]
        logs.append(live + "/batch-log/" + batch["id"])
        data = {"version": 0, "outcomes": ["absent"] * 5, "ranking": []}
        path = live + "/judge/batches/" + batch["id"] + "/submit"
        assert client.post(path, json=data).is_success
        assert client.post(path, json=data).is_success
        rows = r.owner.get(live + "/dashboard").json()["teams"]
        assert all((t["absences"], t["submitted"], t["points"]) == (index + 1, index, 0)
                   for t in rows if t["table"] != 6)
        assert r.owner.get(logs[-1]).json()["points"] == [None if index == 0 else 0] * 5
    edit = {"version": 1, "outcomes": ["evaluated"] * 5, "ranking": [1, 2, 3]}
    assert r.owner.patch(logs[0], json=edit).is_success
    assert r.owner.get(logs[1]).json()["points"] == [None] * 5
    assert r.owner.get(logs[2]).json()["points"] == [0] * 5


def test_correct_closed_batch_and_history(rehearsal):
    r = rehearsal
    judge = r.judge(r.alice)
    live = r.base + "/live"
    assert r.issue(r.brad).is_success
    assert r.owner.post(live + "/start").is_success
    batch = judge.post(live + "/judge/batch").json()["attempt"]
    path = live + "/batch-log/" + batch["id"]
    payload = {"version": 0, "outcomes": ["evaluated"] * 5, "ranking": [1, 2, 3], "notes": "original"}
    assert r.owner.patch(path, json=payload).status_code == 409
    assert judge.post(live + "/judge/batches/" + batch["id"] + "/submit", json=payload).is_success
    assert r.owner.post(live + "/end").is_success
    assert judge.get(path).status_code == judge.patch(path, json=payload).status_code == 401
    assert r.owner.get(r.other + "/live/batch-log/" + batch["id"]).status_code == 404
    original = r.owner.get(path).json()
    assert original["history"] == [] and original["points"] == [3, 2, 1, 0, 0]
    edit = payload | {"version": original["version"], "ranking": [2, 1, 3], "notes": "fixed", "reason": "swapped"}
    for invalid in ([2, 2, 1], [2], []):
        assert r.owner.patch(path, json=edit | {"ranking": invalid}).status_code == 422
    updated = r.owner.patch(path, json=edit).json()
    assert updated["points"] == [2, 3, 1, 0, 0]
    assert updated["submitted_at"] == original["submitted_at"]
    assert updated["history"][0]["reason"] == "swapped"
    assert updated["history"][0]["before"]["notes"] == "original"
    assert r.owner.patch(path, json=edit).status_code == 409
    change = {"version": updated["version"], "outcomes": ["absent"] * 5, "ranking": []}
    empty = r.owner.patch(path, json=change).json()
    assert empty["points"] == [None] * 5 and empty["notes"] == "fixed"
    report = r.owner.get(live + "/dashboard").json()
    assert sum(t["submitted"] for t in report["teams"]) == 0
    assert report["judges"][0]["completed_batches"] == 1
    change.update(version=empty["version"], outcomes=["evaluated"] + ["absent"] * 4, ranking=[1])
    restored = r.owner.patch(path, json=change).json()
    assert len(restored["history"]) == 3
    assert restored["history"][0]["after"]["ranking"] == [1]
    assert restored["history"][0]["organizer"] == "owner@example.com"
    assert r.owner.get(live + "/batch-log").json()[0]["edited"]
    assert judge.get(live + "/judge").json()["status"] == "closed"
    rows = r.owner.get(live + "/dashboard").json()["teams"]
    assert [(t["table"], t["points"]) for t in rows if t["submitted"]] == [(tables(batch)[0], 3)]


def test_correction_respects_reserved_slots_and_rolls_back(rehearsal):
    r = rehearsal
    r.set_review_target(3)
    live = r.base + "/live"
    alice = r.judge(r.alice)
    others = [check_in(r, f"Judge {i}")[1] for i in range(3)]
    assert r.issue(r.brad).is_success
    assert r.owner.post(live + "/start").is_success
    sixth = next(t for t in r.owner.get(r.base + "/teams").json() if t["table_number"] == 6)
    assert r.owner.post(live + "/teams/" + sixth["id"] + "/pause", json={"paused": True}).is_success
    batch = alice.post(live + "/judge/batch").json()["attempt"]
    path = live + "/batch-log/" + batch["id"]
    empty = {"version": 0, "outcomes": ["absent"] * 5, "ranking": []}
    assert alice.post(live + "/judge/batches/" + batch["id"] + "/submit", json=empty).is_success
    for i, client in enumerate(others):
        other = client.post(live + "/judge/batch").json()["attempt"]
        if i < 2:
            data = {"version": 0, "outcomes": ["absent"] + ["evaluated"] * 4, "ranking": [2, 3, 4]}
            assert client.post(live + "/judge/batches/" + other["id"] + "/submit", json=data).is_success
    edit = {"version": 1, "outcomes": ["evaluated"] * 2 + ["absent"] * 3, "ranking": [1, 2]}
    assert r.owner.patch(path, json=edit).status_code == 409
    unchanged = r.owner.get(path).json()
    assert unchanged["outcomes"] == empty["outcomes"] and unchanged["history"] == []
