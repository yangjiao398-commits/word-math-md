import re
import uuid

from word_math_md.exam_bank import (
    delete_paper,
    get_deepseek_animation,
    get_variant_comparison,
    list_deepseek_animation_lessons,
    list_papers,
    list_variant_papers,
    save_deepseek_animation,
    save_variant_question,
    PAPER_EXAM_TYPES,
    PAPER_GAOKAO_PAPERS,
    PAPER_PROVINCES,
    PAPER_SEMESTERS,
    _storage_prefix,
    extract_options,
    guess_type,
    normalize_gaokao_paper,
    find_papers_by_source_filename,
    infer_paper_exam_type,
    infer_paper_semester,
    normalize_paper_exam_type,
    normalize_paper_province,
    normalize_paper_semester,
    paper_matches_list_filters,
    parse_knowledge_points,
    parse_markdown_paper,
    questions_to_markdown,
)


SAMPLE = """# 测试卷

1. 已知 $a>0$（5分）
A. $1$
B. $2$
C. $3$
D. $4$
【答案】A
【分析】比较大小即可。
【详解】选 A。
【知识点】1.1 集合的含义；1.2 集合间的基本关系

2. 下列正确的是（多选）
A. 甲
B. 乙
C. 丙
D. 丁
【答案】A、C
【详解】甲和丙正确。

3. 空格填 ______ 。
【答案】$3$

4. 证明：三角形内角和为 $180^\\circ$。
【详解】延长并作平行线。
"""


def test_paper_meta_allowed_values():
    assert normalize_paper_semester("高二下学期") == "高二下学期"
    assert normalize_paper_semester("  ") == ""
    assert normalize_paper_exam_type("期中") == "期中"
    assert normalize_paper_exam_type("") == ""
    try:
        normalize_paper_semester("高四")
        raise AssertionError("expected ValueError")
    except ValueError:
        pass
    try:
        normalize_paper_exam_type("周测")
        raise AssertionError("expected ValueError")
    except ValueError:
        pass
    assert len(PAPER_SEMESTERS) == 6
    assert PAPER_EXAM_TYPES == ("月考", "期中", "期末")
    assert normalize_paper_province("广东省") == "广东"
    assert normalize_paper_province("内蒙古自治区") == "内蒙古"
    assert normalize_paper_province("") == ""
    assert normalize_gaokao_paper("全国甲卷") == "全国A卷"
    assert normalize_gaokao_paper("乙卷") == "全国B卷"
    assert normalize_gaokao_paper("  ") == ""
    try:
        normalize_paper_province("加州")
        raise AssertionError("expected ValueError")
    except ValueError:
        pass
    try:
        normalize_gaokao_paper("新高考I卷")
        raise AssertionError("expected ValueError")
    except ValueError:
        pass
    assert len(PAPER_PROVINCES) == 31
    assert PAPER_GAOKAO_PAPERS == ("全国A卷", "全国B卷")


def test_parse_scores_from_type_headers_and_item_notes():
    md = """# 模拟卷

一、选择题：本题共2小题，每小题5分，共10分.只有一个选项符合题目要求.

1. 已知 $a>0$
A. $1$
B. $2$
【答案】A

2. 下列正确的是
A. 甲
B. 乙
【答案】A

二、填空题：本题共1小题，每小题5分，共5分.

3. 空格填 ______ 。
【答案】$3$

三、解答题：本题共2小题，共20分.解答应写出文字说明.

4. （12分）证明：三角形内角和为 $180^\\circ$。
【详解】延长并作平行线。

5. 计算 $1+1$。
【详解】$2$
"""
    paper = parse_markdown_paper(md, filename="score.md")
    assert [q.score for q in paper.questions] == [5.0, 5.0, 5.0, 12.0, 8.0]


def test_parse_scores_from_numbered_range():
    md = """第1～2题每小题4分。第3题8分。

1. 题一
A. 1
B. 2
【答案】A

2. 题二
A. 1
B. 2
【答案】B

3. 证明本题。
【详解】略
"""
    paper = parse_markdown_paper(md, filename="range.md")
    assert [q.score for q in paper.questions] == [4.0, 4.0, 8.0]


