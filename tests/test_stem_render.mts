/**
 * Practice/daily stem rendering should match paper KaTeX output.
 * Run: npx tsx tests/test_stem_render.mts
 */
import { renderStemHtml } from "../gaokao_docx/stem-render-browser.ts";

function assert(cond: unknown, msg: string): asserts cond {
  if (!cond) {
    console.error("FAIL:", msg);
    process.exit(1);
  }
}

const reported =
  "给定函数$f\\left ( { x } \\right )=x+2$，$g\\left ( { x } \\right )=4-x ^ { 2 }$，对于$\\forall x\\in R$，用$M\\left ( { x } \\right )$表示$f\\left ( { x } \\right )$，$g\\left ( { x } \\right )$中的较大者，记为$M\\left ( { x } \\right )={ \\rm{ m } }{ \\rm{ a } }{ \\rm{ x } }\\left \\{ \\begin{array}{l} f\\left ( { x } \\right ),g\\left ( { x } \\right ) \\end{array} \\right \\}$，则$M\\left ( { 2 } \\right )=$\\_\\_\\_\\_\\_，若$x\\in \\left[ 0,3 \\right]$，$M\\left ( { x } \\right )$的值域为\\_\\_\\_\\_\\_. ";

const html = renderStemHtml(reported);
assert(html.includes("katex"), "reported stem should render KaTeX");
assert(!html.includes("katex-error"), `reported stem KaTeX error: ${html.slice(0, 200)}`);
assert(!html.includes("katex-mathml"), "student stems should not emit MathML copies");
assert(!html.includes("\\_"), `escaped blanks leaked: ${html}`);
assert(html.includes("______") || html.includes("_____"), `blanks missing: ${html}`);
assert(!/\$f\\left/.test(html), "raw TeX leaked");

const italic = renderStemHtml("则*b*的值为（ ）");
assert(italic.includes("<em>b</em>"), `markdown italic not rendered: ${italic}`);
assert(!italic.includes("*b*"), "raw asterisks leaked");

const interval = renderStemHtml(
  "已知$f(x)=x ^ { 2 }$在区间\\[0，1\\]上的最大值为*g*(*a*)",
);
assert(interval.includes("katex"), `interval delimiters not rendered: ${interval}`);
assert(!interval.includes("\\[0"), `raw \\[ leaked: ${interval}`);

const brokenSet = renderStemHtml(
  "已知集合$M＝\\left  \\begin{array}{l} \\left ( { x,y } \\right ){ \\rm{ \\| } }x+y\\le 1,x\\in  \\end{array} \\right.\\|x ^ { 2 } +y ^ { 2 } \\le 2$}",
);
assert(!brokenSet.includes("katex-error"), `set builder still broken: ${brokenSet.slice(0, 240)}`);

const trailing = renderStemHtml(
  "设命题$p:\\forall x\\in (-1,+\\infty ),\\ $不等式成立",
);
assert(!trailing.includes("katex-error"), `trailing slash space still fails: ${trailing.slice(0, 240)}`);

const pua = renderStemHtml("已知$f(x)=\\frac { \\|x\\|+x } { 2 }+1\\ \\ \\ (-1 < x < 1)$");
assert(!pua.includes("katex-error"), `private-use char still fails: ${pua.slice(0, 240)}`);
assert(!pua.includes(""), "private-use char leaked");

const breaks = renderStemHtml("第一步。\\n\\n所以选 B。$\\neq 0$");
assert(breaks.includes("<br/>"), `escaped line breaks not rendered: ${breaks}`);
assert(breaks.includes("katex"), "formula after line break should still render");

const nestedCases = renderStemHtml(
  "则$\\left \\{ \\begin{array}{l}  \\begin{array}{l} g\\left ( { 0 } \\right )\\ge 0 \\\\  \\begin{array}{l} g\\left ( { \\frac { 15 } { 4 } } \\right )\\ge 0 \\\\ { \\rm{ \\Delta  } }&gt;0 \\end{array}  \\end{array}  \\end{array} \\right.$",
);
assert(!nestedCases.includes("katex-error"), `nested cases still broken: ${nestedCases.slice(0, 240)}`);
assert(!nestedCases.includes("\\begin{cases}"), `raw cases leaked in stem: ${nestedCases.slice(0, 240)}`);

const gluedInterval = renderStemHtml(
  "故$f\\left ( { x } \\right )$$\\left ( { -\\infty ,0 } \\right )$单调递减，且$f\\left ( { 2 } \\right )=0$，\n\n当$x\\ge 0$时，$x+2\\ge 2$，故$f\\left ( { x+2 } \\right )\\ge f\\left ( { 2 } \\right )=0$，",
);
const gluedText = gluedInterval.replace(/<[^>]+>/g, "");
assert(!gluedInterval.includes("katex-error"), `glued interval still broken: ${gluedInterval.slice(0, 240)}`);
assert(!gluedText.includes("$"), `glued interval left raw dollars: ${gluedText}`);
assert(!gluedText.includes("\\left"), `glued interval left raw left: ${gluedText}`);

const vectorArrow = renderStemHtml(
  "则$\\overset\\rightarrow { OA }\\cdot\\overset\\rightarrow { OB }=3x-\\sqrt{ 3 }y=0$",
);
const vectorText = vectorArrow.replace(/<[^>]+>/g, "");
assert(!vectorArrow.includes("katex-error"), `vector arrow still broken: ${vectorArrow.slice(0, 240)}`);
assert(!vectorText.includes("overset"), `raw overset leaked in stem: ${vectorText}`);
assert(!vectorText.includes("arrow"), `raw arrow leaked in stem: ${vectorText}`);

const splitSup = renderStemHtml("D. $2022 ^ {a-} ^ {c} +a&gt;2022 ^ {b-} ^ {c} +b$");
const splitSupText = splitSup.replace(/<[^>]+>/g, "");
assert(!splitSup.includes("katex-error"), `split superscript still broken: ${splitSup.slice(0, 240)}`);
assert(!splitSupText.includes("^"), `raw caret leaked in stem: ${splitSupText}`);

console.log("ok");
