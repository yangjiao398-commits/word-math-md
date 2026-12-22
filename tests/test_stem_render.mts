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

console.log("ok");
