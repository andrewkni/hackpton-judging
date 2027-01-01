import pytest


@pytest.mark.parametrize("mode", ["practice", "live"])
def test_ballot_validation_order_and_partial_drafts(rehearsal, mode):
    r = rehearsal
    judge = r.judge(r.alice)
    if mode == "practice":
        assert r.owner.post(r.practice + "/organizer", json={"open": True}).is_success
        draft_path = r.practice + "/attempt"
        attempt = judge.post(draft_path).json()["attempt"]
        submit_path = r.practice + "/submit"
    else:
        assert r.issue(r.brad).is_success
        assert r.owner.post(r.base + "/live/start").is_success
        attempt = judge.post(r.base + "/live/judge/batch").json()["attempt"]
        draft_path = r.base + "/live/judge/batches/" + attempt["id"]
        submit_path = draft_path + "/submit"

    partial = ["evaluated", "absent", None, None, None]
    invalid_rank = "Rank distinct evaluated projects only."
    incomplete = "Finish every visit and rank the required projects before submitting."
    for outcomes, ranking, message in [
        (partial[:-1], [1, 1], "Provide one outcome for each assigned project."),
        (partial, [1, 1], invalid_rank),
        (partial, [2], invalid_rank),
        (partial, [1], incomplete),
        (["evaluated"] * 5, [1, 2], incomplete),
    ]:
        payload = {"version": attempt["version"], "outcomes": outcomes, "ranking": ranking}
        response = judge.post(submit_path, json=payload)
        assert response.status_code == 422
        assert response.json()["detail"] == message

    draft = {"version": attempt["version"], "outcomes": partial, "ranking": [1]}
    saved = judge.patch(draft_path, json=draft).json()["attempt"]
    final = {"version": saved["version"], "outcomes": ["evaluated"] + ["absent"] * 4, "ranking": [1]}
    assert judge.post(submit_path, json=final).is_success
