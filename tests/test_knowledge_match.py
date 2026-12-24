from word_math_md.exam_bank import auto_link_untagged_knowledge
from word_math_md.knowledge_match import (
    explanation_text,
    match_knowledge_codes,
    question_already_linked,
)


CATALOG = [
    {"code": "1.1"},
    {"code": "1.3"},
    {"code": "1.4"},
    {"code": "2.2"},
    {"code": "3.2"},
    {"code": "3.3"},
    {"code": "5.5"},
]


def test_match_solution_text_to_catalog_codes():
    assert match_knowledge_codes(
        "则补集与并集为∁_U P ∪ Q。",
        CATALOG,
        semester="高一上学期",
    ) == ["1.3"]
    assert "1.4" in match_knowledge_codes(
        "由充分不必要条件的定义可知，只有D选项符合。",
        CATALOG,
        semester="高一上学期",
    )
    assert "3.3" in match_knowledge_codes(
        "因为该函数是幂函数，所以指数满足条件。",
        CATALOG,
        semester="高一上学期",
    )
    assert "5.5" in match_knowledge_codes(
        "(sinθ+cosθ)^2=1+2sinθcosθ",
        CATALOG,
        semester="高一上学期",
    )


def test_explanation_text_combines_analysis_and_solution():
    assert explanation_text({"solution_md": "", "analysis_md": "利用子集定义判断。"}) == "利用子集定义判断。"
    assert explanation_text({"solution_md": "由幂函数定义可知。", "analysis_md": ""}) == "由幂函数定义可知。"
    assert (
        explanation_text(
            {"analysis_md": "本题考查子集。", "solution_md": "利用子集定义判断。"}
        )
        == "本题考查子集。\n利用子集定义判断。"
    )
    assert question_already_linked({"id": "q1", "knowledge_codes": ["1.1"]}) is True
    assert question_already_linked({"id": "q2", "knowledge_codes": []}, {"q2"}) is True
    assert question_already_linked({"id": "q3", "knowledge_codes": []}) is False


def test_match_uses_analysis_keywords_when_solution_is_empty():
    assert "1.3" in match_knowledge_codes(
        explanation_text({"analysis_md": "本题考查交集、并集与补集。", "solution_md": ""}),
        CATALOG,
        semester="高一上学期",
    )


def test_auto_link_skips_questions_that_already_have_knowledge_points(monkeypatch):
    paper_id = "11111111-1111-1111-1111-111111111111"
    linked_id = "22222222-2222-2222-2222-222222222222"
    open_id = "33333333-3333-3333-3333-333333333333"
    client_tables = {
        "papers": [
            {
                "id": paper_id,
                "title": "高一上学期期中",
                "semester": "高一上学期",
                "source_filename": "demo.md",
                "paper_code": "demo",
            }
        ],
        "questions": [
            {
                "id": linked_id,
                "paper_id": paper_id,
                "question_no": 1,
                "solution_md": "由充分不必要条件的定义可知。",
                "analysis_md": "",
                "knowledge_codes": ["1.1"],
            },
            {
                "id": open_id,
                "paper_id": paper_id,
                "question_no": 2,
                "solution_md": "因为该函数是幂函数。",
                "analysis_md": "",
                "knowledge_codes": [],
            },
        ],
        "question_knowledge_points": [
            {"question_id": linked_id, "knowledge_code": "1.1", "sort_order": 0}
        ],
        "knowledge_points": [{"code": "1.1"}, {"code": "3.3"}, {"code": "1.4"}],
    }

    class Client:
        def __init__(self, tables):
            self.tables = tables

        def table(self, name):
            return Query(self, name)

    class Query:
        def __init__(self, client, name):
            self.client = client
            self.name = name
            self._eq = {}
            self._update = None
            self._insert = None

        def select(self, *_a, **_k):
            return self

        def range(self, *_a, **_k):
            return self

        def order(self, *_a, **_k):
            return self

        def limit(self, *_a, **_k):
            return self

        def eq(self, key, value):
            self._eq[key] = value
            return self

        def insert(self, rows):
            self._insert = rows
            return self

        def update(self, row):
            self._update = row
            return self

        def execute(self):
            rows = self.client.tables.setdefault(self.name, [])
            if self._insert is not None:
                payload = self._insert if isinstance(self._insert, list) else [self._insert]
                rows.extend(dict(item) for item in payload)
                return type("R", (), {"data": payload})()
            if self._update is not None:
                matched = []
                for row in rows:
                    if all(row.get(key) == value for key, value in self._eq.items()):
                        row.update(self._update)
                        matched.append(row)
                return type("R", (), {"data": matched})()
            filtered = [
                row
                for row in rows
                if all(row.get(key) == value for key, value in self._eq.items())
            ]
            return type("R", (), {"data": filtered})()

    client = Client(client_tables)
    monkeypatch.setattr("word_math_md.exam_bank._client", lambda: client)
    monkeypatch.setattr(
        "word_math_md.exam_bank.list_knowledge_points",
        lambda limit=2000: client_tables["knowledge_points"],
    )
    out = auto_link_untagged_knowledge()
    assert out["skipped"] == 1
    assert out["linked"] == 1
    assert client_tables["questions"][0]["knowledge_codes"] == ["1.1"]
    assert client_tables["questions"][1]["knowledge_codes"] == ["3.3"]
    linked_codes = {
        (row["question_id"], row["knowledge_code"])
        for row in client_tables["question_knowledge_points"]
    }
    assert (linked_id, "1.1") in linked_codes
    assert (open_id, "3.3") in linked_codes
