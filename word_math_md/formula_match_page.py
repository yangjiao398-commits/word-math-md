"""Match formulas to their knowledge points."""

PAGE_HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>知识点对应公式</title>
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
    .status { min-height:1.4em; color:var(--muted); }
    .point, .opt { display:block; width:100%; text-align:left; margin:8px 0 0; padding:10px 12px; border-radius:10px; border:1px solid var(--line); background:#f8fbfa; color:var(--ink); cursor:pointer; }
    .point.on, .opt.on { border-color:var(--accent); background:#e7f5ef; }
    .opt.good { border-color:#0f7b5a; background:#e7f5ef; }
    button.primary, button.secondary, button.type { border:0; border-radius:10px; padding:10px 14px; font-weight:700; cursor:pointer; }
    button.primary { background:var(--accent); color:#fff; }
    button.secondary, button.type { background:#e7eef0; color:var(--ink); }
    button.type.on { background:#e7f5ef; color:var(--accent); }
    button:disabled { opacity:.55; cursor:default; }
    .row { display:flex; flex-wrap:wrap; gap:8px; margin-top:12px; }
    input[type=text], select { width:100%; padding:10px 12px; border-radius:10px; border:1px solid var(--line); font-size:1rem; margin:0 0 8px; }
    .math { overflow-x:auto; }
    a { color:var(--accent); }
    [hidden] { display:none !important; }
  </style>
</head>
<body>
  <main>
    <h1>知识点对应公式</h1>
    <p class="lead">先选一个知识点和题型。选择题给出公式的文字信息，你从多个公式里选出正确写法；默写公式则先在纸上默写，显示答案后自行勾选是否正确。</p>
    <p class="status" id="status">正在读取知识点…</p>
    <section class="card" id="weakCard">
      <p class="kicker">公式记忆薄弱的知识点</p>
      <div id="weakPoints"><p class="lead" style="margin:0;">完成默写并勾选后，这里会列出记忆薄弱的知识点。</p></div>
    </section>
    <section class="card" id="pickCard">
      <p class="kicker">选择题型</p>
      <div class="row" id="types">
        <button type="button" class="type on" data-type="choice">选择题</button>
        <button type="button" class="type" data-type="dictation">默写公式</button>
      </div>
      <p class="kicker" style="margin-top:16px;">选择知识点</p>
      <input id="filter" type="text" placeholder="搜索编号、名称或知识范畴" />
      <select id="semester"><option value="">全部学期</option></select>
      <div id="points"></div>
      <div class="row"><button type="button" class="primary" id="btnStart" disabled>开始本轮</button></div>
    </section>
    <section class="card" id="quizCard" hidden>
      <p class="kicker" id="progress">对应公式</p>
      <h2 id="title" style="margin:0 0 8px;font-size:1.15rem;"></h2>
      <p id="ask"></p>
      <div id="options"></div>
      <div class="row">
        <button type="button" class="secondary" id="btnHint">看提示</button>
        <button type="button" class="primary" id="btnSubmit">提交</button>
        <button type="button" class="primary" id="btnShowAnswer" hidden>显示答案</button>
        <button type="button" class="primary" id="btnRight" hidden>默写正确</button>
        <button type="button" class="secondary" id="btnWrong" hidden>默写不正确</button>
        <button type="button" class="primary" id="btnNext" hidden>下一条</button>
        <button type="button" class="primary" id="btnFollow" hidden>接着做 1 道小题</button>
        <button type="button" class="secondary" id="btnFinish">结束本轮</button>
      </div>
      <div id="reveal"></div>
    </section>
    <section class="card" id="doneCard" hidden>
      <p class="kicker">本轮结束</p>
      <p id="doneText">这个知识点下的公式都对应上了。</p>
      <div class="row">
        <button type="button" class="primary" id="btnFollowDone" hidden>接着做 1 道小题</button>
        <button type="button" class="secondary" id="btnBack">换知识点</button>
      </div>
    </section>
    <p><a href="/formula-daily">每日背公式</a> · <a href="/formulas">公式库</a> · <a href="/">返回首页</a></p>
  </main>
  <script src="/vendor/katex/katex.min.js"></script>
  <script>
    const statusEl = document.getElementById("status");
    const storeKey = "formula-match-session";
    let points = [];
    let selected = "";
    let drill = null;
    let picked = "";
    let chosenType = "choice";
    const studentKey = "formula-student-id";

    function followHref(follow) {
      const qid = (follow && follow.question_id) || "";
      const code = (follow && follow.knowledge_code) || "";
      if (qid) return "/daily?count=1&qid=" + encodeURIComponent(qid);
      if (code) return "/daily?count=1&code=" + encodeURIComponent(code);
      return "/daily?count=1";
    }

    function bindFollow(btn, follow) {
      if (!btn) return;
      const ready = Boolean(follow && (follow.question_id || follow.knowledge_code || follow.text));
      btn.hidden = !ready;
      btn.onclick = ready ? function () { location.href = followHref(follow); } : null;
    }

    function studentId() {
      let id = localStorage.getItem(studentKey) || "";
      if (!id) {
        id = "s-" + Math.random().toString(36).slice(2) + Date.now().toString(36);
        localStorage.setItem(studentKey, id);
      }
      return id;
    }

    async function loadWeakPoints() {
      const res = await fetch("/api/formula-memory?student_id=" + encodeURIComponent(studentId()), { cache: "no-store" });
      const data = await readJson(res);
      const holder = document.getElementById("weakPoints");
      holder.textContent = "";
      const rows = (data && data.weak_points) || [];
      if (!rows.length) {
        const empty = document.createElement("p");
        empty.className = "lead";
        empty.style.margin = "0";
        empty.textContent = "完成默写并勾选后，这里会列出记忆薄弱的知识点。";
        holder.appendChild(empty);
        return;
      }
      rows.forEach(function (item) {
        const line = document.createElement("p");
        line.style.margin = "8px 0 0";
        line.textContent = (item.label || item.code) + " · 默写 " + (item.total || 0) + " 次，不正确 " + (item.incorrect || 0) + " 次";
        holder.appendChild(line);
      });
    }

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
      try { return JSON.parse(text); } catch (err) { throw new Error(text.slice(0, 160) || "接口没有返回 JSON"); }
    }

    function drawPoints() {
      const q = document.getElementById("filter").value.trim();
      const semester = document.getElementById("semester").value;
      const holder = document.getElementById("points");
      holder.textContent = "";
      points.filter(function (item) {
        if (semester && item.semester !== semester) return false;
        const blob = [item.code, item.minor_category, item.major_category, item.semester].join(" ");
        return !q || blob.indexOf(q) >= 0;
      }).forEach(function (item) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "point" + (selected === item.code ? " on" : "");
        btn.textContent = item.code + " " + (item.minor_category || item.major_category) + " · " + item.formula_count + " 条 · " + (item.semester || "");
        btn.addEventListener("click", function () {
          selected = item.code;
          document.getElementById("btnStart").disabled = false;
          drawPoints();
        });
        holder.appendChild(btn);
      });
    }

    function showDrill(data) {
      drill = data;
      picked = "";
      if (data.session_id) localStorage.setItem(storeKey, data.session_id);
      document.getElementById("pickCard").hidden = true;
      document.getElementById("weakCard").hidden = true;
      if (data.ended) {
        document.getElementById("quizCard").hidden = true;
        document.getElementById("doneCard").hidden = false;
        document.getElementById("weakCard").hidden = false;
        const total = (data.summary || {}).total || (data.progress || {}).total || 0;
        const label = (data.knowledge || {}).label || "";
        const follow = data.follow_up || {};
        document.getElementById("doneText").textContent = (label ? label + "：" : "") + (total ? ("这一轮 " + total + " 条公式都完成了。") : "这一轮完成了。")
          + (follow.text ? " " + follow.text : " 接着用这条公式做 1 道小题。");
        statusEl.textContent = "本轮完成。";
        loadWeakPoints().catch(function () {});
        bindFollow(document.getElementById("btnFollowDone"), follow);
        return;
      }
      document.getElementById("doneCard").hidden = true;
      document.getElementById("quizCard").hidden = false;
      const prompt = data.prompt || {};
      const progress = data.progress || {};
      document.getElementById("progress").textContent = "第 " + (progress.current_no || 1) + " / " + (progress.total || 1) + " 条";
      document.getElementById("title").textContent = ((data.knowledge || {}).label || prompt.knowledge_label || "") + " · " + (prompt.title || "");
      document.getElementById("ask").textContent = prompt.ask || "";
      const dictation = data.question_type === "dictation";
      const holder = document.getElementById("options");
      holder.textContent = "";
      if (!dictation) {
        (data.options || []).forEach(function (opt) {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "opt";
          btn.appendChild(document.createElement("strong")).textContent = (opt.id || "") + ". ";
          const body = document.createElement("span");
          renderMath(body, opt.formula_latex || "");
          btn.appendChild(body);
          if (data.reveal && data.reveal.correct_id && opt.id === data.reveal.correct_id && progress.mastered) btn.classList.add("good");
          btn.addEventListener("click", function () {
            if (progress.mastered) return;
            picked = opt.id || "";
            holder.querySelectorAll(".opt").forEach(function (item) { item.classList.remove("on"); });
            btn.classList.add("on");
          });
          holder.appendChild(btn);
        });
      }
      document.getElementById("btnSubmit").hidden = dictation || Boolean(progress.mastered);
      document.getElementById("btnHint").hidden = dictation || Boolean(progress.mastered);
      document.getElementById("btnShowAnswer").hidden = !dictation || Boolean(progress.revealed);
      document.getElementById("btnRight").hidden = !dictation || !progress.revealed || Boolean(progress.checked);
      document.getElementById("btnWrong").hidden = !dictation || !progress.revealed || Boolean(progress.checked);
      document.getElementById("btnNext").hidden = !progress.mastered;
      document.getElementById("btnNext").textContent = (progress.current_no || 1) >= (progress.total || 1) ? "完成本轮" : "下一条";
      bindFollow(document.getElementById("btnFollow"), progress.mastered ? (data.follow_up || {}) : {});
      const reveal = document.getElementById("reveal");
      reveal.textContent = "";
      if (data.reveal && data.reveal.formula_latex) {
        const line = document.createElement("p");
        line.textContent = "正确公式：";
        const math = document.createElement("div");
        renderMath(math, data.reveal.formula_latex);
        reveal.appendChild(line);
        reveal.appendChild(math);
      }
      statusEl.textContent = data.message || prompt.ask || "";
    }

    async function loadPoints() {
      const res = await fetch("/api/formula-match/knowledge-points", { cache: "no-store" });
      const data = await readJson(res);
      if (!res.ok || !data.ok) throw new Error(data.message || data.detail || "知识点读取失败");
      points = data.knowledge_points || [];
      const semester = document.getElementById("semester");
      const seen = {};
      points.forEach(function (item) {
        if (item.semester && !seen[item.semester]) {
          seen[item.semester] = true;
          const opt = document.createElement("option");
          opt.value = item.semester;
          opt.textContent = item.semester;
          semester.appendChild(opt);
        }
      });
      drawPoints();
      const saved = localStorage.getItem(storeKey) || "";
      if (saved) {
        const resume = await fetch("/api/formula-match?session_id=" + encodeURIComponent(saved), { cache: "no-store" });
        const session = await readJson(resume);
        if (resume.ok && session.ok && !session.ended) { showDrill(session); return; }
        localStorage.removeItem(storeKey);
      }
      statusEl.textContent = "请选择一个有公式的知识点。";
      loadWeakPoints().catch(function () {});
    }

    document.getElementById("types").addEventListener("click", function (event) {
      const btn = event.target.closest("[data-type]");
      if (!btn) return;
      chosenType = btn.getAttribute("data-type") || "choice";
      document.querySelectorAll("#types .type").forEach(function (item) { item.classList.remove("on"); });
      btn.classList.add("on");
    });
    document.getElementById("filter").addEventListener("input", drawPoints);
    document.getElementById("semester").addEventListener("change", drawPoints);
    document.getElementById("btnStart").addEventListener("click", async function () {
      if (!selected) return;
      statusEl.textContent = "正在准备公式…";
      const res = await fetch("/api/formula-match/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code: selected, question_type: chosenType, student_id: studentId() }),
      });
      const data = await readJson(res);
      if (!res.ok || !data.ok) { statusEl.textContent = data.message || data.detail || "开始失败"; return; }
      showDrill(data);
    });
    document.getElementById("btnShowAnswer").addEventListener("click", async function () {
      const res = await fetch("/api/formula-match/show-answer", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: drill.session_id }),
      });
      const data = await readJson(res);
      if (!res.ok || !data.ok) { statusEl.textContent = data.message || data.detail || "答案读取失败"; return; }
      showDrill(data);
    });
    async function markDictation(correct) {
      const res = await fetch("/api/formula-match/self-check", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: drill.session_id, self_correct: correct }),
      });
      const data = await readJson(res);
      if (!res.ok || !data.ok) { statusEl.textContent = data.message || data.detail || "勾选记录失败"; return; }
      showDrill(data);
    }
    document.getElementById("btnRight").addEventListener("click", function () { markDictation(true); });
    document.getElementById("btnWrong").addEventListener("click", function () { markDictation(false); });
    document.getElementById("btnHint").addEventListener("click", async function () {
      const res = await fetch("/api/formula-match/hint", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: drill.session_id }),
      });
      const data = await readJson(res);
      if (!res.ok || !data.ok) { statusEl.textContent = data.message || data.detail || "提示读取失败"; return; }
      showDrill(data);
    });
    document.getElementById("btnSubmit").addEventListener("click", async function () {
      if (!picked) { statusEl.textContent = "先选一条公式。"; return; }
      const res = await fetch("/api/formula-match/check", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: drill.session_id, option_id: picked }),
      });
      const data = await readJson(res);
      if (!res.ok || !data.ok) { statusEl.textContent = data.message || data.detail || "提交失败"; return; }
      showDrill(data);
    });
    document.getElementById("btnNext").addEventListener("click", async function () {
      const res = await fetch("/api/formula-match/next", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: drill.session_id }),
      });
      const data = await readJson(res);
      if (!res.ok || !data.ok) { statusEl.textContent = data.message || data.detail || "还不能进入下一条"; return; }
      showDrill(data);
    });
    function backToPicker() {
      localStorage.removeItem(storeKey);
      drill = null;
      document.getElementById("quizCard").hidden = true;
      document.getElementById("doneCard").hidden = true;
      document.getElementById("pickCard").hidden = false;
      document.getElementById("weakCard").hidden = false;
      statusEl.textContent = "请选择一个有公式的知识点。";
      loadWeakPoints().catch(function () {});
    }
    document.getElementById("btnFinish").addEventListener("click", backToPicker);
    document.getElementById("btnBack").addEventListener("click", backToPicker);
    loadPoints().catch(function (err) { statusEl.textContent = err.message; });
  </script>
</body>
</html>
"""


def page_html() -> str:
    return PAGE_HTML
