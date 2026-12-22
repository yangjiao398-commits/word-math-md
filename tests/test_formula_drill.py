from word_math_md.formula_drill import (
    knowledge_points_with_formulas,
    memory_report,
    next_item,
    self_check,
    show_answer,
    start_match,
    start_recall,
    submit_answer,
)


def test_recall_hides_the_answer_until_submit() -> None:
    from word_math_md import formula_drill

    started = start_recall(3)
    assert started["ok"] is True
    assert started["progress"]["total"] == 3
    assert started["prompt"]["title"]
    assert started["prompt"]["knowledge_label"]
    assert "formula_latex" not in started["prompt"]
    assert len(started["options"]) == 4
    assert all("formula_latex" in opt for opt in started["options"])
    assert "reveal" not in started
    state = next(iter(formula_drill._SESSIONS[started["session_id"]]["states"].values()))
    wrong = next(opt["id"] for opt in started["options"] if opt["id"] != state["correct_id"])
    checked = submit_answer(started["session_id"], wrong)
    assert checked["progress"]["mastered"] is False
    assert checked["reveal"]["correct_id"] == state["correct_id"]
    assert checked["reveal"]["formula_latex"]


def test_recall_can_limit_formulas_to_one_semester() -> None:
    from word_math_md import formula_drill
    from word_math_md.formula_library import formula_catalog

    semester = "高二上（选择性必修第一册）"
    started = start_recall(3, semester=semester)
    assert started["ok"] is True
    assert started["semester"] == semester
    assert started["prompt"]["semester"] == semester
    assert started["knowledge"]["semester"] == semester
    queue = formula_drill._SESSIONS[started["session_id"]]["queue"]
    by_code = {item["formula_code"]: item for item in formula_catalog()}
    assert queue
    assert all(by_code[code]["semester"] == semester for code in queue)
    option_latex = {opt["formula_latex"] for opt in started["options"]}
    semester_latex = {item["formula_latex"] for item in formula_catalog() if item["semester"] == semester}
    assert option_latex <= semester_latex


def test_recall_can_limit_formulas_to_selected_knowledge_points() -> None:
    from word_math_md import formula_drill
    from word_math_md.formula_drill import recall_knowledge_points
    from word_math_md.formula_library import formula_catalog

    semester = "高二上（选择性必修第一册）"
    points = recall_knowledge_points(semester)
    assert points
    assert all(item["semester"] == semester for item in points)
    code = points[0]["code"]
    started = start_recall(5, semester=semester, knowledge_codes=[code])
    assert started["ok"] is True
    assert started["semester"] == semester
    assert started["knowledge_codes"] == [code]
    assert started["prompt"]["knowledge_code"] == code
    queue = formula_drill._SESSIONS[started["session_id"]]["queue"]
    by_code = {item["formula_code"]: item for item in formula_catalog()}
    assert queue
    assert all(by_code[item]["knowledge_code"] == code for item in queue)
    assert started["progress"]["total"] == min(5, points[0]["formula_count"])


def test_match_asks_for_the_formula() -> None:
    from word_math_md import formula_drill

    points = knowledge_points_with_formulas()
    point = next(item for item in points if item["formula_count"] >= 1)
    started = start_match(point["code"])
    assert started["ok"] is True
    assert started["prompt"]["title"]
    assert started["prompt"]["knowledge_label"]
    assert "formula_latex" not in started["prompt"]
    assert len(started["options"]) == 4
    assert all("formula_latex" in opt for opt in started["options"])
    state = next(iter(formula_drill._SESSIONS[started["session_id"]]["states"].values()))
    checked = submit_answer(started["session_id"], state["correct_id"])
    assert checked["progress"]["mastered"] is True


def test_dictation_reveals_formula_and_records_weak_points(tmp_path) -> None:
    from word_math_md import formula_drill

    formula_drill._RECORDS_STORE = tmp_path / "formula-memory.json"
    formula_drill._RECORDS = {}
    started = start_recall(1, question_type="dictation", student_id="tester")
    assert started["ok"] is True
    assert started["question_type"] == "dictation"
    assert started["prompt"]["title"]
    assert started["options"] == []
    assert "reveal" not in started
    blocked = next_item(started["session_id"])
    assert blocked["ok"] is False
    shown = show_answer(started["session_id"])
    assert shown["reveal"]["formula_latex"]
    assert shown["progress"]["revealed"] is True
    checked = self_check(started["session_id"], False)
    assert checked["progress"]["checked"] is True
    assert checked["progress"]["self_correct"] is False
    moved = next_item(started["session_id"])
    assert moved["ok"] is True
    report = memory_report("tester")
    assert report["weak_points"]
    assert report["weak_points"][0]["incorrect"] == 1


def test_correct_formula_offers_one_follow_up_question(tmp_path) -> None:
    from word_math_md import formula_drill

    formula_drill._RECORDS_STORE = tmp_path / "formula-memory.json"
    formula_drill._RECORDS = {}
    started = start_recall(1, question_type="dictation", student_id="follow")
    show_answer(started["session_id"])
    checked = self_check(started["session_id"], True)
    follow = checked.get("follow_up") or {}
    assert follow.get("text")
    assert "1 道" in follow["text"]
    assert follow.get("knowledge_code")
    assert len(follow.get("questions") or []) <= 1
