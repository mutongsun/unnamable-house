/* api.js —— 数据层：只连本地 127.0.0.1:8790 的接口，同源请求，无外部依赖。 */

const API = (() => {
  let online = true;

  async function req(path, method = 'GET', body) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 12000);
    try {
      const res = await fetch(path, {
        method,
        signal: ctrl.signal,
        headers: body ? { 'Content-Type': 'application/json' } : undefined,
        body: body ? JSON.stringify(body) : undefined,
      });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      online = true;
      return await res.json();
    } catch (err) {
      online = false;
      throw err;
    } finally {
      clearTimeout(timer);
    }
  }

  const get = (p) => req(p);
  const post = (p, b) => req(p, 'POST', b || {});

  return {
    isOnline: () => online,
    ping: () => get('/api/ping'),
    overview: () => get('/api/overview'),
    nodes: (filter, course) => get('/api/nodes?filter=' + encodeURIComponent(filter || 'all') + (course ? '&course=' + encodeURIComponent(course) : '')),
    courses: () => get('/api/courses'),
    records: () => get('/api/records'),
    settings: () => get('/api/settings'),
    saveSettings: (body) => post('/api/settings', body),
    scan: () => post('/api/scan'),
    scanStatus: () => get('/api/scan/status'),
    session: () => get('/api/session'),
    sessionStart: () => post('/api/session/start'),
    sessionNext: () => post('/api/session/next'),
    sessionStop: () => post('/api/session/stop'),
    openNode: (id) => post('/api/open', { id }),
    addCourse: (name, url) => post('/api/courses/add', { name, url }),
    removeCourses: (ids) => post('/api/courses/remove', { ids }),
    enableCourses: (ids, enabled) => post('/api/courses/enable', { ids, enabled }),
  };
})();
