"""Match a question analysis and solution to catalog knowledge-point codes."""

from __future__ import annotations

import html
import re
from typing import Any

# Each rule is (pattern, weight). Patterns run on compacted, unescaped text.
_RULES: dict[str, tuple[tuple[str, int], ...]] = {
    "1.1": (
        (r"集合", 3),
        (r"元素", 2),
        (r"列举法|描述法", 4),
        (r"全集", 3),
        (r"属于|不属于", 2),
    ),
    "1.2": (
        (r"子集|真子集", 5),
        (r"空集|∅|\\varnothing", 4),
        (r"集合相等|包含关系", 4),
        (r"\\subseteq|\\subset|\\subsetneq", 3),
    ),
    "1.3": (
        (r"交集|并集|补集", 5),
        (r"韦恩图|德摩根|容斥", 4),
        (r"\\cap|\\cup|\\complement|∁", 4),
        (r"A-B|A\\setminus", 3),
    ),
    "1.4": (
        (r"充分不必要|必要不充分|充要条件", 6),
        (r"充分条件|必要条件", 5),
        (r"充分|必要", 3),
        (r"逆否命题", 4),
    ),
    "1.5": (
        (r"全称量词|存在量词", 6),
        (r"任意的|存在一个", 2),
        (r"\\forall|\\exists", 4),
        (r"命题的否定", 4),
    ),
    "2.1": (
        (r"不等式性质|不等式的性质", 5),
        (r"作差法|比较大小", 3),
    ),
    "2.2": (
        (r"基本不等式|均值不等式", 6),
        (r"一正二定三相等", 5),
        (r"当且仅当", 2),
        (r"\\frac\{1\}\{[xy]\}", 2),
    ),
    "2.3": (
        (r"二次函数|一元二次", 5),
        (r"判别式|韦达定理|求根公式", 5),
        (r"对称轴", 3),
        (r"开口向上|开口向下", 3),
        (r"\\Delta", 3),
    ),
    "3.1": (
        (r"定义域", 4),
        (r"值域", 4),
        (r"对应关系|函数的概念", 4),
        (r"分段函数", 4),
        (r"函数图象|函数图像", 3),
    ),
    "3.2": (
        (r"单调递增|单调递减|单调性|增函数|减函数", 5),
        (r"奇函数|偶函数|奇偶性", 5),
        (r"最大值|最小值|最值", 3),
        (r"f\(x\)=f\(-x\)|f\(-x\)=f\(x\)|f\(-x\)=-f\(x\)", 4),
    ),
    "3.3": (
        (r"幂函数", 6),
    ),
    "3.4": (
        (r"函数的应用|实际问题.*函数|函数模型", 4),
    ),
    "4.1": (
        (r"分数指数|负指数|根式", 4),
        (r"同底幂|幂的乘方", 4),
    ),
    "4.2": (
        (r"指数函数", 6),
        (r"指数爆炸|指数增长", 3),
    ),
    "4.3": (
        (r"对数", 4),
        (r"换底", 5),
        (r"log_|\\log|\\ln|\\lg", 4),
    ),
    "4.4": (
        (r"对数函数", 6),
    ),
    "4.5": (
        (r"零点存在|函数的零点|零点", 4),
    ),
    "4.6": (
        (r"指数.*应用|对数.*应用", 3),
    ),
    "5.1": (
        (r"弧度制|任意角", 5),
        (r"弧长|扇形", 4),
    ),
    "5.2": (
        (r"三角函数的定义|终边", 4),
        (r"同角三角函数|sin\^2.*cos\^2|\\sin\^2.*\\cos\^2", 4),
        (r"象限角", 3),
    ),
    "5.3": (
        (r"诱导公式", 6),
        (r"sin\(\d+|cos\(\d+|sin\(180|cos\(180|sin\(90|cos\(90", 4),
        (r"\\sin\(\\pi|\\cos\(\\pi|\\sin\(\\frac\{\\pi\}\{2\}", 4),
    ),
    "5.4": (
        (r"正弦函数|余弦函数|正切函数", 4),
        (r"周期", 3),
        (r"五点法|三角函数的图象|三角函数图像", 4),
    ),
    "5.5": (
        (r"三角恒等|和角公式|差角公式|二倍角|半角", 6),
        (r"辅助角|降幂公式|积化和差|和差化积", 5),
        (r"sin.{0,12}cos|cos.{0,12}sin|\\sin.{0,12}\\cos|\\cos.{0,12}\\sin", 4),
    ),
    "5.6": (
        (r"A\\sin|Asin\(|y=A", 4),
        (r"正弦型函数|初相", 5),
    ),
    "5.7": (
        (r"三角函数的应用", 4),
    ),
    "6.1": (
        (r"平面向量|向量的概念|单位向量|零向量", 4),
    ),
    "6.2": (
        (r"向量加法|向量减法|数量积", 5),
        (r"\\overrightarrow|\\vec", 3),
    ),
    "6.3": (
        (r"向量坐标|基本定理", 4),
        (r"坐标表示", 3),
    ),
    "6.4": (
        (r"正弦定理|余弦定理", 6),
        (r"解三角形", 5),
    ),
    "7.1": (
        (r"复数", 4),
        (r"共轭复数|虚部|实部", 4),
        (r"i\^2=-1", 3),
    ),
    "7.2": (
        (r"复数.*加减|复数.*乘|复数.*除|复数的四则", 5),
    ),
    "7.3": (
        (r"三角形式|棣莫弗", 5),
    ),
    "8.1": (
        (r"棱柱|棱锥|圆柱|圆锥|球", 3),
        (r"基本立体", 4),
    ),
    "8.2": (
        (r"直观图|斜二测", 5),
    ),
    "8.3": (
        (r"表面积|体积", 4),
    ),
    "8.4": (
        (r"异面直线|共面|点线面", 4),
        (r"空间点、直线、平面", 5),
    ),
    "8.5": (
        (r"线面平行|面面平行|直线与平面平行", 5),
    ),
    "8.6": (
        (r"线面垂直|面面垂直|直线与平面垂直", 5),
    ),
    "9.1": (
        (r"随机抽样|简单随机抽样|分层抽样|系统抽样", 6),
    ),
    "9.2": (
        (r"样本均值|样本方差|标准差|用样本估计", 5),
        (r"平均数", 3),
    ),
    "9.3": (
        (r"统计案例", 4),
    ),
    "10.1": (
        (r"古典概型|随机事件", 5),
        (r"互斥事件|对立事件", 4),
    ),
    "10.2": (
        (r"相互独立|独立事件", 5),
    ),
    "10.3": (
        (r"频率与概率|用频率估计", 5),
    ),
    "11.1": (
        (r"空间向量", 5),
    ),
    "11.2": (
        (r"空间向量基本定理", 6),
    ),
    "11.3": (
        (r"空间向量坐标|空间直角坐标系", 5),
    ),
    "11.4": (
        (r"二面角|线面角|异面直线夹角", 5),
        (r"点到平面距离", 4),
    ),
    "12.1": (
        (r"倾斜角|斜率", 4),
    ),
    "12.2": (
        (r"点斜式|斜截式|两点式|直线方程", 5),
    ),
    "12.3": (
        (r"点到直线距离|两点间距离", 5),
        (r"交点坐标", 3),
    ),
    "12.4": (
        (r"圆的方程|圆的标准方程|圆的一般方程", 6),
    ),
    "12.5": (
        (r"直线与圆|圆与圆", 5),
        (r"相切|相交弦", 3),
    ),
    "13.1": (
        (r"椭圆", 5),
        (r"离心率", 3),
    ),
    "13.2": (
        (r"双曲线", 6),
        (r"渐近线", 4),
    ),
    "13.3": (
        (r"抛物线的定义|抛物线方程|焦点.*准线|准线", 5),
    ),
    "13.4": (
        (r"圆锥曲线", 5),
    ),
    "14.1": (
        (r"数列", 3),
        (r"通项公式|前n项和|S_n", 3),
    ),
    "14.2": (
        (r"等差数列|等差中项|公差", 6),
    ),
    "14.3": (
        (r"等比数列|等比中项|公比", 6),
    ),
    "14.4": (
        (r"裂项相消|错位相减|数列求和", 5),
    ),
    "15.1": (
        (r"导数的定义|导数概念", 5),
    ),
    "15.2": (
        (r"求导|导数公式", 4),
        (r"f'\(|f\^\{\\prime\}", 3),
    ),
    "15.3": (
        (r"导数.*单调|利用导数", 5),
        (r"极值|极大值|极小值", 4),
    ),
    "15.4": (
        (r"恒成立", 4),
        (r"导数.*零点", 4),
    ),
    "16.1": (
        (r"分类加法|分步乘法|计数原理", 6),
    ),
    "16.2": (
        (r"排列", 5),
        (r"A_n\^|排列数", 4),
    ),
    "16.3": (
        (r"组合", 5),
        (r"C_n\^|组合数", 4),
    ),
    "16.4": (
        (r"二项式定理|二项展开", 6),
    ),
    "17.1": (
        (r"条件概率|全概率|贝叶斯", 6),
    ),
    "17.2": (
        (r"分布列", 5),
    ),
    "17.3": (
        (r"数学期望|期望|方差", 4),
    ),
    "17.4": (
        (r"二项分布", 6),
    ),
    "17.5": (
        (r"正态分布|标准正态", 6),
    ),
    "18.1": (
        (r"相关关系|相关系数", 5),
    ),
    "18.2": (
        (r"线性回归|回归方程|回归直线", 6),
    ),
    "18.3": (
        (r"独立性检验|卡方|\\chi", 6),
    ),
}

