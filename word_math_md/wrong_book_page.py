"""Wrong-question notebook page."""

PAGE_HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>错题本</title>
  <link rel="stylesheet" href="/vendor/katex/katex.min.css"/>
  <style>
    :root { --bg:#f4f7f6; --ink:#1c2830; --muted:#5d6d78; --line:#d5e0e4; --accent:#0f7b5a; --card:#fff; }
    * { box-sizing: border-box; }
    body { margin:0; color:var(--ink); background:var(--bg); font-family:"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif; }
    main { max-width:760px; margin:0 auto; padding:28px 18px 64px; }
    h1 { margin:0 0 6px; font-size:1.7rem; }
    .lead { color:var(--muted); margin:0 0 18px; line-height:1.6; }
    .card { background:var(--card); border:1px solid var(--line); border-radius:16px; padding:16px; margin:0 0 12px; }
    .kicker { color:var(--accent); font-weight:700; font-size:.82rem; margin:0 0 8px; }
    .rich { line-height:1.75; }
    .opt { display:block; width:100%; text-align:left; margin:8px 0 0; padding:10px 12px; border-radius:10px; border:1px solid var(--line); background:#f8fbfa; color:var(--ink); cursor:pointer; }
    .opt.on { border-color:var(--accent); background:#e7f5ef; }
    button.primary, button.secondary { border:0; border-radius:10px; padding:10px 14px; font-weight:700; cursor:pointer; }
    button.primary { background:var(--accent); color:#fff; }
    button.secondary { background:#e7eef0; color:var(--ink); }
    .row { display:flex; flex-wrap:wrap; gap:8px; margin-top:12px; }
    .filters { display:flex; flex-wrap:wrap; gap:8px; margin:0 0 12px; }
    .chip { border:1px solid var(--line); background:#fff; color:var(--ink); border-radius:999px; padding:8px 12px; font-weight:700; cursor:pointer; }
    .chip.on { border-color:var(--accent); background:#e7f5ef; color:var(--accent); }
    input[type=text] { width:100%; padding:10px 12px; border-radius:10px; border:1px solid var(--line); font-size:1rem; }
    a { color:var(--accent); }
    [hidden] { display:none !important; }
  </style>
</head>
<body>
  <main>
    <h1>错题本</h1>
    <p class="lead">先重做原题。做对后再做一道同方法变式。这是把错题拿回来：独立做对 1/2 后再对一次，就拿掉。</p>
    <p class="lead" id="status">正在读取错题…</p>
    <div class="filters" id="filters" hidden></div>
    <div class="row" id="reviewRow" hidden>
      <button type="button" class="primary" id="btnReviewPoint">复习这个知识点</button>
    </div>
    <section id="listCard"></section>
    <section class="card" id="quizCard" hidden>
      <p class="kicker" id="progress">重做错题</p>
      <div class="rich" id="stem"></div>
      <div id="options"></div>
      <input id="blank" type="text" placeholder="写下这一题的结果" hidden />
      <div class="row">
        <button type="button" class="secondary" id="btnHint">看提示</button>
        <button type="button" class="primary" id="btnCheck">提交</button>
        <button type="button" class="primary" id="btnVariant" hidden>做变式</button>
        <button type="button" class="primary" id="btnVariantCheck" hidden>提交变式</button>
      </div>
      <div class="rich" id="hint"></div>
      <div id="stepList"></div>
      <div class="rich" id="variantStem"></div>
      <div id="variantOptions"></div>
    </section>
    <p><a href="/today">今日学习</a> · <a href="/">返回首页</a></p>
  </main>
  <script src="/vendor/katex/katex.min.js"></script>
  <script src="/static/stem-render.js"></script>
  <script>
    const params = new URLSearchParams(location.search);
    let book = null;
    let daily = null;
    let picked = "";
    let variantPicked = "";
    let selectedCode = params.get("code") || "";
    function studentId() {
      let id = localStorage.getItem("learn-student-id") || localStorage.getItem("formula-student-id") || "";
      if (!id) id = "s-" + Math.random().toString(36).slice(2) + Date.now().toString(36);
      localStorage.setItem("learn-student-id", id);
      localStorage.setItem("formula-student-id", id);
      return id;
    }
    function renderMath(root, source) {
      if (!root) return;
      const text = source == null ? (root.textContent || "") : String(source || "");
      if (window.StemRender && typeof window.StemRender.renderStemHtml === "function") {
        root.innerHTML = window.StemRender.renderStemHtml(text);
        return;
      }
      if (!window.katex) {
        root.textContent = text;
        return;
      }
      root.innerHTML = text.replace(/\$\$([\s\S]+?)\$\$/g, function (_, tex) {
        return katex.renderToString(tex, { throwOnError: false, displayMode: true, output: "html" });
      }).replace(/\$([^$]+)\$/g, function (_, tex) {
        return katex.renderToString(tex, { throwOnError: false, displayMode: false, output: "html" });
      }).replace(/\\_/g, "_");
    }
    async function readJson(res) {
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || data.message || "请求失败");
      return data;
    }
    function pointKey(item) {
      return String((item && item.knowledge_code) || "");
    }
    function visiblePending() {
      const pending = (book && book.pending) || [];
      if (!selectedCode) return pending;
      return pending.filter(function (item) { return pointKey(item) === selectedCode; });
    }
    function drawFilters(pending) {
      const holder = document.getElementById("filters");
      const reviewRow = document.getElementById("reviewRow");
      const points = (book && book.knowledge_points) || [];
      holder.textContent = "";
      if (!points.length) {
        holder.hidden = true;
        reviewRow.hidden = true;
        return;
      }
      holder.hidden = false;
      const known = points.some(function (point) { return point.code === selectedCode; });
      if (selectedCode && !known) selectedCode = "";
      function addChip(code, label, count, on) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "chip" + (on ? " on" : "");
        btn.textContent = label + "（" + count + "）";
        btn.addEventListener("click", function () {
          selectedCode = code;
          const url = new URL(location.href);
          if (code) url.searchParams.set("code", code);
          else url.searchParams.delete("code");
          history.replaceState(null, "", url);
          drawList();
        });
        holder.appendChild(btn);
      }
      addChip("", "全部知识点", pending.length, !selectedCode);
      points.forEach(function (point) {
        const code = point.code || "";
        const label = point.label || code || "未标注知识点";
        addChip(code, label, point.count || 0, selectedCode === code);
      });
      reviewRow.hidden = !selectedCode || !visiblePending().length;
    }
    function drawList() {
      const holder = document.getElementById("listCard");
      holder.textContent = "";
      const pending = (book && book.pending) || [];
      drawFilters(pending);
      const shown = visiblePending();
      const point = ((book && book.knowledge_points) || []).find(function (row) { return row.code === selectedCode; });
      if (!pending.length) {
        document.getElementById("status").textContent = "现在没有待巩固的错题。";
      } else if (selectedCode) {
        document.getElementById("status").textContent = (point && point.label ? point.label : selectedCode) + " 待巩固 " + shown.length + " 道。";
      } else {
        document.getElementById("status").textContent = "待巩固 " + pending.length + " 道。";
      }
      if (pending.length && !shown.length) {
        const empty = document.createElement("p");
        empty.className = "lead";
        empty.textContent = "这个知识点现在没有待巩固的错题。";
        holder.appendChild(empty);
      }
      shown.forEach(function (item) {
        const card = document.createElement("section");
        card.className = "card";
        card.innerHTML = '<p class="kicker">' + (item.knowledge_label || item.knowledge_code || "未标注知识点") + '</p>'
          + '<p>来源 ' + (item.source || "") + ' · 当时作答 ' + (item.student_answer || "（空）") + ' · 卡在第 ' + (item.stuck_step || 1) + ' 步</p>'
          + '<p class="lead">这道题已经独立做对 ' + (item.independent_streak || 0) + '/2，再对一次就拿掉。</p>';
        const btn = document.createElement("button");
        btn.className = "primary";
        btn.textContent = "重做这道题";
        btn.addEventListener("click", function () { startReview(item); });
        card.appendChild(btn);
        holder.appendChild(card);
      });
    }
    async function loadBook() {
      const res = await fetch("/api/wrong-book?student_id=" + encodeURIComponent(studentId()), { cache: "no-store" });
      book = await readJson(res);
      drawList();
      const wanted = params.get("item");
      if (wanted) {
        const item = (book.pending || []).find(function (row) { return row.id === wanted; });
        if (item) startReview(item);
      }
    }
    async function startReview(item) {
      const res = await fetch("/api/wrong-book/review", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ student_id: studentId(), item_id: item.id, question_id: item.question_id })
      });
      daily = await readJson(res);
      showQuiz();
    }
    function showQuiz() {
      document.getElementById("quizCard").hidden = false;
      const q = daily.question || {};
      document.getElementById("progress").textContent = "重做错题";
      const stemEl = document.getElementById("stem");
      if (q.stem_html) stemEl.innerHTML = q.stem_html;
      else renderMath(stemEl, q.stem_md || "");
      const holder = document.getElementById("options");
      holder.textContent = "";
      picked = "";
      (q.options || []).forEach(function (opt) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "opt";
        btn.textContent = (opt.label || "") + ". " + (opt.content_md || "");
        btn.addEventListener("click", function () {
          picked = opt.label || "";
          holder.querySelectorAll(".opt").forEach(function (item) { item.classList.remove("on"); });
          btn.classList.add("on");
        });
        holder.appendChild(btn);
      });
      document.getElementById("blank").hidden = (q.options || []).length > 0;
      const coach = daily.coach || {};
      document.getElementById("btnVariant").hidden = coach.phase !== "variant";
      document.getElementById("btnCheck").hidden = coach.phase && coach.phase !== "answering";
      const steps = document.getElementById("stepList");
      steps.textContent = "";
      (coach.steps || []).forEach(function (step, index) {
        const p = document.createElement("p");
        p.textContent = (index + 1) + ". " + (step.reveal || step.action || "");
        steps.appendChild(p);
      });
      if (daily.variant && daily.variant.stem_md) {
        renderMath(document.getElementById("variantStem"), daily.variant.stem_md);
        document.getElementById("btnVariantCheck").hidden = false;
      }
      document.getElementById("status").textContent = (coach.message || daily.message || "");
    }
    document.getElementById("btnReviewPoint").addEventListener("click", function () {
      const next = visiblePending()[0];
      if (next) startReview(next);
    });
    document.getElementById("btnCheck").addEventListener("click", async function () {
      const answer = picked || document.getElementById("blank").value;
      const res = await fetch("/api/daily/check", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: daily.session_id, question_id: daily.question.id, answer: answer })
      });
      daily = await readJson(res);
      if ((daily.coach || {}).phase === "variant") {
        const ready = await fetch("/api/daily/variant", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ session_id: daily.session_id, question_id: daily.question.id })
        });
        daily = Object.assign(daily, await readJson(ready));
      }
      showQuiz();
    });
    document.getElementById("btnHint").addEventListener("click", async function () {
      const res = await fetch("/api/daily/hint?session_id=" + encodeURIComponent(daily.session_id) + "&question_id=" + encodeURIComponent(daily.question.id));
      const data = await readJson(res);
      document.getElementById("hint").textContent = data.hint || "";
    });
    document.getElementById("btnVariant").addEventListener("click", async function () {
      const res = await fetch("/api/daily/variant", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: daily.session_id, question_id: daily.question.id })
      });
      daily = Object.assign(daily, await readJson(res));
      showQuiz();
    });
    document.getElementById("btnVariantCheck").addEventListener("click", async function () {
      const res = await fetch("/api/daily/variant-check", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: daily.session_id, question_id: daily.question.id, answer: variantPicked || document.getElementById("blank").value })
      });
      daily = await readJson(res);
      document.getElementById("quizCard").hidden = true;
      if (params.get("today") === "1") {
        await fetch("/api/today/done", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ student_id: studentId(), task_id: params.get("task") || "review" })
        });
      }
      await loadBook();
      const still = (book.pending || []).find(function (row) { return row.id === ((daily && daily.review_item_id) || params.get("item")); });
      if (!still) {
        document.getElementById("status").textContent = "这道错题拿回来了。";
      } else {
        document.getElementById("status").textContent = "这道题已经独立做对 " + (still.independent_streak || 0) + "/2，再对一次就拿掉。";
      }
    });
    loadBook().catch(function (err) { document.getElementById("status").textContent = err.message; });
  </script>
</body>
</html>
"""


def page_html() -> str:
    return PAGE_HTML
