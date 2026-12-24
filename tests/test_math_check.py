from pathlib import Path

from word_math_md.exam_bank import repair_split_superscripts
from word_math_md.gaokao_docx_convert import check_rendered_paper_math


NESTED_CASES = r"""
1. 解答题
【答案】见解析
【详解】设$g(u)=au^{2}-u+1$，则$\left \{ \begin{array}{l}  \begin{array}{l} g\left ( { 0 } \right )\ge 0 \\  \begin{array}{l} g\left ( { \frac { 15 } { 4 } } \right )\ge 0 \\ { \rm{ \Delta  } }>0 \end{array}  \end{array}  \end{array} \right.$，解之即可。
"""


def test_nested_cases_render_without_raw_latex(tmp_path: Path):
    src = tmp_path / "nested.md"
    src.write_text(NESTED_CASES, encoding="utf-8")
    result = check_rendered_paper_math(src)
    assert result["checked"] == 1
    assert result["failed_questions"] == []
    assert result["ok"] is True


GLUED_INTERVAL = r"""
1. 解答题
【答案】见解析
【详解】故$f\left ( { x } \right )$$\left ( { -\infty ,0 } \right )$单调递减，且$f\left ( { 2 } \right )=0$，

当$x\ge 0$时，$x+2\ge 2$，故$f\left ( { x+2 } \right )\ge f\left ( { 2 } \right )=0$，
"""


def test_glued_inline_dollars_do_not_leak_raw_tex(tmp_path: Path):
    src = tmp_path / "glued.md"
    src.write_text(GLUED_INTERVAL, encoding="utf-8")
    result = check_rendered_paper_math(src)
    assert result["checked"] == 1
    assert result["failed_questions"] == []
    assert result["ok"] is True


VECTOR_ARROW = r"""
1. 解答题
【答案】见解析
【详解】则$\overset\rightarrow { OA }\cdot\overset\rightarrow { OB }=3x-\sqrt{ 3 }y=0$
"""


def test_vector_rightarrow_is_not_split(tmp_path: Path):
    src = tmp_path / "vector.md"
    src.write_text(VECTOR_ARROW, encoding="utf-8")
    result = check_rendered_paper_math(src)
    assert result["checked"] == 1
    assert result["failed_questions"] == []
    assert result["ok"] is True


SPLIT_SUPERSCRIPT = r"""
1. 选择题
A. 1
B. 2
C. 3
D. $2022 ^ {a-} ^ {c} +a>2022 ^ {b-} ^ {c} +b$
【答案】D
【详解】$2022 ^ { a- }  ^ { c } +a>2022 ^ { b-c } +b$
"""


def test_repair_split_superscripts_merges_minus_exponent():
    assert repair_split_superscripts("2022 ^ {a-} ^ {c}") == "2022 ^{a-c}"
    assert repair_split_superscripts("2022 ^ { x- }  ^ { c }") == "2022 ^{x-c}"
    assert repair_split_superscripts("x ^ { 2 } ^ { 3 }") == "x ^ { 2 } ^ { 3 }"


def test_split_superscript_renders(tmp_path: Path):
    src = tmp_path / "sup.md"
    src.write_text(SPLIT_SUPERSCRIPT, encoding="utf-8")
    result = check_rendered_paper_math(src)
    assert result["checked"] == 1
    assert result["failed_questions"] == []
    assert result["ok"] is True