_REVIEW_CODES = {
    "19.1",
    "19.2",
    "20.1",
    "20.2",
    "21.1",
    "21.2",
    "22.1",
    "22.2",
    "23",
    "24",
    "25",
    "26",
}
_COMPILED = {
    code: tuple((re.compile(pattern), weight) for pattern, weight in rules)
    for code, rules in _RULES.items()
}
_MIN_SCORE = 4
_MAX_CODES = 3


def normalize_match_text(text: str) -> str:
    value = html.unescape(text or "")
    value = re.sub(r"<[^>]+>", " ", value)
    value = value.replace("\\left", "").replace("\\right", "")
    value = re.sub(r"\s+", "", value)
    return value


def explanation_text(question: dict[str, Any]) -> str:
    parts = [
        str(question.get("analysis_md") or "").strip(),
        str(question.get("solution_md") or "").strip(),
    ]
    return "\n".join(part for part in parts if part)


def _semester_majors(semester: str) -> set[str]:
    text = semester or ""
    if "高一上" in text:
        return {"1", "2", "3", "4", "5"}
    if "高一下" in text:
        return {"6", "7", "8", "9", "10"}
    if "高二上" in text:
        return {"11", "12", "13"}
    if "高二下" in text:
        return {"14", "15", "16", "17", "18"}
    if "高三" in text:
        return set()
    return set()