def test_parse_keeps_exam_header_out_of_first_stem():
    md = """深圳实验学校高中部2023-2024学年度第一学期第二阶段考试

高一数学

时间：120分钟 满分：150分

考生注意：答题前请认真阅读。

一、选择题（本大题共1小题，每小题5分，共5分）

1. 已知 $a>0$（5分）
A. $1$
B. $2$
【答案】A
"""
    paper = parse_markdown_paper(md, filename="深圳实验.md")
    stem = paper.questions[0].stem_md
    assert "已知" in stem
    assert "深圳实验学校" not in stem
    assert "120分钟" not in stem
    assert "满分：150分" not in stem
    assert paper.questions[0].score == 5


MISSING_DELIMITER_PAPER = """# 测试卷

1. 已知集合 $A$（ ）
A. 1
B. 2
【答案】A
【详解】交集。

2. 命题否定（ ）
A. 1
B. 2
【答案】B
【详解】否定。

3 已知 tan α = 1/2（ ）
A. 1
B. 2
【答案】A
【详解】代入。

4. 弧长为（ ）
A. 1
B. 2
【答案】A
【详解】弧长公式。
"""


def test_parse_recovers_question_missing_delimiter():
    paper = parse_markdown_paper(MISSING_DELIMITER_PAPER, filename="missing-dot.md")
    assert [q.question_no for q in paper.questions] == [1, 2, 3, 4]
    assert "tan" in paper.questions[2].stem_md
    assert paper.questions[0].stem_md.startswith("已知集合")


def test_parse_questions_in_order():
    paper = parse_markdown_paper(SAMPLE, filename="测试卷.md", paper_code="T-01")
    assert paper.paper_code == "T-01"
    assert [q.question_no for q in paper.questions] == [1, 2, 3, 4]
    assert paper.questions[0].type_code == "single_choice"
    assert paper.questions[0].score == 5
    assert [o.label for o in paper.questions[0].options] == ["A", "B", "C", "D"]
    assert paper.questions[1].type_code == "multi_choice"
    assert paper.questions[2].type_code == "fill_blank"
    assert paper.questions[3].type_code == "solution"
    assert "比较大小" in paper.questions[0].analysis_md
    assert "选 A" in paper.questions[0].solution_md
    assert [kp.code for kp in paper.questions[0].knowledge_points] == ["1.1", "1.2"]
    assert paper.questions[0].knowledge_points[0].description == "集合的含义"
    assert paper.questions[1].knowledge_points == []


def test_parse_knowledge_points_codes_only():
    items = parse_knowledge_points("2.1、2.3，3.1")
    assert [kp.code for kp in items] == ["2.1", "2.3", "3.1"]
    assert all(kp.description == "" for kp in items)


def test_extract_options_keeps_stem():
    stem, options = extract_options("已知函数\nA. 1\nB. 2\nC. 3\nD. 4\n")
    assert stem == "已知函数"
    assert [o.content_md for o in options] == ["1", "2", "3", "4"]


def test_guess_type_multi():
    _, options = extract_options("题\nA. 1\nB. 2\nC. 3\nD. 4\n")
    assert guess_type("题", "BD", options) == "multi_choice"


def test_storage_prefix_is_ascii():
    key = _storage_prefix("精品解析-广东省深圳联盟校2023-2024学年高一上学期期中数学试题-解析版-ole-latex-preprocessed")
    assert key.isascii()
    assert "/" not in key
    assert re.fullmatch(r"[A-Za-z0-9._-]+", key)
    assert key == _storage_prefix("精品解析-广东省深圳联盟校2023-2024学年高一上学期期中数学试题-解析版-ole-latex-preprocessed")


def test_guess_type_fill_blank_escaped_underscores():
    stem = r"则 $f(2)=$\_\_\_\_\_\_\_\_\_\_\_."
    assert guess_type(stem, r"$\frac{3}{2}$", []) == "fill_blank"


def test_normalize_knowledge_codes():
    from word_math_md.exam_bank import normalize_knowledge_codes

    assert normalize_knowledge_codes(["1.1", "1.1", " 2.3 ", "", "bad code"]) == [
        "1.1",
        "2.3",
    ]
    assert normalize_knowledge_codes(None) == []
    assert len(normalize_knowledge_codes([f"1.{i}" for i in range(50)], limit=5)) == 5


