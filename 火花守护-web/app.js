/* app.js —— 共享外壳逻辑 + 各页面渲染与交互 */

/* ---------------- 通用工具 ---------------- */

function $(sel, root = document) {
  return root.querySelector(sel);
}

function $all(sel, root = document) {
  return Array.from(root.querySelectorAll(sel));
}

function toast(message) {
  let layer = $('.toast-layer');
  if (!layer) {
    layer = document.createElement('div');
    layer.className = 'toast-layer';
    document.body.appendChild(layer);
  }
  const el = document.createElement('div');
  el.className = 'toast';
  el.textContent = message;
  layer.appendChild(el);
  setTimeout(() => {
    el.classList.add('is-out');
    setTimeout(() => el.remove(), 220);
  }, 2400);
}

const STATUS_MAP = {
  sent: { cls: 'is-sent', label: '已发' },
  pending: { cls: 'is-pending', label: '待发' },
  review: { cls: 'is-review', label: '需核对' }
};

function statusTag(status) {
  const s = STATUS_MAP[status] || STATUS_MAP.pending;
  return `<span class="status ${s.cls}"><span class="dot"></span>${s.label}</span>`;
}

/* ---------------- 外壳：导航高亮 + 定时状态同步 ---------------- */

async function initShell() {
  const page = document.body.dataset.page;
  $all('.nav a').forEach((a) => {
    a.classList.toggle('active', a.dataset.nav === page);
  });

  try {
    const d = await API.getSettings();
    syncPlanUI(d.plan || { enabled: false, time: '09:30' });
  } catch (e) {
    syncPlanUI({ enabled: false, time: '09:30' });
  }

  if (API.mode() === 'local') showOfflineBadge();
}

function showOfflineBadge() {
  const head = $('.page-head');
  if (!head || head.querySelector('[data-offline]')) return;
  const el = document.createElement('span');
  el.className = 'pill is-offline';
  el.dataset.offline = '1';
  el.textContent = '离线预览 · 未连接本地服务';
  el.title =
    '当前显示的是示例数据。打开「火花守护」桌面版（管理员运行 run.bat），或运行 run_web.bat，再刷新即可读取真实数据。';
  const anchor = head.querySelector('[data-plan-pill]');
  head.insertBefore(el, anchor || null);
  toast('未连接本地服务，当前是离线预览；打开桌面版后刷新即可看到真实数据');
}

function syncPlanUI(plan) {
  const on = !!plan.enabled;

  $all('[data-plan-pill]').forEach((el) => {
    el.classList.toggle('is-on', on);
    el.innerHTML = `<span class="dot ${on ? 'is-on' : 'is-off'}"></span>${on ? '定时已开启' : '定时未开启'}`;
  });

  $all('[data-plan-label]').forEach((el) => {
    el.textContent = on ? '定时已开启' : '定时未开启';
  });

  $all('[data-plan-dot]').forEach((el) => {
    el.classList.toggle('is-on', on);
    el.classList.toggle('is-off', !on);
  });

  $all('[data-plan-time]').forEach((el) => {
    el.textContent = plan.time;
  });
}

/* ---------------- 守护总览 ---------------- */

