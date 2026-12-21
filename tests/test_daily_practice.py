from word_math_md.daily_practice import (
    check_answer,
    choose_question_id,
    first_formula,
    hint_text,
    public_question,
)


def test_same_day_picks_the_same_question() -> None:
    ids = ["b", "a", "c"]
    first = choose_question_id("2026-12-21", "1.1", ids, avoid_id="a")
    second = choose_question_id("2026-12-21", "1.1", ids, avoid_id="a")
    assert first == second
    assert first != "a"
    assert first in ids


def test_hint_hides_the_solution_until_the_third_ask() -> None:
    question = {
        "analysis_md": "先看定义域。再比较端点。",
        "solution_md": "所以选 C。",
        "answer_md": "C",
    }
    knowledge = {"code": "1.1", "description": "集合的含义"}
    assert "集合的含义" in hint_text(question, 1, knowledge)
    assert "所以选 C" not in hint_text(question, 1, knowledge)
    assert "先看定义域" in hint_text(question, 2, knowledge)
    assert "所以选 C" in hint_text(question, 3, knowledge)


def test_public_question_drops_the_answer() -> None:
    shown = public_question(
        {
            "id": "q1",
            "stem_md": "求 $x$",
            "answer_md": "C",
            "solution_md": "详解",
            "options": [{"label": "C", "content_md": "$1$"}],
        }
    )
    assert "answer_md" not in shown
    assert shown["options"][0]["label"] == "C"


def test_choice_answer_and_formula() -> None:
    question = {"type_code": "single_choice", "answer_md": "C"}
    assert check_answer(question, "C")["correct"] is True
    assert check_answer(question, "A")["correct"] is False
    assert first_formula("由 $a^2+b^2=c^2$ 得到") == "a^2+b^2=c^2"


def test_daily_page_and_practice_start(monkeypatch) -> None:
    from fastapi.testclient import TestClient

    from word_math_md import server
    from word_math_md.daily_page import page_html

    html = page_html()
    assert "每日一题" in html
    assert "给我一句提示" in html
    assert "answer_md" not in html

    monkeypatch.setattr(server, "exam_bank_configured", lambda: True)
    monkeypatch.setattr(
        server,
        "load_daily",
        lambda: {
            "ok": True,
            "day": "2026-12-21",
            "reason": "recent_miss",
            "knowledge": {"code": "1.1", "description": "集合的含义"},
            "question": {
                "id": "q1",
                "stem_md": "求集合",
                "options": [{"label": "A", "content_md": "1"}],
            },
            "watch": {"title": "审题", "caption": "先看条件", "href": ""},
            "formula": {"when": "集合的含义", "formula": "", "example": ""},
        },
    )
    monkeypatch.setattr(server, "_attach_daily_html", lambda payload: payload)
    client = TestClient(server.app)
    page = client.get("/daily")
    assert page.status_code == 200
    assert "每日一题" in page.text
    practice = client.get("/practice", follow_redirects=False)
    assert practice.status_code == 200
    assert "text/html" in practice.headers.get("content-type", "")
    assert "知识点专项训练" in practice.text
    assert "开始本轮" in practice.text
    assert "/daily" not in practice.headers.get("location", "")
    data = client.get("/api/daily").json()
    assert data["ok"] is True
    assert "answer_md" not in data["question"]
    assert "solution_md" not in data["question"]