def test_questions_to_markdown_roundtrip_markers():
    md = questions_to_markdown(
        [
            {
                "question_no": 1,
                "stem_md": "已知 $a>0$",
                "options": [
                    {"label": "A", "content_md": "$1$"},
                    {"label": "B", "content_md": "$2$"},
                ],
                "answer_md": "A",
                "analysis_md": "比较即可",
                "solution_md": "选 A",
                "knowledge_points": [{"code": "1.1", "description": "集合"}],
            }
        ]
    )
    assert md.startswith("1. 已知")
    assert "A. $1$" in md
    assert "【答案】A" in md
    assert "【分析】比较即可" in md
    assert "【详解】选 A" in md
    assert "【知识点】1.1 集合" in md


class _FakeResult:
    def __init__(self, data=None):
        self.data = data or []


class _FakeStorage:
    def __init__(self):
        self.removed = []

    def from_(self, _bucket):
        return self

    def remove(self, keys):
        self.removed.extend(keys)
        return {"data": list(keys)}


class _FakeQuery:
    def __init__(self, client, name):
        self.client = client
        self.name = name
        self._eq = {}
        self._in = {}
        self._delete = False
        self._op = ""
        self._payload = None
        self._conflict = ""
        self._order = None
        self._single = False

    def select(self, *_a, **_k):
        return self

    def eq(self, key, value):
        self._eq[key] = value
        return self

    def in_(self, key, values):
        self._in[key] = list(values)
        return self

    def limit(self, _n):
        return self

    def single(self):
        self._single = True
        return self

    def range(self, _start, _end):
        return self

    def order(self, column, desc=False):
        self._order = (column, bool(desc))
        return self

    def delete(self):
        self._delete = True
        return self

    def insert(self, row):
        self._op = "insert"
        self._payload = row
        return self

    def update(self, row):
        self._op = "update"
        self._payload = row
        return self

    def upsert(self, row, on_conflict=""):
        self._op = "upsert"
        self._payload = row
        self._conflict = on_conflict
        return self

    def _matches(self, row):
        if any(row.get(key) != value for key, value in self._eq.items()):
            return False
        for key, values in self._in.items():
            if row.get(key) not in values:
                return False
        return True

    def execute(self):
        rows = self.client.tables.setdefault(self.name, [])
        if self._delete:
            self.client.tables[self.name] = [row for row in rows if not self._matches(row)]
            self.client.deletes.append(self.name)
            return _FakeResult([])
        if self._op == "insert":
            payload = self._payload if isinstance(self._payload, list) else [self._payload]
            saved = []
            for raw in payload:
                item = dict(raw)
                item.setdefault("id", str(uuid.uuid4()))
                rows.append(item)
                saved.append(item)
            return _FakeResult(saved)
        if self._op == "update":
            matched = []
            for row in rows:
                if self._matches(row):
                    row.update(self._payload)
                    matched.append(row)
            return _FakeResult(matched)
        if self._op == "upsert":
            keys = [key.strip() for key in (self._conflict or "id").split(",") if key.strip()]
            found = next((row for row in rows if all(row.get(key) == self._payload.get(key) for key in keys)), None)
            if found is None:
                found = dict(self._payload)
                found.setdefault("id", str(uuid.uuid4()))
                rows.append(found)
            else:
                found.update(self._payload)
            return _FakeResult([found])
        filtered = [row for row in rows if self._matches(row)]
        if self._order:
            column, desc = self._order
            filtered.sort(key=lambda row: row.get(column) or 0, reverse=desc)
        if self._single:
            return _FakeResult(filtered[0] if filtered else None)
        return _FakeResult(filtered)


class _FakeClient:
    def __init__(self, tables):
        self.tables = tables
        self.deletes = []
        self.storage = _FakeStorage()

    def table(self, name):
        return _FakeQuery(self, name)


def test_list_papers_counts_questions_in_one_pass(monkeypatch):
    paper_a = "11111111-1111-1111-1111-111111111111"
    paper_b = "22222222-2222-2222-2222-222222222222"
    client = _FakeClient(
        {
            "papers": [
                {
                    "id": paper_a,
                    "paper_code": "A",
                    "title": "卷一",
                    "updated_at": 2,
                    "semester": "",
                    "exam_type": "",
                    "province": "",
                    "gaokao_paper": "",
                },
                {
                    "id": paper_b,
                    "paper_code": "B",
                    "title": "卷二",
                    "updated_at": 1,
                    "semester": "",
                    "exam_type": "",
                    "province": "",
                    "gaokao_paper": "",
                },
            ],
            "questions": [
                {"id": "q1", "paper_id": paper_a},
                {"id": "q2", "paper_id": paper_a},
                {"id": "q3", "paper_id": paper_b},
            ],
        }
    )
    monkeypatch.setattr("word_math_md.exam_bank._client", lambda: client)
    rows = list_papers()
    by_id = {row["id"]: row["question_count"] for row in rows}
    assert by_id[paper_a] == 2
    assert by_id[paper_b] == 1


