/* app.js —— 版本守护面板：五个页面共用的小工具与各自初始化。 */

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

function fmtMb(n) {
  if (!n) return '0 MB';
  if (n < 1024 * 1024) return (n / 1024).toFixed(0) + ' KB';
  return (n / 1048576).toFixed(1) + ' MB';
}

function showOffline(err) {
  toast('连不上本地服务，先确认版本守护还在运行', 'error');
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

async function initOverview() {
  try {
    const data = await API.overview();
    const c = data.counts || {};
    [['groups', c.groups], ['today', c.todayVersions], ['dup', c.duplicates], ['files', c.files]]
      .forEach(([key, value]) => {
        const node = $('[data-stat="' + key + '"]');
        if (node) node.textContent = value == null ? 0 : value;
      });
    const sub = $('[data-overview-sub]');
    if (sub) {
      sub.textContent = data.folders
        ? '正在看着 ' + data.folders + ' 个作业文件夹；上次扫描 ' + (data.lastRun || '—') + '。'
        : '还没有添加作业文件夹，先点左边「监控文件夹」加一个。';
    }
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
        : '<tr><td colspan="4" class="empty">还没有记录，点「立即扫描」开始整理。</td></tr>';
    }
    const last = $('[data-lastrun]');
    if (last) {
      last.textContent = data.lastNote || '还没有扫描记录';
      const at = $('[data-lastrun-at]');
      if (at) at.textContent = data.lastRun ? '上次扫描 ' + data.lastRun : '';
    }
  } catch (err) {
    showOffline(err);
  }
}

/* ---------------- 作业分组 ---------------- */

const G = { filter: 'all', data: [], modal: null };

async function initGroups() {
  try {
    const data = await API.groups(G.filter);
    G.data = data.items || [];
    renderGroups(data);
  } catch (err) {
    showOffline(err);
  }
}

function renderGroups(data) {
  const list = $('[data-group-list]');
  if (!list) return;
  const s = data.summary || {};
  if ($('[data-group-count]')) $('[data-group-count]').textContent = (s.groups || 0) + ' 组';
  if ($('[data-group-foot]')) {
    $('[data-group-foot]').textContent =
      '共 ' + (s.groups || 0) + ' 组 · ' + (s.files || 0) + ' 个文件 · 重复 ' + (s.duplicates || 0) + ' 个';
  }
  if (!G.data.length) {
    list.innerHTML = '<div class="empty">' +
      (G.filter === 'all'
        ? '还没有归好组的作业。去「监控文件夹」加一个目录，再点「立即扫描」。'
        : '这个筛选下暂时没有内容。') + '</div>';
    return;
  }
  list.innerHTML = G.data.map((g) => {
    const versions = g.versions || [];
    const rows = versions.map((v) => {
      const dup = v.dupOf;
      return '<div class="version-row' + (v.current ? ' is-current' : '') + (dup ? ' is-dup' : '') + '">' +
        '<span class="vno">' + (dup ? '同 v' + v.version : 'v' + v.version) + '</span>' +
        '<span class="fname" title="' + esc(v.path) + '">' + esc(v.name) +
          (v.current ? '<small>当前版</small>' : '') + '</span>' +
        '<span class="mtime">' + esc(v.modified) + '</span>' +
        '<span class="ops">' +
          '<button class="btn btn-sm" data-open="' + v.id + '">打开</button>' +
          '<button class="btn btn-sm" data-restore="' + v.id + '">恢复</button>' +
          '<button class="btn btn-sm" data-pick="' + v.id + '">对比</button>' +
        '</span>' +
        '</div>';
    }).join('');
    return '<div class="group" data-group="' + g.id + '">' +
      '<div class="group-head">' +
        '<h3>' + esc(g.title) + '</h3>' +
        '<span class="meta">' + versions.length + ' 个版本 · 最近 ' + esc(g.modified || '—') +
          (g.duplicates ? ' · 重复 ' + g.duplicates : '') + '</span>' +
        '<span class="spacer"></span>' +
        '<button class="btn btn-sm" data-compare="' + g.id + '">对比最新两版</button>' +
        '<button class="btn btn-sm" data-rename="' + g.id + '">重命名</button>' +
      '</div>' +
      '<div class="group-body">' + rows + '</div>' +
    '</div>';
  }).join('');
}

