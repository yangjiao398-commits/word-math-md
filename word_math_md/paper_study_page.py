"""Study one paper question with the daily coach flow."""

PAGE_HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>看懂这一题</title>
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
    input[type=text] { width:100%; padding:10px 12px; border-radius:10px; border:1px solid var(--line); font-size:1rem; }
    a { color:var(--accent); }
    iframe { width:100%; height:280px; border:0; border-radius:12px; }
    [hidden] { display:none !important; }
  </style>
</head>
<body>
  <main>
    <h1>看懂这一题</h1>
    <p class="lead">先自己做。做错后再逐步对照详解，然后做变式。卡住以后再打开动画或课件。</p>
    <p class="lead" id="status">正在准备这道题…</p>
    <section class="card" id="quizCard" hidden>
      <p class="kicker" id="progress">先自己做</p>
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
      <div id="helpBox" hidden>
        <p class="kicker">卡住以后再看</p>
        <div id="helpLinks"></div>
        <iframe id="scene" hidden></iframe>
      </div>
      <div class="rich" id="variantStem"></div>
    </section>
    <p><a href="/">返回首页</a></p>
  </main>
  <script src="/vendor/katex/katex.min.js"></script>
  <script src="/static/stem-render.js"></script>
  <script>
    const params = new URLSearchParams(location.search);
    let daily = null;
    let picked = "";
    function studentId() {
      let id = localStorage.getItem("learn-student-id") || localStorage.getItem("formula-student-id") || "";
      if (!id) id = "s-" + Math.random().toString(36).slice(2) + Date.now().toString(36);
      localStorage.setItem("learn-student-id", id);
      return id;
    }
    async function readJson(res) {
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || data.message || "请求失败");
      return data;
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
    function showQuiz() {
      document.getElementById("quizCard").hidden = false;
      const q = daily.question || {};
      const stemEl = document.getElementById("stem");
      if (q.stem_html) stemEl.innerHTML = q.stem_html;
      else renderMath(stemEl, q.stem_md || "");
      const holder = document.getElementById("options");
      holder.textContent = "";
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
      document.getElementById("btnCheck").hidden = coach.phase && coach.phase !== "answering";
      document.getElementById("btnVariant").hidden = coach.phase !== "variant";
      const steps = document.getElementById("stepList");
      steps.textContent = "";
      (coach.steps || []).forEach(function (step, index) {
        const p = document.createElement("p");
        p.textContent = (index + 1) + ". " + (step.reveal || step.action || "");
        steps.appendChild(p);
        if (step.scene_href) {
          document.getElementById("helpBox").hidden = false;
          document.getElementById("scene").hidden = false;
          document.getElementById("scene").src = step.scene_href;
        }
      });
      const help = daily.help || {};
      if ((coach.steps || []).length || help.formulas) {
        document.getElementById("helpBox").hidden = coach.phase === "answering";
        const links = document.getElementById("helpLinks");
        links.textContent = "";
        (help.formulas || []).forEach(function (item) {
          const p = document.createElement("p");
          p.textContent = "公式：" + (item.title || "");
          links.appendChild(p);
        });
        (help.courseware || []).forEach(function (item) {
          const a = document.createElement("a");
          a.href = item.office_view_url || item.public_url || "#";
          a.target = "_blank";
          a.textContent = "课件：" + (item.title || item.filename || "知识点课件");
          links.appendChild(a);
          links.appendChild(document.createElement("br"));
        });
      }
      if (daily.variant && daily.variant.stem_md) {
        renderMath(document.getElementById("variantStem"), daily.variant.stem_md);
        document.getElementById("btnVariantCheck").hidden = false;
      }
      document.getElementById("status").textContent = coach.message || daily.message || "";
    }
    async function start() {
      const questionId = params.get("question_id") || "";
      if (!questionId) throw new Error("请从试卷里点进一道题。");
      const res = await fetch("/api/paper-study/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ student_id: studentId(), question_id: questionId })
      });
      daily = await readJson(res);
      showQuiz();
    }
    document.getElementById("btnCheck").addEventListener("click", async function () {
      const answer = picked || document.getElementById("blank").value;
      daily = await readJson(await fetch("/api/daily/check", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: daily.session_id, question_id: daily.question.id, answer: answer })
      }));
      showQuiz();
    });
    document.getElementById("btnHint").addEventListener("click", async function () {
      const data = await readJson(await fetch("/api/daily/hint?session_id=" + encodeURIComponent(daily.session_id) + "&question_id=" + encodeURIComponent(daily.question.id)));
      document.getElementById("hint").textContent = data.hint || "";
    });
    document.getElementById("btnVariant").addEventListener("click", async function () {
      daily = Object.assign(daily, await readJson(await fetch("/api/daily/variant", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: daily.session_id, question_id: daily.question.id })
      })));
      showQuiz();
    });
    document.getElementById("btnVariantCheck").addEventListener("click", async function () {
      daily = await readJson(await fetch("/api/daily/variant-check", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: daily.session_id, question_id: daily.question.id, answer: picked || document.getElementById("blank").value })
      }));
      showQuiz();
    });
    start().catch(function (err) { document.getElementById("status").textContent = err.message; });
  </script>
</body>
</html>
"""


def page_html() -> str:
    return PAGE_HTML