def test_delete_paper_removes_questions_and_paper(monkeypatch):
    paper_id = "11111111-1111-1111-1111-111111111111"
    q1 = "22222222-2222-2222-2222-222222222222"
    q2 = "33333333-3333-3333-3333-333333333333"
    client = _FakeClient(
        {
            "papers": [{"id": paper_id, "paper_code": "demo", "title": "测试卷"}],
            "questions": [
                {"id": q1, "paper_id": paper_id},
                {"id": q2, "paper_id": paper_id},
            ],
            "question_options": [{"question_id": q1, "label": "A"}],
            "question_knowledge_points": [{"question_id": q1, "knowledge_code": "1.1"}],
            "answer_sheets": [{"id": "s1", "paper_id": paper_id}],
            "answer_sheet_items": [{"question_id": q1, "sheet_id": "s1"}],
            "assets": [{"paper_id": paper_id, "storage_key": "demo/a.png"}],
        }
    )
    monkeypatch.setattr("word_math_md.exam_bank._client", lambda: client)
    out = delete_paper(paper_id)
    assert out["paper_id"] == paper_id
    assert out["title"] == "测试卷"
    assert out["question_count"] == 2
    assert out["asset_count"] == 1
    assert client.tables["papers"] == []
    assert client.tables["questions"] == []
    assert client.tables["question_options"] == []
    assert client.tables["question_knowledge_points"] == []
    assert client.tables["answer_sheets"] == []
    assert client.tables["answer_sheet_items"] == []
    assert client.tables["assets"] == []
    assert "demo/a.png" in client.storage.removed


def test_save_variant_question_then_compare_with_the_original(monkeypatch):
    paper_id = "11111111-1111-1111-1111-111111111111"
    question_id = "22222222-2222-2222-2222-222222222222"
    client = _FakeClient(
        {
            "papers": [
                {
                    "id": paper_id,
                    "paper_code": "SZ-01",
                    "title": "月考",
                    "source_filename": "paper.md",
                    "semester": "高一上学期",
                    "exam_type": "月考",
                    "province": "广东",
                    "gaokao_paper": "",
                }
            ],
            "questions": [
                {
                    "id": question_id,
                    "paper_id": paper_id,
                    "question_no": 1,
                    "sort_order": 1,
                    "type_code": "single_choice",
                    "score": 5,
                    "stem_md": "原题 $x$",
                    "answer_md": "A",
                    "analysis_md": "原分析",
                    "solution_md": "原详解",
                    "knowledge_codes": ["1.1"],
                }
            ],
            "question_options": [
                {"question_id": question_id, "label": "A", "content_md": "$1$", "sort_order": 1}
            ],
            "variant_papers": [],
            "variant_questions": [],
        }
    )
    monkeypatch.setattr("word_math_md.exam_bank._client", lambda: client)
    saved = save_variant_question(
        paper_id,
        question_id,
        {
            "supported": True,
            "source": "local",
            "point": "集合",
            "essence": "换数据",
            "axis": "数据",
            "changes": ["数字改了"],
            "stem_md": "变式 $y$",
            "options": [{"label": "A", "content_md": "$2$"}],
            "answer": "A",
            "analysis_md": "新分析",
            "solution_md": "新详解",
        },
    )
    assert saved["status"] == "complete"
    assert saved["ready_count"] == 1
    again = save_variant_question(
        paper_id,
        question_id,
        {
            "supported": True,
            "stem_md": "第二次变式 $z$",
            "answer": "B",
            "options": [],
            "analysis_md": "",
            "solution_md": "第二次详解",
        },
    )
    assert again["variant_paper_id"] == saved["variant_paper_id"]
    assert len(client.tables["variant_papers"]) == 1
    assert len(client.tables["variant_questions"]) == 1
    assert client.tables["variant_questions"][0]["stem_md"] == "第二次变式 $z$"
    listed = list_variant_papers()
    assert listed[0]["title"] == "月考（题型变式）"
    compared = get_variant_comparison(paper_id)
    pair = compared["pairs"][0]
    assert pair["original"]["stem_md"] == "原题 $x$"
    assert pair["original"]["options"][0]["content_md"] == "$1$"
    assert pair["variant"]["stem_md"] == "第二次变式 $z$"
    assert pair["variant"]["answer_md"] == "B"


