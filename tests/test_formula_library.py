from word_math_md.formula_data import FORMULA_ROWS
from word_math_md.formula_library import SEMESTER_ORDER, formula_catalog
from word_math_md.formulas_page import page_html
from word_math_md.gaokao_knowledge_data import GAOKAO_KNOWLEDGE_POINTS


def test_formula_rows_cover_every_semester_and_known_points() -> None:
    codes = {row[0] for row in GAOKAO_KNOWLEDGE_POINTS}
    used = {row[1] for row in FORMULA_ROWS}
    assert used <= codes
    catalog = formula_catalog()
    assert len(catalog) == len(FORMULA_ROWS)
    assert len({item["formula_code"] for item in catalog}) == len(catalog)
    semesters = {item["semester"] for item in catalog}
    assert set(SEMESTER_ORDER) <= semesters
    for item in catalog:
        assert item["formula_latex"]
        assert item["knowledge_code"]
        assert item["semester"]
        assert "$" not in item["formula_latex"]


def test_formula_catalog_has_major_category() -> None:
    catalog = formula_catalog()
    assert all(item["major_category"] for item in catalog)
    trig = [item for item in catalog if item["major_category"] == "三角函数"]
    assert trig
    assert all(item["semester"] == "高一上（必修第一册）" for item in trig)


def test_formula_page_has_semester_picker() -> None:
    html = page_html()
    assert "高中数学公式库" in html
    assert "选择学期" in html
    assert "选择知识范畴" in html
    assert "打印当前知识范畴" in html
    assert "<table>" in html
    assert "/api/formulas" in html
    assert "window.print()" in html
