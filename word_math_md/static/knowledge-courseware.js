/* Browse PDF courseware linked to knowledge-point codes. */
(function () {
  function esc(s) {
    return String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  }

  async function readJson(res) {
    const raw = await res.text();
    try {
      return JSON.parse(raw);
    } catch (e) {
      throw new Error(raw.slice(0, 180) || "接口未返回 JSON");
    }
  }

  function formatSize(n) {
    const v = Number(n) || 0;
    if (v < 1024) return v + " B";
    if (v < 1024 * 1024) return (v / 1024).toFixed(1) + " KB";
    return (v / (1024 * 1024)).toFixed(1) + " MB";
  }

  function ensureDialog() {
    let dlg = document.getElementById("cwDialog");
    if (dlg) return dlg;
    dlg = document.createElement("div");
    dlg.id = "cwDialog";
    dlg.hidden = true;
    dlg.style.cssText = "position:fixed;inset:0;z-index:80;display:none;align-items:center;justify-content:center;";
    dlg.innerHTML =
      '<div class="kp-backdrop" id="cwBackdrop"></div>' +
      '<div class="kp-panel cw-panel" role="dialog" aria-labelledby="cwTitle">' +
      '<h3 id="cwTitle">知识点课件</h3>' +
      '<p class="summary" id="cwHint"></p>' +
      '<div class="cw-layout">' +
      '<ul class="cw-list" id="cwList"></ul>' +
      '<div class="cw-view">' +
      '<iframe id="cwFrame" title="PDF 预览"></iframe>' +
      "</div></div>" +
      '<p class="muted" id="cwViewHint" style="margin:10px 0 0">选择左侧课件在线预览 PDF。也可下载 PDF 到本地打开。</p>' +
      '<div class="kp-actions">' +
      '<a id="cwDownload" href="#" target="_blank" rel="noopener">下载当前课件</a>' +
      '<button type="button" class="secondary" id="cwClose">关闭</button>' +
      "</div></div>";
    document.body.appendChild(dlg);
    const backdrop = document.getElementById("cwBackdrop");
    const panel = dlg.querySelector(".cw-panel");
    backdrop.style.cssText = "position:absolute;inset:0;background:rgba(0,0,0,.55);";
    panel.style.cssText =
      "position:relative;z-index:1;width:min(1080px,96vw);max-height:92vh;overflow:auto;" +
      "display:flex;flex-direction:column;background:#1a222c;color:#e8eef5;" +
      "border:1px solid #2a3542;border-radius:14px;padding:16px;";
    const frame = document.getElementById("cwFrame");
    frame.style.cssText = "flex:none;width:100%;height:100%;min-height:0;border:0;border-radius:10px;background:#fff;";
    const view = dlg.querySelector(".cw-view");
    if (view) view.style.cssText = "height:min(62vh,640px);min-height:280px;overflow:hidden;";
    const layout = dlg.querySelector(".cw-layout");
    if (layout) layout.style.maxHeight = "none";
    const list = document.getElementById("cwList");
    if (list) list.style.cssText = "max-height:22vh;overflow:auto;";
    const actions = dlg.querySelector(".kp-actions");
    if (actions) {
      actions.style.cssText = "display:flex;gap:8px;justify-content:flex-end;align-items:center;margin-top:12px;";
    }
    const download = document.getElementById("cwDownload");
    if (download) {
      download.style.cssText = "margin-right:auto;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;";
    }
    const closeBtn = document.getElementById("cwClose");
    if (closeBtn) closeBtn.style.cssText = "flex:none;white-space:nowrap;";
    backdrop.addEventListener("click", close);
    document.getElementById("cwClose").addEventListener("click", close);
    return dlg;
  }

  function close() {
    const dlg = document.getElementById("cwDialog");
    if (!dlg) return;
    dlg.hidden = true;
    dlg.style.display = "none";
    const frame = document.getElementById("cwFrame");
    if (frame) frame.src = "about:blank";
  }

  function showItem(item) {
    const frame = document.getElementById("cwFrame");
    const dl = document.getElementById("cwDownload");
    const hint = document.getElementById("cwViewHint");
    if (!item) {
      if (frame) frame.src = "about:blank";
      if (dl) dl.href = "#";
      return;
    }
    const view = item.preview_url || item.public_url || "";
    if (frame) frame.src = view || "about:blank";
    if (dl) {
      dl.href = item.download_url || item.preview_url || item.public_url || "#";
      dl.textContent = "下载：" + (item.filename || item.title || "课件.pdf");
    }
    if (hint) {
      hint.textContent = view
        ? "正在预览 PDF 课件。若无法显示，请用下方下载链接打开。"
        : "暂无预览地址。";
    }
    document.querySelectorAll(".cw-list li").forEach((li) => {
      li.classList.toggle("active", li.dataset.id === item.id);
    });
  }

  async function deleteItem(id, onDone) {
    if (!confirm("确定删除这份课件？")) return;
    const res = await fetch("/api/exam-bank/knowledge-courseware/" + encodeURIComponent(id), {
      method: "DELETE",
    });
    const data = await readJson(res);
    if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
    if (onDone) onDone();
  }

  async function openForCodes(codes, title, options) {
    options = options || {};
    const cleaned = [...new Set((codes || []).map((c) => String(c || "").trim()).filter(Boolean))];
    if (!cleaned.length) {
      alert("没有关联的知识点编号。");
      return;
    }
    ensureDialog();
    const dlg = document.getElementById("cwDialog");
    const listEl = document.getElementById("cwList");
    document.getElementById("cwTitle").textContent = title || "知识点 PDF 课件";
    document.getElementById("cwHint").textContent = "知识点：" + cleaned.join("、");
    listEl.innerHTML = "<li class=\"muted\">加载中…</li>";
    dlg.hidden = false;
    dlg.style.display = "flex";
    const res = await fetch(
      "/api/exam-bank/knowledge-courseware?codes=" + encodeURIComponent(cleaned.join(","))
    );
    const data = await readJson(res);
    if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
    const grouped = data.by_code || {};
    const items = [];
    cleaned.forEach((code) => {
      (grouped[code] || []).forEach((row) => items.push(row));
    });
    if (!items.length) {
      listEl.innerHTML =
        '<li class="muted">这些知识点还没有上传课件。请到 <a href="/knowledge">知识点维护</a> 页面上传 PPT，系统会保存为 PDF。</li>';
      showItem(null);
      return;
    }
    listEl.innerHTML = items
      .map(
        (row) =>
          '<li data-id="' +
          esc(row.id) +
          '"><div class="cw-row-top"><button type="button" class="cw-pick">' +
          esc(row.knowledge_code) +
          " · " +
          esc(row.title || row.filename) +
          '</button>' +
          (options.manage
            ? '<button type="button" class="secondary cw-del" style="width:auto;flex:none;white-space:nowrap;padding:4px 8px;font-size:0.75rem">删除</button>'
            : "") +
          '</div><span class="muted">' +
          esc(formatSize(row.byte_size)) +
          "</span></li>"
      )
      .join("");
    listEl.querySelectorAll(".cw-pick").forEach((btn, i) => {
      btn.addEventListener("click", () => showItem(items[i]));
    });
    if (options.manage) {
      listEl.querySelectorAll(".cw-del").forEach((btn, i) => {
        btn.addEventListener("click", async (ev) => {
          ev.stopPropagation();
          try {
            await deleteItem(items[i].id, () =>
              openForCodes(cleaned, title, options).catch((err) => alert(err.message))
            );
          } catch (err) {
            alert("删除失败: " + err.message);
          }
        });
      });
    }
    showItem(items[0]);
  }

  window.KnowledgeCourseware = { openForCodes, close };
})();