def test_save_deepseek_animation_replaces_the_saved_scene(monkeypatch):
    question_id = "22222222-2222-2222-2222-222222222222"
    scene = {"title": "第一次", "engine": "plane", "steps": [{"title": "审题", "caption": "看题"}]}
    client = _FakeClient(
        {
            "questions": [{"id": question_id}],
            "question_deepseek_animations": [],
        }
    )
    monkeypatch.setattr("word_math_md.exam_bank._client", lambda: client)
    saved = save_deepseek_animation(question_id, scene, title="第一次")
    assert question_id in saved["href"]
    assert saved["href"].endswith("&embed=1&auto=1")
    replacement = {"title": "第二次", "engine": "plane", "steps": [{"title": "结论", "caption": "选 C"}]}
    save_deepseek_animation(question_id, replacement, title="第二次")
    rows = client.tables["question_deepseek_animations"]
    assert len(rows) == 1
    assert rows[0]["title"] == "第二次"
    assert rows[0]["scene"]["steps"][0]["caption"] == "选 C"
    loaded = get_deepseek_animation(question_id)
    assert loaded["scene"]["title"] == "第二次"
    lessons = list_deepseek_animation_lessons()
    assert lessons[question_id]["title"] == "第二次"
    assert "deepseek-animation/scene" in lessons[question_id]["href"]


def test_supabase_client_is_reused_on_one_thread_and_not_shared(monkeypatch):
    import threading

    from word_math_md import exam_bank

    created = []

    def fake_create(url, key, options=None):
        client = object()
        created.append(client)
        return client

    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-key")
    monkeypatch.setattr(exam_bank, "_load_env", lambda: None)
    monkeypatch.setattr("supabase.create_client", fake_create)
    exam_bank.reset_clients()

    first = exam_bank._client()
    second = exam_bank._client()
    assert first is second

    other = []

    def worker():
        other.append(exam_bank._client())
        other.append(exam_bank._client())

    thread = threading.Thread(target=worker)
    thread.start()
    thread.join()
    assert other[0] is other[1]
    assert other[0] is first
    assert len(created) == 1


def test_ordered_connect_targets_prefers_last_good_address(monkeypatch):
    from word_math_md import exam_bank

    infos = [
        (2, 1, 6, "", ("1.1.1.1", 443)),
        (2, 1, 6, "", ("2.2.2.2", 443)),
    ]
    monkeypatch.setattr(exam_bank.socket, "getaddrinfo", lambda *args, **kwargs: infos)
    exam_bank._LAST_GOOD_ADDR.clear()
    first = exam_bank._ordered_connect_targets("example.supabase.co", 443)
    assert [item[3][0] for item in first] == ["1.1.1.1", "2.2.2.2"]
    exam_bank._remember_good_addr("example.supabase.co", 443, ("2.2.2.2", 443))
    second = exam_bank._ordered_connect_targets("example.supabase.co", 443)
    assert [item[3][0] for item in second] == ["2.2.2.2", "1.1.1.1"]