function groupById(id) {
  return G.data.find((g) => String(g.id) === String(id));
}

function openDiffModal(group, aId, bId) {
  const modal = G.modal || (G.modal = $('[data-diff-modal]'));
  if (!modal) return;
  const versions = group.versions || [];
  const selA = $('[data-diff-a]', modal);
  const selB = $('[data-diff-b]', modal);
  const options = versions
    .filter((v) => !v.dupOf || String(v.id) === String(aId) || String(v.id) === String(bId))
    .map((v) => '<option value="' + v.id + '">v' + v.version + ' · ' + esc(v.name) + '</option>')
    .join('');
  selA.innerHTML = options;
  selB.innerHTML = options;
  selA.value = String(aId || versions[0] && versions[0].id);
  selB.value = String(bId || versions[versions.length - 1] && versions[versions.length - 1].id);
  $('[data-diff-title]', modal).textContent = group.title;
  $('[data-diff-result]', modal).innerHTML = '';
  modal.classList.add('show');
}

function closeDiffModal() {
  const modal = G.modal || $('[data-diff-modal]');
  if (modal) modal.classList.remove('show');
}

async function runDiff() {
  const modal = G.modal || $('[data-diff-modal]');
  const a = $('[data-diff-a]', modal).value;
  const b = $('[data-diff-b]', modal).value;
  const box = $('[data-diff-result]', modal);
  box.innerHTML = '<div class="diff-empty">正在比对…</div>';
  try {
    const r = await API.diff(a, b);
    if (!r.ok) {
      box.innerHTML = '<div class="diff-empty">' + esc(r.message || '比对失败') + '</div>';
      return;
    }
    if (r.error) {
      box.innerHTML = '<div class="diff-empty">' + esc(r.error) + '</div>';
      return;
    }
    const s = r.stats || {};
    const tr = r.truncated ? '<div class="diff-note">差异太多，只显示前 1600 行；建议先看统计再决定怎么合并。</div>' : '';
    const rows = (r.rows || []).map((row) => (
      '<div class="diff-line ' + row.t + '">' + (row.text === '' ? ' ' : esc(row.text)) + '</div>'
    )).join('');
    box.innerHTML =
      '<div class="diff-box">' +
        '<div class="diff-head">' +
          '<span>' + esc(r.a.name) + ' → ' + esc(r.b.name) + '</span>' +
          '<span class="spacer"></span>' +
          '<span class="stat-add">+' + (s.added || 0) + '</span>' +
          '<span class="stat-del">-' + (s.removed || 0) + '</span>' +
          '<span class="stat-chg">~' + (s.changed || 0) + '</span>' +
        '</div>' +
        '<div class="diff-body">' + (rows || '<div class="diff-empty">两版内容一致</div>') + '</div>' +
        tr +
      '</div>';
  } catch (err) {
    box.innerHTML = '<div class="diff-empty">比对失败：' + esc(err.message) + '</div>';
  }
}