def _code_major(code: str) -> str:
    return (code or "").split(".", 1)[0]


def match_knowledge_codes(
    text: str,
    catalog: list[dict[str, Any]] | None = None,
    *,
    semester: str = "",
) -> list[str]:
    """Return catalog codes that the analysis and solution text support, strongest first."""
    blob = normalize_match_text(text)
    if not blob:
        return []
    allowed = None
    if catalog:
        allowed = {str(row.get("code") or "") for row in catalog if row.get("code")}
    scores: dict[str, int] = {}
    for code, rules in _COMPILED.items():
        if allowed is not None and code not in allowed:
            continue
        score = 0
        for pattern, weight in rules:
            if pattern.search(blob):
                score += weight
        if score >= _MIN_SCORE:
            scores[code] = score
    if not scores:
        return []

    majors = _semester_majors(semester)
    if majors:
        for code in list(scores):
            if _code_major(code) in majors:
                scores[code] += 2

    ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    specific = [(code, score) for code, score in ranked if code not in _REVIEW_CODES]
    pool = specific or ranked
    best = pool[0][1]
    picked = [code for code, score in pool if score >= best - 2]
    return picked[:_MAX_CODES]


def question_already_linked(question: dict[str, Any], linked_ids: set[str] | None = None) -> bool:
    question_id = str(question.get("id") or "")
    if linked_ids and question_id in linked_ids:
        return True
    if question.get("knowledge_points"):
        return True
    codes = question.get("knowledge_codes") or []
    return any(str(code).strip() for code in codes)
