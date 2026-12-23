from word_math_md.gaokao_knowledge_data import GAOKAO_KNOWLEDGE_POINTS
from word_math_md.knowledge_catalog import list_catalog, parse_catalog_text


def test_parse_catalog_one_per_line():
    items = parse_catalog_text("1.1 集合的含义\n1.2 集合间的基本关系\n")
    assert [(i.code, i.description) for i in items] == [
        ("1.1", "集合的含义"),
        ("1.2", "集合间的基本关系"),
    ]


def test_parse_catalog_skips_blank_and_comment():
    items = parse_catalog_text("# 必修一\n\n2.1 函数的概念\n")
    assert [i.code for i in items] == ["2.1"]


class _Rows:
    def __init__(self, data):
        self.data = data


class _Query:
    def __init__(self, rows):
        self.rows = rows

    def select(self, *args, **kwargs):
        return self

    def order(self, *args, **kwargs):
        return self

    def limit(self, *args, **kwargs):
        return self

    def execute(self):
        if isinstance(self.rows, Exception):
            raise self.rows
        return _Rows(self.rows)


class _CatalogClient:
    def __init__(self, tables):
        self.tables = tables

    def table(self, name):
        return _Query(self.tables.get(name, []))


def test_list_catalog_counts_links_in_one_pass(monkeypatch):
    client = _CatalogClient(
        {
            "question_knowledge_points": [
                {"knowledge_code": "1.1"},
                {"knowledge_code": "1.1"},
                {"knowledge_code": "2.1"},
            ],
            "knowledge_geogebra_animations": [{"knowledge_code": "1.1"}],
            "knowledge_point_courseware": [
                {"knowledge_code": "1.1"},
                {"knowledge_code": "1.1"},
                {"knowledge_code": "1.1"},
            ],
        }
    )
    monkeypatch.setattr(
        "word_math_md.knowledge_catalog.list_knowledge_points",
        lambda limit=2000: [{"code": "1.1", "description": "集合的含义"}],
    )
    monkeypatch.setattr("word_math_md.knowledge_catalog._client", lambda: client)
    rows = list_catalog()
    assert rows[0]["question_count"] == 2
    assert rows[0]["animation_count"] == 1
    assert rows[0]["courseware_count"] == 3


def test_list_catalog_keeps_rows_when_optional_tables_missing(monkeypatch):
    client = _CatalogClient(
        {
            "question_knowledge_points": [{"knowledge_code": "1.1"}],
            "knowledge_geogebra_animations": RuntimeError("missing"),
            "knowledge_point_courseware": RuntimeError("missing"),
        }
    )
    monkeypatch.setattr(
        "word_math_md.knowledge_catalog.list_knowledge_points",
        lambda limit=2000: [{"code": "1.1"}],
    )
    monkeypatch.setattr("word_math_md.knowledge_catalog._client", lambda: client)
    rows = list_catalog()
    assert rows[0]["question_count"] == 1
    assert rows[0]["animation_count"] == 0
    assert rows[0]["courseware_count"] == 0


def test_gaokao_catalog_unique_codes():
    codes = [row[0] for row in GAOKAO_KNOWLEDGE_POINTS]
    assert len(codes) == 89
    assert len(set(codes)) == 89
    assert codes[0] == "1.1"
    assert codes[-1] == "26"
