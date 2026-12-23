"""Standalone page for maintaining the knowledge-point catalog."""

from __future__ import annotations

PAGE_HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>知识点维护 · word-math-md</title>
  <style>
    :root {
      --bg: #0f1419; --panel: #1a222c; --ink: #e8eef5; --muted: #8b9aab;
      --accent: #3d9cf0; --line: #2a3542;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0; min-height: 100vh; color: var(--ink);
      font-family: "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
      background:
        radial-gradient(900px 500px at 10% -10%, #1c3a5a 0%, transparent 55%),
        radial-gradient(700px 400px at 100% 0%, #243048 0%, transparent 50%),
        var(--bg);
    }
    main { max-width: 1080px; margin: 0 auto; padding: 48px 20px 80px; }
    h1 { font-size: clamp(1.6rem, 3vw, 2.1rem); margin: 0 0 8px; font-weight: 650; }
    .brand { color: var(--accent); font-weight: 700; }
    p.lead { color: var(--muted); margin: 0 0 22px; line-height: 1.6; }
    a { color: var(--accent); }
    .panel {
      background: color-mix(in srgb, var(--panel) 88%, black);
      border: 1px solid var(--line); border-radius: 14px; padding: 18px 18px 14px;
      margin-bottom: 16px;
    }
    label { display: block; font-size: 0.85rem; color: var(--muted); margin: 12px 0 6px; }
    input[type=text], textarea {
      width: 100%; padding: 10px 12px; border-radius: 8px;
      border: 1px solid var(--line); background: #12181f; color: var(--ink);
    }
    textarea { min-height: 140px; resize: vertical; font-family: inherit; }
    .row { display: grid; grid-template-columns: 120px 1fr 1fr 1fr auto; gap: 10px; align-items: end; }
    @media (max-width: 900px) { .row { grid-template-columns: 1fr; } }
    button {
      padding: 10px 16px; border: 0; border-radius: 10px;
      background: linear-gradient(135deg, #3d9cf0, #2a7fd4); color: white;
      font-weight: 600; cursor: pointer;
    }
    button.secondary { background: #243140; border: 1px solid var(--line); }
    button.danger { background: #5a2a2a; border: 1px solid #7a3a3a; }
    button:disabled { opacity: 0.6; cursor: wait; }
    #status { color: #c5d0dc; font-size: 0.92rem; margin: 8px 0 0; min-height: 1.4em; }
    #cwProgress {
      position: fixed; inset: 0; z-index: 90;
      display: flex; align-items: center; justify-content: center;
      background: rgba(0, 0, 0, 0.55);
    }
    #cwProgress[hidden] { display: none !important; }
    .cw-progress-card {
      width: min(480px, 92vw); background: #1a222c; color: #e8eef5;
      border: 1px solid #2a3542; border-radius: 14px; padding: 18px 18px 16px;
    }
    .cw-progress-card h3 { margin: 0 0 8px; font-size: 1.05rem; }
    #cwProgressText { margin: 0 0 10px; color: #d7e4f2; line-height: 1.5; }
    #cwProgressPercent { margin: 8px 0 0; color: #9ecbff; font-weight: 650; }
    .cw-bar {
      height: 14px; border-radius: 999px; overflow: hidden;
      background: #12181f; border: 1px solid var(--line);
    }
    .cw-bar > div {
      height: 100%; width: 0; border-radius: inherit;
      background: linear-gradient(90deg, #3d9cf0, #67c08a);
      transition: width .35s ease;
    }
    table { width: 100%; border-collapse: collapse; font-size: 0.9rem; }
    th, td { border-bottom: 1px solid var(--line); padding: 8px 10px; text-align: left; vertical-align: top; }
    th { color: #9ecbff; font-weight: 600; }
    .muted { color: var(--muted); }
    .actions { display: flex; gap: 8px; flex-wrap: wrap; }
    .actions button { padding: 6px 10px; font-size: 0.8rem; width: auto; }
    #filter { margin-bottom: 10px; }
    input[type=file] {
      width: 100%; padding: 8px; border-radius: 8px;
      border: 1px solid var(--line); background: #12181f; color: var(--ink);
    }
  </style>
  <link rel="stylesheet" href="/static/knowledge-courseware.css?v=2"/>
</head>
<body>
  <main>
    <div class="brand">word-math-md</div>
    <h1>高中数学知识点维护</h1>
    <p class="lead">
      知识点字典在 <code>knowledge_points</code>：编号、学期、大类、小类。
      每个知识点可上传多份本地 <strong>PPT/PPTX</strong> 课件，上传后会转成 <strong>PDF</strong> 保存。文件在 Supabase Storage，元数据在
      <code>knowledge_point_courseware</code>。浏览和下载都使用 PDF。
      给题目勾选后才写入关联表 <code>question_knowledge_points</code>。
      已经做好平面演示的知识点，在该行可以打开<strong>动画演示</strong>。
      <a href="/">返回转换首页</a>
      · <a href="/practice">知识点专项训练</a>
    </p>

    <section class="panel">
      <h2 style="margin:0 0 8px;font-size:1.05rem;">导入高中课标目录</h2>
      <p class="muted">写入高一至高三共 89 条（已存在的编号会更新学期/大类/小类）。</p>
      <button type="button" id="btnSeed">导入课标知识点</button>
    </section>

    <section class="panel">
      <h2 style="margin:0 0 8px;font-size:1.05rem;">单条录入</h2>
      <div class="row">
        <div>
          <label>编号</label>
          <input type="text" id="code" placeholder="如 1.1" />
        </div>
        <div>
          <label>学期</label>
          <input type="text" id="semester" placeholder="如 高一上（必修第一册）" />
        </div>
        <div>
          <label>知识点大类</label>
          <input type="text" id="major" placeholder="如 集合与常用逻辑用语" />
        </div>
        <div>
          <label>知识点小类</label>
          <input type="text" id="minor" placeholder="如 集合的概念与表示" />
        </div>
        <button type="button" id="btnAdd">保存</button>
      </div>
    </section>

    <section class="panel">
      <h2 style="margin:0 0 8px;font-size:1.05rem;">批量录入</h2>
      <label>每行一条：编号 + 空格 + 小类描述</label>
      <textarea id="bulk" placeholder="1.1 集合的概念与表示&#10;1.2 集合间的基本关系"></textarea>
      <div style="margin-top:10px">
        <button type="button" id="btnBulk">批量写入</button>
      </div>
    </section>

    <section class="panel">
      <h2 style="margin:0 0 8px;font-size:1.05rem;">已有知识点</h2>
      <input type="text" id="filter" placeholder="按编号或描述筛选" />
      <div id="tableWrap">加载中…</div>
    </section>
    <p id="status"></p>
    <input type="file" id="cwFile" accept=".ppt,.pptx,application/vnd.ms-powerpoint,application/vnd.openxmlformats-officedocument.presentationml.presentation" hidden />
  </main>
  <div id="cwProgress" hidden>
    <div class="cw-progress-card" role="dialog" aria-labelledby="cwProgressTitle">
      <h3 id="cwProgressTitle">正在处理课件</h3>
      <p id="cwProgressText">准备上传…</p>
      <div class="cw-bar" aria-hidden="true"><div id="cwProgressFill"></div></div>
      <p id="cwProgressPercent">0%</p>
    </div>
  </div>
  <script>
    const status = document.getElementById('status');
    const tableWrap = document.getElementById('tableWrap');
    const cwFile = document.getElementById('cwFile');
    let rows = [];
    let lessonsByCode = {};
    let cwUploadCode = '';
    function esc(s) {
      return String(s ?? '').replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
    }
    async function readJson(res) {
      const raw = await res.text();
      try { return JSON.parse(raw); }
      catch (e) { throw new Error(raw.slice(0, 180) || '接口未返回 JSON'); }
    }
    function setStatus(msg) { status.textContent = msg || ''; }
    function renderTable() {
      const q = document.getElementById('filter').value.trim().toLowerCase();
      const shown = rows.filter(r => {
        if (!q) return true;
        const blob = [r.code, r.semester, r.major_category, r.minor_category, r.description]
          .join(' ').toLowerCase();
        return blob.includes(q);
      });
      if (!shown.length) {
        tableWrap.innerHTML = '<p class="muted">没有匹配的知识点。</p>';
        return;
      }
      tableWrap.innerHTML = '<table><thead><tr><th>编号</th><th>学期</th><th>大类</th><th>小类</th><th>动画</th><th>引用</th><th>课件</th><th></th></tr></thead><tbody>' +
        shown.map(r => {
          const lessons = lessonsByCode[r.code] || [];
          const anim = lessons.length
            ? '<button type="button" class="secondary" data-anim>动画演示</button>'
            : '<span class="muted">—</span>';
          return '<tr data-code="' + esc(r.code) + '"><td>' + esc(r.code) +
          '</td><td>' + esc(r.semester || '') + '</td><td>' + esc(r.major_category || '') +
          '</td><td>' + esc(r.minor_category || '') +
          '</td><td class="actions">' + anim +
          '</td><td>' + esc(r.question_count || 0) +
          '</td><td class="actions">' + esc(r.courseware_count || 0) +
          ' <button type="button" class="secondary" data-cw-view>浏览</button>' +
          ' <button type="button" class="secondary" data-cw-upload>上传</button></td><td class="actions">' +
          '<button type="button" class="secondary" data-edit>修改</button>' +
          '<button type="button" class="danger" data-del>删除</button></td></tr>';
        }).join('') + '</tbody></table>';
    }
    async function loadLessons() {
      try {
        const res = await fetch('/static/scenes/plane-lessons.json?v=3');
        if (!res.ok) return;
        const data = await res.json();
        lessonsByCode = data && typeof data === 'object' ? data : {};
      } catch (e) {
        lessonsByCode = {};
      }
    }
    function setProgress(percent, message) {
      const box = document.getElementById('cwProgress');
      const text = document.getElementById('cwProgressText');
      const fill = document.getElementById('cwProgressFill');
      const percentEl = document.getElementById('cwProgressPercent');
      if (!box || !text || !fill) return;
      const value = Math.max(0, Math.min(100, Number(percent) || 0));
      box.hidden = false;
      text.textContent = message || ('进度 ' + value + '%');
      fill.style.width = value + '%';
      if (percentEl) percentEl.textContent = value + '%';
    }
    function hideProgress() {
      const box = document.getElementById('cwProgress');
      if (box) box.hidden = true;
    }
    async function reload(options) {
      const quiet = !!(options && options.quiet);
      if (!quiet) tableWrap.textContent = '加载中…';
      const lessonsPromise = loadLessons();
      const res = await fetch('/api/exam-bank/knowledge-points?with_usage=1');
      const data = await readJson(res);
      await lessonsPromise;
      if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
      rows = data.knowledge_points || [];
      renderTable();
      if (!quiet) setStatus('共 ' + rows.length + ' 条知识点。');
    }
    function sleep(ms) { return new Promise((resolve) => setTimeout(resolve, ms)); }
    async function waitForCoursewareJob(jobId) {
      for (let i = 0; i < 160; i += 1) {
        const res = await fetch('/api/exam-bank/knowledge-courseware/jobs/' + encodeURIComponent(jobId));
        const data = await readJson(res);
        if (!res.ok && data.stage !== 'error') throw new Error(data.detail || data.message || '查询转换进度失败');
        setProgress(data.percent, data.message || '正在处理课件…');
        if (data.stage === 'done') return data;
        if (data.stage === 'error') throw new Error(data.message || data.error || '课件转换失败');
        await sleep(800);
      }
      throw new Error('转换时间过长，请稍后点「浏览」查看是否已经生成 PDF。');
    }
    function uploadCoursewareFile(code, file, title) {
      return new Promise((resolve, reject) => {
        const xhr = new XMLHttpRequest();
        const fd = new FormData();
        fd.append('file', file);
        fd.append('title', title);
        xhr.open('POST', '/api/exam-bank/knowledge-points/' + encodeURIComponent(code) + '/courseware');
        xhr.upload.onprogress = (ev) => {
          if (!ev.lengthComputable) {
            setProgress(8, '正在上传 ' + file.name + ' …');
            return;
          }
          const pct = Math.max(1, Math.min(30, Math.round(ev.loaded / ev.total * 30)));
          setProgress(pct, '正在上传 PPT：' + pct + '%');
        };
        xhr.onerror = () => reject(new Error('上传中断，请检查网络后重试。'));
        xhr.onload = () => {
          let data = {};
          try { data = JSON.parse(xhr.responseText || '{}'); }
          catch (err) { reject(new Error((xhr.responseText || '接口未返回 JSON').slice(0, 180))); return; }
          if (xhr.status < 200 || xhr.status >= 300) {
            reject(new Error(data.detail || data.message || '上传失败'));
            return;
          }
          resolve(data);
        };
        setProgress(1, '开始上传 ' + file.name);
        xhr.send(fd);
      });
    }
    document.getElementById('filter').addEventListener('input', renderTable);
    document.getElementById('btnAdd').addEventListener('click', async () => {
      const code = document.getElementById('code').value.trim();
      const semester = document.getElementById('semester').value.trim();
      const major_category = document.getElementById('major').value.trim();
      const minor_category = document.getElementById('minor').value.trim();
      try {
        const res = await fetch('/api/exam-bank/knowledge-points', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ code, semester, major_category, minor_category }),
        });
        const data = await readJson(res);
        if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
        ['code','semester','major','minor'].forEach(id => document.getElementById(id).value = '');
        await reload();
        setStatus('已保存 ' + code + '。');
      } catch (err) {
        setStatus('保存失败: ' + err.message);
      }
    });
    document.getElementById('btnSeed').addEventListener('click', async () => {
      if (!confirm('导入高中课标 89 条知识点？已有编号会被更新。')) return;
      try {
        const res = await fetch('/api/exam-bank/knowledge-points/seed-gaokao', { method: 'POST' });
        const data = await readJson(res);
        if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
        await reload();
        setStatus('课标导入完成：新增 ' + data.inserted + '，更新 ' + data.updated + '。');
      } catch (err) {
        setStatus('课标导入失败: ' + err.message);
      }
    });
    document.getElementById('btnBulk').addEventListener('click', async () => {
      const text = document.getElementById('bulk').value;
      try {
        const res = await fetch('/api/exam-bank/knowledge-points/bulk', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ text }),
        });
        const data = await readJson(res);
        if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
        document.getElementById('bulk').value = '';
        await reload();
        setStatus('批量完成：新增 ' + data.inserted + '，更新 ' + data.updated + '。');
      } catch (err) {
        setStatus('批量失败: ' + err.message);
      }
    });
    cwFile.addEventListener('change', async () => {
      const file = cwFile.files && cwFile.files[0];
      const code = cwUploadCode;
      cwUploadCode = '';
      if (!file || !code) {
        if (file && !code) alert('没有选中知识点，请重新点击该行的「上传」。');
        cwFile.value = '';
        return;
      }
      const defaultTitle = file.name.replace(/\.(pptx?)$/i, '');
      const title = prompt('课件显示名称（取消则使用文件名）', defaultTitle);
      const chosen = title == null ? defaultTitle : (title.trim() || defaultTitle);
      setStatus('正在处理「' + file.name + '」。上传和转换完成前请不要离开本页。');
      try {
        const started = await uploadCoursewareFile(code, file, chosen);
        if (!started.job_id) throw new Error('没有拿到转换任务编号。');
        setProgress(32, '课件已上传，正在转换为 PDF…');
        const job = await waitForCoursewareJob(started.job_id);
        await reload({ quiet: true });
        const saved = job.courseware || {};
        setStatus('已生成 PDF「' + (saved.filename || file.name) + '」，知识点 ' + code + ' 可以浏览。');
        setProgress(100, 'PDF 已生成，正在打开预览。');
        if (window.KnowledgeCourseware) {
          await window.KnowledgeCourseware.openForCodes([code], code + ' · PDF 课件', { manage: true });
        }
        hideProgress();
      } catch (err) {
        setStatus('上传失败: ' + err.message);
        setProgress(100, '失败：' + err.message);
        alert('上传失败: ' + err.message);
      } finally {
        cwFile.value = '';
      }
    });
    tableWrap.addEventListener('click', async (ev) => {
      const tr = ev.target.closest('tr[data-code]');
      if (!tr) return;
      const code = tr.getAttribute('data-code');
      const row = rows.find(r => r.code === code);
      if (ev.target.closest('[data-cw-upload]')) {
        cwUploadCode = code;
        cwFile.value = '';
        cwFile.click();
        return;
      }
      if (ev.target.closest('[data-anim]')) {
        const lessons = lessonsByCode[code] || [];
        if (!window.KnowledgeAnimations) {
          setStatus('动画脚本没有加载，请刷新本页后再点「动画演示」。');
          return;
        }
        if (!lessons.length) {
          setStatus('知识点 ' + code + ' 还没有动画。');
          return;
        }
        window.KnowledgeAnimations.open(code, lessons);
        setStatus('已打开知识点 ' + code + ' 的动画演示。');
        return;
      }
      if (ev.target.closest('[data-cw-view]')) {
        if (window.KnowledgeCourseware) {
          window.KnowledgeCourseware.openForCodes([code], code + ' · PDF 课件', { manage: true }).catch(err => {
            setStatus('浏览失败: ' + err.message);
          });
        }
        return;
      }
      if (ev.target.closest('[data-edit]')) {
        const semester = prompt('学期', row ? (row.semester || '') : '');
        if (semester == null) return;
        const major_category = prompt('知识点大类', row ? (row.major_category || '') : '');
        if (major_category == null) return;
        const minor_category = prompt('知识点小类', row ? (row.minor_category || row.description || '') : '');
        if (minor_category == null) return;
        try {
          const res = await fetch('/api/exam-bank/knowledge-points/' + encodeURIComponent(code), {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ semester, major_category, minor_category }),
          });
          const data = await readJson(res);
          if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
          await reload();
          setStatus('已更新 ' + code + '。');
        } catch (err) {
          setStatus('更新失败: ' + err.message);
        }
      }
      if (ev.target.closest('[data-del]')) {
        if (!confirm('确定删除知识点 ' + code + '？已被题目引用的不能删。')) return;
        try {
          const res = await fetch('/api/exam-bank/knowledge-points/' + encodeURIComponent(code), {
            method: 'DELETE',
          });
          const data = await readJson(res);
          if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
          await reload();
          setStatus('已删除 ' + code + '。');
        } catch (err) {
          setStatus('删除失败: ' + err.message);
        }
      }
    });
    reload().catch(err => {
      tableWrap.innerHTML = '<p>加载失败: ' + esc(err.message) + '</p>';
    });
  </script>
  <script src="/static/knowledge-animations.js?v=2"></script>
  <script src="/static/knowledge-courseware.js?v=8"></script>
</body>
</html>
"""


def page_html() -> str:
    return PAGE_HTML
