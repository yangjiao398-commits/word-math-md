"""Parent weekly report page."""

PAGE_HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>家长周报</title>
  <style>
    :root { --bg:#f4f7f6; --ink:#1c2830; --muted:#5d6d78; --line:#d5e0e4; --accent:#0f7b5a; --card:#fff; }
    * { box-sizing: border-box; }
    body { margin:0; color:var(--ink); background:var(--bg); font-family:"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif; }
    main { max-width:760px; margin:0 auto; padding:28px 18px 64px; }
    h1 { margin:0 0 6px; font-size:1.7rem; }
    .lead { color:var(--muted); margin:0 0 18px; line-height:1.6; }
    .card { background:var(--card); border:1px solid var(--line); border-radius:16px; padding:16px; margin:0 0 12px; }
    .kicker { color:var(--accent); font-weight:700; font-size:.82rem; margin:0 0 8px; }
    a { color:var(--accent); }
  </style>
</head>
<body>
  <main>
    <h1>家长周报</h1>
    <p class="lead">每周只看三件事：公式还不稳的知识点、看完详解才会的题、已经重做通过的错题。</p>
    <p class="lead" id="status">正在读取本周记录…</p>
    <section class="card"><p class="kicker">公式还不稳</p><div id="formulas"></div></section>
    <section class="card"><p class="kicker">看完详解才会</p><div id="needed"></div></section>
    <section class="card"><p class="kicker">错题已重做通过</p><div id="cleared"></div></section>
    <p><a href="/today">今日学习</a> · <a href="/">返回首页</a></p>
  </main>
  <script>
    function studentId() {
      return localStorage.getItem("learn-student-id") || localStorage.getItem("formula-student-id") || "local";
    }
    function fill(id, rows, empty, render) {
      const holder = document.getElementById(id);
      holder.textContent = "";
      if (!rows.length) {
        holder.textContent = empty;
        return;
      }
      rows.forEach(function (item) {
        const p = document.createElement("p");
        p.textContent = render(item);
        holder.appendChild(p);
      });
    }
    fetch("/api/weekly?student_id=" + encodeURIComponent(studentId()), { cache: "no-store" })
      .then(function (res) { return res.json(); })
      .then(function (data) {
        document.getElementById("status").textContent = (data.from || "") + " 至 " + (data.to || "") + "。" + ((data.summary || []).join("；"));
        fill("formulas", data.weak_formulas || [], "本周没有公式不稳的记录。", function (item) {
          return (item.label || item.code) + " · 默写不正确 " + (item.incorrect || 0) + " 次";
        });
        fill("needed", data.needed_solution || [], "本周没有需要看详解才会的题。", function (item) {
          return (item.knowledge_label || item.knowledge_code || "题目") + " · 看了 " + (item.hint_steps || 0) + " 步";
        });
        fill("cleared", data.cleared_wrong || [], "本周还没有错题重做通过。", function (item) {
          return (item.knowledge_label || item.knowledge_code || "错题") + " 已连续独立做对";
        });
      })
      .catch(function (err) { document.getElementById("status").textContent = err.message; });
  </script>
</body>
</html>
"""


def page_html() -> str:
    return PAGE_HTML
