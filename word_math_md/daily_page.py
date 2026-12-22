"""Child-facing daily question page."""

PAGE_HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>每日一题</title>
  <link rel="stylesheet" href="/vendor/katex/katex.min.css"/>
  <style>
    :root { --bg:#f4f7f6; --ink:#1c2830; --muted:#5d6d78; --line:#d5e0e4; --accent:#0f7b5a; --card:#fff; }
    * { box-sizing: border-box; }
    body { margin:0; color:var(--ink); background:var(--bg); font-family:"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif; }
    main { max-width:760px; margin:0 auto; padding:28px 18px 64px; }
    h1 { margin:0 0 6px; font-size:1.7rem; }
    .lead { color:var(--muted); margin:0 0 18px; line-height:1.6; }
    .card { background:var(--card); border:1px solid var(--line); border-radius:16px; padding:16px 16px 14px; margin:0 0 12px; }
    .kicker { color:var(--accent); font-weight:700; font-size:.82rem; margin:0 0 8px; }
    .rich { line-height:1.75; }
    .rich img { max-width:100%; height:auto; display:block; margin:8px 0; }
    .rich .katex-display { overflow-x:auto; overflow-y:hidden; }
    .katex-mathml { position:absolute; clip:rect(1px,1px,1px,1px); width:1px; height:1px; overflow:hidden; padding:0; border:0; }
    .opt, .count { display:block; width:100%; text-align:left; margin:8px 0 0; padding:10px 12px; border-radius:10px; border:1px solid var(--line); background:#f8fbfa; color:var(--ink); cursor:pointer; }
    .opt.on, .count.on { border-color:var(--accent); background:#e7f5ef; }
    button.primary, button.secondary { border:0; border-radius:10px; padding:10px 14px; font-weight:700; cursor:pointer; }
    button.primary { background:var(--accent); color:#fff; }
    button.secondary { background:#e7eef0; color:var(--ink); }
    button:disabled { opacity:.55; cursor:default; }
    .row { display:flex; flex-wrap:wrap; gap:8px; margin-top:12px; }
    input[type=text], input[type=number] { width:100%; padding:10px 12px; border-radius:10px; border:1px solid var(--line); font-size:1rem; }
    .status { min-height:1.4em; color:var(--muted); }
    iframe { width:100%; height:280px; border:0; border-radius:12px; background:#fff; }
    a { color:var(--accent); }
    .formula { margin:8px 0 0; padding:10px 12px; border:1px solid var(--line); border-radius:12px; background:#f8fbfa; }
    [hidden] { display:none !important; }
  </style>
</head>
<body>
  <main>
    <h1>每日一题</h1>
    <p class="lead">先选择这次要做几道题。每道题先自己交答案。错了就把详解按步骤列出来，方便对照自己的思路；做对了直接做变式。变式做对后才能进入下一题。</p>
    <p class="status" id="status">正在准备…</p>

    <section class="card" id="countCard" hidden>
      <p class="kicker">选择题目数量</p>
      <div class="row" id="countPresets">
        <button type="button" class="count" data-count="3">3 道</button>
        <button type="button" class="count" data-count="5">5 道</button>
        <button type="button" class="count" data-count="10">10 道</button>
      </div>
      <p class="lead" style="margin:12px 0 8px;">也可以自己填 1 到 20 道。</p>
      <input id="countInput" type="number" min="1" max="20" value="5" />
      <div class="row">
        <button type="button" class="primary" id="btnStart">开始</button>
        <button type="button" class="secondary" id="btnResume" hidden>继续上次练习</button>
      </div>
    </section>

    <section class="card" id="warmupCard" hidden>
      <p class="kicker">先看懂这个知识点</p>
      <p class="lead" id="warmupReason" style="margin:0 0 8px;"></p>
      <div id="warmupFormulas"></div>
      <div class="row" id="warmupAnims"></div>
    </section>

    <section class="card" id="doCard" hidden>
      <p class="kicker" id="progress">先自己做</p>
      <div class="rich" id="stem"></div>
      <div id="options"></div>
      <input id="blank" type="text" placeholder="写下这一题的结果" hidden />
      <div class="row">
        <button type="button" class="secondary" id="btnHint">看提示</button>
        <button type="button" class="primary" id="btnCheck">提交</button>
      </div>
      <div class="rich" id="hint"></div>
    </section>

    <section class="card" id="stepCard" hidden>
      <p class="kicker">按步骤对照详解</p>
      <div id="stepList"></div>
      <div class="row"><button type="button" class="primary" id="btnAfterSteps">对照完了，做变式</button></div>
    </section>

    <section class="card" id="variantCard" hidden>
      <p class="kicker">变式</p>
      <p class="lead">原题做对后先跳过讲解。方法不变，只换数字。变式做对才算会了。</p>
      <div class="rich" id="variantStem"></div>
      <div id="variantOptions"></div>
      <input id="variantBlank" type="text" placeholder="写下变式的结果" hidden />
      <div class="row">
        <button type="button" class="secondary" id="btnVariant">做变式</button>
        <button type="button" class="primary" id="btnVariantCheck" hidden>提交变式</button>
      </div>
      <div id="variantReveal" hidden>
        <p class="kicker">变式答案</p>
        <div class="rich" id="variantAnswer"></div>
        <p class="kicker">分析</p>
        <div class="rich" id="variantAnalysis"></div>
        <p class="kicker">详解</p>
        <div class="rich" id="variantSolution"></div>
      </div>
    </section>

    <section class="card" id="nextCard" hidden>
      <p class="kicker">这道题会了</p>
      <p id="nextText">变式做对以后，才算这道题会了。</p>
      <div class="row"><button type="button" class="primary" id="btnNext">下一题</button></div>
    </section>

    <section class="card" id="doneCard" hidden>
      <p class="kicker">本轮完成</p>
      <p id="doneText">这一轮做完了。可以停，也可以再选数量继续练。</p>
      <div class="row">
        <button type="button" class="primary" id="btnAgain">再选数量</button>
      </div>
      <p><a href="/practice">按知识点再练</a> · <a href="/formulas">公式库</a></p>
    </section>
  </main>
  <script src="/vendor/katex/katex.min.js"></script>
  <script src="/static/stem-render.js"></script>
  <script>
    const statusEl = document.getElementById("status");
    const storeKey = "daily-practice-session";
    const params = new URLSearchParams(location.search);
    let daily = null;
    let hintLevel = 0;
    let picked = "";
    let variantPicked = "";
    let chosenCount = 5;

    function studentId() {
      let id = localStorage.getItem("learn-student-id") || localStorage.getItem("formula-student-id") || "";
      if (!id) id = "s-" + Math.random().toString(36).slice(2) + Date.now().toString(36);
      localStorage.setItem("learn-student-id", id);
      localStorage.setItem("formula-student-id", id);
      return id;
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
        if (match.index > last) appendText(el, source.slice(last, match.index).replace(/\\_/g, "_"));
        const node = document.createElement("span");
        const tex = (match[1] || match[2] || "").trim();
        if (window.katex) window.katex.render(tex, node, { throwOnError: false, displayMode: Boolean(match[1]), output: "html" });
        else node.textContent = tex;
        el.appendChild(node);
        last = match.index + match[0].length;
      }
      if (last < source.length) appendText(el, source.slice(last).replace(/\\_/g, "_"));
    }

    function appendText(el, text) {
      String(text || "").split("\n").forEach(function (part, index) {
        if (index) el.appendChild(document.createElement("br"));
        if (part) el.appendChild(document.createTextNode(part));
      });
    }

    async function readJson(res) {
      const text = await res.text();
      try { return JSON.parse(text); } catch (err) { throw new Error(text.slice(0, 120) || "接口没有返回 JSON"); }
    }

    function fillOptions(holder, options, onPick) {
      holder.textContent = "";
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
          holder.querySelectorAll(".opt").forEach(function (item) { item.classList.remove("on"); });
          btn.classList.add("on");
          onPick(opt.label || "");
        });
        holder.appendChild(btn);
      });
    }

    function hideRound() {
      document.getElementById("warmupCard").hidden = true;
      document.getElementById("doCard").hidden = true;
      document.getElementById("stepCard").hidden = true;
      document.getElementById("variantCard").hidden = true;
      document.getElementById("nextCard").hidden = true;
      document.getElementById("doneCard").hidden = true;
    }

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

    function resetQuestionUi() {
      picked = "";
      variantPicked = "";
      hintLevel = 0;
      document.getElementById("hint").textContent = "";
      document.getElementById("btnHint").disabled = false;
      document.getElementById("btnHint").textContent = "看提示";
      document.getElementById("btnVariant").disabled = false;
      document.getElementById("btnVariant").textContent = "做变式";
      document.getElementById("btnVariantCheck").hidden = true;
      document.getElementById("variantStem").textContent = "";
      document.getElementById("variantOptions").textContent = "";
      document.getElementById("variantBlank").value = "";
      document.getElementById("blank").value = "";
      document.getElementById("options").textContent = "";
    }

    function saveSession(id) {
      if (id) localStorage.setItem(storeKey, id);
      else localStorage.removeItem(storeKey);
    }

    function showCountPicker(message) {
      hideRound();
      document.getElementById("countCard").hidden = false;
      statusEl.textContent = message || "先选择这次要做几道题。";
    }

    function showCoach(coach) {
      coach = coach || {};
      const phase = coach.phase || "answering";
      const mastered = Boolean(coach.mastered);
      const variant = (daily && daily.variant) || {};
      const variantChecked = Boolean(variant.checked);
      const canNext = mastered || variantChecked;
      document.getElementById("btnCheck").hidden = phase !== "answering";
      document.getElementById("btnHint").hidden = phase !== "answering" || canNext;
      document.getElementById("stepCard").hidden = phase !== "stepping";
      document.getElementById("variantCard").hidden = !((phase === "variant" && !mastered) || variantChecked);
      document.getElementById("nextCard").hidden = !canNext || Boolean(daily && daily.ended);
      const progress = (daily && daily.progress) || {};
      const last = progress.current_no && progress.total && progress.current_no >= progress.total;
      document.getElementById("btnNext").textContent = last ? "完成本轮" : "下一题";
      document.getElementById("nextText").textContent = mastered
        ? (last ? "这一题会了。本轮题目都做完了。" : "这一题会了。可以进入下一题。")
        : (last ? "看完答案和详解后，可以完成本轮。" : "看完答案和详解后，可以进入下一题。");
      document.getElementById("btnVariantCheck").hidden = variantChecked || !variant.supported;
      const reveal = document.getElementById("variantReveal");
      reveal.hidden = !variantChecked;
      if (variantChecked) {
        renderMath(document.getElementById("variantAnswer"), variant.answer || "本题暂无答案。");
        renderMath(document.getElementById("variantAnalysis"), variant.analysis_md || "本题暂无分析。");
        renderMath(document.getElementById("variantSolution"), variant.solution_md || "本题暂无详解。");
      }
      const stepList = document.getElementById("stepList");
      stepList.textContent = "";
      if (phase === "stepping") {
        (coach.steps || []).forEach(function (step, index) {
          const block = document.createElement("div");
          block.style.marginTop = "12px";
          const title = document.createElement("p");
          title.className = "kicker";
          title.textContent = (index + 1) + " / " + coach.steps.length + " · " + (step.action || "这一步");
          const body = document.createElement("p");
          body.className = "rich";
          renderMath(body, step.reveal || "");
          block.appendChild(title);
          block.appendChild(body);
          if (step.scene_href) {
            const frame = document.createElement("iframe");
            frame.title = "这一步的画面";
            frame.src = step.scene_href;
            block.appendChild(frame);
          }
          stepList.appendChild(block);
        });
      }
      if (coach.message) statusEl.textContent = coach.message;
      if (phase !== "answering") document.getElementById("warmupCard").hidden = true;
    }

    function applyDaily(data) {
      daily = data;
      if (data.session_id) saveSession(data.session_id);
      if (data.ended) {
        hideRound();
        document.getElementById("countCard").hidden = true;
        document.getElementById("doneCard").hidden = false;
        const total = ((data.summary || {}).total) || ((data.progress || {}).total) || 0;
        document.getElementById("doneText").textContent = total ? ("这一轮 " + total + " 道题做完了。可以停，也可以再选数量继续练。") : "这一轮做完了。可以停，也可以再选数量继续练。";
        statusEl.textContent = "本轮完成。";
        if (params.get("today") === "1") {
          fetch("/api/today/done", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ student_id: studentId(), task_id: params.get("task") || "review" })
          }).catch(function () {});
        }
        return;
      }
      if (data.need_count || !data.question) {
        showCountPicker(data.message);
        return;
      }
      document.getElementById("countCard").hidden = true;
      document.getElementById("doneCard").hidden = true;
      resetQuestionUi();
      const q = data.question || {};
      renderMath(document.getElementById("stem"), q.stem_md || "");
      const options = q.options || [];
      const blank = document.getElementById("blank");
      if (options.length) {
        fillOptions(document.getElementById("options"), options, function (label) { picked = label; });
        blank.hidden = true;
      } else {
        blank.hidden = false;
      }
      document.getElementById("doCard").hidden = false;
      const progress = data.progress || {};
      document.getElementById("progress").textContent = "第 " + (progress.current_no || 1) + " / " + (progress.total || 1) + " 题 · 先自己做";
      const reason = data.reason === "recent_miss" ? "按最近错过的知识点选出。" : "按今天的日期从已标注知识点的题目里选出。";
      statusEl.textContent = data.message || ((data.day || "") + " · " + reason);
      const help = data.help || {};
      const answering = ((data.coach || {}).phase || "answering") === "answering";
      showWarmup(help, answering);
      if (help.reason || (help.formulas || []).length) {
        statusEl.textContent = (help.reason || statusEl.textContent) + ((help.formulas || []).length ? " 先看公式：" + help.formulas.map(function (item) { return item.title || ""; }).filter(Boolean).join("、") : "");
      }
      showCoach(data.coach || {});
      if (data.variant && data.variant.supported && ((data.coach || {}).phase === "variant" || data.variant.checked)) {
        renderMath(document.getElementById("variantStem"), data.variant.stem_md || "");
        const vopts = data.variant.options || [];
        const vblank = document.getElementById("variantBlank");
        if (vopts.length) {
          fillOptions(document.getElementById("variantOptions"), vopts, function (label) { variantPicked = label; });
          vblank.hidden = true;
        } else {
          vblank.hidden = false;
        }
        document.getElementById("btnVariantCheck").hidden = false;
        document.getElementById("btnVariant").textContent = "已换好数字";
        document.getElementById("btnVariant").disabled = true;
      }
    }

    async function loadDaily() {
      if (params.get("today") === "1" || params.get("count") || params.get("qid") || params.get("code")) {
        const count = Number(params.get("count") || 1);
        document.getElementById("countInput").value = String(count);
        await startRound(false);
        return;
      }
      const saved = localStorage.getItem(storeKey) || "";
      const url = saved ? ("/api/daily?session_id=" + encodeURIComponent(saved)) : "/api/daily";
      const res = await fetch(url, { cache: "no-store" });
      const data = await readJson(res);
      if (!res.ok || !data.ok) throw new Error(data.message || data.detail || "今日题目没有准备好");
      if (saved && data.need_count) saveSession("");
      applyDaily(data);
      if (saved && !data.need_count && !data.ended) {
        document.getElementById("btnResume").hidden = true;
      }
    }

    async function startRound(resume) {
      const count = Number(document.getElementById("countInput").value || chosenCount);
      const saved = localStorage.getItem(storeKey) || "";
      statusEl.textContent = "正在准备题目…";
      const res = await fetch("/api/daily/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          count: params.get("qid") ? 1 : count,
          session_id: resume ? saved : "",
          student_id: studentId(),
          question_ids: params.get("qid") ? [params.get("qid")] : [],
          knowledge_code: params.get("code") || ""
        }),
      });
      const data = await readJson(res);
      if (!res.ok || !data.ok) throw new Error(data.message || data.detail || "开始失败");
      applyDaily(data);
    }

    document.getElementById("countPresets").addEventListener("click", function (event) {
      const btn = event.target.closest("[data-count]");
      if (!btn) return;
      chosenCount = Number(btn.getAttribute("data-count"));
      document.getElementById("countInput").value = String(chosenCount);
      document.querySelectorAll("#countPresets .count").forEach(function (item) { item.classList.remove("on"); });
      btn.classList.add("on");
    });

    document.getElementById("btnStart").addEventListener("click", function () {
      startRound(false).catch(function (err) { statusEl.textContent = err.message; });
    });
    document.getElementById("btnResume").addEventListener("click", function () {
      startRound(true).catch(function (err) { statusEl.textContent = err.message; });
    });
    document.getElementById("btnAgain").addEventListener("click", function () {
      saveSession("");
      daily = null;
      showCountPicker("再选一次题目数量。");
    });

    document.getElementById("btnHint").addEventListener("click", async function () {
      const res = await fetch("/api/daily/hint?session_id=" + encodeURIComponent(daily.session_id) + "&question_id=" + encodeURIComponent(daily.question.id));
      const data = await readJson(res);
      if (!res.ok) { statusEl.textContent = data.detail || "提示读取失败"; return; }
      const holder = document.getElementById("hint");
      holder.textContent = "";
      (data.hints || [data.hint || ""]).forEach(function (text) {
        const line = document.createElement("p");
        renderMath(line, text);
        holder.appendChild(line);
      });
      if (data.done) {
        this.disabled = true;
        this.textContent = "提示已看完";
      } else {
        this.textContent = "再看下一步提示";
      }
    });

    document.getElementById("btnCheck").addEventListener("click", async function () {
      const answer = (daily.question.options || []).length ? picked : document.getElementById("blank").value;
      const res = await fetch("/api/daily/check", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: daily.session_id, question_id: daily.question.id, answer: answer }),
      });
      const data = await readJson(res);
      if (!res.ok) { statusEl.textContent = data.detail || "提交失败"; return; }
      daily.coach = data.coach || daily.coach;
      daily.progress = data.progress || daily.progress;
      showCoach(daily.coach);
    });

    document.getElementById("btnAfterSteps").addEventListener("click", async function () {
      document.getElementById("variantCard").hidden = false;
      document.getElementById("btnVariant").click();
    });

    document.getElementById("btnVariant").addEventListener("click", async function () {
      this.disabled = true;
      this.textContent = "正在换数字…";
      try {
        const res = await fetch("/api/daily/variant", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ session_id: daily.session_id, question_id: daily.question.id }),
        });
        const data = await readJson(res);
        if (!res.ok) throw new Error(data.message || data.detail || "这道题暂时换不出新数字");
        if (!data.supported) {
          daily.coach = data.coach || daily.coach;
          daily.progress = data.progress || daily.progress;
          statusEl.textContent = (data.message || "这道题暂时换不出新数字") + "。原题已经做完。";
          showCoach(daily.coach || { mastered: true, message: statusEl.textContent });
          this.textContent = "做变式";
          this.disabled = false;
          return;
        }
        daily.variant = data;
        renderMath(document.getElementById("variantStem"), data.stem_md || "");
        const options = data.options || [];
        const blank = document.getElementById("variantBlank");
        if (options.length) {
          fillOptions(document.getElementById("variantOptions"), options, function (label) { variantPicked = label; });
          blank.hidden = true;
        } else {
          blank.hidden = false;
        }
        document.getElementById("btnVariantCheck").hidden = false;
        this.textContent = "已换好数字";
      } catch (err) {
        statusEl.textContent = err.message;
        this.textContent = "做变式";
        this.disabled = false;
      }
    });

    document.getElementById("btnVariantCheck").addEventListener("click", async function () {
      const answer = document.getElementById("variantBlank").hidden ? variantPicked : document.getElementById("variantBlank").value;
      const res = await fetch("/api/daily/variant-check", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: daily.session_id, question_id: daily.question.id, answer: answer }),
      });
      const data = await readJson(res);
      if (!res.ok) { statusEl.textContent = data.detail || "提交失败"; return; }
      daily.coach = data.coach || daily.coach;
      daily.progress = data.progress || daily.progress;
      if (data.variant) daily.variant = data.variant;
      showCoach(daily.coach);
    });

    document.getElementById("btnNext").addEventListener("click", async function () {
      const res = await fetch("/api/daily/next", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: daily.session_id }),
      });
      const data = await readJson(res);
      if (!res.ok) { statusEl.textContent = data.detail || "还不能进入下一题"; return; }
      applyDaily(data);
    });

    loadDaily().catch(function (err) { statusEl.textContent = err.message; });
  </script>
</body>
</html>
"""


def page_html() -> str:
    return PAGE_HTML