function bindGroups() {
  $$('[data-filter]').forEach((btn) => {
    btn.addEventListener('click', () => {
      G.filter = btn.dataset.filter;
      $$('[data-filter]').forEach((b) => b.classList.toggle('is-on', b === btn));
      initGroups();
    });
  });
  const refresh = $('[data-refresh]');
  refresh && refresh.addEventListener('click', () => withBusy(refresh, '刷新中…', initGroups));
  const scan = $('[data-scan]');
  scan && scan.addEventListener('click', () => withBusy(scan, '扫描中…', async () => {
    await API.scan();
    setTimeout(initGroups, 1200);
  }));

  document.addEventListener('click', async (ev) => {
    const openBtn = ev.target.closest('[data-open]');
    if (openBtn) {
      const r = await API.openFile(openBtn.dataset.open);
      if (!r.ok) toast(r.message || '打不开', 'error');
      return;
    }
    const restoreBtn = ev.target.closest('[data-restore]');
    if (restoreBtn) {
      if (!confirm('把这一版复制一份回来当当前版？原文件不会被覆盖，副本会放在同一个文件夹。')) return;
      const r = await API.restore(restoreBtn.dataset.restore);
      if (r.ok) {
        toast('已复制：' + r.file);
        setTimeout(initGroups, 1500);
      } else {
        toast(r.message || '恢复失败', 'error');
      }
      return;
    }
    const pickBtn = ev.target.closest('[data-pick]');
    if (pickBtn) {
      const groupEl = pickBtn.closest('[data-group]');
      const group = groupById(groupEl.dataset.group);
      const versions = group.versions || [];
      const other = versions.find((v) => String(v.id) !== pickBtn.dataset.pick);
      openDiffModal(group, other && other.id, pickBtn.dataset.pick);
      return;
    }
    const compareBtn = ev.target.closest('[data-compare]');
    if (compareBtn) {
      const group = groupById(compareBtn.dataset.compare);
      const versions = (group.versions || []).filter((v) => !v.dupOf);
      if (versions.length < 2) {
        toast('这组只有一个有效版本，暂时没得比');
        return;
      }
      openDiffModal(group, versions[versions.length - 2].id, versions[versions.length - 1].id);
      return;
    }
    const renameBtn = ev.target.closest('[data-rename]');
    if (renameBtn) {
      const group = groupById(renameBtn.dataset.rename);
      const title = prompt('给这组起个名字（只改面板里的显示名）', group.title);
      if (title && title.trim()) {
        const r = await API.renameGroup(group.id, title.trim());
        if (r.ok) {
          toast('已重命名');
          initGroups();
        } else {
          toast(r.message || '重命名失败', 'error');
        }
      }
      return;
    }
    if (ev.target.closest('[data-diff-close]') || ev.target.classList.contains('modal')) {
      closeDiffModal();
    }
  });

  const run = $('[data-diff-run]');
  run && run.addEventListener('click', () => withBusy(run, '比对中…', runDiff));
}

/* ---------------- 监控文件夹 ---------------- */

async function initFolders() {
  try {
    const data = await API.folders();
    const list = data.items || [];
    const body = $('[data-folder-body]');
    if (!body) return;
    body.innerHTML = list.length
      ? list.map((f) => (
        '<tr>' +
        '<td>' + esc(f.label) + (f.enabled ? '' : '<span class="pill" style="margin-left:6px">已暂停</span>') + '</td>' +
        '<td class="mono" style="font-size:11.5px;word-break:break-all">' + esc(f.path) + '</td>' +
        '<td>' + f.count + '</td>' +
        '<td>' + f.groups + '</td>' +
        '<td>' + (f.exists ? '<span class="status is-sent"><span class="dot"></span>正常</span>'
                            : '<span class="status is-review"><span class="dot"></span>找不到</span>') + '</td>' +
        '<td style="text-align:right;white-space:nowrap">' +
          '<button class="btn btn-sm" data-fscan="' + f.id + '">扫描</button> ' +
          '<button class="btn btn-sm" data-fopen="' + f.id + '">打开</button> ' +
          '<button class="btn btn-sm" data-fenable="' + f.id + '" data-on="' + (f.enabled ? '0' : '1') + '">' +
            (f.enabled ? '暂停' : '启用') + '</button> ' +
          '<button class="btn btn-sm" data-fremove="' + f.id + '">移除</button>' +
        '</td>' +
        '</tr>'
      )).join('')
      : '<tr><td colspan="6" class="empty">还没有监控文件夹。先在上面填一个作业目录，例如桌面上的「作业」文件夹。</td></tr>';
    if ($('[data-folder-count]')) $('[data-folder-count]').textContent = list.length + ' 个';
  } catch (err) {
    showOffline(err);
  }
}

