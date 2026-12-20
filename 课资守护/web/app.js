/* app.js —— 五个页面的渲染与交互（总览 / 课程 / 监控源 / 记录 / 设置）。 */

(() => {
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const page = document.body.dataset.page;

  const esc = (s) =>
    String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  function toast(msg, kind) {
    let box = $('#cg-toast');
    if (!box) {
      box = document.createElement('div');
      box.id = 'cg-toast';
      box.style.cssText =
        'position:fixed;right:22px;top:22px;z-index:99;padding:10px 16px;border-radius:10px;' +
        'font-size:13px;font-weight:600;box-shadow:4px 4px 0 rgba(17,17,17,.35);background:#111;color:#fff;' +
        'border:2px solid #111;transition:opacity .2s;max-width:380px;';
      document.body.appendChild(box);
    }
    box.textContent = msg;
    box.style.background = kind === 'error' ? '#d92d1c' : '#111';
    box.style.opacity = '1';
    clearTimeout(box._timer);
    box._timer = setTimeout(() => { box.style.opacity = '0'; }, 2400);
  }

  async function withBusy(btn, text, fn) {
    if (!btn) return fn();
    const old = btn.textContent;
    btn.disabled = true;
    btn.textContent = text;
    try {
      return await fn();
    } finally {
      btn.disabled = false;
      btn.textContent = old;
    }
  }

  /* ---------------- 公共：侧栏状态 ---------------- */

  function applyChrome(settings) {
    const on = !!settings.schedule.enabled;
    $$('[data-plan-pill]').forEach((p) => {
      p.className = 'pill' + (on ? ' is-on' : '');
      p.innerHTML = '<span class="dot ' + (on ? 'is-on' : 'is-off') + '"></span>' + (on ? '监听中' : '已暂停');
    });
    $$('[data-plan-dot]').forEach((d) => { d.className = 'dot ' + (on ? 'is-on' : 'is-off'); });
    $$('[data-plan-label]').forEach((t) => {
      t.textContent = on ? '监听中 · 每 ' + settings.schedule.interval + ' 分钟' : '监听已暂停';
    });
    $$('[data-side-library]').forEach((t) => { t.textContent = '课资库：' + (settings.library || '—'); });
    $$('[data-plan-switch]').forEach((s) => s.setAttribute('aria-checked', on ? 'true' : 'false'));
  }

  async function loadSettings() {
    try {
      return await API.getSettings();
    } catch (e) {
      return window.MOCK.settings;
    }
  }

  /* ---------------- 总览 ---------------- */

  async function initOverview(settings) {
    const data = await API.getOverview();
    const s = data.summary || {};
    $$('[data-stat]').forEach((n) => { n.textContent = s[n.dataset.stat] != null ? s[n.dataset.stat] : 0; });

    const rows = data.rows || [];
    const withUpdate = new Set(rows.filter((r) => r.status === '已归档').map((r) => r.course)).size;
    const total = Math.max(1, s.courses || 1);
    const pct = Math.min(100, Math.round((withUpdate / total) * 100));
    const ring = $('[data-ring]');
    if (ring) ring.style.setProperty('--p', pct);
    if ($('[data-ring-pct]')) $('[data-ring-pct]').textContent = s.today || 0;
    if ($('[data-ring-word]')) $('[data-ring-word]').textContent = '今日新资料';
    if ($('[data-ring-count]')) $('[data-ring-count]').textContent = withUpdate + ' / ' + (s.courses || 0) + ' 门课有更新';

    if ($('[data-hero-lead]')) {
      const bits = [];
      if (s.today) bits.push('今天收了 ' + s.today + ' 份新资料');
      if (s.notices) bits.push(s.notices + ' 条提醒待确认');
      if (s.tasks) bits.push('学习通还有 ' + s.tasks + ' 个任务点没完成');
      $('[data-hero-lead]').textContent = bits.length
        ? bits.join('，') + '。'
        : '还没有新资料。让它挂着，有新文件会自动收进来。';
    }
    if ($('[data-semester-tag]')) $('[data-semester-tag]').textContent = '学期 · ' + (data.plan.semester || '—');

    const body = $('[data-overview-body]');
    if (body) {
      body.innerHTML = rows.length
        ? rows.map((r) => {
            const cls = r.status === '待确认' ? 'var(--warning)' : 'var(--success)';
            return '<tr>' +
              '<td>' + esc(r.course) + '</td>' +
              '<td>' + esc(r.name) + '</td>' +
              '<td>' + esc(r.kind) + '</td>' +
              '<td><span style="color:' + cls + ';font-weight:600">' + esc(r.status) + '</span></td>' +
              '<td class="mono">' + esc(r.time || '—') + '</td>' +
              '</tr>';
          }).join('')
        : '<tr><td colspan="5" style="color:var(--text-faint);padding:26px 0;text-align:center">今天还没有新资料</td></tr>';
    }
    if ($('[data-overview-foot]')) {
      $('[data-overview-foot]').textContent = '共 ' + rows.length + ' 条 · 待确认 ' + (s.notices || 0) + ' 条';
    }

    if ($('[data-lastrun-title]')) $('[data-lastrun-title]').textContent = data.lastRun.title;
    if ($('[data-lastrun-at]')) $('[data-lastrun-at]').textContent = data.lastRun.at;
    if ($('[data-lastrun-body]')) {
      $('[data-lastrun-body]').innerHTML = (data.lastRun.lines || []).map((l) => '<p>' + esc(l) + '</p>').join('');
    }

    if ($('[data-plan-interval]')) $('[data-plan-interval]').textContent = data.plan.interval;
    if ($('[data-plan-next]')) $('[data-plan-next]').textContent = data.plan.nextRun;
    if ($('[data-check-web]')) $('[data-check-web]').checked = !!data.plan.checkWeb;
    if ($('[data-skip-temp]')) $('[data-skip-temp]').checked = true;
  }

  function bindOverview() {
    const scanBtn = $('[data-scan]');
    if (scanBtn) {
      scanBtn.addEventListener('click', () => withBusy(scanBtn, '扫描中…', async () => {
        try {
          const r = await API.scan();
          const st = r.stats || {};
          toast('扫描完成：新归档 ' + (st.archived || 0) + ' 份，重复跳过 ' + (st.duplicate || 0) + ' 份，新通知 ' + (st.notices || 0) + ' 条');
        } catch (e) {
          toast('扫描失败：' + e.message, 'error');
        }
        await initOverview(await loadSettings());
      }));
    }

    $$('[data-open-library]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const r = await API.openPath('library');
        if (!r.ok) toast(r.message || '打不开目录', 'error');
      });
    });

    const apply = $('[data-plan-apply]');
    if (apply) {
      apply.addEventListener('click', () => withBusy(apply, '保存中…', async () => {
        if ($('[data-plan-saved]')) $('[data-plan-saved]').textContent = '已保存';
        await initOverview(await loadSettings());
        toast('计划已更新');
      }));
    }

    const sw = $('[data-plan-switch]');
    if (sw) {
      sw.addEventListener('click', async () => {
        const now = sw.getAttribute('aria-checked') === 'true';
        const settings = await loadSettings();
        const r = await API.saveSettings({ schedule: { enabled: !now, interval: settings.schedule.interval } });
        const next = r.settings || settings;
        applyChrome(next);
        if ($('[data-plan-next]')) {
          $('[data-plan-next]').textContent = next.schedule.enabled ? '每 ' + next.schedule.interval + ' 分钟' : '已暂停';
        }
        toast(!now ? '已开启自动监听' : '已暂停自动监听');
      });
    }

    ['[data-check-web]', '[data-skip-temp]'].forEach((sel, idx) => {
      const box = $(sel);
      if (!box) return;
      box.addEventListener('change', async () => {
        const key = idx === 0 ? 'checkWeb' : 'skipTemp';
        await API.saveSettings({ schedule: { [key]: box.checked } });
        toast('已保存');
      });
    });
  }

  /* ---------------- 课程名单 ---------------- */

  async function initCourses() {
    const list = await API.getCourses();
    const body = $('[data-course-body]');
    if (!body) return;
    body.innerHTML = list.length
      ? list.map((c) => (
          '<tr>' +
          '<td class="check-cell"><input type="checkbox" data-row="' + esc(c.name) + '"></td>' +
          '<td>' + (c.enabled ? '<span class="dot is-on" style="display:inline-block"></span>' : '<span class="dot is-off" style="display:inline-block"></span>') + '</td>' +
          '<td><strong>' + esc(c.name) + '</strong></td>' +
          '<td>' + (c.keywords && c.keywords.length ? esc(c.keywords.join('、')) : '<span style="color:var(--text-faint)">—</span>') + '</td>' +
          '<td class="mono">' + (c.today || 0) + '</td>' +
          '<td class="mono">' + (c.sources || 0) + '</td>' +
          '<td class="mono" style="font-size:11.5px;color:var(--text-sub)">' + esc(c.folder || '—') + '</td>' +
          '</tr>'
        )).join('')
      : '<tr><td colspan="7" style="color:var(--text-faint);padding:26px 0;text-align:center">还没有课程，点左上角「添加课程」</td></tr>';

    if ($('[data-course-count]')) $('[data-course-count]').textContent = list.length + ' 门';
    if ($('[data-course-foot]')) {
      const on = list.filter((c) => c.enabled).length;
      $('[data-course-foot]').textContent = '共 ' + list.length + ' 门 · 启用 ' + on + ' 门 · 停用的课程不会参与自动归档';
    }
  }

  function selected(attr) {
    return $$('input[' + attr + ']:checked').map((i) => i.dataset.row || i.dataset.id);
  }

  function bindCourses() {
    const modal = $('[data-modal]');
    const open = () => { if (modal) modal.classList.add('show'); };
    const close = () => { if (modal) modal.classList.remove('show'); };

    $('[data-add-open]') && $('[data-add-open]').addEventListener('click', open);
    $('[data-add-cancel]') && $('[data-add-cancel]').addEventListener('click', close);
    modal && modal.addEventListener('click', (e) => { if (e.target === modal) close(); });

    const confirm = $('[data-add-confirm]');
    if (confirm) {
      confirm.addEventListener('click', async () => {
        const name = ($('[data-add-name]') || {}).value || '';
        const kws = (($('[data-add-keywords]') || {}).value || '')
          .split(/[,，、]/).map((s) => s.trim()).filter(Boolean);
        const r = await API.addCourse({ name: name.trim(), keywords: kws });
        if (!r.ok) { toast(r.message || '添加失败', 'error'); return; }
        close();
        toast('已添加「' + name.trim() + '」');
        await initCourses();
      });
    }

    $('[data-select-all]') && $('[data-select-all]').addEventListener('change', (e) => {
      $$('input[data-row]').forEach((i) => { i.checked = e.target.checked; });
    });

    const enable = $('[data-enable]');
    enable && enable.addEventListener('click', async () => {
      const names = selected('data-row');
      if (!names.length) { toast('先勾选课程', 'error'); return; }
      await API.enableCourses(names, true);
      await initCourses();
      toast('已启用 ' + names.length + ' 门');
    });

    const disable = $('[data-disable]');
    disable && disable.addEventListener('click', async () => {
      const names = selected('data-row');
      if (!names.length) { toast('先勾选课程', 'error'); return; }
      await API.enableCourses(names, false);
      await initCourses();
      toast('已停用 ' + names.length + ' 门');
    });

    const remove = $('[data-remove]');
    remove && remove.addEventListener('click', async () => {
      const names = selected('data-row');
      if (!names.length) { toast('先勾选课程', 'error'); return; }
      if (!confirm('删除 ' + names.length + ' 门课程？已归档的文件不会删除。')) return;
      await API.removeCourses(names);
      await initCourses();
      toast('已删除');
    });
  }

  /* ---------------- 监控源 ---------------- */

  async function initSources() {
    const list = await API.getSources();
    const body = $('[data-source-body]');
    if (!body) return;
    body.innerHTML = list.length
      ? list.map((s) => {
          const ok = s.state === '正常';
          const target = s.kind === 'folder' ? esc(s.path || s.label) : esc(s.url || s.label);
          return '<tr>' +
            '<td class="check-cell"><input type="checkbox" data-id="' + esc(s.id) + '"></td>' +
            '<td>' + (s.enabled ? '<span class="dot is-on" style="display:inline-block"></span>' : '<span class="dot is-off" style="display:inline-block"></span>') + '</td>' +
            '<td>' + esc(s.kindLabel) + '</td>' +
            '<td>' + (s.course ? esc(s.course) : '<span style="color:var(--text-faint)">自动识别</span>') +
              ((s.watchCourses && s.watchCourses.length)
                ? '<br><span style="font-size:11px;color:var(--warning)">只看：' + esc(s.watchCourses.join('、')) + '</span>'
                : '') +
            '</td>' +
            '<td style="font-size:12px;color:var(--text-sub)"><strong style="color:var(--text)">' + esc(s.label) + '</strong><br>' + target + '</td>' +
            '<td><span style="color:' + (ok ? 'var(--success)' : 'var(--danger)') + ';font-weight:600">' + esc(s.state) + '</span>' +
              (s.kind === 'chaoxing'
                ? '<br><span style="font-size:11px;color:var(--text-sub)">' + (s.pendingTasks || 0) + ' 个未完成</span>'
                : '') +
            '</td>' +
            '<td>' + (s.kind === 'folder'
              ? '<button class="btn btn-sm" data-open="' + esc(s.id) + '">打开</button>'
              : '<a class="btn btn-sm" href="' + esc(s.url) + '" target="_blank" rel="noopener">访问</a>') +
            '</td></tr>';
        }).join('')
      : '<tr><td colspan="7" style="color:var(--text-faint);padding:26px 0;text-align:center">还没有监控源，点左上角添加</td></tr>';

    if ($('[data-source-count]')) $('[data-source-count]').textContent = list.length + ' 个源';
    if ($('[data-source-foot]')) {
      const on = list.filter((s) => s.enabled).length;
      $('[data-source-foot]').textContent = '共 ' + list.length + ' 个 · 启用 ' + on + ' 个 · 只读监听，不改动原始文件';
    }

    $$('[data-open]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const r = await API.openPath('source', btn.dataset.open);
        if (!r.ok) toast(r.message || '打不开目录', 'error');
      });
    });
  }

  function bindSources() {
    const modal = $('[data-modal]');
    const open = () => { if (modal) modal.classList.add('show'); };
    const close = () => { if (modal) modal.classList.remove('show'); };

    $('[data-add-folder]') && $('[data-add-folder]').addEventListener('click', () => {
      $$('[data-src-kind]').forEach((r) => { r.checked = r.value === 'folder'; });
      toggleKind('folder');
      open();
    });
    $('[data-add-web]') && $('[data-add-web]').addEventListener('click', () => {
      $$('[data-src-kind]').forEach((r) => { r.checked = r.value === 'web'; });
      toggleKind('web');
      open();
    });
    $('[data-add-cancel]') && $('[data-add-cancel]').addEventListener('click', close);
    modal && modal.addEventListener('click', (e) => { if (e.target === modal) close(); });

    function toggleKind(kind) {
      if ($('[data-folder-field]')) $('[data-folder-field]').style.display = kind === 'folder' ? '' : 'none';
      if ($('[data-web-field]')) $('[data-web-field]').style.display = kind === 'folder' ? 'none' : '';
      if ($('[data-cookie-field]')) $('[data-cookie-field]').style.display = kind === 'chaoxing' ? '' : 'none';
      if ($('[data-watch-field]')) $('[data-watch-field]').style.display = kind === 'chaoxing' ? '' : 'none';
      if ($('[data-src-url]')) {
        $('[data-src-url]').placeholder = kind === 'chaoxing'
          ? 'https://mooc1.chaoxing.com/mycourse/studentcourse?courseId=...&clazzid=...'
          : 'https://jwc.example.edu.cn/notice/';
      }
    }
    $$('[data-src-kind]').forEach((r) => r.addEventListener('change', () => toggleKind(r.value)));

    // 课程下拉 + 白名单勾选列表
    API.getCourses().then((list) => {
      const sel = $('[data-src-course]');
      if (sel) {
        sel.innerHTML = '<option value="">（按文件名自动判断）</option>' +
          list.map((c) => '<option value="' + esc(c.name) + '">' + esc(c.name) + '</option>').join('');
      }
      const watch = $('[data-watch-list]');
      if (watch) {
        watch.innerHTML = list.length
          ? list.map((c) => (
              '<label class="check"><input type="checkbox" data-watch value="' + esc(c.name) + '"> ' +
              esc(c.name) + '</label>'
            )).join('')
          : '<span style="font-size:12px;color:var(--text-sub)">还没有课程，先去「课程名单」加课</span>';
      }
    });

    const confirm = $('[data-src-confirm]');
    if (confirm) {
      confirm.addEventListener('click', async () => {
        const kind = ($$('[data-src-kind]').find((r) => r.checked) || {}).value || 'folder';
        const payload = {
          kind,
          course: (($('[data-src-course]') || {}).value || '').trim(),
          label: (($('[data-src-label]') || {}).value || '').trim(),
          path: kind === 'folder' ? (($('[data-src-path]') || {}).value || '').trim() : '',
          url: kind === 'folder' ? '' : (($('[data-src-url]') || {}).value || '').trim(),
          cookie: kind === 'chaoxing' ? (($('[data-src-cookie]') || {}).value || '').trim() : '',
          watchCourses: kind === 'chaoxing' ? $$('[data-watch]:checked').map((i) => i.value) : []
        };
        const r = await API.addSource(payload);
        if (!r.ok) { toast(r.message || '添加失败', 'error'); return; }
        close();
        toast('已添加监控源');
        await initSources();
      });
    }

    $('[data-select-all]') && $('[data-select-all]').addEventListener('change', (e) => {
      $$('input[data-id]').forEach((i) => { i.checked = e.target.checked; });
    });

    const enable = $('[data-enable]');
    enable && enable.addEventListener('click', async () => {
      const ids = selected('data-id');
      if (!ids.length) { toast('先勾选监控源', 'error'); return; }
      await API.enableSources(ids, true);
      await initSources();
      toast('已启用 ' + ids.length + ' 个');
    });

    const disable = $('[data-disable]');
    disable && disable.addEventListener('click', async () => {
      const ids = selected('data-id');
      if (!ids.length) { toast('先勾选监控源', 'error'); return; }
      await API.enableSources(ids, false);
      await initSources();
      toast('已停用 ' + ids.length + ' 个');
    });

    const scanSel = $('[data-scan-selected]');
    scanSel && scanSel.addEventListener('click', () => withBusy(scanSel, '检查中…', async () => {
      const ids = selected('data-id');
      if (!ids.length) { toast('先勾选监控源', 'error'); return; }
      for (const id of ids) {
        try {
          await API.scan(null, id);
        } catch (e) {
          toast('检查失败：' + e.message, 'error');
        }
      }
      await initSources();
      toast('已检查 ' + ids.length + ' 个源');
    }));

    const scanAll = $('[data-scan-all]');
    scanAll && scanAll.addEventListener('click', () => withBusy(scanAll, '扫描中…', async () => {
      try {
        const r = await API.scan();
        const st = r.stats || {};
        toast('扫描完成：新归档 ' + (st.archived || 0) + ' 份，新通知 ' + (st.notices || 0) + ' 条');
      } catch (e) {
        toast('扫描失败：' + e.message, 'error');
      }
      await initSources();
    }));

    const remove = $('[data-remove]');
    remove && remove.addEventListener('click', async () => {
      const ids = selected('data-id');
      if (!ids.length) { toast('先勾选监控源', 'error'); return; }
      if (!confirm('删除 ' + ids.length + ' 个监控源？已归档的文件不受影响。')) return;
      await API.removeSources(ids);
      await initSources();
      toast('已删除');
    });
  }

  /* ---------------- 任务点 ---------------- */

  let TASK_FILTER = 'all';

  async function initTasks() {
    const data = await API.getTasks();
    const s = data.summary || {};
    $$('[data-task-stat]').forEach((n) => {
      n.textContent = s[n.dataset.taskStat] != null ? s[n.dataset.taskStat] : 0;
    });

    const items = (data.items || []).filter((it) =>
      TASK_FILTER === 'all' ? true : TASK_FILTER === 'pending' ? !it.done : it.done
    );
    const body = $('[data-task-body]');
    if (body) {
      body.innerHTML = items.length
        ? items.map((it) => (
            '<tr>' +
            '<td>' + esc(it.course) + '</td>' +
            '<td>' + esc(it.title) + '</td>' +
            '<td><span style="color:' + (it.done ? 'var(--success)' : 'var(--warning)') + ';font-weight:600">'
              + (it.done ? '已完成' : '未完成') + '</span>'
              + (!it.done && it.pend > 0 ? '<span style="color:var(--text-sub);font-size:11.5px"> · 还剩 ' + it.pend + ' 个任务点</span>' : '')
              + '</td>' +
            '<td class="mono" style="font-size:11.5px;white-space:nowrap">' + esc(it.firstSeen) + '</td>' +
            '<td class="mono" style="font-size:11.5px;white-space:nowrap">' + esc(it.updated) + '</td>' +
            '<td style="font-size:12px;color:var(--text-sub)">' + esc(it.source) + '</td>' +
            '</tr>'
          )).join('')
        : '<tr><td colspan="6" style="color:var(--text-faint);padding:26px 0;text-align:center">还没有任务点，先去「监控源」加一个学习通任务点源</td></tr>';
    }
    if ($('[data-task-count]')) $('[data-task-count]').textContent = items.length + ' 个';
    if ($('[data-task-foot]')) {
      $('[data-task-foot]').textContent =
        '共 ' + (s.total || 0) + ' 个 · 未完成 ' + (s.pending || 0) + ' 个 · 已完成 ' + (s.done || 0) + ' 个';
    }

    const cbody = $('[data-change-body]');
    if (cbody) {
      const changes = data.changes || [];
      cbody.innerHTML = changes.length
        ? changes.map((c) => {
            const color = c.action === '任务点已完成' || c.action === '任务点有进展'
              ? 'var(--success)'
              : c.action === '任务点重新打开' ? 'var(--danger)' : 'var(--warning)';
            return '<tr>' +
              '<td class="mono" style="font-size:11.5px;white-space:nowrap">' + esc(c.time) + '</td>' +
              '<td><span style="color:' + color + ';font-weight:600">' + esc(c.action) + '</span></td>' +
              '<td>' + esc(c.course || '—') + '</td>' +
              '<td style="font-size:12px;color:var(--text-sub)">' + esc(c.name || c.note || '—')
                + (c.action === '任务点有进展' && c.note ? ' <span style="color:var(--text-faint)">(' + esc(c.note) + ')</span>' : '')
                + '</td>' +
              '</tr>';
          }).join('')
        : '<tr><td colspan="4" style="color:var(--text-faint);padding:22px 0;text-align:center">还没有变化记录</td></tr>';
    }
  }

  function bindTasks() {
    $$('[data-filter]').forEach((btn) => {
      btn.addEventListener('click', () => {
        TASK_FILTER = btn.dataset.filter;
        $$('[data-filter]').forEach((b) => b.classList.toggle('is-on', b === btn));
        initTasks();
      });
    });
    const refresh = $('[data-refresh]');
    refresh && refresh.addEventListener('click', () => withBusy(refresh, '刷新中…', initTasks));
    const scan = $('[data-scan]');
    scan && scan.addEventListener('click', () => withBusy(scan, '扫描中…', async () => {
      try {
        await API.scan();
        toast('扫描完成');
      } catch (e) {
        toast('扫描失败：' + e.message, 'error');
      }
      await initTasks();
    }));
  }

  /* ---------------- 运行记录 ---------------- */

  async function initLogs() {
    const rows = await API.getLogs();
    const body = $('[data-log-body]');
    if (!body) return;
    body.innerHTML = rows.length
      ? rows.map((r) => (
          '<tr>' +
          '<td class="mono" style="font-size:11.5px;white-space:nowrap">' + esc(r.time) + '</td>' +
          '<td>' + esc(r.method) + '</td>' +
          '<td>' + esc(r.object) + '</td>' +
          '<td>' + esc(r.result) + '</td>' +
          '<td style="font-size:12px;color:var(--text-sub)">' + esc(r.note) + '</td>' +
          '</tr>'
        )).join('')
      : '<tr><td colspan="5" style="color:var(--text-faint);padding:26px 0;text-align:center">还没有记录</td></tr>';

    if ($('[data-log-count]')) $('[data-log-count]').textContent = '最近 ' + rows.length + ' 条记录';
    if ($('[data-log-total]')) $('[data-log-total]').textContent = rows.length;
  }

  function bindLogs() {
    const btn = $('[data-refresh]');
    btn && btn.addEventListener('click', () => withBusy(btn, '刷新中…', () => initLogs()));
    $$('[data-open-library]').forEach((b) => b.addEventListener('click', async () => {
      const r = await API.openPath('library');
      if (!r.ok) toast(r.message || '打不开目录', 'error');
    }));
  }

  /* ---------------- 设置 ---------------- */

  async function initSettings(settings) {
    if ($('[data-library]')) $('[data-library]').value = settings.library || '';
    if ($('[data-semester]')) $('[data-semester]').value = settings.semester || '';
    if ($('[data-val="interval"]')) $('[data-val="interval"]').textContent = settings.schedule.interval;
    if ($('[data-val="maxDepth"]')) $('[data-val="maxDepth"]').textContent = settings.schedule.maxDepth;
    if ($('[data-check-web]')) $('[data-check-web]').checked = !!settings.schedule.checkWeb;
    if ($('[data-skip-temp]')) $('[data-skip-temp]').checked = !!settings.schedule.skipTemp;
    $$('[data-copy-mode]').forEach((r) => { r.checked = r.value === settings.behavior.copyMode; });
    if ($('[data-rename-date]')) $('[data-rename-date]').checked = !!settings.behavior.renameWithDate;
    if ($('[data-notify]')) $('[data-notify]').checked = !!settings.behavior.notifyTray;
    if ($('[data-debug-html]')) $('[data-debug-html]').checked = !!settings.behavior.debugSaveHtml;

    $$('[data-step]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const key = btn.dataset.step;
        const node = $('[data-val="' + key + '"]');
        if (!node) return;
        const dir = Number(btn.dataset.dir);
        const min = key === 'interval' ? 1 : 1;
        const max = key === 'interval' ? 120 : 8;
        const next = Math.min(max, Math.max(min, Number(node.textContent) + dir));
        node.textContent = next;
      });
    });
  }

  function bindSettings(settings) {
    const save = $('[data-save]');
    save && save.addEventListener('click', () => withBusy(save, '保存中…', async () => {
      const payload = {
        library: ($('[data-library]') || {}).value || '',
        semester: ($('[data-semester]') || {}).value || '',
        schedule: {
          enabled: $('[data-plan-switch]') ? $('[data-plan-switch]').getAttribute('aria-checked') === 'true' : settings.schedule.enabled,
          interval: Number(($('[data-val="interval"]') || {}).textContent || 10),
          maxDepth: Number(($('[data-val="maxDepth"]') || {}).textContent || 3),
          checkWeb: !!($('[data-check-web]') || {}).checked,
          skipTemp: !!($('[data-skip-temp]') || {}).checked
        },
        behavior: {
          copyMode: ($$('[data-copy-mode]').find((r) => r.checked) || {}).value || 'copy',
          renameWithDate: !!($('[data-rename-date]') || {}).checked,
          notifyTray: !!($('[data-notify]') || {}).checked,
          debugSaveHtml: !!($('[data-debug-html]') || {}).checked
        }
      };
      const r = await API.saveSettings(payload);
      if (!r.ok) { toast(r.message || '保存失败', 'error'); return; }
      const next = r.settings || payload;
      applyChrome(next);
      if ($('[data-save-ok]')) {
        $('[data-save-ok]').textContent = '已保存';
        setTimeout(() => { if ($('[data-save-ok]')) $('[data-save-ok]').textContent = ''; }, 2000);
      }
      toast('设置已保存');
    }));

    const sw = $('[data-plan-switch]');
    sw && sw.addEventListener('click', () => {
      const now = sw.getAttribute('aria-checked') === 'true';
      sw.setAttribute('aria-checked', now ? 'false' : 'true');
    });

    $$('[data-open-library]').forEach((b) => b.addEventListener('click', async () => {
      const r = await API.openPath('library');
      if (!r.ok) toast(r.message || '打不开目录', 'error');
    }));
  }

  /* ---------------- 启动 ---------------- */

  (async () => {
    const settings = await loadSettings();
    applyChrome(settings);
    try {
      if (page === 'overview') { bindOverview(); await initOverview(settings); }
      if (page === 'courses') { await initCourses(); bindCourses(); }
      if (page === 'sources') { await initSources(); bindSources(); }
      if (page === 'tasks') { await initTasks(); bindTasks(); }
      if (page === 'logs') { await initLogs(); bindLogs(); }
      if (page === 'settings') { await initSettings(settings); bindSettings(settings); }
    } catch (e) {
      toast('加载失败：' + e.message, 'error');
    }
  })();
})();
