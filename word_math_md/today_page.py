"""Today learning plan page."""

PAGE_HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>今日学习</title>
  <style>
    :root { --bg:#eef4f1; --ink:#1c2830; --muted:#5d6d78; --line:#d5e0e4; --accent:#0f7b5a; --card:#fff; --soft:#e7f5ef; --warn:#b86b12; --warnsoft:#fff4e5; --formula:#c9842a; }
    * { box-sizing: border-box; }
    body { margin:0; color:var(--ink); background:linear-gradient(180deg,#dceee6 0%, var(--bg) 260px); font-family:"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif; }
    main { max-width:960px; margin:0 auto; padding:28px 18px 64px; }
    h1 { margin:0 0 6px; font-size:1.85rem; letter-spacing:-.02em; }
    h2 { margin:0 0 10px; font-size:1.05rem; }
    .lead { color:var(--muted); margin:0 0 18px; line-height:1.6; }
    .card { background:var(--card); border:1px solid var(--line); border-radius:20px; padding:18px; margin:0 0 12px; box-shadow:0 10px 28px rgba(28,40,48,.05); }
    .kicker { color:var(--accent); font-weight:700; font-size:.82rem; margin:0 0 8px; }
    button.primary, button.secondary { border:0; border-radius:12px; padding:10px 14px; font-weight:700; cursor:pointer; }
    button.primary { background:var(--accent); color:#fff; }
    button.secondary { background:#e7eef0; color:var(--ink); }
    .row { display:flex; flex-wrap:wrap; gap:8px; margin-top:12px; }
    a { color:var(--accent); }
    .hero { display:grid; grid-template-columns:148px 1fr; gap:20px; align-items:center; background:linear-gradient(135deg,#ffffff 0%, #f3fbf7 100%); }
    .ring { width:128px; height:128px; border-radius:50%; display:grid; place-items:center; background:conic-gradient(var(--accent) 0 0, #dce8e3 0); }
    .ring span { width:92px; height:92px; border-radius:50%; background:#fff; display:grid; place-items:center; font-weight:800; font-size:1.25rem; }
    .stats { display:grid; grid-template-columns:repeat(4, minmax(0,1fr)); gap:10px; margin:0 0 12px; }
    .stat { background:var(--card); border:1px solid var(--line); border-radius:16px; padding:12px 14px; }
    .stat b { display:block; font-size:1.4rem; margin-top:4px; letter-spacing:-.03em; }
    .stat span { color:var(--muted); font-size:.82rem; }
    .legend { display:flex; gap:14px; color:var(--muted); font-size:.78rem; margin:0 0 8px; }
    .legend i { display:inline-block; width:10px; height:10px; border-radius:3px; margin-right:6px; }
    .legend .q { background:var(--accent); }
    .legend .f { background:var(--formula); }
    .chart { display:flex; align-items:flex-end; gap:6px; height:148px; padding-top:8px; }
    .bar { flex:1; display:flex; flex-direction:column; align-items:center; justify-content:flex-end; height:100%; gap:4px; }
    .stack { width:100%; max-width:28px; display:flex; flex-direction:column-reverse; justify-content:flex-start; min-height:4px; }
    .stack b, .stack em { display:block; width:100%; }
    .stack b { background:linear-gradient(180deg,#2aa37a, var(--accent)); border-radius:0 0 4px 4px; }
    .stack em { background:linear-gradient(180deg,#e0a24a, var(--formula)); border-radius:8px 8px 0 0; font-style:normal; }
    .bar small { color:var(--muted); font-size:.68rem; }
    .point { margin:0 0 12px; cursor:pointer; }
    .point header { display:flex; justify-content:space-between; gap:8px; font-size:.92rem; }
    .meta { color:var(--muted); font-size:.78rem; margin-top:4px; }
    .track { height:8px; background:#e7eef0; border-radius:99px; overflow:hidden; margin-top:6px; }
    .track b { display:block; height:100%; background:var(--accent); }
    .track.weak b { background:var(--warn); }
    .tag { font-size:.75rem; font-weight:700; border-radius:99px; padding:2px 8px; white-space:nowrap; }
    .tag.weak { background:var(--warnsoft); color:var(--warn); }
    .tag.ok { background:var(--soft); color:var(--accent); }
    .tag.mid { background:#eef2f4; color:var(--muted); }
    .steps { display:grid; gap:12px; }
    .step { display:grid; grid-template-columns:42px 1fr; gap:12px; padding:4px 0; }
    .num { width:42px; height:42px; border-radius:50%; display:grid; place-items:center; background:var(--soft); color:var(--accent); font-weight:800; }
    .step.done .num { background:var(--accent); color:#fff; }
    .done { opacity:.78; }
    .chip { border:1px solid var(--line); background:#fff; color:var(--ink); border-radius:999px; padding:8px 12px; font-weight:700; cursor:pointer; }
    .chip.on { border-color:var(--accent); background:var(--soft); color:var(--accent); }
    .goalbar { height:10px; background:#e7eef0; border-radius:99px; overflow:hidden; margin-top:10px; }
    .goalbar b { display:block; height:100%; background:var(--accent); }
    @media (max-width:720px) {
      .hero, .stats { grid-template-columns:1fr 1fr; }
      .hero { grid-template-columns:1fr; justify-items:center; text-align:center; }
    }
  </style>
</head>
<body>
  <main>
    <h1>今日学习</h1>
    <p class="lead">先看积累和知识点是否均衡。前两件按顺序完成，第三件可以自己选，并给今天定一个小目标。</p>
    <p class="lead" id="status">正在准备今天的任务…</p>
    <section class="card" id="completeCard" hidden>
      <p class="kicker">今天做成了</p>
      <h2 id="completeTitle" style="margin:0 0 8px;">今天的 3 件事做完了。</h2>
      <p class="lead" id="completeText" style="margin:0;"></p>
    </section>
    <section class="card" id="goalCard" hidden>
      <p class="kicker">今天的小目标</p>
      <h2 id="goalTitle" style="margin:0 0 8px;font-size:1.1rem;"></h2>
      <p class="lead" id="goalDetail" style="margin:0;"></p>
      <div class="goalbar"><b id="goalBar" style="width:0%"></b></div>
      <p class="lead" id="goalMessage" style="margin:8px 0 0;"></p>
      <div class="row" id="goalOptions"></div>
    </section>
    <section class="card hero" id="hero" hidden>
      <div class="ring" id="ring"><span id="ringText">0 / 3</span></div>
      <div>
        <p class="kicker" id="heroKicker">今天从这里开始</p>
        <h2 id="heroTitle">准备今日学习</h2>
        <p class="lead" id="heroDetail" style="margin:0;"></p>
        <div class="row">
          <button type="button" class="primary" id="btnStart">开始今日学习</button>
        </div>
      </div>
    </section>
    <div class="stats" id="stats" hidden></div>
    <section class="card" id="trendCard" hidden>
      <p class="kicker">近 14 天学习量</p>
      <p class="legend"><span><i class="q"></i>做题</span><span><i class="f"></i>公式</span></p>
      <div class="chart" id="chart"></div>
    </section>
    <section class="card" id="balanceCard" hidden>
      <p class="kicker">知识点是否均衡</p>
      <p class="lead" id="balanceText" style="margin:0 0 12px;"></p>
      <div class="row" id="balanceActions" style="margin:0 0 14px;"></div>
      <div id="points"></div>
    </section>
    <section class="card" id="choiceCard" hidden>
      <p class="kicker">第三件可以自己选</p>
      <p class="lead" style="margin:0 0 8px;">前两件按顺序完成。第三件从下面选一件。</p>
      <div class="row" id="choices"></div>
    </section>
    <section class="card">
      <p class="kicker">今天的 3 件事</p>
      <div class="steps" id="tasks"></div>
    </section>
    <p><a href="/my-week">我的一周</a> · <a href="/wrong-book">错题本</a> · <a href="/weekly">家长周报</a> · <a href="/">返回首页</a></p>
  </main>
  <script>
    function studentId() {
      let id = localStorage.getItem("learn-student-id") || localStorage.getItem("formula-student-id") || "";
      if (!id) {
        id = "s-" + Math.random().toString(36).slice(2) + Date.now().toString(36);
      }
      localStorage.setItem("learn-student-id", id);
      localStorage.setItem("formula-student-id", id);
      return id;
    }
    function escapeHtml(value) {
      return String(value ?? "").replace(/[&<>"']/g, function (ch) {
        return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch];
      });
    }
    function pct(value) {
      if (value == null || value === "") return "—";
      return Math.round(Number(value) * 100) + "%";
    }
    function drawDashboard(data) {
      const dash = data.dashboard || {};
      const overview = dash.overview || {};
      const done = data.done_count || 0;
      const ring = document.getElementById("ring");
      ring.style.background = "conic-gradient(var(--accent) 0 " + (done / 3 * 360) + "deg, #dce8e3 0)";
      document.getElementById("ringText").textContent = done + " / 3";
      const current = data.current;
      document.getElementById("hero").hidden = false;
      document.getElementById("heroKicker").textContent = current ? ("下一步 · 第 " + current.order + " 件") : "今天的任务已完成";
      document.getElementById("heroTitle").textContent = current ? (current.title || "开始今日学习") : "今天的 3 件事已完成";
      document.getElementById("heroDetail").textContent = current ? (current.detail || "") : ((data.completion || {}).message || "可以看看下面的积累，或去补一个还不够均衡的知识点。");
      const start = document.getElementById("btnStart");
      start.hidden = !current;
      start.onclick = function () { if (current && current.href) location.href = current.href; };
      const stats = document.getElementById("stats");
      stats.hidden = false;
      stats.innerHTML = [
        ["学习天数", overview.study_days || 0],
        ["做过的题", overview.question_count || 0],
        ["独立做对", pct(overview.independent_rate)],
        ["公式正确", pct(overview.formula_rate)],
        ["练过的知识点", overview.knowledge_count || 0],
        ["需加强", overview.weak_count || 0],
        ["待巩固错题", overview.wrong_pending || 0],
        ["已拿掉错题", overview.wrong_cleared || 0]
      ].map(function (item) {
        return '<div class="stat"><span>' + escapeHtml(item[0]) + '</span><b>' + escapeHtml(item[1]) + '</b></div>';
      }).join("");
      const days = dash.days || [];
      const max = Math.max(1, ...days.map(function (item) { return item.total || 0; }));
      const chart = document.getElementById("chart");
      chart.innerHTML = "";
      days.forEach(function (item) {
        const col = document.createElement("div");
        col.className = "bar";
        const questions = item.questions || 0;
        const formulas = item.formulas || 0;
        const qh = questions ? Math.max(4, Math.round(questions / max * 96)) : 0;
        const fh = formulas ? Math.max(4, Math.round(formulas / max * 96)) : 0;
        const empty = (!questions && !formulas) ? "<b style='height:4px;background:#dce8e3;border-radius:4px;'></b>" : "";
        col.innerHTML = "<div class='stack' title='" + escapeHtml(item.day || "") + " · 做题 " + questions + " · 公式 " + formulas + "'>"
          + empty
          + (questions ? "<b style='height:" + qh + "px'></b>" : "")
          + (formulas ? "<em style='height:" + fh + "px'></em>" : "")
          + "</div><small>" + escapeHtml(item.label || "") + "</small>";
        chart.appendChild(col);
      });
      document.getElementById("trendCard").hidden = false;
      const balance = dash.balance || {};
      document.getElementById("balanceText").textContent = balance.message || "";
      const actions = document.getElementById("balanceActions");
      actions.textContent = "";
      if (balance.suggest_code) {
        const go = document.createElement("button");
        go.className = "primary";
        go.textContent = "去补 " + (balance.suggest_label || "这个知识点");
        go.addEventListener("click", function () {
          location.href = "/practice?code=" + encodeURIComponent(balance.suggest_code);
        });
        actions.appendChild(go);
      }
      const holder = document.getElementById("points");
      holder.textContent = "";
      const points = dash.knowledge || [];
      const peak = Math.max(1, ...points.map(function (item) { return (item.attempts || 0) + (item.formula_total || 0); }));
      if (!points.length) {
        holder.innerHTML = '<p class="lead" style="margin:0;">还没有知识点练习记录。</p>';
      }
      points.forEach(function (item) {
        const total = (item.attempts || 0) + (item.formula_total || 0);
        const row = document.createElement("div");
        row.className = "point";
        const tone = item.status === "需加强" ? "weak" : (item.status === "较稳" ? "ok" : "mid");
        row.innerHTML = "<header><span>" + escapeHtml(item.label || item.code || "") + "</span><span class='tag " + tone + "'>" + escapeHtml(item.status || "") + " · " + total + " 次</span></header>"
          + "<div class='meta'>做题 " + (item.attempts || 0) + " · 独立做对 " + pct(item.question_rate) + " · 公式 " + pct(item.formula_rate) + "</div>"
          + "<div class='track" + (item.status === "需加强" ? " weak" : "") + "'><b style='width:" + Math.round(total / peak * 100) + "%'></b></div>";
        row.addEventListener("click", function () {
          if (item.code) location.href = "/practice?code=" + encodeURIComponent(item.code);
        });
        holder.appendChild(row);
      });
      document.getElementById("balanceCard").hidden = false;
    }
    async function loadPlan() {
      const res = await fetch("/api/today?student_id=" + encodeURIComponent(studentId()), { cache: "no-store" });
      const data = await res.json();
      if (!res.ok || !data.ok) throw new Error(data.detail || data.message || "今日任务读取失败");
      document.getElementById("status").textContent = "已完成 " + (data.done_count || 0) + " / 3。 " + (data.message || "");
      drawDashboard(data);
      const completion = data.completion;
      const completeCard = document.getElementById("completeCard");
      completeCard.hidden = !completion;
      if (completion) {
        document.getElementById("completeTitle").textContent = completion.message || "今天的 3 件事做完了。";
        document.getElementById("completeText").textContent = "今天独立做对 " + (completion.independent_today || 0) + " 道，拿掉 " + (completion.cleared_today || 0) + " 道错题。"
          + (completion.goal_done ? " 小目标也完成了。" : "")
          + (completion.tomorrow ? " 明天建议先补 " + completion.tomorrow + "。" : "");
      }
      const goal = data.goal || {};
      document.getElementById("goalCard").hidden = !goal.id;
      document.getElementById("goalTitle").textContent = goal.title || "";
      document.getElementById("goalDetail").textContent = goal.detail || "";
      document.getElementById("goalMessage").textContent = goal.message || "";
      const target = Math.max(1, Number(goal.target || 1));
      document.getElementById("goalBar").style.width = Math.round(((goal.progress || 0) / target) * 100) + "%";
      const goalOptions = document.getElementById("goalOptions");
      goalOptions.textContent = "";
      (goal.options || []).forEach(function (item) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "chip" + (item.id === goal.id ? " on" : "");
        btn.textContent = item.title || "";
        btn.addEventListener("click", async function () {
          const res = await fetch("/api/today/goal", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ student_id: studentId(), goal: item.id })
          });
          const next = await res.json();
          if (!res.ok || !next.ok) {
            document.getElementById("status").textContent = next.detail || next.message || "还不能改今天的小目标";
            return;
          }
          loadPlan().catch(function (err) { document.getElementById("status").textContent = err.message; });
        });
        goalOptions.appendChild(btn);
      });
      const thirdDone = ((data.tasks || [])[2] || {}).done;
      document.getElementById("choiceCard").hidden = Boolean(thirdDone);
      const choices = document.getElementById("choices");
      choices.textContent = "";
      (data.choices || []).forEach(function (item) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "chip" + (item.id === data.choice ? " on" : "");
        btn.textContent = item.title || "";
        btn.title = item.detail || "";
        btn.addEventListener("click", async function () {
          const res = await fetch("/api/today/choose", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ student_id: studentId(), choice: item.id })
          });
          const next = await res.json();
          if (!res.ok || !next.ok) {
            document.getElementById("status").textContent = next.detail || next.message || "还不能改第三件事";
            return;
          }
          loadPlan().catch(function (err) { document.getElementById("status").textContent = err.message; });
        });
        choices.appendChild(btn);
      });
      const holder = document.getElementById("tasks");
      holder.textContent = "";
      (data.tasks || []).forEach(function (task) {
        const card = document.createElement("section");
        card.className = "step" + (task.done ? " done" : "");
        card.innerHTML = '<div class="num">' + (task.done ? "✓" : task.order) + '</div>';
        const body = document.createElement("div");
        body.innerHTML = '<p class="kicker">第 ' + task.order + ' 件' + (task.done ? " · 已完成" : "") + '</p>'
          + '<h2 style="margin:0 0 8px;font-size:1.1rem;">' + escapeHtml(task.title || "") + '</h2>'
          + '<p class="lead" style="margin:0;">' + escapeHtml(task.detail || "") + '</p>';
        const row = document.createElement("div");
        row.className = "row";
        if (!task.done) {
          const go = document.createElement("button");
          go.className = "primary";
          go.textContent = "开始这一件";
          go.addEventListener("click", function () { location.href = task.href; });
          row.appendChild(go);
          const done = document.createElement("button");
          done.className = "secondary";
          done.textContent = "这项做完了";
          done.addEventListener("click", async function () {
            await fetch("/api/today/done", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ student_id: studentId(), task_id: task.id })
            });
            loadPlan().catch(function (err) { document.getElementById("status").textContent = err.message; });
          });
          row.appendChild(done);
        }
        body.appendChild(row);
        card.appendChild(body);
        holder.appendChild(card);
      });
    }
    loadPlan().catch(function (err) { document.getElementById("status").textContent = err.message; });
  </script>
</body>
</html>
"""


def page_html() -> str:
    return PAGE_HTML
