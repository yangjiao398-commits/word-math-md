"""Student weekly summary page."""

PAGE_HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>我的一周</title>
  <style>
    :root { --bg:#eef4f1; --ink:#1c2830; --muted:#5d6d78; --line:#d5e0e4; --accent:#0f7b5a; --card:#fff; }
    * { box-sizing: border-box; }
    body { margin:0; color:var(--ink); background:linear-gradient(180deg,#dceee6 0%, var(--bg) 220px); font-family:"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif; }
    main { max-width:760px; margin:0 auto; padding:28px 18px 64px; }
    h1 { margin:0 0 6px; font-size:1.7rem; }
    .lead { color:var(--muted); margin:0 0 18px; line-height:1.6; }
    .card { background:var(--card); border:1px solid var(--line); border-radius:16px; padding:16px; margin:0 0 12px; }
    .kicker { color:var(--accent); font-weight:700; font-size:.82rem; margin:0 0 8px; }
    .stats { display:grid; grid-template-columns:repeat(3, minmax(0,1fr)); gap:10px; margin:0 0 12px; }
    .stat { background:var(--card); border:1px solid var(--line); border-radius:16px; padding:12px; }
    .stat b { display:block; font-size:1.4rem; margin-top:4px; }
    .stat span { color:var(--muted); font-size:.82rem; }
    a { color:var(--accent); }
    @media (max-width:720px) { .stats { grid-template-columns:1fr; } }
  </style>
</head>
<body>
  <main>
    <h1>我的一周</h1>
    <p class="lead">只看自己这周做成了什么，以及下周先补哪一块。</p>
    <p class="lead" id="status">正在读取本周记录…</p>
    <div class="stats" id="stats" hidden></div>
    <section class="card"><p class="kicker">已经较稳的知识点</p><div id="improved"></div></section>
    <section class="card"><p class="kicker">下周先补</p><p class="lead" id="next" style="margin:0;"></p></section>
    <p><a href="/today">今日学习</a> · <a href="/weekly">家长周报</a> · <a href="/">返回首页</a></p>
  </main>
  <script>
    function studentId() {
      return localStorage.getItem("learn-student-id") || localStorage.getItem("formula-student-id") || "local";
    }
    fetch("/api/student-weekly?student_id=" + encodeURIComponent(studentId()), { cache: "no-store" })
      .then(function (res) { return res.json(); })
      .then(function (data) {
        document.getElementById("status").textContent = (data.from || "") + " 至 " + (data.to || "") + "。" + ((data.summary || []).join("；"));
        const stats = document.getElementById("stats");
        stats.hidden = false;
        stats.innerHTML = [
          ["独立做对", data.independent_count || 0],
          ["较稳知识点", (data.improved || []).length],
          ["拿掉的错题", data.cleared_count || 0]
        ].map(function (item) {
          return '<div class="stat"><span>' + item[0] + '</span><b>' + item[1] + '</b></div>';
        }).join("");
        const holder = document.getElementById("improved");
        const rows = data.improved || [];
        holder.textContent = rows.length ? "" : "这周还没有新的较稳知识点。";
        rows.forEach(function (item) {
          const p = document.createElement("p");
          p.textContent = (item.label || item.code) + " · 较稳";
          holder.appendChild(p);
        });
        document.getElementById("next").textContent = data.next_label
          ? ("下周先补 " + data.next_label + "。")
          : "下周继续按今日学习推进即可。";
      })
      .catch(function (err) { document.getElementById("status").textContent = err.message; });
  </script>
</body>
</html>
"""


def page_html() -> str:
    return PAGE_HTML