def test_import_markdown_api_asks_before_duplicate_filename(monkeypatch):
    from fastapi.testclient import TestClient

    from word_math_md import server

    monkeypatch.setattr(server, "exam_bank_configured", lambda: True)
    monkeypatch.setattr(
        server,
        "find_papers_by_source_filename",
        lambda name: [
            {
                "id": "11111111-1111-1111-1111-111111111111",
                "paper_code": "SZ-01",
                "title": "已有卷",
                "source_filename": "dup.md",
            }
        ]
        if str(name).lower().endswith("dup.md")
        else [],
    )
    imported = {"count": 0}

    def fake_import(*_args, **_kwargs):
        imported["count"] += 1
        return {
            "paper_id": "11111111-1111-1111-1111-111111111111",
            "paper_code": "SZ-01",
            "title": "已有卷",
            "question_count": 1,
            "asset_count": 0,
            "replaced": True,
            "questions": [],
        }

    monkeypatch.setattr(server, "import_markdown_file", fake_import)
    client = TestClient(server.app)
    files = {"file": ("dup.md", b"# paper\n\n1. hello\n", "text/markdown")}

    blocked = client.post("/api/exam-bank/import-markdown", files=files)
    assert blocked.status_code == 409
    assert blocked.json()["duplicate"] is True
    assert imported["count"] == 0

    confirmed = client.post(
        "/api/exam-bank/import-markdown",
        files=files,
        data={"confirm_duplicate": "1"},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["ok"] is True
    assert imported["count"] == 1

    fresh = client.post(
        "/api/exam-bank/import-markdown",
        files={"file": ("fresh.md", b"# paper\n\n1. hello\n", "text/markdown")},
    )
    assert fresh.status_code == 200
    assert imported["count"] == 2


def test_find_papers_by_source_filename_matches_case_insensitively(monkeypatch):
    client = _FakeClient(
        {
            "papers": [
                {
                    "id": "11111111-1111-1111-1111-111111111111",
                    "paper_code": "SZ-01",
                    "title": "深圳中学期中",
                    "source_filename": "深圳中学期中.md",
                },
                {
                    "id": "22222222-2222-2222-2222-222222222222",
                    "paper_code": "SZ-02",
                    "title": "另一套",
                    "source_filename": "other.md",
                },
            ]
        }
    )
    monkeypatch.setattr("word_math_md.exam_bank._client", lambda: client)
    matches = find_papers_by_source_filename(r"C:\papers\深圳中学期中.MD")
    assert [row["paper_code"] for row in matches] == ["SZ-01"]
    assert find_papers_by_source_filename("missing.md") == []
    assert find_papers_by_source_filename("") == []


def test_find_papers_by_paper_filename_matches_docx_to_saved_markdown(monkeypatch):
    from word_math_md.exam_bank import find_papers_by_paper_filename

    client = _FakeClient(
        {
            "papers": [
                {
                    "id": "11111111-1111-1111-1111-111111111111",
                    "paper_code": "SZ-01",
                    "title": "阶段考",
                    "source_filename": "阶段考（解析版）.md",
                }
            ]
        }
    )
    monkeypatch.setattr("word_math_md.exam_bank._client", lambda: client)
    matches = find_papers_by_paper_filename(r"folder\阶段考（解析版）.docx")
    assert [row["paper_code"] for row in matches] == ["SZ-01"]
    assert find_papers_by_paper_filename("阶段考.docx") == matches
    assert find_papers_by_paper_filename("其他试卷（解析版）.docx") == []


def test_normalize_paper_file_stem_ignores_edition_and_conversion_suffixes():
    from word_math_md.exam_bank import normalize_paper_file_stem

    expected = "精品解析：深圳中学期中数学试题"
    assert normalize_paper_file_stem("精品解析：深圳中学期中数学试题（解析版）.docx") == expected.casefold()
    assert normalize_paper_file_stem("精品解析：深圳中学期中数学试题.md") == expected.casefold()
    assert (
        normalize_paper_file_stem("精品解析：深圳中学期中数学试题（解析版）.ole-latex.preprocessed.md")
        == expected.casefold()
    )


def test_batch_import_skips_duplicate_filename(monkeypatch):
    from fastapi.testclient import TestClient

    from word_math_md import server

    monkeypatch.setattr(server, "exam_bank_configured", lambda: True)
    monkeypatch.setattr(
        server,
        "find_papers_by_paper_filename",
        lambda name: [
            {
                "id": "11111111-1111-1111-1111-111111111111",
                "paper_code": "SZ-01",
                "title": "阶段考",
                "source_filename": "阶段考（解析版）.md",
            }
        ]
        if "阶段考" in str(name)
        else [],
    )
    imported = {"count": 0}

    def fake_pipeline(*_args, **_kwargs):
        imported["count"] += 1
        return {
            "paper_id": "11111111-1111-1111-1111-111111111111",
            "paper_code": "SZ-01",
            "title": "阶段考",
            "question_count": 1,
            "replaced": False,
        }

    monkeypatch.setattr(server, "import_docx_pipeline", fake_pipeline)
    client = TestClient(server.app)
    skipped = client.post(
        "/api/exam-bank/import-docx",
        files={
            "file": (
                "阶段考（解析版）.docx",
                b"docx",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert skipped.status_code == 200
    body = skipped.json()
    assert body["duplicate"] is True
    assert body["skipped"] is True
    assert imported["count"] == 0

    fresh = client.post(
        "/api/exam-bank/import-docx",
        files={
            "file": (
                "新试卷（解析版）.docx",
                b"docx",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert fresh.status_code == 200
    assert fresh.json()["ok"] is True
    assert imported["count"] == 1


def test_paper_list_filters_match_title_when_metadata_empty():
    untitled = {
        "title": "精品解析：广东省深圳第二外国语学校2025-2026学年高一上学期期中考试数学试题",
        "paper_code": "sz-midterm",
        "semester": "",
        "exam_type": "",
    }
    monthly = {
        "title": "精品解析：广东省深圳市宝安中学2024-2025学年高一上学期10月月考数学试卷",
        "paper_code": "baoan-monthly",
        "semester": "",
        "exam_type": "",
    }
    stored = {
        "title": "题库连通测试卷",
        "paper_code": "probe",
        "semester": "高一上学期",
        "exam_type": "月考",
    }
    assert infer_paper_semester(untitled) == "高一上学期"
    assert infer_paper_exam_type(untitled) == "期中"
    assert infer_paper_exam_type(monthly) == "月考"
    assert infer_paper_semester(stored) == "高一上学期"
    assert infer_paper_exam_type(stored) == "月考"
    assert paper_matches_list_filters(untitled, q="第二外国语")
    assert paper_matches_list_filters(untitled, semester="高一上学期", exam_type="期中")
    assert not paper_matches_list_filters(untitled, exam_type="月考")
    assert paper_matches_list_filters(monthly, q="宝安", exam_type="月考")
    assert paper_matches_list_filters(stored, semester="高一上学期", exam_type="月考")
    assert not paper_matches_list_filters(stored, q="期中")


def test_get_paper_questions_loads_links_without_waiting_on_each_query(monkeypatch):
    from word_math_md.exam_bank import get_paper_questions

    paper_id = "11111111-1111-1111-1111-111111111111"
    question_id = "22222222-2222-2222-2222-222222222222"
    client = _FakeClient(
        {
            "papers": [{"id": paper_id, "paper_code": "demo", "title": "测试卷", "source_md": "1. 题"}],
            "questions": [
                {
                    "id": question_id,
                    "paper_id": paper_id,
                    "question_no": 1,
                    "sort_order": 1,
                    "knowledge_codes": ["1.1"],
                }
            ],
            "question_options": [{"question_id": question_id, "label": "A", "sort_order": 1}],
            "question_knowledge_points": [
                {"question_id": question_id, "knowledge_code": "1.1", "sort_order": 0}
            ],
            "knowledge_points": [{"code": "1.1", "description": "集合", "semester": "高一上"}],
        }
    )
    monkeypatch.setattr("word_math_md.exam_bank._client", lambda: client)
    out = get_paper_questions(paper_id)
    assert out["paper"]["title"] == "测试卷"
    assert out["questions"][0]["options"][0]["label"] == "A"
    assert out["questions"][0]["knowledge_points"][0]["code"] == "1.1"
    assert out["questions"][0]["knowledge_points"][0]["description"] == "集合"


def test_assemble_nested_questions_keeps_options_and_knowledge_points():
    from word_math_md.exam_bank import _assemble_nested_questions

    rows, missing = _assemble_nested_questions(
        [
            {
                "id": "q1",
                "question_no": 1,
                "knowledge_codes": ["1.1"],
                "question_options": [
                    {"label": "B", "content_md": "2", "sort_order": 2},
                    {"label": "A", "content_md": "1", "sort_order": 1},
                ],
                "question_knowledge_points": [
                    {
                        "knowledge_code": "1.1",
                        "sort_order": 0,
                        "knowledge_points": {
                            "code": "1.1",
                            "description": "集合",
                            "semester": "高一上",
                            "major_category": "预备知识",
                            "minor_category": "集合",
                        },
                    }
                ],
            }
        ]
    )
    assert missing == set()
    assert [opt["label"] for opt in rows[0]["options"]] == ["A", "B"]
    assert rows[0]["knowledge_points"][0]["description"] == "集合"
    assert "question_options" not in rows[0]


def test_delete_paper_rejects_missing_and_invalid_ids(monkeypatch):
    client = _FakeClient({"papers": []})
    monkeypatch.setattr("word_math_md.exam_bank._client", lambda: client)
    try:
        delete_paper("not-a-uuid")
        raise AssertionError("expected ValueError")
    except ValueError as exc:
        assert "无效" in str(exc)
    try:
        delete_paper("11111111-1111-1111-1111-111111111111")
        raise AssertionError("expected ValueError")
    except ValueError as exc:
        assert "不存在" in str(exc)


def test_get_paper_questions_retries_transient_connect_error(monkeypatch):
    from word_math_md import exam_bank

    calls = {"n": 0, "reset": 0}

    def boom_then_ok(paper_id):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("[Errno 11001] getaddrinfo failed")
        return {"paper": {"id": paper_id, "title": "测试卷"}, "questions": []}

    monkeypatch.setattr(exam_bank, "_load_paper_questions", boom_then_ok)
    monkeypatch.setattr(exam_bank, "reset_clients", lambda: calls.__setitem__("reset", calls["reset"] + 1))
    monkeypatch.setattr(exam_bank.time, "sleep", lambda _seconds: None)

    out = exam_bank.get_paper_questions("11111111-1111-1111-1111-111111111111")
    assert out["paper"]["title"] == "测试卷"
    assert calls["n"] == 2
    assert calls["reset"] == 1


def test_get_paper_questions_does_not_retry_permanent_error(monkeypatch):
    from word_math_md import exam_bank

    calls = {"n": 0}

    def always_missing(paper_id):
        calls["n"] += 1
        raise ValueError("试卷不存在")

    monkeypatch.setattr(exam_bank, "_load_paper_questions", always_missing)
    monkeypatch.setattr(exam_bank.time, "sleep", lambda _seconds: None)
    try:
        exam_bank.get_paper_questions("11111111-1111-1111-1111-111111111111")
        raise AssertionError("expected ValueError")
    except ValueError as exc:
        assert "不存在" in str(exc)
    assert calls["n"] == 1


def test_paper_preview_reuses_cached_parse_and_refreshes_knowledge(monkeypatch, tmp_path):
    import json

    from word_math_md import server

    paper_id = "11111111-1111-1111-1111-111111111111"
    question_id = "22222222-2222-2222-2222-222222222222"
    calls = {"parse": 0}
    raw = {
        "paper": {
            "id": paper_id,
            "paper_code": "T-01",
            "title": "测试卷",
            "source_filename": "t.md",
            "source_md": "1. 已知 $x>0$",
        },
        "questions": [
            {
                "id": question_id,
                "question_no": 1,
                "type_code": "single",
                "score": 5,
                "knowledge_points": [{"code": "1.1", "description": "集合"}],
                "knowledge_codes": ["1.1"],
                "analysis_md": "分析",
                "solution_md": "详解",
                "extra": {},
            }
        ],
    }

    def fake_parse(src):
        calls["parse"] += 1
        data = {
            "questions": [{"index": 1, "stemHtml": "<p>题</p>"}],
            "notices": [],
            "warnings": [],
            "unresolvedImages": [],
        }
        src.with_suffix(src.suffix + ".parse.json").write_text(
            json.dumps(data), encoding="utf-8"
        )
        return data

    monkeypatch.setattr(server, "WORK", tmp_path)
    monkeypatch.setattr(server, "get_paper_questions", lambda pid: raw)
    monkeypatch.setattr(server, "parse_markdown_like_gaokao", fake_parse)
    monkeypatch.setattr("word_math_md.solution_steps.saved_variant_ids", lambda ids: set())
    monkeypatch.setattr("word_math_md.solution_steps.question_has_steps", lambda question: True)

    first = server.build_paper_preview(paper_id)
    raw["questions"][0]["knowledge_codes"] = ["1.2"]
    raw["questions"][0]["knowledge_points"] = [{"code": "1.2", "description": "函数"}]
    second = server.build_paper_preview(paper_id)

    assert calls["parse"] == 1
    assert first["questions"][0]["knowledge_codes"] == ["1.1"]
    assert second["questions"][0]["knowledge_codes"] == ["1.2"]
    assert second["questions"][0]["question_id"] == question_id
    assert second["questions"][0]["has_steps"] is True