function bindFolders() {
  const add = $('[data-add-folder]');
  add && add.addEventListener('click', () => withBusy(add, '添加中…', async () => {
    const path = $('[data-folder-path]').value.trim();
    const label = $('[data-folder-label]').value.trim();
    if (!path) {
      toast('先填文件夹路径');
      return;
    }
    const r = await API.addFolder(path, label);
    if (r.ok) {
      toast('已添加，正在后台扫描');
      $('[data-folder-path]').value = '';
      $('[data-folder-label]').value = '';
      setTimeout(initFolders, 1200);
    } else {
      toast(r.message || '添加失败', 'error');
    }
  }));

  document.addEventListener('click', async (ev) => {
    const scanBtn = ev.target.closest('[data-fscan]');
    if (scanBtn) {
      await API.scanFolder(scanBtn.dataset.fscan);
      toast('已开始扫描这个文件夹');
      return;
    }
    const openBtn = ev.target.closest('[data-fopen]');
    if (openBtn) {
      const r = await API.openFolder(openBtn.dataset.fopen);
      if (!r.ok) toast(r.message || '打不开', 'error');
      return;
    }
    const enableBtn = ev.target.closest('[data-fenable]');
    if (enableBtn) {
      await API.enableFolders([enableBtn.dataset.fenable], enableBtn.dataset.on === '1');
      initFolders();
      return;
    }
    const removeBtn = ev.target.closest('[data-fremove]');
    if (removeBtn) {
      if (!confirm('移除这个监控文件夹？只删除面板里的索引，不会动你的文件。')) return;
      const r = await API.removeFolders([removeBtn.dataset.fremove]);
      if (r.ok) {
        toast('已移除');
        initFolders();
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
    const map = {
      nameSim: s.nameSim, textSim: s.textSim, timeWindow: s.timeWindow,
      maxDepth: s.maxDepth, maxTextMb: s.maxTextMb, interval: s.interval,
    };
    Object.keys(map).forEach((key) => {
      const node = $('[data-set="' + key + '"]');
      if (node) node.value = map[key];
    });
    const se = $('[data-set="scheduleEnabled"]');
    if (se) se.checked = !!s.scheduleEnabled;
    const nt = $('[data-set="notifyTray"]');
    if (nt) nt.checked = !!s.notifyTray;
    const ver = $('[data-version]');
    if (ver) ver.textContent = s.version || '';
  } catch (err) {
    showOffline(err);
  }
}

function bindSettings() {
  const save = $('[data-save-settings]');
  save && save.addEventListener('click', () => withBusy(save, '保存中…', async () => {
    const num = (key) => Number($('[data-set="' + key + '"]').value);
    const body = {
      nameSim: num('nameSim'),
      textSim: num('textSim'),
      timeWindow: num('timeWindow'),
      maxDepth: num('maxDepth'),
      maxTextMb: num('maxTextMb'),
      interval: num('interval'),
      scheduleEnabled: $('[data-set="scheduleEnabled"]').checked,
      notifyTray: $('[data-set="notifyTray"]').checked,
    };
    const r = await API.saveSettings(body);
    if (r.ok) {
      toast('设置已保存，下一轮扫描生效');
    } else {
      toast(r.message || '保存失败', 'error');
    }
  }));
}

/* ---------------- 启动 ---------------- */

document.addEventListener('DOMContentLoaded', () => {
  const page = document.body.dataset.page;
  if (page === 'overview') {
    const scan = $('[data-scan]');
    scan && scan.addEventListener('click', () => withBusy(scan, '扫描中…', async () => {
      await API.scan();
      setTimeout(initOverview, 1500);
    }));
    initOverview();
    setInterval(initOverview, 20000);
  } else if (page === 'groups') {
    bindGroups();
    initGroups();
  } else if (page === 'folders') {
    bindFolders();
    initFolders();
  } else if (page === 'logs') {
    bindLogs();
    initLogs();
  } else if (page === 'settings') {
    bindSettings();
    initSettings();
  }
});