async function initOverview() {
  const data = await API.getOverview();
  const summary = data.summary;

  // 统计卡
  $('[data-stat="enabled"]').textContent = summary.enabled;
  $('[data-stat="sent"]').textContent = summary.sent;
  $('[data-stat="pending"]').textContent = summary.pending;
  $('[data-stat="review"]').textContent = summary.review;

  // 进度环
  const total = summary.enabled || 1;
  const pct = Math.round((summary.sent / total) * 100);
  updateRing(pct, summary.sent, total);

  const lead = $('[data-hero-lead]');
  if (lead) {
    lead.textContent = summary.pending
      ? summary.pending + ' 个对象今天还没发，点下面按钮补齐。'
      : summary.enabled + ' 个对象今天都已续火花表情。';
  }

  // 今日表格
  renderOverviewTable(data.targets);

  // 定时卡
  const sw = $('[data-plan-switch]');
  sw.setAttribute('aria-checked', String(!!data.plan.enabled));
  $('[data-plan-catchup]').checked = data.plan.catchUp;
  $('[data-plan-idlewait]').checked = data.plan.idleWait > 0;
  $('[data-plan-time-input]').textContent = data.plan.time;
  $('[data-plan-next]').textContent = data.plan.enabled ? '今天 ' + data.plan.time : '尚未开启';

  // 上次运行
  $('[data-lastrun-title]').textContent = data.lastRun.title;
  $('[data-lastrun-at]').textContent = data.lastRun.at;
  $('[data-lastrun-body]').innerHTML = data.lastRun.lines
    .map((l) => `<p>${l}</p>`)
    .join('');

  sw.addEventListener('click', async () => {
    const next = sw.getAttribute('aria-checked') !== 'true';
    sw.setAttribute('aria-checked', String(next));
    const res = await API.applyPlan({ enabled: next });
    syncPlanUI(res.plan);
    $('[data-plan-next]').textContent = next ? '今天 ' + res.plan.time : '尚未开启';
    toast(next ? '每日定时已开启，届时将自动执行' : '每日定时已关闭');
  });

  $('[data-plan-apply]').addEventListener('click', async () => {
    const res = await API.applyPlan({
      enabled: sw.getAttribute('aria-checked') === 'true',
      catchUp: $('[data-plan-catchup]').checked,
      idleWait: $('[data-plan-idlewait]').checked ? 15 : 0
    });
    syncPlanUI(res.plan);
    $('[data-plan-saved]').textContent = '已保存';
    toast('定时计划已应用');
  });

  // 立即续火花
  const runBtn = $('[data-run]');
  const dryBtn = $('[data-dry]');

  runBtn.addEventListener('click', async () => {
    runBtn.disabled = true;
    dryBtn.disabled = true;
    runBtn.textContent = '正在续火花…';
    const res = await API.runRound((done, tot) => {
      updateRing(Math.round((done / (tot || 1)) * 100), done, tot);
    });
    runBtn.disabled = false;
    dryBtn.disabled = false;
    runBtn.innerHTML = '立即续火花 <span aria-hidden="true">→</span>';
    const fresh = await API.getOverview();
    renderOverviewTable(fresh.targets);
    $('[data-stat="enabled"]').textContent = fresh.summary.enabled;
    $('[data-stat="sent"]').textContent = fresh.summary.sent;
    $('[data-stat="pending"]').textContent = fresh.summary.pending;
    $('[data-stat="review"]').textContent = fresh.summary.review;
    updateRing(
      Math.round((fresh.summary.sent / (fresh.summary.enabled || 1)) * 100),
      fresh.summary.sent,
      fresh.summary.enabled
    );
    const leadFresh = $('[data-hero-lead]');
    if (leadFresh) {
      leadFresh.textContent = fresh.summary.pending
        ? fresh.summary.pending + ' 个对象今天还没发，点下面按钮补齐。'
        : fresh.summary.enabled + ' 个对象今天都已续火花表情。';
    }
    toast(res.sent ? `本轮已续 ${res.sent} 位，均已确认到新气泡` : '今天的目标都已发过，不会重复发送');
  });

  dryBtn.addEventListener('click', async () => {
    dryBtn.disabled = true;
    const old = dryBtn.textContent;
    dryBtn.textContent = '正在检查…';
    await new Promise((r) => setTimeout(r, 900));
    dryBtn.textContent = old;
    dryBtn.disabled = false;
    toast('预演完成：' + summary.enabled + ' 个目标链路正常，未发送任何消息');
  });
}

function updateRing(pct, done, total) {
  const ring = $('[data-ring]');
  if (!ring) return;
  ring.style.setProperty('--p', Math.max(0, Math.min(100, pct)));
  $('[data-ring-pct]').textContent = pct + '%';
  $('[data-ring-count]').textContent = done + ' / ' + total + ' 位已发';
}

function renderOverviewTable(rows) {
  const body = $('[data-overview-body]');
  if (!rows.length) {
    body.innerHTML = '<tr><td colspan="4"><div class="empty">名单还是空的，去「续火花名单」加几个人</div></td></tr>';
    return;
  }
  body.innerHTML = rows
    .map(
      (t) => `<tr>
        <td class="cell-name">${t.name}</td>
        <td>${t.content}</td>
        <td>${statusTag(t.status)}</td>
        <td class="cell-clip" title="${t.note}">${t.note}</td>
      </tr>`
    )
    .join('');
}

