from pathlib import Path

from word_math_md import learning_store as store


def test_wrong_book_clears_after_two_independent_reviews(tmp_path: Path) -> None:
    store.reset_store(tmp_path / "learning-profile.json")
    store.record_question(
        "s1",
        question_id="q1",
        knowledge_code="3.1",
        source="daily",
        student_answer="B",
        original_correct=False,
        independent=False,
        stuck_step=2,
    )
    pending = store.pending_wrong("s1")
    assert len(pending) == 1
    item_id = pending[0]["id"]
    store.record_question(
        "s1",
        question_id="q1",
        knowledge_code="3.1",
        source="review",
        original_correct=True,
        independent=True,
        variant_correct=True,
        review_item_id=item_id,
    )
    assert store.pending_wrong("s1")[0]["independent_streak"] == 1
    store.record_question(
        "s1",
        question_id="q1",
        knowledge_code="3.1",
        source="review",
        original_correct=True,
        independent=True,
        variant_correct=True,
        review_item_id=item_id,
    )
    assert store.pending_wrong("s1") == []


def test_today_plan_has_three_ordered_tasks(tmp_path: Path) -> None:
    store.reset_store(tmp_path / "learning-profile.json")
    plan = store.today_plan("s1")
    assert plan["ok"] is True
    assert [task["id"] for task in plan["tasks"]] == ["formula", "practice", "review"]
    store.mark_today_done("s1", "formula")
    again = store.today_plan("s1")
    assert again["done_count"] == 1
    assert again["current"]["id"] == "practice"
    assert again["dashboard"]["days"]
    assert len(again["dashboard"]["days"]) == 14


def test_today_dashboard_tracks_knowledge_balance(tmp_path: Path) -> None:
    store.reset_store(tmp_path / "learning-profile.json")
    store.record_formula("s1", "3.1", False, "和角公式")
    store.record_question(
        "s1",
        question_id="q-balance",
        knowledge_code="3.1",
        source="practice",
        original_correct=False,
        independent=False,
    )
    store.record_question(
        "s1",
        question_id="q-other",
        knowledge_code="1.1",
        source="daily",
        original_correct=True,
        independent=True,
    )
    dashboard = store.today_plan("s1")["dashboard"]
    overview = dashboard["overview"]
    assert overview["question_count"] == 2
    assert overview["formula_count"] == 1
    assert overview["knowledge_count"] == 2
    codes = {row["code"] for row in dashboard["knowledge"]}
    assert codes == {"3.1", "1.1"}
    assert dashboard["balance"]["message"]
    assert dashboard["balance"]["suggest_code"]
    assert dashboard["days"][-1]["total"] >= 1


def test_today_dashboard_suggests_less_practiced_point(tmp_path: Path) -> None:
    store.reset_store(tmp_path / "learning-profile.json")
    for index in range(4):
        store.record_question(
            "s1",
            question_id=f"q-focus-{index}",
            knowledge_code="3.2",
            source="practice",
            original_correct=False,
            independent=False,
        )
    store.record_formula("s1", "1.1", True, "集合")
    dashboard = store.today_plan("s1")["dashboard"]
    assert dashboard["balance"]["concentrated"] is True
    assert dashboard["balance"]["suggest_code"] == "1.1"
    assert "3.2" in dashboard["balance"]["focus_label"]


def test_weekly_report_lists_three_parent_items(tmp_path: Path) -> None:
    store.reset_store(tmp_path / "learning-profile.json")
    store.record_formula("s1", "3.1", False, "和角公式")
    store.record_question(
        "s1",
        question_id="q2",
        knowledge_code="3.1",
        source="practice",
        original_correct=True,
        independent=False,
        hint_steps=2,
    )
    report = store.weekly_report("s1")
    assert report["weak_formulas"]
    assert report["needed_solution"]
    assert "summary" in report
    mine = store.student_weekly_report("s1")
    assert mine["independent_count"] == 0
    assert "summary" in mine


def test_today_choice_and_goal_can_be_changed(tmp_path: Path) -> None:
    store.reset_store(tmp_path / "learning-profile.json")
    plan = store.today_plan("s1")
    assert plan["goal"]["id"] in {"independent3", "clear1"}
    assert [item["id"] for item in plan["choices"]] == ["review", "practice", "formula"]
    chosen = store.choose_today_task("s1", "formula")
    assert chosen["choice"] == "formula"
    assert chosen["tasks"][2]["kind"] == "formula_dictation"
    goal = store.set_today_goal("s1", "independent3")
    assert goal["goal"]["id"] == "independent3"
    store.record_question(
        "s1",
        question_id="q-goal",
        knowledge_code="1.1",
        source="daily",
        original_correct=True,
        independent=True,
    )
    again = store.today_plan("s1")
    assert again["goal"]["progress"] >= 1


def test_sheet_wrong_items_enter_wrong_book_with_remediation(tmp_path: Path) -> None:
    store.reset_store(tmp_path / "learning-profile.json")
    recorded = store.record_sheet(
        "s1",
        [{"question_id": "q3", "question_no": 7, "is_correct": False, "student_answer": "C"}],
        {"q3": {"id": "q3", "knowledge_codes": ["3.1"]}},
    )
    assert recorded["remediation"]
    assert "第 7 题" in recorded["remediation"][0]["text"]
    assert store.pending_wrong("s1")[0]["source"] == "sheet"


def test_wrong_book_groups_pending_by_knowledge(tmp_path: Path) -> None:
    store.reset_store(tmp_path / "learning-profile.json")
    for question_id, code in (("q1", "3.1"), ("q2", "3.1"), ("q3", "1.1")):
        store.record_question(
            "s1",
            question_id=question_id,
            knowledge_code=code,
            source="practice",
            original_correct=False,
            independent=False,
        )
    payload = store.wrong_book_payload("s1")
    assert payload["pending_count"] == 3
    counts = {row["code"]: row["count"] for row in payload["knowledge_points"]}
    assert counts == {"3.1": 2, "1.1": 1}
    assert payload["knowledge_points"][0]["code"] == "3.1"


def test_help_for_knowledge_includes_formulas_and_animations() -> None:
    help_payload = store.help_for_knowledge("3.2")
    assert help_payload["warmup"] is True
    assert help_payload["formulas"]
    assert help_payload["animations"]
    assert help_payload["animations"][0]["href"]


def test_difficulty_key_puts_choice_before_solution() -> None:
    easy = store.difficulty_key({"type_code": "single_choice", "score": 5, "question_no": 1})
    hard = store.difficulty_key({"type_code": "solution", "score": 12, "question_no": 17})
    assert easy < hard
