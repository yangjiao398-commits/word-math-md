"""Daily formula recall page."""

PAGE_HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>每日背公式</title>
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
    .opt { display:block; width:100%; text-align:left; margin:8px 0 0; padding:10px 12px; border-radius:10px; border:1px solid var(--line); background:#f8fbfa; color:var(--ink); cursor:pointer; }
    .opt.on { border-color:var(--accent); background:#e7f5ef; }
    .opt.good { border-color:#0f7b5a; background:#e7f5ef; }
    .opt.bad { border-color:#b42318; background:#fdecea; }
    button.primary, button.secondary, button.count, button.sem, button.point { border:0; border-radius:10px; padding:10px 14px; font-weight:700; cursor:pointer; }
    button.primary { background:var(--accent); color:#fff; }
    button.secondary, button.count, button.sem, button.point { background:#e7eef0; color:var(--ink); }
    button.count.on, button.sem.on, button.point.on, button.type.on { background:#e7f5ef; color:var(--accent); }
    button.type { border:0; border-radius:10px; padding:10px 14px; font-weight:700; cursor:pointer; background:#e7eef0; color:var(--ink); }
    button.point { display:block; width:100%; text-align:left; margin:8px 0 0; }
    button:disabled { opacity:.55; cursor:default; }
    .row { display:flex; flex-wrap:wrap; gap:8px; margin-top:12px; }
    #points { max-height:280px; overflow:auto; margin-top:8px; }
    input[type=number] { width:100%; padding:10px 12px; border-radius:10px; border:1px solid var(--line); font-size:1rem; }
    .math { overflow-x:auto; }
    a { color:var(--accent); }
    [hidden] { display:none !important; }
  </style>
</head>
<body>
  <main>
    <h1>每日背公式</h1>
    <p class="lead">先选择学期、知识点和题型，再选择今天要背几条。选择题从选项里选出正确写法；默写公式则先在纸上默写，显示答案后自行勾选是否正确。</p>
    <p class="status" id="status">正在准备…</p>
    <section class="card" id="weakCard">
      <p class="kicker">公式记忆薄弱的知识点</p>
      <div id="weakPoints"><p class="lead" style="margin:0;">完成默写并勾选后，这里会列出记忆薄弱的知识点。</p></div>
    </section>
    <section class="card" id="countCard">
      <p class="kicker">选择题型</p>
      <div class="row" id="types">
        <button type="button" class="type on" data-type="choice">选择题</button>
        <button type="button" class="type" data-type="dictation">默写公式</button>
      </div>
      <p class="kicker" style="margin-top:16px;">选择学期</p>
      <div class="row" id="semesters"></div>
      <p class="kicker" style="margin-top:16px;">选择知识点</p>
      <p class="lead" id="pointLead" style="margin:0 0 8px;">可选择一个或多个知识点，也可以背该学期的全部知识点。</p>
      <div id="points"></div>
      <p class="kicker" style="margin-top:16px;">选择公式数量</p>
      <div class="row" id="countPresets">
        <button type="button" class="count" data-count="3">3 条</button>
        <button type="button" class="count" data-count="5">5 条</button>
        <button type="button" class="count" data-count="10">10 条</button>
      </div>
      <p class="lead" id="countLead" style="margin:12px 0 8px;">也可以自己填 1 到 20 条。</p>
      <input id="countInput" type="number" min="1" max="20" value="5" />
      <div class="row">
        <button type="button" class="primary" id="btnStart">开始</button>
        <button type="button" class="secondary" id="btnResume" hidden>继续上次的练习</button>
      </div>
    </section>
    <section class="card" id="quizCard" hidden>
      <p class="kicker" id="progress">背公式</p>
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
        <button type="button" class="secondary" id="btnReselect">重新选择范围</button>
      </div>
      <div id="reveal"></div>
    </section>
    <section class="card" id="doneCard" hidden>
      <p class="kicker">本轮完成</p>
      <p id="doneText">今天要背的公式都对上了。</p>
      <div class="row">
        <button type="button" class="primary" id="btnFollowDone" hidden>接着做 1 道小题</button>
        <button type="button" class="secondary" id="btnAgain">再选学期、知识点和数量</button>
      </div>
    </section>
    <p><a href="/formula-match">知识点对应公式</a> · <a href="/formulas">公式库</a> · <a href="/">返回首页</a></p>
  </main>
  <script src="/vendor/katex/katex.min.js"></script>
  <script>
    const statusEl = document.getElementById("status");
    const storeKey = "formula-daily-session";
    let drill = null;
    let picked = "";
    let chosenSemester = "";
    let chosenCodes = [];
    let knowledgePoints = [];
    let savedSession = "";
    let chosenType = "choice";
    const studentKey = "formula-student-id";
    const params = new URLSearchParams(location.search);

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
      let id = localStorage.getItem("learn-student-id") || localStorage.getItem(studentKey) || "";
      if (!id) {
        id = "s-" + Math.random().toString(36).slice(2) + Date.now().toString(36);
      }
      localStorage.setItem("learn-student-id", id);
      localStorage.setItem(studentKey, id);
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

    function selectedFormulaCount() {
      if (!chosenCodes.length) {
        return knowledgePoints.reduce(function (sum, item) { return sum + (item.formula_count || 0); }, 0);
      }
      return knowledgePoints.filter(function (item) { return chosenCodes.indexOf(item.code) >= 0; })
        .reduce(function (sum, item) { return sum + (item.formula_count || 0); }, 0);
    }

    function refreshCountLead() {
      const total = selectedFormulaCount();
      document.getElementById("countLead").textContent = total
        ? ("当前范围共 " + total + " 条公式，也可以自己填 1 到 20 条。")
        : "也可以自己填 1 到 20 条。";
    }

    function showPicker(message) {
      document.getElementById("quizCard").hidden = true;
      document.getElementById("doneCard").hidden = true;
      document.getElementById("countCard").hidden = false;
      document.getElementById("weakCard").hidden = false;
      document.getElementById("btnResume").hidden = !savedSession;
      statusEl.textContent = message || "先选择学期，再选择知识点，然后选择今天要背几条公式。";
      loadWeakPoints().catch(function () {});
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

    function showDrill(data) {
      drill = data;
      picked = "";
      if (data.session_id) {
        savedSession = data.session_id;
        localStorage.setItem(storeKey, data.session_id);
      }
      document.getElementById("countCard").hidden = true;
      document.getElementById("weakCard").hidden = true;
      document.getElementById("btnResume").hidden = true;
      if (data.ended) {
        document.getElementById("quizCard").hidden = true;
        document.getElementById("doneCard").hidden = false;
        const total = (data.summary || {}).total || (data.progress || {}).total || 0;
        const follow = data.follow_up || {};
        document.getElementById("doneText").textContent = (total ? ("这一轮 " + total + " 条公式都完成了。") : "这一轮完成了。")
          + (follow.text ? " " + follow.text : " 接着用这条公式做 1 道小题。");
        statusEl.textContent = "本轮完成。";
        loadWeakPoints().catch(function () {});
        document.getElementById("weakCard").hidden = false;
        bindFollow(document.getElementById("btnFollowDone"), follow);
        if (params.get("today") === "1") {
          fetch("/api/today/done", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ student_id: studentId(), task_id: params.get("task") || "formula" })
          }).catch(function () {});
        }
        return;
      }
      document.getElementById("doneCard").hidden = true;
      document.getElementById("quizCard").hidden = false;
      const prompt = data.prompt || {};
      const progress = data.progress || {};
      document.getElementById("progress").textContent = [data.semester, data.knowledge_scope, "第 " + (progress.current_no || 1) + " / " + (progress.total || 1) + " 条"].filter(Boolean).join(" · ");
      document.getElementById("title").textContent = (prompt.knowledge_label || "") + " · " + (prompt.title || "");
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

    async function loadSemesters() {
      const res = await fetch("/api/formula-daily/semesters", { cache: "no-store" });
      const data = await readJson(res);
      if (!res.ok || !data.ok) throw new Error(data.message || data.detail || "学期读取失败");
      const holder = document.getElementById("semesters");
      holder.textContent = "";
      const all = document.createElement("button");
      all.type = "button";
      all.className = "sem on";
      all.setAttribute("data-semester", "");
      all.textContent = "全部学期";
      holder.appendChild(all);
      (data.semesters || []).forEach(function (item) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "sem";
        btn.setAttribute("data-semester", item.semester || "");
        btn.textContent = (item.semester || "") + "（" + (item.count || 0) + "）";
        holder.appendChild(btn);
      });
    }

    function drawPoints() {
      const holder = document.getElementById("points");
      holder.textContent = "";
      const all = document.createElement("button");
      all.type = "button";
      all.className = "point" + (chosenCodes.length ? "" : " on");
      all.setAttribute("data-code", "");
      all.textContent = (chosenSemester ? "该学期全部知识点" : "全部知识点") + "（" + selectedFormulaCount() + "）";
      if (chosenCodes.length) {
        all.textContent = (chosenSemester ? "该学期全部知识点" : "全部知识点") + "（" + knowledgePoints.reduce(function (sum, item) { return sum + (item.formula_count || 0); }, 0) + "）";
      }
      holder.appendChild(all);
      knowledgePoints.forEach(function (item) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "point" + (chosenCodes.indexOf(item.code) >= 0 ? " on" : "");
        btn.setAttribute("data-code", item.code || "");
        btn.textContent = (item.code || "") + " " + (item.minor_category || item.description || "") + "（" + (item.formula_count || 0) + "）";
        holder.appendChild(btn);
      });
      refreshCountLead();
    }

    async function loadKnowledgePoints() {
      const query = chosenSemester ? ("?semester=" + encodeURIComponent(chosenSemester)) : "";
      const res = await fetch("/api/formula-daily/knowledge-points" + query, { cache: "no-store" });
      const data = await readJson(res);
      if (!res.ok || !data.ok) throw new Error(data.message || data.detail || "知识点读取失败");
      knowledgePoints = data.knowledge_points || [];
      chosenCodes = [];
      drawPoints();
    }

    async function loadSaved() {
      await loadSemesters();
      await loadKnowledgePoints();
      if (params.get("today") === "1" || params.get("type") || params.get("count")) {
        chosenType = params.get("type") || "dictation";
        document.querySelectorAll("#types .type").forEach(function (item) {
          item.classList.toggle("on", item.getAttribute("data-type") === chosenType);
        });
        const codes = (params.get("codes") || "").split(",").map(function (item) { return item.trim(); }).filter(Boolean);
        if (codes.length) chosenCodes = codes;
        const count = Number(params.get("count") || 3);
        document.getElementById("countInput").value = String(count);
        document.getElementById("btnStart").click();
        return;
      }
      const saved = localStorage.getItem(storeKey) || "";
      if (!saved) { showPicker(); return; }
      const res = await fetch("/api/formula-daily?session_id=" + encodeURIComponent(saved), { cache: "no-store" });
      const data = await readJson(res);
      if (!res.ok || !data.ok || data.ended) {
        localStorage.removeItem(storeKey);
        savedSession = "";
        showPicker();
        return;
      }
      savedSession = saved;
      showPicker("可以先选择学期和知识点开始新的一轮，也可以继续上次的练习。");
    }

    document.getElementById("types").addEventListener("click", function (event) {
      const btn = event.target.closest("[data-type]");
      if (!btn) return;
      chosenType = btn.getAttribute("data-type") || "choice";
      document.querySelectorAll("#types .type").forEach(function (item) { item.classList.remove("on"); });
      btn.classList.add("on");
    });

    document.getElementById("semesters").addEventListener("click", async function (event) {
      const btn = event.target.closest("[data-semester]");
      if (!btn) return;
      chosenSemester = btn.getAttribute("data-semester") || "";
      document.querySelectorAll("#semesters .sem").forEach(function (item) { item.classList.remove("on"); });
      btn.classList.add("on");
      statusEl.textContent = "正在读取该学期的知识点…";
      try {
        await loadKnowledgePoints();
        statusEl.textContent = "再选择知识点，然后选择今天要背几条公式。";
      } catch (err) {
        statusEl.textContent = err.message;
      }
    });

    document.getElementById("points").addEventListener("click", function (event) {
      const btn = event.target.closest("[data-code]");
      if (!btn) return;
      const code = btn.getAttribute("data-code") || "";
      if (!code) {
        chosenCodes = [];
      } else if (chosenCodes.indexOf(code) >= 0) {
        chosenCodes = chosenCodes.filter(function (item) { return item !== code; });
      } else {
        chosenCodes = chosenCodes.concat([code]);
      }
      drawPoints();
    });

    document.getElementById("countPresets").addEventListener("click", function (event) {
      const btn = event.target.closest("[data-count]");
      if (!btn) return;
      document.getElementById("countInput").value = btn.getAttribute("data-count");
      document.querySelectorAll("#countPresets .count").forEach(function (item) { item.classList.remove("on"); });
      btn.classList.add("on");
    });

    document.getElementById("btnStart").addEventListener("click", async function () {
      statusEl.textContent = "正在准备公式…";
      const count = Number(document.getElementById("countInput").value || 5);
      const res = await fetch("/api/formula-daily/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ count: count, semester: chosenSemester, knowledge_codes: chosenCodes, question_type: chosenType, student_id: studentId() }),
      });
      const data = await readJson(res);
      if (!res.ok || !data.ok) { statusEl.textContent = data.message || data.detail || "开始失败"; return; }
      showDrill(data);
    });

    document.getElementById("btnResume").addEventListener("click", async function () {
      if (!savedSession) { showPicker(); return; }
      const res = await fetch("/api/formula-daily?session_id=" + encodeURIComponent(savedSession), { cache: "no-store" });
      const data = await readJson(res);
      if (!res.ok || !data.ok || data.ended) {
        localStorage.removeItem(storeKey);
        savedSession = "";
        showPicker("上次的练习已经结束，请重新选择学期和知识点。");
        return;
      }
      showDrill(data);
    });

    document.getElementById("btnReselect").addEventListener("click", function () {
      showPicker("再选一次学期、知识点和今天要背的数量。");
    });

    document.getElementById("btnShowAnswer").addEventListener("click", async function () {
      const res = await fetch("/api/formula-daily/show-answer", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: drill.session_id }),
      });
      const data = await readJson(res);
      if (!res.ok || !data.ok) { statusEl.textContent = data.message || data.detail || "答案读取失败"; return; }
      showDrill(data);
    });

    async function markDictation(correct) {
      const res = await fetch("/api/formula-daily/self-check", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: drill.session_id, self_correct: correct }),
      });
      const data = await readJson(res);
      if (!res.ok || !data.ok) { statusEl.textContent = data.message || data.detail || "勾选记录失败"; return; }
      showDrill(data);
    }

    document.getElementById("btnRight").addEventListener("click", function () { markDictation(true); });
    document.getElementById("btnWrong").addEventListener("click", function () { markDictation(false); });

    document.getElementById("btnHint").addEventListener("click", async function () {
      const res = await fetch("/api/formula-daily/hint", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: drill.session_id }),
      });
      const data = await readJson(res);
      if (!res.ok || !data.ok) { statusEl.textContent = data.message || data.detail || "提示读取失败"; return; }
      showDrill(data);
    });

    document.getElementById("btnSubmit").addEventListener("click", async function () {
      if (!picked) { statusEl.textContent = "先选一条公式。"; return; }
      const res = await fetch("/api/formula-daily/check", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: drill.session_id, option_id: picked }),
      });
      const data = await readJson(res);
      if (!res.ok || !data.ok) { statusEl.textContent = data.message || data.detail || "提交失败"; return; }
      showDrill(data);
    });

    document.getElementById("btnNext").addEventListener("click", async function () {
      const res = await fetch("/api/formula-daily/next", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: drill.session_id }),
      });
      const data = await readJson(res);
      if (!res.ok || !data.ok) { statusEl.textContent = data.message || data.detail || "还不能进入下一条"; return; }
      showDrill(data);
    });

    document.getElementById("btnAgain").addEventListener("click", function () {
      localStorage.removeItem(storeKey);
      savedSession = "";
      drill = null;
      showPicker("再选一次学期、知识点和今天要背的数量。");
    });

    loadSaved().catch(function (err) { statusEl.textContent = err.message; });
  </script>
</body>
</html>
"""


def page_html() -> str:
    return PAGE_HTML
