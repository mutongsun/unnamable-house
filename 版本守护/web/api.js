/* api.js —— 数据层：只连本地 127.0.0.1:8789 的接口，同源请求，无外部依赖。 */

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
    groups: (filter) => get('/api/groups?filter=' + encodeURIComponent(filter || 'all')),
    folders: () => get('/api/folders'),
    records: () => get('/api/records'),
    settings: () => get('/api/settings'),
    saveSettings: (body) => post('/api/settings', body),
    scan: () => post('/api/scan'),
    scanFolder: (id) => post('/api/scan/folder', { id }),
    scanStatus: () => get('/api/scan/status'),
    addFolder: (path, label) => post('/api/folders/add', { path, label }),
    removeFolders: (ids) => post('/api/folders/remove', { ids }),
    enableFolders: (ids, enabled) => post('/api/folders/enable', { ids, enabled }),
    openFolder: (id) => post('/api/folders/open', { id }),
    openFile: (id) => post('/api/open', { id }),
    restore: (id) => post('/api/restore', { id }),
    renameGroup: (id, title) => post('/api/group/rename', { id, title }),
    diff: (a, b) => get('/api/diff?a=' + a + '&b=' + b),
  };
})();
