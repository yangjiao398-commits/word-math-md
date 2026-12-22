/**
 * Browser stem renderer for practice / daily pages.
 * Reuses the paper Markdown → KaTeX pipeline so Word blanks and formulas
 * display the same way as 查看试卷.
 */
import { markdownFragmentToHtml } from "./markdown-paper-parser";

function stripPrivateUse(text: string): string {
  return text.replace(/[\uE000-\uF8FF]/g, "");
}

export function renderStemHtml(source: string): string {
  const cleaned = stripPrivateUse(String(source || "")).replace(
    /\\n(?![A-Za-z])/g,
    "\n",
  );
  if (!cleaned.trim()) return "";
  return markdownFragmentToHtml(cleaned);
}

const api = { renderStemHtml };
(globalThis as unknown as { StemRender: typeof api }).StemRender = api;
