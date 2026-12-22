"""Student practice: pick one knowledge point and drill its questions one by one."""

PAGE_HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>知识点专项训练</title>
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
    .rich img { max-width:100%; height:auto; display:block; margin:8px 0; }
    .rich .katex-display { overflow-x:auto; overflow-y:hidden; }
    .katex-mathml { position:absolute; clip:rect(1px,1px,1px,1px); width:1px; height:1px; overflow:hidden; padding:0; border:0; }
    .opt, .point { display:block; width:100%; text-align:left; margin:8px 0 0; padding:10px 12px; border-radius:10px; border:1px solid var(--line); background:#f8fbfa; color:var(--ink); cursor:pointer; }
    .opt.on, .point.on { border-color:var(--accent); background:#e7f5ef; }
    button.primary, button.secondary { border:0; border-radius:10px; padding:10px 14px; font-weight:700; cursor:pointer; }
    button.primary { background:var(--accent); color:#fff; }
    button.secondary { background:#e7eef0; color:var(--ink); }
    button:disabled { opacity:.55; cursor:default; }
    .row { display:flex; flex-wrap:wrap; gap:8px; margin-top:12px; }
    input[type=text], select { width:100%; padding:10px 12px; border-radius:10px; border:1px solid var(--line); font-size:1rem; margin:0 0 8px; }
    .status { min-height:1.4em; color:var(--muted); }
    .muted { color:var(--muted); }
    a { color:var(--accent); }
    .formula { margin:8px 0 0; padding:10px 12px; border:1px solid var(--line); border-radius:12px; background:#f8fbfa; }
    iframe { width:100%; height:280px; border:0; border-radius:12px; background:#fff; }
    [hidden] { display:none !important; }
  </style>
</head>
<body>
  <main>
    <h1>知识点专项训练</h1>
    <p class="lead">先选一个知识点。同一知识点先出基础题，独立做对后再出试卷难度的题。一次只出一道。连续做错时会退回更基础的一题，并打开该知识点的公式或课件。</p>
    <p class="status" id="status">正在读取知识点…</p>

    <section class="card" id="pickCard">
      <p class="kicker">选择知识点</p>
      <input id="filter" type="text" placeholder="搜索编号、名称、大类或小类" />
      <select id="semester"><option value="">全部学期</option></select>
      <div id="points"></div>
      <div class="row">
        <button type="button" class="primary" id="btnStart" disabled>开始本轮</button>
        <button type="button" class="secondary" id="btnResume" hidden>继续上次练习</button>
      </div>
    </section>

    <section class="card" id="warmupCard" hidden>
      <p class="kicker">先看懂这个知识点</p>
      <p class="lead" id="warmupReason" style="margin:0 0 8px;"></p>
      <div id="warmupFormulas"></div>
      <div class="row" id="warmupAnims"></div>
    </section>

    <section class="card" id="quizCard" hidden>
      <p class="kicker" id="progress">本轮</p>
      <h2 id="pointTitle" style="margin:0 0 8px;font-size:1.1rem;"></h2>
      <div class="rich" id="stem"></div>
      <div id="options"></div>
      <input id="blank" type="text" placeholder="写下这一题的结果" hidden />
      <div class="row">
        <button type="button" class="primary" id="btnSubmit">提交</button>
        <button type="button" class="secondary" id="btnHint">看提示</button>
        <button type="button" class="primary" id="btnVariant" hidden>做变式</button>
        <button type="button" class="primary" id="btnNext" hidden>下一题</button>
        <button type="button" class="secondary" id="btnFinish">结束本轮</button>
      </div>
      <div class="rich" id="explain"></div>
      <div id="stepBox" hidden>
        <p class="kicker">按步骤对照详解</p>
        <div id="stepList"></div>
      </div>
      <div id="variantBox" hidden>
        <p class="kicker">变式</p>
        <div class="rich" id="variantStem"></div>
        <div id="variantOptions"></div>
        <input id="variantBlank" type="text" placeholder="写下变式的结果" hidden />
        <div class="row"><button type="button" class="primary" id="btnVariantCheck">提交变式</button></div>
        <div id="variantReveal" hidden>
          <p class="kicker">变式答案</p>
          <div class="rich" id="variantAnswer"></div>
          <p class="kicker">分析</p>
          <div class="rich" id="variantAnalysis"></div>
          <p class="kicker">详解</p>
          <div class="rich" id="variantSolution"></div>
        </div>
      </div>
    </section>

    <section class="card" id="doneCard" hidden>
      <p class="kicker">本轮结束</p>
      <p id="summary"></p>
      <div class="row">
        <button type="button" class="primary" id="btnAgain">再练一轮</button>
        <button type="button" class="secondary" id="btnBack">换知识点</button>
      </div>
    </section>
    <p><a href="/daily">每日一题</a> · <a href="/formulas">公式库</a> · <a href="/">返回首页</a></p>
  </main>
  <script src="/vendor/katex/katex.min.js"></script>
  <script src="/static/stem-render.js"></script>
  <script>
    const statusEl = document.getElementById("status");
    const storeKey = "knowledge-practice-session";
    const params = new URLSearchParams(location.search);
    let points = [];
    let selected = "";
    let session = null;
    let picked = "";
    let variantPicked = "";

    function studentId() {
      let id = localStorage.getItem("learn-student-id") || localStorage.getItem("formula-student-id") || "";
      if (!id) id = "s-" + Math.random().toString(36).slice(2) + Date.now().toString(36);
      localStorage.setItem("learn-student-id", id);
      localStorage.setItem("formula-student-id", id);
      return id;
    }
    let busy = false;

    function showWarmup(help, answering) {
      const card = document.getElementById("warmupCard");
      const formulas = (help && help.formulas) || [];
      const animations = (help && help.animations) || [];
      if (!answering || (!formulas.length && !animations.length && !(help && help.reason))) {
        card.hidden = true;
        return;
      }
      card.hidden = false;
      document.getElementById("warmupReason").textContent = (help && help.reason) || "先看懂这个知识点，再开始做题。";
      const holder = document.getElementById("warmupFormulas");
      holder.textContent = "";
      formulas.forEach(function (item) {
        const block = document.createElement("div");
        block.className = "formula";
        const title = document.createElement("p");
        title.className = "kicker";
        title.textContent = item.title || "公式";
        const math = document.createElement("div");
        renderMath(math, item.formula_latex || "");
        block.appendChild(title);
        block.appendChild(math);
        holder.appendChild(block);
      });
      const anims = document.getElementById("warmupAnims");
      anims.textContent = "";
      animations.forEach(function (item) {
        const link = document.createElement("a");
        link.href = item.href || "#";
        link.target = "_blank";
        link.rel = "noopener";
        link.textContent = item.title || "看动画";
        anims.appendChild(link);
      });
    }

    function setBusy(on, message) {
      busy = Boolean(on);
      ["btnSubmit", "btnHint", "btnVariant", "btnVariantCheck", "btnNext", "btnFinish"].forEach(function (id) {
        const btn = document.getElementById(id);
        if (btn) btn.disabled = busy;
      });
      if (message) statusEl.textContent = message;
    }

    function appendPlain(el, text) {
      const source = String(text || "").replace(/\*\*/g, "");
      const re = /!\[([^\]]*)\]\(([^)]+)\)/g;
      let last = 0;
      let match;
      while ((match = re.exec(source))) {
        if (match.index > last) appendText(el, source.slice(last, match.index));
        const img = document.createElement("img");
        img.alt = match[1] || "配图";
        img.src = match[2];
        el.appendChild(img);
        last = match.index + match[0].length;
      }
      if (last < source.length) appendText(el, source.slice(last));
    }

    function appendText(el, text) {
      String(text || "").split("\n").forEach(function (part, index) {
        if (index) el.appendChild(document.createElement("br"));
        if (part) el.appendChild(document.createTextNode(part));
      });
    }

    function decodeMarkup(text) {
      let value = String(text || "");
      for (let i = 0; i < 3; i++) {
        const next = value
          .replace(/&nbsp;/g, " ")
          .replace(/&quot;/g, '"')
          .replace(/&#39;/g, "'")
          .replace(/&lt;/g, "<")
          .replace(/&gt;/g, ">")
          .replace(/&amp;/g, "&");
        if (next === value) return value;
        value = next;
      }
      return value;
    }

    function renderMath(el, text) {
      const source = decodeMarkup(text);
      if (window.StemRender && typeof window.StemRender.renderStemHtml === "function") {
        el.innerHTML = window.StemRender.renderStemHtml(source);
        return;
      }
      el.textContent = "";
      const re = /\$\$([\s\S]+?)\$\$|\$([^$]+)\$/g;
      let last = 0;
      let match;
      while ((match = re.exec(source))) {
        if (match.index > last) appendPlain(el, source.slice(last, match.index).replace(/\\_/g, "_"));
        const node = document.createElement("span");
        const tex = (match[1] || match[2] || "").trim();
        if (window.katex) window.katex.render(tex, node, { throwOnError: false, displayMode: Boolean(match[1]), output: "html" });
        else node.textContent = tex;
        el.appendChild(node);
        last = match.index + match[0].length;
      }
      if (last < source.length) appendPlain(el, source.slice(last).replace(/\\_/g, "_"));
    }

    async function readJson(res) {
      const text = await res.text();
      try { return JSON.parse(text); } catch (err) { throw new Error(text.slice(0, 120) || "接口没有返回 JSON"); }
    }

    function fillOptions(options, variant) {
      const holder = document.getElementById(variant ? "variantOptions" : "options");
      holder.textContent = "";
      if (variant) variantPicked = "";
      else picked = "";
      (options || []).forEach(function (opt) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "opt";
        const label = document.createElement("strong");
        label.textContent = (opt.label || "") + ". ";
        const body = document.createElement("span");
        renderMath(body, opt.content_md || "");
        btn.appendChild(label);
        btn.appendChild(body);
        btn.addEventListener("click", function () {
          if (!variant && session && session.coach && session.coach.phase && session.coach.phase !== "answering") return;
          holder.querySelectorAll(".opt").forEach(function (item) { item.classList.remove("on"); });
          btn.classList.add("on");
          if (variant) variantPicked = opt.label || "";
          else picked = opt.label || "";
        });
        holder.appendChild(btn);
      });
    }

    function renderPoints() {
      const holder = document.getElementById("points");
      const q = document.getElementById("filter").value.trim();
      const semester = document.getElementById("semester").value;
      holder.textContent = "";
      points.filter(function (item) {
        const blob = [item.code, item.description, item.major_category, item.minor_category, item.semester].join(" ");
        if (semester && item.semester !== semester) return false;
        return !q || blob.indexOf(q) >= 0;
      }).forEach(function (item) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "point" + (selected === item.code ? " on" : "");
        btn.textContent = item.code + "  " + (item.description || "") + "  ·  " + (item.question_count || 0) + " 题";
        btn.addEventListener("click", function () {
          selected = item.code;
          document.getElementById("btnStart").disabled = false;
          renderPoints();
        });
        holder.appendChild(btn);
      });
    }

    function showSession(data) {
      session = data;
      localStorage.setItem(storeKey, JSON.stringify({ session_id: data.session_id, code: data.knowledge.code }));
      document.getElementById("pickCard").hidden = true;
      document.getElementById("doneCard").hidden = !data.ended;
      document.getElementById("quizCard").hidden = Boolean(data.ended);
      document.getElementById("warmupCard").hidden = true;
      if (data.ended) {
        const summary = data.summary || {};
        document.getElementById("summary").textContent = "本轮做了 " + (summary.answered || 0) + " 题，对了 " + (summary.correct_count || 0) + " 题。";
        statusEl.textContent = "本轮结束。可以再练一轮，或换一个知识点。";
        if (params.get("today") === "1") {
          fetch("/api/today/done", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ student_id: studentId(), task_id: params.get("task") || "practice" })
          }).catch(function () {});
        }
        return;
      }
      const knowledge = data.knowledge || {};
      const progress = data.progress || {};
      const question = data.question || {};
      document.getElementById("pointTitle").textContent = (knowledge.code || "") + "  " + (knowledge.description || "");
      document.getElementById("progress").textContent = "第 " + (progress.current_no || 0) + " / " + (progress.total || 0) + " 题 · 已对 " + (progress.correct_count || 0) + " 题";
      renderMath(document.getElementById("stem"), question.stem_md || "");
      const options = question.options || [];
      const blank = document.getElementById("blank");
      if (options.length) {
        fillOptions(options);
        blank.hidden = true;
      } else {
        document.getElementById("options").textContent = "";
        blank.hidden = false;
        blank.value = "";
      }
      const coach = data.coach || {};
      const phase = coach.phase || "answering";
      const mastered = Boolean(coach.mastered);
      const variant = data.variant;
      const variantChecked = Boolean(variant && variant.checked);
      const canNext = mastered || variantChecked;
      document.getElementById("btnSubmit").hidden = phase !== "answering";
      const hintBtn = document.getElementById("btnHint");
      hintBtn.hidden = canNext || phase !== "answering";
      hintBtn.disabled = false;
      hintBtn.textContent = "看提示";
      document.getElementById("btnVariant").hidden = !((phase === "variant" || phase === "stepping") && !variant);
      document.getElementById("btnVariant").textContent = phase === "stepping" ? "对照完了，做变式" : "做变式";
      document.getElementById("btnNext").hidden = !canNext;
      document.getElementById("btnNext").textContent = (progress.current_no || 0) >= (progress.total || 0) ? "完成本轮" : "下一题";
      document.getElementById("explain").textContent = "";
      const stepBox = document.getElementById("stepBox");
      stepBox.hidden = phase !== "stepping";
      const stepList = document.getElementById("stepList");
      stepList.textContent = "";
      if (phase === "stepping") {
        (coach.steps || []).forEach(function (step, index) {
          const block = document.createElement("div");
          block.style.marginTop = "12px";
          const title = document.createElement("p");
          title.className = "kicker";
          title.textContent = (index + 1) + " / " + (coach.steps.length) + " · " + (step.action || "这一步");
          const body = document.createElement("p");
          body.className = "rich";
          renderMath(body, step.reveal || "");
          block.appendChild(title);
          block.appendChild(body);
          if (step.scene_href) {
            const frame = document.createElement("iframe");
            frame.title = "这一步的画面";
            frame.src = step.scene_href;
            frame.style.cssText = "width:100%;height:240px;border:0;border-radius:12px;";
            block.appendChild(frame);
          }
          stepList.appendChild(block);
        });
      }
      const variantBox = document.getElementById("variantBox");
      const showVariant = Boolean(variant) && (phase === "variant" || variantChecked);
      variantBox.hidden = !showVariant;
      const reveal = document.getElementById("variantReveal");
      reveal.hidden = !variantChecked;
      if (showVariant) {
        renderMath(document.getElementById("variantStem"), variant.stem_md || "");
        const vopts = variant.options || [];
        const vblank = document.getElementById("variantBlank");
        if (vopts.length) {
          fillOptions(vopts, true);
          vblank.hidden = true;
        } else {
          document.getElementById("variantOptions").textContent = "";
          vblank.hidden = variantChecked;
        }
        document.getElementById("btnVariantCheck").hidden = variantChecked;
        if (variantChecked) {
          renderMath(document.getElementById("variantAnswer"), variant.answer || "本题暂无答案。");
          renderMath(document.getElementById("variantAnalysis"), variant.analysis_md || "本题暂无分析。");
          renderMath(document.getElementById("variantSolution"), variant.solution_md || "本题暂无详解。");
        }
      }
      const help = data.help || {};
      const answering = (coach.phase || "answering") === "answering";
      showWarmup(help, answering && !data.ended);
      if (coach.message && !answering) {
        statusEl.textContent = coach.message;
      } else if (variantChecked && coach.message) {
        statusEl.textContent = coach.message;
      } else if (data.formula_first || help.reason || (help.formulas || []).length) {
        const titles = (help.formulas || []).map(function (item) { return item.title || ""; }).filter(Boolean).join("、");
        statusEl.textContent = (help.reason || data.message || "先确认这个知识点的公式，再做题。") + (titles ? " 公式：" + titles : "");
      } else {
        statusEl.textContent = coach.message || data.message || "先自己做这一题。需要时只能看当前这一步的问句。";
      }
      if (data.difficulty) {
        document.getElementById("progress").textContent += " · " + data.difficulty;
      }
    }

    async function loadPoints() {
      const res = await fetch("/api/practice/knowledge-points", { cache: "no-store" });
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
      renderPoints();
      const wanted = params.get("code") || "";
      const saved = JSON.parse(localStorage.getItem(storeKey) || "null");
      if (saved && saved.session_id && params.get("today") !== "1" && !wanted) {
        const resumeRes = await fetch("/api/practice/session/" + saved.session_id, { cache: "no-store" });
        if (resumeRes.ok) {
          const resumed = await readJson(resumeRes);
          if (resumed.ok && !resumed.ended) {
            showSession(resumed);
            return;
          }
        }
        document.getElementById("btnResume").hidden = false;
      }
      if (wanted) {
        selected = wanted;
        document.getElementById("btnStart").disabled = false;
        renderPoints();
        await startRound(false);
        return;
      }
      statusEl.textContent = "请选择一个知识点，然后开始本轮。";
    }

    async function startRound(resume) {
      const saved = JSON.parse(localStorage.getItem(storeKey) || "null");
      const code = resume && saved ? saved.code : selected;
      if (!code) { statusEl.textContent = "请先选择一个知识点。"; return; }
      statusEl.textContent = "正在生成本轮题目…";
      const res = await fetch("/api/practice/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code: code, session_id: resume && saved ? saved.session_id : "", student_id: studentId() }),
      });
      const data = await readJson(res);
      if (!res.ok || !data.ok) throw new Error(data.message || data.detail || "本轮没有开始");
      selected = code;
      showSession(data);
    }

    document.getElementById("filter").addEventListener("input", renderPoints);
    document.getElementById("semester").addEventListener("change", renderPoints);
    document.getElementById("btnStart").addEventListener("click", function () {
      startRound(false).catch(function (err) { statusEl.textContent = err.message; });
    });
    document.getElementById("btnResume").addEventListener("click", async function () {
      const saved = JSON.parse(localStorage.getItem(storeKey) || "null");
      if (!saved || !saved.session_id) { statusEl.textContent = "没有可继续的练习。"; return; }
      const res = await fetch("/api/practice/session/" + saved.session_id, { cache: "no-store" });
      const data = await readJson(res);
      if (!res.ok || !data.ok) { statusEl.textContent = data.message || data.detail || "上次练习已经结束。"; return; }
      showSession(data);
    });
    document.getElementById("btnSubmit").addEventListener("click", async function () {
      if (!session || !session.question || busy) return;
      const options = session.question.options || [];
      const answer = options.length ? picked : document.getElementById("blank").value;
      setBusy(true, "正在提交…");
      try {
        const res = await fetch("/api/practice/session/" + session.session_id + "/submit", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ answer: answer }),
        });
        const data = await readJson(res);
        if (!res.ok || data.ok === false) { statusEl.textContent = data.message || data.detail || "提交失败"; return; }
        showSession(data);
      } finally {
        setBusy(false);
      }
    });
    document.getElementById("btnHint").addEventListener("click", async function () {
      const res = await fetch("/api/practice/session/" + session.session_id + "/explain");
      const data = await readJson(res);
      if (!res.ok || !data.ok) { statusEl.textContent = data.message || data.detail || "提示读取失败"; return; }
      const holder = document.getElementById("explain");
      holder.textContent = "";
      (data.hints || [data.hint || "先看题目在问什么。"]).forEach(function (text) {
        const line = document.createElement("p");
        renderMath(line, text);
        holder.appendChild(line);
      });
      const hintBtn = document.getElementById("btnHint");
      if (data.done) {
        hintBtn.disabled = true;
        hintBtn.textContent = "提示已看完";
      } else {
        hintBtn.textContent = "再看下一步提示";
      }
    });
    document.getElementById("btnVariant").addEventListener("click", async function () {
      if (!session || busy) return;
      setBusy(true, "正在准备变式…");
      try {
        const res = await fetch("/api/practice/session/" + session.session_id + "/variant", { method: "POST" });
        const data = await readJson(res);
        if (!res.ok || data.ok === false) { statusEl.textContent = data.message || data.detail || "变式没有准备好"; return; }
        showSession(data);
      } finally {
        setBusy(false);
      }
    });
    document.getElementById("btnVariantCheck").addEventListener("click", async function () {
      if (!session || busy) return;
      const variant = session.variant || {};
      const answer = (variant.options || []).length ? variantPicked : document.getElementById("variantBlank").value;
      setBusy(true, "正在提交变式…");
      try {
        const res = await fetch("/api/practice/session/" + session.session_id + "/variant-check", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ answer: answer }),
        });
        const data = await readJson(res);
        if (!res.ok || data.ok === false) { statusEl.textContent = data.message || data.detail || "变式提交失败"; return; }
        showSession(data);
      } finally {
        setBusy(false);
      }
    });
    document.getElementById("btnNext").addEventListener("click", async function () {
      if (!session || busy) return;
      setBusy(true, "正在读取下一题…");
      try {
        const res = await fetch("/api/practice/session/" + session.session_id + "/next", { method: "POST" });
        const data = await readJson(res);
        if (!res.ok || data.ok === false) { statusEl.textContent = data.message || data.detail || "下一题读取失败"; return; }
        showSession(data);
      } finally {
        setBusy(false);
      }
    });
    document.getElementById("btnFinish").addEventListener("click", async function () {
      const res = await fetch("/api/practice/session/" + session.session_id + "/finish", { method: "POST" });
      const data = await readJson(res);
      if (!res.ok || data.ok === false) { statusEl.textContent = data.message || data.detail || "结束失败"; return; }
      showSession(data);
    });
    document.getElementById("btnAgain").addEventListener("click", function () {
      startRound(false).catch(function (err) { statusEl.textContent = err.message; });
    });
    document.getElementById("btnBack").addEventListener("click", function () {
      session = null;
      document.getElementById("doneCard").hidden = true;
      document.getElementById("quizCard").hidden = true;
      document.getElementById("pickCard").hidden = false;
      statusEl.textContent = "请选择一个知识点，然后开始本轮。";
    });

    loadPoints().catch(function (err) { statusEl.textContent = err.message; });
  </script>
</body>
</html>
"""


def page_html() -> str:
    return PAGE_HTML
