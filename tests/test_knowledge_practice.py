from pathlib import Path

from word_math_md import knowledge_practice as kp


Q1 = "11111111-1111-1111-1111-111111111111"
Q2 = "22222222-2222-2222-2222-222222222222"
Q3 = "33333333-3333-3333-3333-333333333333"


def _questions() -> dict[str, dict]:
    return {
        Q1: {
            "id": Q1,
            "type_code": "single_choice",
            "stem_md": "第一题",
            "answer_md": "A",
            "analysis_md": "看定义。",
            "solution_md": "所以选 A。",
            "options": [{"label": "A", "content_md": "1"}, {"label": "B", "content_md": "2"}],
        },
        Q2: {
            "id": Q2,
            "type_code": "single_choice",
            "stem_md": "第二题",
            "answer_md": "B",
            "analysis_md": "比较大小。",
            "solution_md": "所以选 B。",
            "options": [{"label": "A", "content_md": "1"}, {"label": "B", "content_md": "2"}],
        },
        Q3: {
            "id": Q3,
            "type_code": "fill_blank",
            "stem_md": "第三题",
            "answer_md": "3",
            "analysis_md": "代入。",
            "solution_md": "结果是 3。",
            "options": [],
        },
    }


def _patch(monkeypatch, tmp_path: Path, ids: list[str] | None = None) -> None:
    bank = _questions()
    wanted = ids if ids is not None else [Q1, Q2, Q3]
    kp.reset_store(tmp_path / "sessions.json")
    monkeypatch.setattr(
        kp,
        "list_catalog",
        lambda: [{"code": "1.1", "description": "集合的含义", "semester": "高一上", "major_category": "集合", "minor_category": "含义", "question_count": len(wanted)}],
    )
    monkeypatch.setattr(
        kp,
        "list_knowledge_points",
        lambda limit=2000: [{"code": "1.1", "description": "集合的含义"}],
    )
    monkeypatch.setattr(
        kp,
        "list_questions_by_knowledge",
        lambda codes, limit=400: {"questions": [{"id": qid} for qid in wanted]},
    )
    monkeypatch.setattr(
        kp,
        "get_questions_by_ids",
        lambda question_ids: [bank[qid] for qid in question_ids if qid in bank],
    )


def test_start_hides_the_answer_and_serves_one_question(monkeypatch, tmp_path) -> None:
    _patch(monkeypatch, tmp_path)
    started = kp.start_round("1.1")
    assert started["ok"] is True
    assert started["progress"]["total"] == 3
    assert started["progress"]["current_no"] == 1
    question = started["question"]
    assert question["id"] in {Q1, Q2, Q3}
    assert "answer_md" not in question
    assert "solution_md" not in question
    assert started["ended"] is False


def test_next_is_blocked_until_submit_and_round_has_no_repeat(monkeypatch, tmp_path) -> None:
    _patch(monkeypatch, tmp_path)
    started = kp.start_round("1.1")
    session_id = started["session_id"]
    blocked = kp.next_question(session_id)
    assert blocked["ok"] is False
    seen = []
    current = started
    while not current.get("ended"):
        qid = current["question"]["id"]
        assert qid not in seen
        seen.append(qid)
        hidden = kp.explain_current(session_id)
        assert hidden["ok"] is False
        answer = _questions()[qid]["answer_md"]
        submitted = kp.submit_answer(session_id, answer)
        assert submitted["result"]["correct"] is True
        explained = kp.explain_current(session_id)
        assert explained["ok"] is True
        assert explained["answer_md"] == answer
        current = kp.next_question(session_id)
    assert seen == list(dict.fromkeys(seen))
    assert len(seen) == 3
    assert current["summary"]["answered"] == 3
    assert current["summary"]["correct_count"] == 3


def test_empty_knowledge_point_does_not_start(monkeypatch, tmp_path) -> None:
    _patch(monkeypatch, tmp_path, ids=[])
    started = kp.start_round("1.1")
    assert started["ok"] is False
    assert "还没有题目" in started["message"]


def test_one_question_finishes_after_submit(monkeypatch, tmp_path) -> None:
    _patch(monkeypatch, tmp_path, ids=[Q1])
    started = kp.start_round("1.1")
    submitted = kp.submit_answer(started["session_id"], "A")
    assert submitted["progress"]["submitted"] is True
    finished = kp.next_question(started["session_id"])
    assert finished["ended"] is True
    assert finished["summary"]["answered"] == 1


def test_deleted_question_is_skipped(monkeypatch, tmp_path) -> None:
    _patch(monkeypatch, tmp_path, ids=[Q1, Q2])
    started = kp.start_round("1.1")
    session_id = started["session_id"]
    first = started["question"]["id"]
    kp.submit_answer(session_id, _questions()[first]["answer_md"])
    remaining = Q2 if first == Q1 else Q1
    monkeypatch.setattr(kp, "get_questions_by_ids", lambda question_ids: [])
    nxt = kp.next_question(session_id)
    assert nxt["ended"] is True
    assert remaining


def test_resume_keeps_the_same_question(monkeypatch, tmp_path) -> None:
    _patch(monkeypatch, tmp_path)
    started = kp.start_round("1.1")
    resumed = kp.start_round("1.1", started["session_id"])
    assert resumed["session_id"] == started["session_id"]
    assert resumed["question"]["id"] == started["question"]["id"]
    loaded = kp.get_session(started["session_id"])
    assert loaded["question"]["id"] == started["question"]["id"]


def test_practice_routes_serve_the_new_page(monkeypatch) -> None:
    from fastapi.testclient import TestClient

    from word_math_md import server

    monkeypatch.setattr(server, "exam_bank_configured", lambda: True)
    monkeypatch.setattr(
        server,
        "list_practice_points",
        lambda: [{"code": "1.1", "description": "集合的含义", "question_count": 2, "semester": "高一上"}],
    )
    client = TestClient(server.app)
    page = client.get("/practice")
    assert page.status_code == 200
    assert "一次只出一道" in page.text
    points = client.get("/api/practice/knowledge-points").json()
    assert points["ok"] is True
    assert points["knowledge_points"][0]["question_count"] == 2
