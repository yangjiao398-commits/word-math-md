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
    .opt { display:block; width:100%; text-align:left; margin:8px 0 0; padding:10px 12px; border-radius:10px; border:1px solid var(--line); background:#f8fbfa; color:var(--ink); cursor:pointer; }
    .opt.on { border-color:var(--accent); background:#e7f5ef; }
    button.primary, button.secondary { border:0; border-radius:10px; padding:10px 14px; font-weight:700; cursor:pointer; }
    button.primary { background:var(--accent); color:#fff; }
    button.secondary { background:#e7eef0; color:var(--ink); }
    .row { display:flex; flex-wrap:wrap; gap:8px; margin-top:12px; }
    input[type=text] { width:100%; padding:10px 12px; border-radius:10px; border:1px solid var(--line); font-size:1rem; }
    .status { min-height:1.4em; color:var(--muted); }
    iframe { width:100%; height:280px; border:0; border-radius:12px; background:#fff; }
    a { color:var(--accent); }
    [hidden] { display:none !important; }
  </style>
</head>
<body>
  <main>
    <h1>每日一题</h1>
    <p class="lead">今天只做这一道。先看一步，再做一个小动作。大约 8 到 12 分钟。</p>
    <p class="status" id="status">正在准备今天的题目…</p>

    <section class="card" id="watchCard" hidden>
      <p class="kicker">1 · 看一步</p>
      <h2 id="watchTitle" style="margin:0 0 8px;font-size:1.1rem;">先读题</h2>
      <p class="rich" id="watchCaption"></p>
      <iframe id="watchFrame" title="审题动画" hidden></iframe>
      <div class="row"><button type="button" class="primary" id="btnWatched">看完了，开始做</button></div>
    </section>

    <section class="card" id="doCard" hidden>
      <p class="kicker">2 · 做一个动作</p>
      <div class="rich" id="stem"></div>
      <div id="options"></div>
      <input id="blank" type="text" placeholder="写下这一步的结果" hidden />
      <div class="row">
        <button type="button" class="secondary" id="btnHint">给我一句提示</button>
        <button type="button" class="primary" id="btnCheck">提交</button>
      </div>
      <p class="rich" id="hint"></p>
    </section>

    <section class="card" id="formulaCard" hidden>
      <p class="kicker">3 · 公式跟着用</p>
      <p id="formulaWhen"></p>
      <p class="rich" id="formulaBody"></p>
      <p class="rich" id="formulaExample"></p>
      <div class="row"><button type="button" class="primary" id="btnFormula">我想好了，刚才用的是这条</button></div>
    </section>

    <section class="card" id="nextWatch" hidden>
      <p class="kicker">再看一步</p>
      <h2 id="nextTitle" style="margin:0 0 8px;font-size:1.1rem;">下一步</h2>
      <p class="rich" id="nextCaption"></p>
      <iframe id="nextFrame" title="下一步动画" hidden></iframe>
    </section>

    <section class="card" id="variantCard" hidden>
      <p class="kicker">4 · 换数字再做</p>
      <p class="lead">方法不变，只换数字。做对就可以结束。</p>
      <div class="rich" id="variantStem"></div>
      <div id="variantOptions"></div>
      <input id="variantBlank" type="text" placeholder="写下这一步的结果" hidden />
      <div class="row">
        <button type="button" class="secondary" id="btnVariant">换数字再做</button>
        <button type="button" class="primary" id="btnVariantCheck" hidden>提交变式</button>
      </div>
    </section>

    <section class="card" id="doneCard" hidden>
      <p class="kicker">今天完成</p>
      <p>这几分钟做完了。可以停。</p>
      <p><a href="/practice">按知识点再练</a></p>
    </section>
  </main>
  <script src="/vendor/katex/katex.min.js"></script>
  <script>
    const statusEl = document.getElementById("status");
    let daily = null;
    let hintLevel = 0;
    let picked = "";
    let variantPicked = "";

    function renderMath(el, text) {
      el.textContent = "";
      const source = String(text || "");
      const re = /\$\$([\s\S]+?)\$\$|\$([^$]+)\$/g;
      let last = 0;
      let match;
      while ((match = re.exec(source))) {
        if (match.index > last) el.appendChild(document.createTextNode(source.slice(last, match.index)));
        const node = document.createElement("span");
        const tex = (match[1] || match[2] || "").trim();
        if (window.katex) window.katex.render(tex, node, { throwOnError: false, displayMode: Boolean(match[1]) });
        else node.textContent = tex;
        el.appendChild(node);
        last = match.index + match[0].length;
      }
      if (last < source.length) el.appendChild(document.createTextNode(source.slice(last)));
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

    async function loadDaily() {
      const res = await fetch("/api/daily", { cache: "no-store" });
      const data = await readJson(res);
      if (!res.ok || !data.ok) throw new Error(data.message || data.detail || "今日题目没有准备好");
      daily = data;
      const watch = data.watch || {};
      document.getElementById("watchTitle").textContent = watch.title || "先读题";
      renderMath(document.getElementById("watchCaption"), watch.caption || "");
      if (watch.href) {
        const frame = document.getElementById("watchFrame");
        frame.hidden = false;
        frame.src = watch.href;
      }
      document.getElementById("watchCard").hidden = false;
      const reason = data.reason === "recent_miss" ? "按最近错过的知识点选出。" : "按今天的日期从已标注知识点的题目里选出。";
      statusEl.textContent = (data.day || "") + " · " + reason;
    }

    document.getElementById("btnWatched").addEventListener("click", function () {
      const q = daily.question || {};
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
      document.getElementById("btnWatched").disabled = true;
    });

    document.getElementById("btnHint").addEventListener("click", async function () {
      hintLevel = Math.min(3, hintLevel + 1);
      const res = await fetch("/api/daily/hint?level=" + hintLevel + "&question_id=" + encodeURIComponent(daily.question.id));
      const data = await readJson(res);
      if (!res.ok) { statusEl.textContent = data.detail || "提示读取失败"; return; }
      renderMath(document.getElementById("hint"), data.hint || "");
      this.textContent = hintLevel >= 3 ? "已经是完整详解" : "再给下一步";
      this.disabled = hintLevel >= 3;
    });

    document.getElementById("btnCheck").addEventListener("click", async function () {
      const answer = (daily.question.options || []).length ? picked : document.getElementById("blank").value;
      const res = await fetch("/api/daily/check", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question_id: daily.question.id, answer: answer }),
      });
      const data = await readJson(res);
      if (!res.ok) { statusEl.textContent = data.detail || "提交失败"; return; }
      if (!data.correct) {
        statusEl.textContent = "还不对。可以再要一句提示，或再试一次。";
        return;
      }
      statusEl.textContent = "这一步对了。";
      const formula = daily.formula || {};
      document.getElementById("formulaWhen").textContent = formula.when || "";
      renderMath(document.getElementById("formulaBody"), formula.formula ? ("$" + formula.formula + "$") : "这题用的是上面这条知识。");
      renderMath(document.getElementById("formulaExample"), formula.example ? ("这一步可以这样想：" + formula.example) : "");
      document.getElementById("formulaCard").hidden = false;
    });

    document.getElementById("btnFormula").addEventListener("click", function () {
      document.getElementById("variantCard").hidden = false;
      this.disabled = true;
    });

    document.getElementById("btnVariant").addEventListener("click", async function () {
      this.disabled = true;
      this.textContent = "正在换数字…";
      try {
        const res = await fetch("/api/daily/variant", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ question_id: daily.question.id }),
        });
        const data = await readJson(res);
        if (!res.ok || !data.supported) throw new Error(data.message || data.detail || "这道题暂时换不出新数字");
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
        statusEl.textContent = err.message + "。原题已经做完，可以结束。";
        document.getElementById("doneCard").hidden = false;
        this.textContent = "换数字再做";
        this.disabled = false;
      }
    });

    document.getElementById("btnVariantCheck").addEventListener("click", async function () {
      const answer = document.getElementById("variantBlank").hidden ? variantPicked : document.getElementById("variantBlank").value;
      const res = await fetch("/api/daily/variant-check", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question_id: daily.question.id, answer: answer }),
      });
      const data = await readJson(res);
      if (!res.ok) { statusEl.textContent = data.detail || "提交失败"; return; }
      if (!data.correct) {
        const next = (daily.watch && daily.watch.next) || {};
        document.getElementById("nextTitle").textContent = next.title || "再看下一步";
        renderMath(document.getElementById("nextCaption"), next.caption || "看完这一步，再做一次。");
        const frame = document.getElementById("nextFrame");
        if (next.href) {
          frame.hidden = false;
          frame.src = next.href;
        }
        document.getElementById("nextWatch").hidden = false;
        statusEl.textContent = "变式还不对。先看下一步，方法没变，再试一次。";
        return;
      }
      statusEl.textContent = "变式也对了。";
      document.getElementById("doneCard").hidden = false;
    });

    loadDaily().catch(function (err) { statusEl.textContent = err.message; });
  </script>
</body>
</html>
"""


def page_html() -> str:
    return PAGE_HTML
