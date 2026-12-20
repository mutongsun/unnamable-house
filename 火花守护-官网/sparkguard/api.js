/* api.js —— 数据层。
   优先连本地接口 http://127.0.0.1:8787（由 run_web.bat / python -m app.webapi 启动）；
   连不上就自动退回到内置 mock，所以直接双击 index.html 也能看。 */

const API = (() => {
  const BASE = 'http://127.0.0.1:8787';
  const delay = (ms) => new Promise((r) => setTimeout(r, ms));

  let mode = 'unknown'; // unknown | remote | local

  async function req(path, method = 'GET', body) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 8000);
    try {
      const res = await fetch(BASE + path, {
        method,
        signal: ctrl.signal,
        headers: body ? { 'Content-Type': 'application/json' } : undefined,
        body: body ? JSON.stringify(body) : undefined
      });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      return await res.json();
    } finally {
      clearTimeout(timer);
    }
  }

  async function detect() {
    if (mode !== 'unknown') return mode;
    try {
      const r = await req('/api/ping');
      mode = r && r.ok ? 'remote' : 'local';
    } catch (e) {
      mode = 'local';
    }
    return mode;
  }

  /* ---------------- 本地 mock（离线回退，与接口同形） ---------------- */

  const state = {
    targets: window.MOCK.targets.map((t) => ({ ...t })),
    logs: window.MOCK.logs.map((l) => ({ ...l })),
    plan: { ...window.MOCK.plan },
    settings: { ...window.MOCK.settings },
    lastRun: { ...window.MOCK.lastRun }
  };

  function summary() {
    const active = state.targets.filter((t) => t.enabled);
    return {
      enabled: active.length,
      sent: active.filter((t) => t.status === 'sent').length,
      pending: active.filter((t) => t.status === 'pending').length,
      review: active.filter((t) => t.status === 'review').length
    };
  }

  const local = {
    async getOverview() {
      await delay(60);
      return {
        summary: summary(),
        targets: state.targets.slice(0, 6),
        plan: { ...state.plan, nextRun: state.plan.enabled ? '今天 ' + state.plan.time : '尚未开启' },
        lastRun: { ...state.lastRun }
      };
    },
    async getTargets() {
      await delay(60);
      return state.targets.map((t) => ({ ...t }));
    },
    async getLogs() {
      await delay(60);
      return state.logs.map((l) => ({ ...l }));
    },
    async getSettings() {
      await delay(40);
      return { plan: { ...state.plan }, settings: { ...state.settings } };
    },
    async saveSettings(patch) {
      await delay(180);
      state.settings = { ...state.settings, ...patch.settings };
      state.plan = { ...state.plan, ...patch.plan };
      return { ok: true };
    },
    async applyPlan(plan) {
      await delay(220);
      state.plan = { ...state.plan, ...plan };
      return { ok: true, plan: { ...state.plan } };
    },
    async runRound(onProgress) {
      const enabled = state.targets.filter((t) => t.enabled);
      const total = enabled.length;
      const pending = enabled.filter((t) => t.status !== 'sent');
      let done = total - pending.length;
      for (const t of pending) {
        await delay(520);
        t.status = 'sent';
        t.lastSuccess = '2026-12-19';
        t.note = '已发送「续火花」表情，并在会话中确认到新气泡';
        done += 1;
        if (onProgress) onProgress(done, total);
      }
      if (pending.length) {
        state.logs.unshift({
          id: 'run-' + Date.now(),
          time: '12-19 ' + new Date().toTimeString().slice(0, 8),
          method: '手动执行',
          object: '—',
          result: '已续',
          note: '本轮成功 ' + pending.length + ' 位，已在会话中确认到新气泡'
        });
      }
      return { ok: true, sent: pending.length, total };
    },
    async setTargetsEnabled(ids, enabled) {
      await delay(120);
      state.targets.forEach((t) => {
        if (ids.includes(t.id)) t.enabled = enabled;
      });
      return { ok: true };
    },
    async removeTargets(ids) {
      await delay(140);
      state.targets = state.targets.filter((t) => !ids.includes(t.id));
      return { ok: true };
    },
    async addTarget(payload) {
      await delay(120);
      const t = {
        id: 't' + Date.now(),
        name: payload.name,
        kind: payload.kind || '好友',
        enabled: true,
        status: 'pending',
        content: '续火花表情',
        sparks: 0,
        lastSuccess: '—',
        note: '今天还没发'
      };
      state.targets.unshift(t);
      return t;
    },
    async detectTargets() {
      await delay(900);
      const found = [
        { name: '简历测评群', kind: '群聊' },
        { name: 'github★互助', kind: '群聊' },
        { name: '计算机专业交流', kind: '群聊' }
      ];
      const existing = new Set(state.targets.map((t) => t.name));
      const added = [];
      for (const f of found) {
        if (existing.has(f.name)) continue;
        state.targets.push({
          id: 't' + Date.now() + Math.random().toString(16).slice(2, 6),
          name: f.name,
          kind: f.kind,
          enabled: true,
          status: 'pending',
          content: '续火花表情',
          sparks: 0,
          lastSuccess: '—',
          note: '自动识别加入'
        });
        added.push(f.name);
      }
      return { ok: true, added };
    }
  };

  /* ---------------- 远程实现 ---------------- */

  const remote = {
    getOverview: () => req('/api/overview'),
    getTargets: () => req('/api/targets'),
    getLogs: () => req('/api/logs'),
    getSettings: () => req('/api/settings'),
    saveSettings: (patch) => req('/api/settings', 'POST', patch),
    applyPlan: (plan) => req('/api/plan', 'POST', plan),
    setTargetsEnabled: (ids, enabled) => req('/api/targets/enable', 'POST', { ids, enabled }),
    removeTargets: (ids) => req('/api/targets/remove', 'POST', { ids }),
    addTarget: (payload) => req('/api/targets/add', 'POST', payload),
    detectTargets: () => req('/api/targets/detect', 'POST', {}),
    quickCheck: () => req('/api/quickcheck', 'POST', {}),
    async runRound(onProgress) {
      const started = await req('/api/run', 'POST', { dryRun: false });
      if (!started.ok) throw new Error(started.message || '启动失败');
      for (;;) {
        await delay(900);
        const s = await req('/api/run/status');
        if (onProgress) onProgress(s.done || 0, s.total || 0);
        if (!s.running) return s.result || { ok: true, sent: 0 };
      }
    }
  };

  function pick(name) {
    return async (...args) => ((await detect()) === 'remote' ? remote[name] : local[name])(...args);
  }

  return {
    state,
    mode: () => mode,
    getOverview: pick('getOverview'),
    getTargets: pick('getTargets'),
    getLogs: pick('getLogs'),
    getSettings: pick('getSettings'),
    saveSettings: pick('saveSettings'),
    applyPlan: pick('applyPlan'),
    setTargetsEnabled: pick('setTargetsEnabled'),
    removeTargets: pick('removeTargets'),
    addTarget: pick('addTarget'),
    detectTargets: pick('detectTargets'),
    runRound: async (onProgress) => ((await detect()) === 'remote' ? remote : local).runRound(onProgress),
    quickCheck: async () =>
      (await detect()) === 'remote'
        ? remote.quickCheck()
        : { ok: true, lines: ['离线预览：未连接本地接口，无法检查抖音环境'] }
  };
})();
