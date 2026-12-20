/* api.js —— 数据层。
   优先连本地接口 http://127.0.0.1:8788（python -m app.webapi 或 main.py 启动）；
   连不上就退回内置 mock，直接双击 html 也能看界面。 */

const API = (() => {
  const BASE = 'http://127.0.0.1:8788';
  const delay = (ms) => new Promise((r) => setTimeout(r, ms));
  let mode = 'unknown';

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

  /* ---------------- 离线 mock ---------------- */

  const clone = (v) => JSON.parse(JSON.stringify(v));
  const state = {
    courses: clone(window.MOCK.courses),
    sources: clone(window.MOCK.sources),
    logs: clone(window.MOCK.logs),
    settings: clone(window.MOCK.settings),
    overview: clone(window.MOCK.overview)
  };

  const local = {
    async getOverview() {
      await delay(50);
      const today = state.courses.reduce((n, c) => n + (c.today || 0), 0);
      return {
        ...state.overview,
        summary: {
          courses: state.courses.filter((c) => c.enabled).length,
          today,
          notices: state.overview.summary.notices,
          archived: state.overview.summary.archived
        },
        plan: {
          ...state.overview.plan,
          enabled: state.settings.schedule.enabled,
          interval: state.settings.schedule.interval,
          checkWeb: state.settings.schedule.checkWeb,
          library: state.settings.library,
          semester: state.settings.semester,
          nextRun: state.settings.schedule.enabled ? '每 ' + state.settings.schedule.interval + ' 分钟' : '已暂停'
        }
      };
    },
    async getCourses() {
      await delay(40);
      return state.courses.map((c) => ({ ...c }));
    },
    async getSources() {
      await delay(40);
      return state.sources.map((s) => ({ ...s }));
    },
    async getLogs() {
      await delay(40);
      return state.logs.map((l) => ({ ...l }));
    },
    async getTasks() {
      await delay(40);
      return clone(window.MOCK.tasks);
    },
    async getSettings() {
      await delay(30);
      return clone(state.settings);
    },
    async saveSettings(patch) {
      await delay(160);
      state.settings = {
        ...state.settings,
        ...patch,
        schedule: { ...state.settings.schedule, ...(patch.schedule || {}) },
        behavior: { ...state.settings.behavior, ...(patch.behavior || {}) }
      };
      return { ok: true, settings: clone(state.settings) };
    },
    async addCourse(payload) {
      await delay(120);
      if (!payload.name) return { ok: false, message: '课程名不能为空' };
      if (state.courses.some((c) => c.name === payload.name)) return { ok: false, message: '已经有这门课了' };
      state.courses.unshift({
        name: payload.name,
        enabled: true,
        keywords: payload.keywords || [],
        teacher: '',
        today: 0,
        sources: 0,
        folder: state.settings.library + '\\' + state.settings.semester + '\\' + payload.name
      });
      return { ok: true };
    },
    async removeCourses(names) {
      await delay(100);
      state.courses = state.courses.filter((c) => !names.includes(c.name));
      return { ok: true };
    },
    async enableCourses(names, enabled) {
      await delay(100);
      state.courses.forEach((c) => { if (names.includes(c.name)) c.enabled = enabled; });
      return { ok: true };
    },
    async addSource(payload) {
      await delay(120);
      const id = 's' + (state.sources.length + 1);
      state.sources.push({
        id,
        kind: payload.kind,
        kindLabel: payload.kind === 'web' ? '公告页' : '本地文件夹',
        label: payload.label || payload.path || payload.url,
        course: payload.course || '',
        path: payload.path || '',
        url: payload.url || '',
        enabled: true,
        state: '正常',
        keywords: payload.keywords || []
      });
      return { ok: true, id };
    },
    async removeSources(ids) {
      await delay(100);
      state.sources = state.sources.filter((s) => !ids.includes(s.id));
      return { ok: true };
    },
    async enableSources(ids, enabled) {
      await delay(100);
      state.sources.forEach((s) => { if (ids.includes(s.id)) s.enabled = enabled; });
      return { ok: true };
    },
    async ackNotice(id) {
      await delay(80);
      state.overview.notices = state.overview.notices.filter((n) => n.id !== id);
      state.overview.summary.notices = state.overview.notices.length;
      return { ok: true };
    },
    async scan(onProgress) {
      await delay(700);
      if (onProgress) onProgress();
      const stats = { scanned: 36, archived: 1, duplicate: 0, skipped: 34, failed: 0, missing: 0, notices: 0 };
      state.logs.unshift({
        id: 'e' + Date.now(),
        time: new Date().toTimeString().slice(0, 5),
        method: '扫描完成',
        object: '—',
        result: '记录',
        note: '离线预览：新归档 1 份（示例数据）'
      });
      return { ok: true, stats };
    },
    async scanStatus() {
      return { running: false, stats: null };
    },
    async openPath() {
      return { ok: false, message: '离线预览模式无法打开目录' };
    }
  };

  /* ---------------- 本地接口 ---------------- */

  const remote = {
    getOverview: () => req('/api/overview'),
    getCourses: () => req('/api/courses'),
    getSources: () => req('/api/sources'),
    getLogs: () => req('/api/records'),
    getTasks: () => req('/api/tasks'),
    getSettings: () => req('/api/settings'),
    saveSettings: (patch) => req('/api/settings', 'POST', patch),
    addCourse: (payload) => req('/api/courses/add', 'POST', payload),
    removeCourses: (names) => req('/api/courses/remove', 'POST', { names }),
    enableCourses: (names, enabled) => req('/api/courses/enable', 'POST', { names, enabled }),
    addSource: (payload) => req('/api/sources/add', 'POST', payload),
    removeSources: (ids) => req('/api/sources/remove', 'POST', { ids }),
    enableSources: (ids, enabled) => req('/api/sources/enable', 'POST', { ids, enabled }),
    ackNotice: (id) => req('/api/notices/ack', 'POST', { id }),
    openPath: (target, id) => req('/api/open', 'POST', { target, id }),
    async scan(onProgress, sourceId) {
      const started = await req('/api/scan', 'POST', { sourceId: sourceId || '' });
      if (!started.ok) throw new Error(started.message || '启动失败');
      if (onProgress) onProgress();
      for (;;) {
        await delay(600);
        const st = await req('/api/scan/status');
        if (!st.running) {
          if (st.error) throw new Error(st.error);
          return { ok: true, stats: st.stats || {} };
        }
      }
    },
    scanStatus: () => req('/api/scan/status')
  };

  function pick(name) {
    return async (...args) => ((await detect()) === 'remote' ? remote[name] : local[name])(...args);
  }

  return {
    state,
    mode: () => mode,
    getOverview: pick('getOverview'),
    getCourses: pick('getCourses'),
    getSources: pick('getSources'),
    getLogs: pick('getLogs'),
    getTasks: pick('getTasks'),
    getSettings: pick('getSettings'),
    saveSettings: pick('saveSettings'),
    addCourse: pick('addCourse'),
    removeCourses: pick('removeCourses'),
    enableCourses: pick('enableCourses'),
    addSource: pick('addSource'),
    removeSources: pick('removeSources'),
    enableSources: pick('enableSources'),
    ackNotice: pick('ackNotice'),
    scan: pick('scan'),
    scanStatus: pick('scanStatus'),
    openPath: async (target, id) =>
      (await detect()) === 'remote'
        ? remote.openPath(target, id)
        : local.openPath()
  };
})();
