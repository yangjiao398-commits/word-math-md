"""Semester and category formula library page."""

PAGE_HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>高中数学公式库</title>
  <link rel="stylesheet" href="/vendor/katex/katex.min.css"/>
  <style>
    :root { --bg:#f4f7f6; --ink:#1c2830; --muted:#5d6d78; --line:#d5e0e4; --accent:#0f7b5a; --card:#fff; }
    * { box-sizing: border-box; }
    body { margin:0; color:var(--ink); background:var(--bg); font-family:"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif; }
    main { max-width:1080px; margin:0 auto; padding:28px 18px 64px; }
    h1 { margin:0 0 6px; font-size:1.7rem; }
    .lead { color:var(--muted); margin:0 0 18px; line-height:1.6; }
    .card { background:var(--card); border:1px solid var(--line); border-radius:16px; padding:16px; margin:0 0 12px; }
    .kicker { color:var(--accent); font-weight:700; font-size:.82rem; margin:0 0 8px; }
    .status { min-height:1.4em; color:var(--muted); }
    .chips { display:flex; flex-wrap:wrap; gap:8px; }
    button.chip, button.print { border:1px solid var(--line); background:#f8fbfa; color:var(--ink); border-radius:999px; padding:8px 12px; cursor:pointer; font-weight:700; }
    button.chip.on { border-color:var(--accent); background:#e7f5ef; color:var(--accent); }
    button.print { border:0; border-radius:10px; background:var(--accent); color:#fff; }
    button.print:disabled { opacity:.55; cursor:default; }
    .toolbar { display:flex; flex-wrap:wrap; gap:8px; align-items:center; justify-content:space-between; }
    table { width:100%; border-collapse:collapse; }
    th, td { border:1px solid var(--line); padding:10px 12px; text-align:left; vertical-align:middle; }
    th { background:#eef5f2; font-size:.9rem; }
    td.cat { white-space:nowrap; font-weight:700; color:var(--accent); }
    td.point { min-width:9em; }
    td.name { min-width:8em; font-weight:700; }
    .math { overflow-x:auto; }
    .print-title { display:none; }
    a { color:var(--accent); }
    @media print {
      body { background:#fff; }
      .no-print { display:none !important; }
      main { max-width:none; padding:0; }
      .card { border:0; padding:0; }
      .print-title { display:block; margin:0 0 12px; font-size:1.3rem; }
      table { page-break-inside:auto; }
      tr { page-break-inside:avoid; }
      th, td { border-color:#999; }
    }
  </style>
</head>
<body>
  <main>
    <h1 class="no-print">高中数学公式库</h1>
    <p class="lead no-print">公式按知识范畴分类，并用表格列出。可单独选择一个知识范畴，再调用打印机打印该范畴的公式。</p>
    <p class="status no-print" id="status">正在读取学期…</p>
    <section class="card no-print">
      <p class="kicker">选择学期</p>
      <div class="chips" id="semesters"></div>
    </section>
    <section class="card no-print">
      <p class="kicker">选择知识范畴</p>
      <div class="chips" id="categories"></div>
    </section>
    <section class="card" id="listCard">
      <div class="toolbar no-print">
        <p class="kicker" id="listTitle">公式表</p>
        <button type="button" class="print" id="btnPrint" disabled>打印当前知识范畴</button>
      </div>
      <h2 class="print-title" id="printTitle">高中数学公式库</h2>
      <table>
        <thead>
          <tr>
            <th>知识范畴</th>
            <th>知识点</th>
            <th>公式名称</th>
            <th>公式</th>
          </tr>
        </thead>
        <tbody id="list"></tbody>
      </table>
    </section>
    <p class="no-print"><a href="/daily">每日一题</a> · <a href="/practice">知识点专项训练</a> · <a href="/">返回首页</a></p>
  </main>
  <script src="/vendor/katex/katex.min.js"></script>
  <script>
    const statusEl = document.getElementById("status");
    const semesterBox = document.getElementById("semesters");
    const categoryBox = document.getElementById("categories");
    const listEl = document.getElementById("list");
    const listTitle = document.getElementById("listTitle");
    const printTitle = document.getElementById("printTitle");
    const printBtn = document.getElementById("btnPrint");
    let currentSemester = "";
    let currentCategory = "";

    function renderMath(el, latex) {
      el.textContent = "";
      const node = document.createElement("div");
      node.className = "math";
      if (window.katex) window.katex.render(latex || "", node, { throwOnError: false, displayMode: true });
      else node.textContent = latex || "";
      el.appendChild(node);
    }

    async function readJson(res) {
      const text = await res.text();
      try { return JSON.parse(text); } catch (err) { throw new Error(text.slice(0, 120) || "接口没有返回 JSON"); }
    }

    function markOn(holder, attr, value) {
      holder.querySelectorAll("button.chip").forEach(function (btn) {
        btn.classList.toggle("on", btn.getAttribute(attr) === value);
      });
    }

    function showFormulas(rows) {
      const categoryLabel = currentCategory || "全部知识范畴";
      listTitle.textContent = currentSemester + " · " + categoryLabel + " · 共 " + rows.length + " 条公式";
      printTitle.textContent = "高中数学公式库 · " + currentSemester + " · " + categoryLabel;
      printBtn.disabled = !rows.length;
      printBtn.textContent = currentCategory ? ("打印「" + currentCategory + "」") : "打印当前学期全部范畴";
      listEl.textContent = "";
      rows.forEach(function (item) {
        const tr = document.createElement("tr");
        const cat = document.createElement("td");
        cat.className = "cat";
        cat.textContent = item.major_category || "未分类";
        const point = document.createElement("td");
        point.className = "point";
        point.textContent = (item.knowledge_code || "") + " " + (item.minor_category || item.knowledge_description || "");
        const name = document.createElement("td");
        name.className = "name";
        name.textContent = item.title || "公式";
        const math = document.createElement("td");
        renderMath(math, item.formula_latex || "");
        tr.appendChild(cat);
        tr.appendChild(point);
        tr.appendChild(name);
        tr.appendChild(math);
        listEl.appendChild(tr);
      });
      statusEl.textContent = rows.length ? ("已按表格显示 " + categoryLabel + " 的公式。") : (categoryLabel + " 还没有公式。");
    }

    async function loadFormulas() {
      statusEl.textContent = "正在读取公式…";
      let url = "/api/formulas?semester=" + encodeURIComponent(currentSemester);
      if (currentCategory) url += "&category=" + encodeURIComponent(currentCategory);
      const res = await fetch(url, { cache: "no-store" });
      const data = await readJson(res);
      if (!res.ok || data.ok === false) throw new Error(data.message || data.detail || "公式读取失败");
      showFormulas(data.formulas || []);
    }

    async function loadCategories() {
      const res = await fetch("/api/formulas/categories?semester=" + encodeURIComponent(currentSemester), { cache: "no-store" });
      const data = await readJson(res);
      if (!res.ok || data.ok === false) throw new Error(data.message || data.detail || "知识范畴读取失败");
      const rows = data.categories || [];
      categoryBox.textContent = "";
      const all = document.createElement("button");
      all.type = "button";
      all.className = "chip";
      all.setAttribute("data-category", "");
      all.textContent = "全部范畴";
      all.addEventListener("click", function () {
        currentCategory = "";
        markOn(categoryBox, "data-category", "");
        loadFormulas().catch(function (err) { statusEl.textContent = err.message; });
      });
      categoryBox.appendChild(all);
      rows.forEach(function (item) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "chip";
        btn.setAttribute("data-category", item.category || "");
        btn.textContent = (item.category || "") + "（" + (item.count || 0) + "）";
        btn.addEventListener("click", function () {
          currentCategory = item.category || "";
          markOn(categoryBox, "data-category", currentCategory);
          loadFormulas().catch(function (err) { statusEl.textContent = err.message; });
        });
        categoryBox.appendChild(btn);
      });
      currentCategory = "";
      markOn(categoryBox, "data-category", "");
      await loadFormulas();
    }

    async function loadSemester(semester) {
      currentSemester = semester;
      markOn(semesterBox, "data-semester", semester);
      await loadCategories();
    }

    async function loadSemesters() {
      const res = await fetch("/api/formulas/semesters", { cache: "no-store" });
      const data = await readJson(res);
      if (!res.ok || data.ok === false) throw new Error(data.message || data.detail || "学期读取失败");
      const rows = data.semesters || [];
      semesterBox.textContent = "";
      rows.forEach(function (item) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "chip";
        btn.setAttribute("data-semester", item.semester || "");
        btn.textContent = (item.semester || "") + "（" + (item.count || 0) + "）";
        btn.addEventListener("click", function () {
          loadSemester(item.semester || "").catch(function (err) { statusEl.textContent = err.message; });
        });
        semesterBox.appendChild(btn);
      });
      if (!rows.length) {
        statusEl.textContent = "公式库还是空的。";
        return;
      }
      await loadSemester(rows[0].semester || "");
    }

    printBtn.addEventListener("click", function () {
      window.print();
    });

    loadSemesters().catch(function (err) { statusEl.textContent = err.message; });
  </script>
</body>
</html>
"""


def page_html() -> str:
    return PAGE_HTML