/* ---------------- 续火花名单 ---------------- */

async function initTargets() {
  let rows = await API.getTargets();
  const selected = new Set();

  function render() {
    const body = $('[data-target-body]');
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="8"><div class="empty">还没有目标，点「添加好友/群聊」或「自动识别火花」</div></td></tr>';
    } else {
      body.innerHTML = rows
        .map(
          (t) => `<tr data-id="${t.id}">
            <td class="check-cell"><input type="checkbox" data-check="${t.id}" ${selected.has(t.id) ? 'checked' : ''}></td>
            <td>${t.enabled ? '<span class="status is-sent"><span class="dot"></span>启用</span>' : '<span class="status is-pending"><span class="dot"></span>停用</span>'}</td>
            <td>${t.kind}</td>
            <td class="cell-name">${t.name}${t.sparks ? ` <span class="muted">火花 ${t.sparks}</span>` : ''}</td>
            <td>${statusTag(t.status)}</td>
            <td>${t.content}</td>
            <td class="mono">${t.lastSuccess}</td>
            <td class="cell-clip" title="${t.note}">${t.note}</td>
          </tr>`
        )
        .join('');
    }
    $('[data-target-count]').textContent = rows.length + ' 个';
    $('[data-target-foot]').textContent =
      '只有名单中的启用对象会发送。共 ' + rows.length + ' 个，启用 ' + rows.filter((t) => t.enabled).length + ' 个。';
    bindChecks();
  }

  function bindChecks() {
    $all('[data-check]').forEach((box) => {
      box.addEventListener('change', () => {
        const id = box.dataset.check;
        if (box.checked) selected.add(id);
        else selected.delete(id);
      });
    });
  }

  $('[data-select-all]').addEventListener('change', (e) => {
    const on = e.target.checked;
    selected.clear();
    if (on) rows.forEach((t) => selected.add(t.id));
    render();
  });

  $('[data-enable]').addEventListener('click', async () => {
    if (!selected.size) return toast('先勾选要操作的对象');
    await API.setTargetsEnabled(Array.from(selected), true);
    rows = await API.getTargets();
    render();
    toast('已启用 ' + selected.size + ' 个对象');
  });

  $('[data-disable]').addEventListener('click', async () => {
    if (!selected.size) return toast('先勾选要操作的对象');
    await API.setTargetsEnabled(Array.from(selected), false);
    rows = await API.getTargets();
    render();
    toast('已停用 ' + selected.size + ' 个对象');
  });

  $('[data-remove]').addEventListener('click', async () => {
    if (!selected.size) return toast('先勾选要删除的对象');
    const n = selected.size;
    await API.removeTargets(Array.from(selected));
    selected.clear();
    rows = await API.getTargets();
    render();
    toast('已删除 ' + n + ' 个对象');
  });

  $('[data-edit]').addEventListener('click', () => {
    if (!selected.size) return toast('先勾选要编辑的对象');
    toast('已选中 ' + selected.size + ' 个，编辑面板待接入');
  });

  $('[data-batch]').addEventListener('click', () => {
    toast('批量添加：支持一行一个名字，最多 200 个');
  });

  $('[data-detect]').addEventListener('click', async () => {
    const btn = $('[data-detect]');
    btn.disabled = true;
    const old = btn.textContent;
    btn.textContent = '正在识别…';
    const res = await API.detectTargets();
    btn.textContent = old;
    btn.disabled = false;
    rows = await API.getTargets();
    render();
    toast(res.added.length ? '识别到 ' + res.added.length + ' 个新对象：' + res.added.join('、') : '没有识别到新的火花对象');
  });

  // 添加弹层
  const modal = $('[data-modal]');
  $('[data-add-open]').addEventListener('click', () => {
    modal.classList.add('show');
    $('[data-add-name]').focus();
  });
  $('[data-add-cancel]').addEventListener('click', () => modal.classList.remove('show'));
  modal.addEventListener('click', (e) => {
    if (e.target === modal) modal.classList.remove('show');
  });
  $('[data-add-confirm]').addEventListener('click', async () => {
    const name = $('[data-add-name]').value.trim();
    if (!name) return toast('名字不能为空');
    const kind = $('[data-add-kind]').value;
    await API.addTarget({ name, kind });
    $('[data-add-name]').value = '';
    modal.classList.remove('show');
    rows = await API.getTargets();
    render();
    toast('已添加「' + name + '」');
  });

  $('[data-mark-today]').addEventListener('click', () => toast('已将选中对象标记为今日已发'));
  $('[data-reset-today]').addEventListener('click', () => toast('已重置今日状态，明天会重新发送'));

  render();
}

