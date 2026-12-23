/* app.js —— 视刷守护面板：五个页面共用的小工具与各自初始化。 */

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.prototype.slice.call(root.querySelectorAll(sel));

const esc = (v) => String(v == null ? '' : v).replace(/[&<>"']/g, (c) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[c]));

function toast(msg, kind = 'info') {
  let layer = $('.toast-layer');
  if (!layer) {
    layer = document.createElement('div');
    layer.className = 'toast-layer';
    document.body.appendChild(layer);
  }
  const node = document.createElement('div');
  node.className = 'toast' + (kind === 'error' ? ' is-error' : '');
  node.textContent = msg;
  layer.appendChild(node);
  setTimeout(() => {
    node.classList.add('is-out');
    setTimeout(() => node.remove(), 220);
  }, 2600);
}

function showOffline(err) {
  toast('连不上本地服务，先确认视刷守护还在运行', 'error');
  console.error(err);
}

async function withBusy(btn, label, fn) {
  if (!btn) return fn();
  const old = btn.textContent;
  btn.disabled = true;
  btn.textContent = label;
  try {
    return await fn();
  } finally {
    btn.disabled = false;
    btn.textContent = old;
  }
}

/* ---------------- 总览 ---------------- */

function renderSession(s) {
  s = s || {};
  const cur = s.current || null;
  const stateNode = $('[data-session-state]');
  if (stateNode) {
    stateNode.textContent = s.active ? '连播中' : (s.status === 'done' ? '已排完' : (s.status === 'empty' ? '没有待看项' : '未开始'));
    stateNode.className = 'status ' + (s.active ? 'is-sent' : 'is-log');
  }
  const curName = $('[data-session-current]');
  if (curName) {
    curName.textContent = cur ? cur.title + '  ·  ' + cur.courseName : '还没有打开任何章节';
  }
  const msg = $('[data-session-msg]');
  if (msg) msg.textContent = s.message || '点「开始连播」会按未完成顺序排队，打开章节页；看完自动切下一个。';
  const btnStart = $('[data-session-start]');
  const btnStop = $('[data-session-stop]');
  if (btnStart) btnStart.disabled = !!s.active;
  if (btnStop) btnStop.disabled = !s.active;
}

async function initOverview() {
  try {
    const data = await API.overview();
    const c = data.counts || {};
    [['total', c.total], ['pending', c.pending], ['done', c.done], ['today', c.todayDone]]
      .forEach(([key, value]) => {
        const node = $('[data-stat="' + key + '"]');
        if (node) node.textContent = value == null ? 0 : value;
      });
    const sub = $('[data-overview-sub]');
    if (sub) {
      if (!data.totalCourses) {
        sub.textContent = '还没有添加课程：先去「课程与章节」粘一门课的章节页地址，再在「设置与说明」粘一次学习通 Cookie。';
      } else if (!data.hasCookie) {
        sub.textContent = '已添加 ' + data.totalCourses + ' 门课，但还没填学习通 Cookie，读不到任务点状态。';
      } else {
        sub.textContent = '正在盯 ' + data.enabledCourses + ' 门课 · 未完成 ' + (c.pending || 0) + ' 个任务点 · 上次检查 ' + (data.lastRun || '—') + '。';
      }
    }
    renderSession(data.session);
    const body = $('[data-recent-body]');
    if (body) {
      const rows = data.recent || [];
      body.innerHTML = rows.length
        ? rows.map((r) => (
          '<tr>' +
          '<td class="mono" style="font-size:11.5px;white-space:nowrap">' + esc(r.time) + '</td>' +
          '<td><span class="status is-log"><span class="dot"></span>' + esc(r.action) + '</span></td>' +
          '<td>' + esc(r.name || '—') + '</td>' +
          '<td style="color:var(--text-sub);font-size:12px">' + esc(r.note || '') + '</td>' +
          '</tr>'
        )).join('')
        : '<tr><td colspan="4" class="empty">还没有记录，先刷新一次任务点。</td></tr>';
    }
    const last = $('[data-lastrun]');
    if (last) {
      last.textContent = data.lastNote || '还没有检查记录';
      const at = $('[data-lastrun-at]');
      if (at) at.textContent = data.lastRun ? '上次检查 ' + data.lastRun : '';
    }
  } catch (err) {
    showOffline(err);
  }
}

async function bindOverview() {
  const scan = $('[data-scan]');
  scan && scan.addEventListener('click', () => withBusy(scan, '刷新中…', async () => {
    const r = await API.scan();
    if (r && r.ok === false) {
      toast(r.message || '刷新失败', 'error');
      return;
    }
    toast('已开始刷新任务点状态');
    setTimeout(initOverview, 2500);
  }));
  const start = $('[data-session-start]');
  start && start.addEventListener('click', () => withBusy(start, '准备中…', async () => {
    const r = await API.sessionStart();
    if (!r.ok) toast(r.message || '没有未完成的任务点', 'error');
    initOverview();
  }));
  const stop = $('[data-session-stop]');
  stop && stop.addEventListener('click', () => withBusy(stop, '暂停中…', async () => {
    await API.sessionStop();
    toast('已暂停连播');
    initOverview();
  }));
  const next = $('[data-session-next]');
  next && next.addEventListener('click', () => withBusy(next, '切换中…', async () => {
    const r = await API.sessionNext();
    if (!r.ok) toast(r.message || '没有下一个了', 'error');
    initOverview();
  }));
}

/* ---------------- 任务点清单 ---------------- */

const V = { filter: 'all', data: [] };

async function initVideos() {
  try {
    const data = await API.nodes(V.filter);
    V.data = data.items || [];
    const s = data.summary || {};
    if ($('[data-node-count]')) $('[data-node-count]').textContent = (s.pending || 0) + ' 个未完成';
    if ($('[data-node-foot]')) {
      $('[data-node-foot]').textContent = '共 ' + (s.total || 0) + ' 个任务点 · 已完成 ' + (s.done || 0) + ' · 未完成 ' + (s.pending || 0)
        + ((s.missing || 0) ? ' · 已失效 ' + s.missing : '');
    }
    const body = $('[data-node-body]');
    if (!body) return;
    body.innerHTML = V.data.length
      ? V.data.map((n) => (
        '<tr>' +
        '<td>' + esc(n.course_name) + '</td>' +
        '<td><strong>' + esc(n.title) + '</strong>' +
          (n.pend ? '<span class="pill" style="margin-left:6px">还剩 ' + n.pend + ' 点</span>' : '') + '</td>' +
        '<td>' + (n.missing ? '<span class="status is-pending"><span class="dot"></span>已失效</span>'
                         : (n.done ? '<span class="status is-sent"><span class="dot"></span>已完成</span>'
                                   : '<span class="status is-review"><span class="dot"></span>待完成</span>')) + '</td>' +
        '<td class="mono" style="font-size:11.5px;white-space:nowrap">' + esc((n.updated || '').slice(5, 16)) + '</td>' +
        '<td style="text-align:right;white-space:nowrap">' +
          (n.missing ? '<span style="color:var(--text-sub);font-size:12px">页面里已找不到</span>'
                     : '<button class="btn btn-sm btn-primary" data-open-node="' + n.id + '">打开章节</button>') +
        '</td>' +
        '</tr>'
      )).join('')
      : '<tr><td colspan="5" class="empty">' +
        (V.filter === 'pending' ? '没有未完成的任务点，或者还没刷新。'
          : V.filter === 'missing' ? '没有已失效的任务点。'
          : V.filter === 'done' ? '还没有已完成的任务点。'
          : '还没有任务点记录：先添加课程并点「刷新」。') +
        '</td></tr>';
  } catch (err) {
    showOffline(err);
  }
}

function bindVideos() {
  $$('[data-filter]').forEach((btn) => {
    btn.addEventListener('click', () => {
      V.filter = btn.dataset.filter;
      $$('[data-filter]').forEach((b) => b.classList.toggle('is-on', b === btn));
      initVideos();
    });
  });
  document.addEventListener('click', async (ev) => {
    const btn = ev.target.closest('[data-open-node]');
    if (!btn) return;
    const r = await API.openNode(btn.dataset.openNode);
    if (r.ok) {
      toast('已在浏览器打开这一节；看完了会自动记一笔');
    } else {
      toast(r.message || '打不开', 'error');
    }
  });
  const scan = $('[data-scan]');
  scan && scan.addEventListener('click', () => withBusy(scan, '刷新中…', async () => {
    const r = await API.scan();
    if (r && r.ok === false) {
      toast(r.message || '刷新失败', 'error');
      return;
    }
    toast('已开始刷新任务点状态');
    setTimeout(initVideos, 2500);
  }));
  const refresh = $('[data-refresh]');
  refresh && refresh.addEventListener('click', () => withBusy(refresh, '刷新中…', initVideos));
}

/* ---------------- 课程与章节 ---------------- */

async function initCourses() {
  try {
    const data = await API.courses();
    const list = data.items || [];
    const body = $('[data-course-body]');
    if (!body) return;
    body.innerHTML = list.length
      ? list.map((c) => (
        '<tr>' +
        '<td><strong>' + esc(c.name) + '</strong>' + (c.enabled ? '' : '<span class="pill" style="margin-left:6px">已暂停</span>') + '</td>' +
        '<td class="mono" style="font-size:11.5px;word-break:break-all">' + esc(c.url) + '</td>' +
        '<td>' + c.total + '</td>' +
        '<td>' + c.pending + '</td>' +
        '<td>' + c.done + '</td>' +
        '<td style="text-align:right;white-space:nowrap">' +
          '<button class="btn btn-sm" data-cenable="' + c.id + '" data-on="' + (c.enabled ? '0' : '1') + '">' + (c.enabled ? '暂停' : '启用') + '</button> ' +
          '<button class="btn btn-sm" data-cremove="' + c.id + '">移除</button>' +
        '</td>' +
        '</tr>'
      )).join('')
      : '<tr><td colspan="6" class="empty">还没有课程。先在上面填课程名和章节页地址。</td></tr>';
    if ($('[data-course-count]')) $('[data-course-count]').textContent = list.length + ' 门';
    const tip = $('[data-cookie-tip]');
    if (tip) {
      tip.textContent = data.hasCookie ? '学习通 Cookie 已保存（只在本机）。' : '还没填学习通 Cookie：去「设置与说明」粘一段，否则读不到任务点。';
      tip.style.color = data.hasCookie ? '' : 'var(--danger)';
    }
  } catch (err) {
    showOffline(err);
  }
}

function bindCourses() {
  const add = $('[data-add-course]');
  add && add.addEventListener('click', () => withBusy(add, '添加中…', async () => {
    const name = $('[data-course-name]').value.trim();
    const url = $('[data-course-url]').value.trim();
    if (!name || !url) {
      toast('请把课程名和章节页地址都填上');
      return;
    }
    const r = await API.addCourse(name, url);
    if (r.ok) {
      toast('已添加，正在后台读取章节');
      $('[data-course-name]').value = '';
      $('[data-course-url]').value = '';
      setTimeout(initCourses, 1200);
    } else {
      toast(r.message || '添加失败', 'error');
    }
  }));

  document.addEventListener('click', async (ev) => {
    const enableBtn = ev.target.closest('[data-cenable]');
    if (enableBtn) {
      await API.enableCourses([enableBtn.dataset.cenable], enableBtn.dataset.on === '1');
      initCourses();
      return;
    }
    const removeBtn = ev.target.closest('[data-cremove]');
    if (removeBtn) {
      if (!confirm('移除这门课？只清掉本机记录，不会动学习通里的任何数据。')) return;
      const r = await API.removeCourses([removeBtn.dataset.cremove]);
      if (r.ok) {
        toast('已移除');
        initCourses();
      } else {
        toast(r.message || '移除失败', 'error');
      }
    }
  });
}

/* ---------------- 运行记录 ---------------- */

async function initLogs() {
  try {
    const data = await API.records();
    const ebody = $('[data-event-body]');
    if (ebody) {
      const rows = data.events || [];
      ebody.innerHTML = rows.length
        ? rows.map((r) => (
          '<tr>' +
          '<td class="mono" style="font-size:11.5px;white-space:nowrap">' + esc(r.time) + '</td>' +
          '<td>' + esc(r.action) + '</td>' +
          '<td>' + esc(r.name || '—') + '</td>' +
          '<td style="color:var(--text-sub);font-size:12px">' + esc(r.note || '') + '</td>' +
          '</tr>'
        )).join('')
        : '<tr><td colspan="4" class="empty">还没有变化记录。</td></tr>';
    }
    const lbody = $('[data-log-body]');
    if (lbody) {
      const rows = data.logs || [];
      lbody.innerHTML = rows.length
        ? rows.slice().reverse().map((r) => (
          '<div class="diff-line ' + (r.level === '错误' ? 'del' : r.level === '警告' ? 'add' : 'eq') + '">' +
          '[' + esc(r.level) + '] ' + esc(r.time) + ' ' + esc(r.text) + '</div>'
        )).join('')
        : '<div class="diff-empty">还没有运行日志。</div>';
    }
  } catch (err) {
    showOffline(err);
  }
}

function bindLogs() {
  const refresh = $('[data-refresh]');
  refresh && refresh.addEventListener('click', () => withBusy(refresh, '刷新中…', initLogs));
}

/* ---------------- 设置 ---------------- */

async function initSettings() {
  try {
    const s = await API.settings();
    const map = { interval: s.interval, pollSec: s.pollSec };
    Object.keys(map).forEach((key) => {
      const node = $('[data-set="' + key + '"]');
      if (node) node.value = map[key];
    });
    ['scheduleEnabled', 'autoNext', 'notifyTray'].forEach((key) => {
      const node = $('[data-set="' + key + '"]');
      if (node) node.checked = !!s[key];
    });
    const hint = $('[data-cookie-hint]');
    if (hint) hint.textContent = s.hasCookie ? '当前状态：' + s.cookieHint : '当前状态：还没有保存 Cookie';
    const ver = $('[data-version]');
    if (ver) ver.textContent = s.version || '';
  } catch (err) {
    showOffline(err);
  }
}

function bindSettings() {
  const save = $('[data-save-settings]');
  save && save.addEventListener('click', () => withBusy(save, '保存中…', async () => {
    const body = {
      interval: Number($('[data-set="interval"]').value),
      pollSec: Number($('[data-set="pollSec"]').value),
      scheduleEnabled: $('[data-set="scheduleEnabled"]').checked,
      autoNext: $('[data-set="autoNext"]').checked,
      notifyTray: $('[data-set="notifyTray"]').checked,
    };
    const cookie = $('[data-cookie]').value.trim();
    if (cookie) body.cookie = cookie;
    if ($('[data-clear-cookie]') && $('[data-clear-cookie]').checked) body.clearCookie = true;
    const r = await API.saveSettings(body);
    if (r.ok) {
      toast('设置已保存');
      if ($('[data-cookie]')) $('[data-cookie]').value = '';
      if ($('[data-clear-cookie]')) $('[data-clear-cookie]').checked = false;
      initSettings();
    } else {
      toast(r.message || '保存失败', 'error');
    }
  }));
}

/* ---------------- 启动 ---------------- */

document.addEventListener('DOMContentLoaded', () => {
  const page = document.body.dataset.page;
  if (page === 'overview') {
    bindOverview();
    initOverview();
    setInterval(initOverview, 10000);
  } else if (page === 'videos') {
    bindVideos();
    initVideos();
  } else if (page === 'courses') {
    bindCourses();
    initCourses();
  } else if (page === 'logs') {
    bindLogs();
    initLogs();
  } else if (page === 'settings') {
    bindSettings();
    initSettings();
  }
});
