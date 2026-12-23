from word_math_md.daily_practice import (
    check_answer,
    choose_question_id,
    choose_question_ids,
    first_formula,
    public_question,
)


def test_same_day_picks_the_same_question() -> None:
    ids = ["b", "a", "c"]
    first = choose_question_id("2026-12-21", "1.1", ids, avoid_id="a")
    second = choose_question_id("2026-12-21", "1.1", ids, avoid_id="a")
    assert first == second
    assert first != "a"
    assert first in ids


def test_daily_round_picks_the_requested_count() -> None:
    ids = ["d", "b", "a", "c"]
    first = choose_question_ids("2026-12-21", "1.1", ids, 3, avoid_id="a")
    second = choose_question_ids("2026-12-21", "1.1", ids, 3, avoid_id="a")
    assert first == second
    assert len(first) == 3
    assert len(set(first)) == 3
    assert "a" not in first


def test_preview_step_flag_skips_animation_lookup(monkeypatch) -> None:
    from word_math_md.solution_steps import question_has_steps, source_hash

    def boom(*_args, **_kwargs):
        raise AssertionError("preview should not look up animations")

    monkeypatch.setattr("word_math_md.exam_bank.get_deepseek_animation", boom)
    analysis = "先看定义域。再比较端点。"
    solution = "所以选 C。"
    digest = source_hash(analysis, solution)
    stored = {
        "id": "22222222-2222-2222-2222-222222222222",
        "analysis_md": analysis,
        "solution_md": solution,
        "extra": {
            "solution_steps_hash": digest,
            "solution_steps": [{"ask": "定义域是什么？", "expect": "x>0"}],
        },
    }
    assert question_has_steps(stored) is True
    assert question_has_steps({"analysis_md": analysis, "solution_md": solution}) is True
    assert question_has_steps({"analysis_md": "", "solution_md": ""}) is False


def test_steps_keep_four_fields_and_hint_only_asks() -> None:
    from word_math_md.solution_steps import extract_steps
    from word_math_md.step_coach import hint_ask, new_coach, public_coach

    steps = extract_steps("先看定义域。再比较端点。", "所以选 C。")
    assert steps
    assert set(steps[0]) >= {"action", "ask", "reveal", "expect"}
    coach = new_coach(steps)
    shown = public_coach(coach, steps)
    assert shown["reveal"] == ""
    assert shown["expect"] == ""
    assert shown["steps"] == []
    from word_math_md.step_coach import next_solution_hint

    first = next_solution_hint(coach, steps)
    assert first["hint_level"] == 1
    assert "先看定义域" in first["hint"]
    assert "所以选 C" not in first["hint"]
    assert "第 1 步先自己做" not in first["hint"]
    second = next_solution_hint(coach, steps)
    assert second["hint_level"] == 2
    assert len(second["hints"]) == 2
    assert second["hints"][0] == first["hint"]
    assert second["done"] is True
    hint = hint_ask(coach, steps)
    assert hint["hint"] == steps[0]["ask"]
    from word_math_md.step_coach import after_original

    after_original(coach, steps, False)
    shown = public_coach(coach, steps)
    assert shown["phase"] == "stepping"
    assert shown["steps"][0]["reveal"] == steps[0]["reveal"]
    assert "expect" not in shown["steps"][0]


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


def test_public_question_unescapes_inequality_entities() -> None:
    shown = public_question(
        {
            "id": "q1",
            "stem_md": r"则不等式$\frac { f\left ( { x } \right ) } { x } &lt; 0$的解集为（ ）",
            "options": [
                {"label": "A", "content_md": r"$\{x\left | {x &lt; -2} \right .$或$x&gt;-2\}$"},
            ],
        }
    )
    assert "&lt;" not in shown["stem_md"]
    assert r"$x < 0$" not in shown["stem_md"]
    assert r"\frac { f\left ( { x } \right ) } { x } < 0" in shown["stem_md"]
    assert shown["options"][0]["content_md"] == r"$\{x\left | {x < -2} \right .$或$x>-2\}$"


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
    assert "看提示" in html
    assert "选择题目数量" in html
    assert "今天只做这一道" not in html
    assert "answer_md" not in html

    monkeypatch.setattr(server, "exam_bank_configured", lambda: True)
    monkeypatch.setattr(
        server,
        "load_daily",
        lambda day=None: {
            "ok": True,
            "need_count": True,
            "day": "2026-12-21",
            "max_count": 20,
            "message": "先选择这次要做几道题。",
        },
    )
    monkeypatch.setattr(
        server,
        "start_daily_round",
        lambda count, session_id="", student_id="", question_ids=None, review_item_id="", reason="", knowledge_code="": {
            "ok": True,
            "need_count": False,
            "session_id": "s1",
            "day": "2026-12-21",
            "reason": "recent_miss",
            "knowledge": {"code": "1.1", "description": "集合的含义"},
            "question": {
                "id": "q1",
                "stem_md": "求集合",
                "options": [{"label": "A", "content_md": "1"}],
            },
            "progress": {"current_no": 1, "total": count, "mastered": False},
        },
    )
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
    assert data["need_count"] is True
    started = client.post("/api/daily/start", json={"count": 3}).json()
    assert started["ok"] is True
    assert started["progress"]["total"] == 3
    assert "answer_md" not in started["question"]
    assert "solution_md" not in started["question"]