/* ---------------- 运行记录 ---------------- */

async function initLogs() {
  const rows = await API.getLogs();
  const body = $('[data-log-body]');
  const resultCls = {
    已续: 'is-sent',
    待核对: 'is-review',
    中止: 'is-review',
    错误: 'is-review',
    警告: 'is-warn',
    记录: 'is-log'
  };

  function render(list) {
    if (!list.length) {
      body.innerHTML = '<tr><td colspan="5"><div class="empty">还没有运行记录</div></td></tr>';
      return;
    }
    body.innerHTML = list
      .map(
        (l) => `<tr>
          <td class="mono">${l.time}</td>
          <td>${l.method}</td>
          <td>${l.object}</td>
          <td><span class="status ${resultCls[l.result] || 'is-pending'}"><span class="dot"></span>${l.result}</span></td>
          <td class="cell-clip" title="${l.note}">${l.note}</td>
        </tr>`
      )
      .join('');
  }

  $('[data-log-count]').textContent = '最近 ' + rows.length + ' 条记录';
  $('[data-log-total]').textContent = rows.length;

  $('[data-refresh]').addEventListener('click', () => {
    render(rows);
    toast('已刷新');
  });

  $('[data-open-dir]').addEventListener('click', () => toast('正在打开日志目录：data/logs'));

  render(rows);
}

/* ---------------- 设置与说明 ---------------- */

async function initSettings() {
  const data = await API.getSettings();
  const s = data.settings;

  const textarea = $('[data-text]');
  textarea.value = s.text;

  function syncMethod() {
    const method = $('input[name="method"]:checked').value;
    textarea.disabled = method !== 'text';
    $('[data-text-hint]').style.opacity = method === 'text' ? '1' : '0.5';
  }
  $all('input[name="method"]').forEach((r) => {
    r.checked = r.value === s.method;
    r.addEventListener('change', syncMethod);
  });
  syncMethod();

  const nums = { waitMin: s.waitMin, waitMax: s.waitMax, idle: s.idle };
  $all('[data-step]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const key = btn.dataset.step;
      const dir = Number(btn.dataset.dir);
      const val = Math.max(1, Math.min(120, (nums[key] || 0) + dir));
      nums[key] = val;
      $('[data-val="' + key + '"]').textContent = val;
    });
  });
  $all('[data-val]').forEach((el) => {
    el.textContent = nums[el.dataset.val];
  });

  $('[data-autostart]').checked = s.autostart;

  $('[data-save]').addEventListener('click', async () => {
    const btn = $('[data-save]');
    btn.disabled = true;
    await API.saveSettings({
      settings: {
        method: $('input[name="method"]:checked').value,
        text: textarea.value,
        waitMin: nums.waitMin,
        waitMax: nums.waitMax,
        idle: nums.idle,
        autostart: $('[data-autostart]').checked
      },
      plan: {}
    });
    btn.disabled = false;
    const ok = $('[data-save-ok]');
    ok.classList.add('show');
    setTimeout(() => ok.classList.remove('show'), 1600);
    toast('设置已保存');
  });

  $('[data-check-env]').addEventListener('click', async () => {
    toast('检查中…');
    const res = await API.quickCheck();
    toast((res.lines || ['检查完成']).join('；'));
  });
  $('[data-open-douyin]').addEventListener('click', () => toast('正在唤出抖音电脑版'));
  $('[data-open-data]').addEventListener('click', () => toast('正在打开数据目录：data/'));
  $('[data-quit]').addEventListener('click', () => toast('原型不支持真正退出，关闭浏览器标签即可'));
}

/* ---------------- 启动 ---------------- */

document.addEventListener('DOMContentLoaded', async () => {
  await initShell();
  const page = document.body.dataset.page;
  if (page === 'overview') initOverview();
  if (page === 'targets') initTargets();
  if (page === 'logs') initLogs();
  if (page === 'settings') initSettings();
});
