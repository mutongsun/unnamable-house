#!/usr/bin/env node
/**
 * 官网自动化校验：本地静态一致性检查 + 线上巡检。
 *
 * 用法：
 *   node ops/validate.mjs                 # 只查本地仓库
 *   node ops/validate.mjs --online        # 再查一遍线上站点
 *   node ops/validate.mjs --online --deep # 线上把安装包也下回来核对 SHA-256（慢）
 *
 * 退出码：0 全部通过；1 有失败项。
 */
import { createHash } from 'node:crypto';
import { closeSync, existsSync, openSync, readFileSync, readdirSync, readSync, statSync } from 'node:fs';
import { dirname, join, relative, resolve, sep } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { diffSparkguard } from './sync-sparkguard.mjs';
import { validateIdeas } from './ideas.mjs';

export const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
export const SITE_DIR = join(ROOT, '火花守护-官网');
export const DEFAULT_BASE = 'https://curved-barracuda-d3e5huo3346f130-1408846507.tcloudbaseapp.com';

// 清单文件 → 应该展示它的页面
export const PAGE_BY_MANIFEST = {
  'version.json': ['huohua/index.html'],
  'kezi.json': ['kezi/index.html'],
  'banben.json': ['banben/index.html'],
  'shishua.json': ['shishua/index.html'],
  'zhengli.json': ['zhengli/index.html'],
};

const STATUSES = ['已上线', '内测中', '规划中'];
const CATEGORIES = ['windows', 'web', 'web-tool', 'script', 'archived'];
const ACT_TYPES = ['primary', 'secondary', 'ghost'];
const REQUIRED_FILES = [
  'index.html', 'site.css', 'tools.json', 'changelog.json', 'changelog/index.html',
  'huohua/index.html', 'kezi/index.html', 'banben/index.html', 'shishua/index.html',
  'download/index.html',
  'sparkguard/index.html', 'sparkguard/targets.html', 'sparkguard/logs.html', 'sparkguard/settings.html',
  'assets/owner.png', 'assets/owner-calligraphy.jpg',
];
const ONLINE_PAGES = [
  '/', '/changelog/', '/changelog.json', '/huohua/', '/kezi/', '/banben/', '/shishua/', '/download/',
  '/sparkguard/', '/sparkguard/targets.html', '/sparkguard/logs.html', '/sparkguard/settings.html',
  '/sparkguard/api.js', '/sparkguard/app.js', '/sparkguard/mock.js', '/sparkguard/styles.css',
  '/site.css', '/assets/owner.png', '/assets/owner-calligraphy.jpg',
];

export class Report {
  constructor() {
    this.items = [];
  }
  ok(name, detail = '') {
    this.items.push({ name, ok: true, skipped: false, detail });
  }
  fail(name, detail = '') {
    this.items.push({ name, ok: false, skipped: false, detail });
  }
  skip(name, detail = '') {
    this.items.push({ name, ok: true, skipped: true, detail });
  }
  check(name, cond, detail = '', okDetail = '') {
    if (cond) this.ok(name, okDetail);
    else this.fail(name, detail);
    return !!cond;
  }
  failures() {
    return this.items.filter((i) => !i.ok);
  }
  get passed() {
    return this.failures().length === 0;
  }
  print(title = '官网校验结果') {
    console.log(`\n=== ${title} ===`);
    for (const it of this.items) {
      const mark = it.skipped ? '…' : it.ok ? '✔' : '✘';
      console.log(`${mark} ${it.name}${it.detail ? ' — ' + it.detail : ''}`);
    }
    const failed = this.failures().length;
    const skipped = this.items.filter((i) => i.skipped).length;
    console.log(`\n共 ${this.items.length} 项：通过 ${this.items.length - failed - skipped}，跳过 ${skipped}，失败 ${failed}`);
    return failed === 0;
  }
}

export function sha256File(path) {
  const hash = createHash('sha256');
  const fd = openSync(path, 'r');
  const buf = Buffer.allocUnsafe(1024 * 1024);
  try {
    let n;
    while ((n = readSync(fd, buf, 0, buf.length, null)) > 0) hash.update(buf.subarray(0, n));
  } finally {
    closeSync(fd);
  }
  return hash.digest('hex');
}

function toPosix(p) {
  return p.split(sep).join('/');
}

function walk(dir, out = []) {
  for (const name of readdirSync(dir)) {
    const full = join(dir, name);
    const st = statSync(full);
    if (st.isDirectory()) walk(full, out);
    else out.push(full);
  }
  return out;
}

function validDate(s) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(s)) return false;
  const d = new Date(`${s}T00:00:00Z`);
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === s;
}

export function extractIconKeys(html) {
  const m = html.match(/var ICONS\s*=\s*\{([\s\S]*?)\n\s*\};/);
  if (!m) return new Set();
  const keys = new Set();
  for (const hit of m[1].matchAll(/^\s*(?:"([\w-]+)"|([\w-]+))\s*:/gm)) keys.add(hit[1] || hit[2]);
  return keys;
}

/* ---------------- 本地检查 ---------------- */

export function validateLocal(siteDir = SITE_DIR, report = new Report()) {
  const read = (rel) => readFileSync(join(siteDir, rel), 'utf8');

  // 1) 必备文件
  const missing = REQUIRED_FILES.filter((f) => !existsSync(join(siteDir, f)));
  report.check('必备页面与资源', missing.length === 0, `缺少：${missing.join('、')}`, `${REQUIRED_FILES.length} 个文件齐全`);

  // 2) tools.json
  let tools = [];
  try {
    tools = JSON.parse(read('tools.json'));
    if (!Array.isArray(tools)) throw new Error('顶层不是数组');
  } catch (err) {
    report.fail('tools.json 解析', String(err.message || err));
    return report;
  }
  const indexHtml = existsSync(join(siteDir, 'index.html')) ? read('index.html') : '';
  const icons = extractIconKeys(indexHtml);
  const ids = new Set();
  for (const [i, t] of tools.entries()) {
    const label = `工具 ${t && t.id ? t.id : '#' + i}`;
    const problems = [];
    if (!t || typeof t !== 'object') {
      report.fail(`${label} 字段`, '不是对象');
      continue;
    }
    if (!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(String(t.id || ''))) problems.push('id 需为小写短横线格式');
    if (ids.has(t.id)) problems.push('id 重复');
    ids.add(t.id);
    if (!t.name || typeof t.name !== 'string') problems.push('缺 name');
    if (!CATEGORIES.includes(t.category)) problems.push(`category 非法：${t.category}`);
    if (!STATUSES.includes(t.status)) problems.push(`status 非法：${t.status}`);
    if (!Array.isArray(t.platform) || !t.platform.length) problems.push('platform 需为非空数组');
    if (['已上线', '内测中'].includes(t.status) && !/^v\d+\.\d+(?:\.\d+)?$/.test(String(t.version || ''))) {
      problems.push(`version 格式不对：${t.version}`);
    }
    if (typeof t.summary !== 'string' || t.summary.trim().length < 8) problems.push('summary 太短');
    if (icons.size && !icons.has(t.icon)) problems.push(`icon "${t.icon}" 在首页 ICONS 里找不到`);
    if (!Array.isArray(t.tags) || !t.tags.length || t.tags.length > 6 || t.tags.some((x) => typeof x !== 'string' || !x.trim())) {
      problems.push('tags 需为 1~6 个非空字符串');
    }
    if (!Array.isArray(t.actions) || !t.actions.length) problems.push('actions 不能为空');
    let enabled = 0;
    for (const a of t.actions || []) {
      if (!a || typeof a.label !== 'string' || !a.label.trim()) problems.push('action 缺 label');
      if (!ACT_TYPES.includes(a.type)) problems.push(`action type 非法：${a && a.type}`);
      const disabled = a.disabled === true || a.type === 'ghost';
      if (disabled) {
        if (a.href || a.download) problems.push(`禁用按钮「${a.label}」不应带 href/download`);
      } else {
        enabled += 1;
        if (!/^(\/|https?:\/\/)/.test(String(a.href || ''))) problems.push(`「${a.label}」href 非法`);
        if (/\.zip($|\?)/.test(String(a.href || '')) && !a.download) problems.push(`下载按钮「${a.label}」缺 download:true`);
        if (t.status !== '已上线' && /\.zip($|\?)/.test(String(a.href || ''))) {
          problems.push(`非「已上线」工具不能挂可点下载链接（${t.status}）`);
        }
      }
    }
    if (!enabled && t.status !== '规划中') problems.push('至少要有一个可点按钮');
    report.check(`${label} 字段与按钮`, problems.length === 0, problems.join('；'), `${t.status} ${t.version || ''}`.trim());
  }
  report.check('tools.json id 唯一', ids.size === tools.length, `去重后 ${ids.size} 个，共 ${tools.length} 个`, `${tools.length} 条`);

  // 3) download/*.json 清单
  const dlDir = join(siteDir, 'download');
  const manifests = {};
  for (const name of readdirSync(dlDir).filter((f) => f.endsWith('.json')).sort()) {
    let m;
    try {
      m = JSON.parse(readFileSync(join(dlDir, name), 'utf8'));
    } catch (err) {
      report.fail(`清单 ${name}`, 'JSON 解析失败：' + (err.message || err));
      continue;
    }
    const problems = [];
    if (!/^\d+\.\d+(?:\.\d+)?$/.test(String(m.version || ''))) problems.push(`version 非法：${m.version}`);
    if (!/^[A-Za-z0-9._-]+\.zip$/.test(String(m.file || ''))) problems.push(`file 非法：${m.file}`);
    if (!Number.isInteger(m.size) || m.size <= 0) problems.push('size 需为正整数');
    if (!/^[0-9a-f]{64}$/.test(String(m.sha256 || ''))) problems.push('sha256 需为 64 位小写十六进制');
    if (!validDate(String(m.released || ''))) problems.push(`released 非法：${m.released}`);
    if (typeof m.platform !== 'string' || !m.platform.trim()) problems.push('缺 platform');
    report.check(`清单 ${name} 字段`, problems.length === 0, problems.join('；'), `v${m.version} · ${m.size} 字节`);

    const zipPath = join(dlDir, String(m.file || ''));
    if (existsSync(zipPath)) {
      const size = statSync(zipPath).size;
      if (size !== m.size) report.fail(`清单 ${name} 安装包大小`, `清单 ${m.size}，本地 ${size}`);
      else {
        const digest = sha256File(zipPath);
        report.check(`清单 ${name} 安装包 SHA-256`, digest === m.sha256, `清单 ${m.sha256}，本地 ${digest}`, `${m.file} 一致`);
      }
    } else {
      report.skip(`清单 ${name} 安装包哈希`, '本地没有 zip（仓库忽略大文件），已交给线上巡检核对');
    }
    manifests[name] = m;
  }
  const seenFiles = new Map();
  for (const [name, m] of Object.entries(manifests)) {
    if (seenFiles.has(m.file)) report.fail('清单安装包重名', `${name} 与 ${seenFiles.get(m.file)} 都指向 ${m.file}`);
    seenFiles.set(m.file, name);
  }

  // 4) tools.json 的下载按钮 ↔ 清单
  const manifestsByFile = new Map(Object.entries(manifests).map(([name, m]) => [m.file, { name, ...m }]));
  for (const t of tools) {
    for (const a of t.actions || []) {
      if (!a || a.disabled || a.type === 'ghost') continue;
      const m = String(a.href || '').match(/^\/download\/([^/?#]+\.zip)$/);
      if (!m) continue;
      const meta = manifestsByFile.get(m[1]);
      if (!meta) {
        report.fail(`工具 ${t.id} 下载链接`, `download/${m[1]} 没有对应清单`);
        continue;
      }
      const expect = 'v' + meta.version;
      report.check(`工具 ${t.id} 版本与清单一致`, t.version === expect, `tools.json ${t.version}，清单 ${expect}（${meta.name}）`, `${expect} · ${meta.name}`);
    }
  }

  // 5) 清单 ↔ 落地页写死的后备值一致
  for (const [name, pages] of Object.entries(PAGE_BY_MANIFEST)) {
    const m = manifests[name];
    if (!m) {
      report.fail(`清单 ${name} 落地页`, '缺少这个清单文件');
      continue;
    }
    for (const page of pages) {
      const full = join(siteDir, page);
      if (!existsSync(full)) {
        report.fail(`页面 ${page}`, '文件不存在');
        continue;
      }
      const text = readFileSync(full, 'utf8');
      const problems = [];
      if (!text.includes(name)) problems.push(`没引用 ${name}`);
      if (!text.includes(m.file)) problems.push(`没写文件名 ${m.file}`);
      const hashes = [...new Set(text.match(/[0-9a-f]{64}/g) || [])];
      // 页面可以写死后备哈希（必须与清单一致），也可以只留占位由 JS 从清单回填
      if (hashes.length && !hashes.includes(m.sha256)) problems.push('写死的 SHA-256 与清单不一致');
      if (!text.includes('v' + m.version)) problems.push(`没写版本 v${m.version}`);
      const how = hashes.length ? '哈希一致' : '哈希由清单动态回填';
      report.check(`页面 ${page} ↔ ${name}`, problems.length === 0, problems.join('；'), `文件名/版本一致 · ${how}`);
    }
  }

  // 6) 所有 HTML 的基本结构与站内链接
  const htmlFiles = walk(siteDir).filter((f) => f.endsWith('.html'));
  const htmlIssues = [];
  for (const full of htmlFiles) {
    const rel = toPosix(relative(siteDir, full));
    const text = readFileSync(full, 'utf8');
    if (!/<!DOCTYPE html>/i.test(text)) htmlIssues.push(`${rel} 缺 DOCTYPE`);
    if (!/<html[^>]+lang=["']zh-CN["']/i.test(text)) htmlIssues.push(`${rel} 缺 lang="zh-CN"`);
    if (!/<meta[^>]+charset=["']?UTF-8/i.test(text)) htmlIssues.push(`${rel} 缺 UTF-8 meta`);
    if (!/<title>[^<]{2,}<\/title>/i.test(text)) htmlIssues.push(`${rel} 缺 title`);
    if (/Lorem ipsum|TODO|FIXME/.test(text)) htmlIssues.push(`${rel} 留有占位文本`);
  }
  report.check('HTML 基本结构', htmlIssues.length === 0, htmlIssues.slice(0, 6).join('；'), `${htmlFiles.length} 个页面`);

  const linkIssues = [];
  let linkCount = 0;
  let anchorCount = 0;
  const idCache = new Map();
  const idsOf = (file) => {
    if (!idCache.has(file)) {
      const html = readFileSync(file, 'utf8');
      idCache.set(file, new Set([...html.matchAll(/\bid\s*=\s*["']([^"']+)["']/g)].map((m) => m[1])));
    }
    return idCache.get(file);
  };
  for (const full of htmlFiles) {
    const rel = toPosix(relative(siteDir, full));
    const text = readFileSync(full, 'utf8');
    for (const hit of text.matchAll(/\b(?:href|src)\s*=\s*["']([^"']+)["']/gi)) {
      const raw = hit[1].trim();
      if (!raw || /^(https?:|mailto:|tel:|data:|javascript:|\/\/)/i.test(raw)) continue;
      const hashAt = raw.indexOf('#');
      const fragment = hashAt >= 0 ? raw.slice(hashAt + 1) : '';
      const target = raw.split('#')[0].split('?')[0];
      if (!target && !fragment) continue;
      let fullTarget;
      if (!target) fullTarget = full;
      else if (target.startsWith('/')) fullTarget = join(siteDir, target);
      else fullTarget = resolve(dirname(full), target);
      if (target) linkCount += 1;
      if (existsSync(fullTarget)) {
        let targetFile = fullTarget;
        if (statSync(fullTarget).isDirectory()) {
          targetFile = join(fullTarget, 'index.html');
          if (!existsSync(targetFile)) {
            if (target) linkIssues.push(`${rel} → ${raw}（目录下没有 index.html）`);
            continue;
          }
        }
        // #锚点：目标 HTML 里必须能找到对应的 id
        if (fragment && fragment !== 'top' && targetFile.endsWith('.html')) {
          anchorCount += 1;
          if (!idsOf(targetFile).has(fragment)) linkIssues.push(`${rel} → ${raw}（目标页没有 #${fragment}）`);
        }
        continue;
      }
      // 下载大文件不在仓库里（已被 .gitignore 忽略）：只要清单里有同名安装包就算通过
      const base = target.split('/').pop();
      if (manifestsByFile.has(base)) continue;
      linkIssues.push(`${rel} → ${raw}（目标不存在）`);
    }
  }
  report.check('站内链接与资源引用', linkIssues.length === 0, linkIssues.slice(0, 8).join('；'), `${linkCount} 个站内引用、${anchorCount} 个锚点均可解析`);

  // 7) 更新日志 changelog.json（首页只显示最近几条，/changelog/ 展示全部）
  let entries = [];
  try {
    entries = JSON.parse(read('changelog.json'));
    if (!Array.isArray(entries)) throw new Error('顶层不是数组');
  } catch (err) {
    report.fail('更新日志 changelog.json 解析', String(err.message || err));
    entries = [];
  }
  const clIssues = [];
  if (entries.length < 3) clIssues.push(`更新日志只有 ${entries.length} 条`);
  const todayDate = new Date();
  const todayStr = `${todayDate.getFullYear()}-${String(todayDate.getMonth() + 1).padStart(2, '0')}-${String(todayDate.getDate()).padStart(2, '0')}`;
  if (entries.length && validDate(String((entries[0] || {}).date || '')) && String(entries[0].date) > todayStr) {
    clIssues.push(`最新一条日期 ${entries[0].date} 晚于今天 ${todayStr}`);
  }
  entries.forEach((e, idx) => {
    const label = `第 ${idx + 1} 条`;
    if (!e || typeof e !== 'object' || Array.isArray(e)) {
      clIssues.push(`${label}不是对象`);
      return;
    }
    const extra = Object.keys(e).filter((k) => !['date', 'tag', 'title', 'body'].includes(k));
    if (extra.length) clIssues.push(`${label}有未知字段：${extra.join('、')}`);
    if (!validDate(String(e.date || ''))) clIssues.push(`${label}日期非法：${e.date}`);
    if (idx > 0 && String(e.date) > String((entries[idx - 1] || {}).date || '')) {
      clIssues.push(`${label}日期不是从新到旧：${e.date} 在 ${entries[idx - 1].date} 之后`);
    }
    if (e.tag != null && (typeof e.tag !== 'string' || !e.tag.trim() || e.tag.length > 12 || /[<>]/.test(e.tag))) {
      clIssues.push(`${label}tag 非法：${e.tag}`);
    }
    const title = typeof e.title === 'string' ? e.title.trim() : '';
    const body = typeof e.body === 'string' ? e.body.trim() : '';
    if (title.length < 4) clIssues.push(`${label}标题太短`);
    if (body.length < 8) clIssues.push(`${label}说明太短`);
    if (/[<>]/.test(title) || /[<>]/.test(body)) clIssues.push(`${label}含尖括号（页面按纯文本渲染，不要写 HTML）`);
    for (const v of title.match(/v\d+(?:\.\d+)+/g) || []) {
      if (!/^v\d+\.\d+(?:\.\d+)?$/.test(v)) clIssues.push(`版本号格式不对：${v}`);
    }
  });
  report.check('更新日志 changelog.json', clIssues.length === 0, clIssues.slice(0, 8).join('；'), `${entries.length} 条，日期倒序、字段齐全`);

  // 8) 首页与完整更新日志页对 changelog.json 的引用
  const clPageIssues = [];
  if (!indexHtml.includes('changelog.json')) clPageIssues.push('首页没读取 changelog.json');
  if (!/id=["']changelog["']/.test(indexHtml)) clPageIssues.push('首页缺少 #changelog 区块');
  if (!indexHtml.includes('href="/changelog/"')) clPageIssues.push('首页缺少 /changelog/ 完整日志链接');
  const clPagePath = join(siteDir, 'changelog/index.html');
  if (existsSync(clPagePath)) {
    const clPageHtml = readFileSync(clPagePath, 'utf8');
    if (!clPageHtml.includes('changelog.json')) clPageIssues.push('changelog/index.html 没读取 changelog.json');
  } else {
    clPageIssues.push('缺少 changelog/index.html');
  }
  report.check('更新日志页面引用', clPageIssues.length === 0, clPageIssues.join('；'), '首页只展示最近几条并链接到 /changelog/ 完整页');

  // 9) 下载与校验总览页（/download/）动态读取 tools.json 与所有下载清单
  const dlHubIssues = [];
  const dlHubPath = join(siteDir, 'download/index.html');
  if (existsSync(dlHubPath)) {
    const hub = readFileSync(dlHubPath, 'utf8');
    if (!hub.includes('tools.json')) dlHubIssues.push('下载总览页没读取 tools.json');
    for (const name of Object.keys(manifests)) {
      if (!hub.includes(name)) dlHubIssues.push(`下载总览页没引用清单 ${name}`);
    }
  } else {
    dlHubIssues.push('缺少 download/index.html');
  }
  report.check('下载总览页引用', dlHubIssues.length === 0, dlHubIssues.slice(0, 8).join('；'), '读取 tools.json 与全部下载清单');

  return report;
}

/* ---------------- 仓库级检查（工具源码 ↔ 官网清单） ---------------- */

export const TOOL_SOURCES = {
  huohua: { dir: '火花守护', manifest: 'version.json' },
  kezi: { dir: '课资守护', manifest: 'kezi.json' },
  banben: { dir: '版本守护', manifest: 'banben.json' },
  shishua: { dir: '视刷守护', manifest: 'shishua.json' },
  zhengli: { dir: '整理守护', manifest: 'zhengli.json' },
};

/** 解析 app/version.py 里的 VERSION / VERSION_LABEL 字符串常量。 */
export function readVersionPy(text) {
  const grab = (name) => {
    const m = String(text || '').match(new RegExp(`^${name}\\s*=\\s*["']([^"']+)["']`, 'm'));
    return m ? m[1] : '';
  };
  return { version: grab('VERSION'), label: grab('VERSION_LABEL') };
}

/** 版本比较口径：去掉前缀 v 和末尾的补丁位 .0（1.3.0 与 1.3、1.0.0 与 1.0 视为一致，至少保留两段）。 */
export function normalizeVersion(v) {
  let s = String(v || '').trim().replace(/^v/i, '');
  while (/^\d+\.\d+\.0$/.test(s)) s = s.replace(/\.0$/, '');
  return s;
}

export function validateRepo(repoRoot = resolve(SITE_DIR, '..'), siteDir = join(repoRoot, '火花守护-官网'), report = new Report()) {
  // 1) 工具版本同源：app/version.py ↔ download/*.json ↔ tools.json
  let tools = [];
  try {
    tools = JSON.parse(readFileSync(join(siteDir, 'tools.json'), 'utf8'));
  } catch {
    tools = [];
  }
  const toolById = new Map((Array.isArray(tools) ? tools : []).map((t) => [t && t.id, t]));
  const versionIssues = [];
  let checked = 0;
  for (const [id, meta] of Object.entries(TOOL_SOURCES)) {
    const pyPath = join(repoRoot, meta.dir, 'app', 'version.py');
    const manifestPath = join(siteDir, 'download', meta.manifest);
    if (!existsSync(pyPath) || !existsSync(manifestPath)) continue;
    checked += 1;
    const py = readVersionPy(readFileSync(pyPath, 'utf8'));
    let manifest = null;
    try {
      manifest = JSON.parse(readFileSync(manifestPath, 'utf8'));
    } catch (err) {
      versionIssues.push(`${meta.manifest} 解析失败：${err.message || err}`);
    }
    if (!py.version) {
      versionIssues.push(`${meta.dir}/app/version.py 缺少 VERSION`);
      continue;
    }
    if (manifest) {
      if (normalizeVersion(py.version) !== normalizeVersion(manifest.version)) {
        versionIssues.push(`${meta.dir}/version.py VERSION=${py.version} 与清单 ${meta.manifest}（${manifest.version}）不一致`);
      }
      const tool = toolById.get(id);
      if (tool) {
        if (normalizeVersion(tool.version) !== normalizeVersion(manifest.version)) {
          versionIssues.push(`tools.json ${id} 版本 ${tool.version} 与清单 ${manifest.version} 不一致`);
        }
        if (py.label && normalizeVersion(py.label) !== normalizeVersion(tool.version)) {
          versionIssues.push(`${meta.dir}/version.py VERSION_LABEL=${py.label} 与 tools.json ${tool.version} 不一致`);
        }
      }
    }
  }
  if (!checked) {
    report.skip('工具版本同源（version.py ↔ 清单 ↔ tools.json）', '未找到工具源码目录，跳过');
  } else {
    report.check('工具版本同源（version.py ↔ 清单 ↔ tools.json）', versionIssues.length === 0,
      versionIssues.join('；'), `${checked} 个工具版本一致`);
  }

  // 2) 火花守护 spec 必须把网页版前端打进包
  const specPath = join(repoRoot, '火花守护', '火花守护.spec');
  if (existsSync(specPath)) {
    const spec = readFileSync(specPath, 'utf8');
    const ok = spec.includes('火花守护-web') && /datas\s*=\s*\[[^\]]*['"]web['"]/s.test(spec);
    report.check('火花守护.spec 打包内容含网页版', ok,
      'spec 的 datas 里没有把 火花守护-web 打到 web 目录（照 spec 打包会丢失网页版界面）',
      'datas 含 火花守护-web → web');
  } else {
    report.skip('火花守护.spec 打包内容含网页版', '未找到 火花守护.spec');
  }

  // 3) 官网 sparkguard 必须由 火花守护-web 同步生成（npm run sync:sparkguard）
  if (existsSync(join(repoRoot, '火花守护-web')) && existsSync(join(repoRoot, 'ops', 'templates', 'sparkguard-mock.js'))) {
    let issues = [];
    try {
      issues = diffSparkguard(repoRoot, join(siteDir, 'sparkguard'));
    } catch (err) {
      issues = [String(err.message || err)];
    }
    report.check('官网 sparkguard 与 火花守护-web 同源', issues.length === 0,
      issues.slice(0, 6).join('；'), '8 个文件一致（mock.js 用脱敏模板）');
  } else {
    report.skip('官网 sparkguard 与 火花守护-web 同源', '未找到火花前端源目录，跳过');
  }

  // 4) ideas.json 选题池格式（AI 自更新工作流会从这里取想法）
  const ideasPath = join(repoRoot, 'ideas.json');
  if (existsSync(ideasPath)) {
    let ideasIssues = [];
    try {
      ideasIssues = validateIdeas(JSON.parse(readFileSync(ideasPath, 'utf8')));
    } catch (err) {
      ideasIssues = [String(err.message || err)];
    }
    report.check('ideas.json 选题池格式', ideasIssues.length === 0,
      ideasIssues.slice(0, 5).join('；'), 'id / title / description / built 合法');
  } else {
    report.skip('ideas.json 选题池格式', '未找到 ideas.json');
  }

  return report;
}

/* ---------------- 线上巡检 ---------------- */

function stripSlash(base) {
  return String(base || '').replace(/\/+$/, '');
}

async function request(url, opts = {}) {
  const res = await fetch(url, {
    redirect: 'follow',
    ...opts,
    headers: {
      'Cache-Control': 'no-cache',
      'User-Agent': 'unnamable-house-ops/1.0',
      ...(opts.headers || {}),
    },
    signal: AbortSignal.timeout(opts.timeout || 20000),
  });
  return res;
}

async function remoteSize(url, timeout) {
  // 用 Range 请求拿总大小，比 HEAD 稳（有的 CDN 对 HEAD 返回怪值）
  let res = await request(url, { headers: { Range: 'bytes=0-0' }, timeout });
  if (res.status === 206) {
    const cr = res.headers.get('content-range') || '';
    const m = cr.match(/\/(\d+)$/);
    await res.arrayBuffer().catch(() => {});
    if (m) return { ok: true, size: Number(m[1]), status: 206 };
    return { ok: false, status: 206, error: `content-range 格式不对：${cr}` };
  }
  if (res.status === 200) {
    const len = Number(res.headers.get('content-length') || 0);
    await res.body?.cancel?.().catch(() => {});
    return { ok: len > 0, size: len, status: 200 };
  }
  await res.body?.cancel?.().catch(() => {});
  return { ok: false, status: res.status, error: `HTTP ${res.status}` };
}

async function remoteSha256(url, timeout) {
  const res = await request(url, { timeout });
  if (res.status !== 200 || !res.body) return { ok: false, error: `HTTP ${res.status}` };
  const hash = createHash('sha256');
  let total = 0;
  for await (const chunk of res.body) {
    total += chunk.length;
    hash.update(chunk);
  }
  return { ok: true, size: total, sha256: hash.digest('hex') };
}

export async function validateOnline({
  base = DEFAULT_BASE,
  siteDir = SITE_DIR,
  deep = false,
  timeout = 20000,
  report = new Report(),
} = {}) {
  const root = stripSlash(base);
  const bust = () => `?v=${Date.now()}`;

  // 本地清单与工具清单（用于对比）
  let localTools = null;
  const localManifests = {};
  if (siteDir && existsSync(join(siteDir, 'tools.json'))) {
    try {
      localTools = JSON.parse(readFileSync(join(siteDir, 'tools.json'), 'utf8'));
      const dl = join(siteDir, 'download');
      for (const name of readdirSync(dl).filter((f) => f.endsWith('.json')).sort()) {
        localManifests[name] = JSON.parse(readFileSync(join(dl, name), 'utf8'));
      }
    } catch {
      localTools = null;
    }
  }

  // 1) 首页
  try {
    const res = await request(`${root}/${bust()}`, { timeout });
    const html = await res.text();
    const problems = [];
    if (res.status !== 200) problems.push(`HTTP ${res.status}`);
    if (!html.includes('不可名状之屋')) problems.push('缺站点标题');
    if (!html.includes('OUR PROMISE')) problems.push('缺信任声明区块');
    if (!html.includes('tools.json')) problems.push('首页没请求 tools.json');
    if (!html.includes('changelog.json')) problems.push('首页没请求 changelog.json');
    report.check('线上首页', problems.length === 0, problems.join('；'), `HTTP 200 · ${html.length} 字节`);
  } catch (err) {
    report.fail('线上首页', String(err.message || err));
  }

  // 2) 工具清单一致
  try {
    const res = await request(`${root}/tools.json${bust()}`, { timeout });
    const remote = await res.json();
    const problems = [];
    if (res.status !== 200) problems.push(`HTTP ${res.status}`);
    if (!Array.isArray(remote) || !remote.length) problems.push('不是非空数组');
    if (localTools && JSON.stringify(remote) !== JSON.stringify(localTools)) problems.push('与仓库里的 tools.json 不一致');
    report.check('线上 tools.json', problems.length === 0, problems.join('；'), `${remote.length} 条工具，与仓库一致`);
  } catch (err) {
    report.fail('线上 tools.json', String(err.message || err));
  }

  // 2b) 更新日志一致（首页最近几条与 /changelog/ 都读它）
  try {
    const res = await request(`${root}/changelog.json${bust()}`, { timeout });
    const remote = await res.json();
    const problems = [];
    if (res.status !== 200) problems.push(`HTTP ${res.status}`);
    if (!Array.isArray(remote) || !remote.length) problems.push('不是非空数组');
    const clPath = join(siteDir, 'changelog.json');
    if (siteDir && existsSync(clPath)) {
      const local = JSON.parse(readFileSync(clPath, 'utf8'));
      if (JSON.stringify(remote) !== JSON.stringify(local)) problems.push('与仓库里的 changelog.json 不一致');
    }
    report.check('线上 changelog.json', problems.length === 0, problems.join('；'), `${remote.length} 条更新，与仓库一致`);
  } catch (err) {
    report.fail('线上 changelog.json', String(err.message || err));
  }

  // 3) 清单一致 + 安装包可达且大小一致
  for (const [name, local] of Object.entries(localManifests)) {
    try {
      const res = await request(`${root}/download/${name}${bust()}`, { timeout });
      const remote = await res.json();
      const same = JSON.stringify(remote) === JSON.stringify(local);
      report.check(`线上清单 download/${name}`, res.status === 200 && same, res.status !== 200 ? `HTTP ${res.status}` : '与仓库里的清单不一致', `v${remote.version} 与本地一致`);

      const info = await remoteSize(`${root}/download/${remote.file}`, timeout);
      report.check(
        `线上安装包 ${remote.file}`,
        info.ok && info.size === remote.size,
        info.ok ? `清单 ${remote.size} 字节，线上 ${info.size} 字节` : info.error,
        `${info.size} 字节与清单一致`,
      );

      if (deep) {
        const got = await remoteSha256(`${root}/download/${remote.file}`, timeout);
        report.check(
          `线上安装包 SHA-256 ${remote.file}`,
          got.ok && got.sha256 === remote.sha256 && got.size === remote.size,
          got.ok ? `清单 ${remote.sha256}，线上 ${got.sha256}` : got.error,
          '完整下载核对一致',
        );
      }
    } catch (err) {
      report.fail(`线上清单/安装包 ${name}`, String(err.message || err));
    }
  }

  // 4) 各页面与静态资源 + 工具按钮链接
  const urls = new Set(ONLINE_PAGES);
  for (const t of localTools || []) {
    for (const a of t.actions || []) {
      if (a && !a.disabled && a.type !== 'ghost' && typeof a.href === 'string' && a.href.startsWith('/')) {
        if (!/\.zip($|\?)/.test(a.href)) urls.add(a.href);
      }
    }
  }
  const bad = [];
  for (const u of [...urls].sort()) {
    try {
      const res = await request(`${root}${u}${u.includes('?') ? '&' : '?'}v=${Date.now()}`, { timeout });
      await res.body?.cancel?.().catch(() => {});
      if (res.status !== 200) bad.push(`${u} → HTTP ${res.status}`);
    } catch (err) {
      bad.push(`${u} → ${err.message || err}`);
    }
  }
  report.check('线上页面与静态资源', bad.length === 0, bad.join('；'), `${urls.size} 个地址均 200`);

  return report;
}

/* ---------------- CLI ---------------- */

export function parseArgs(argv) {
  const args = { online: false, deep: false, base: DEFAULT_BASE, siteDir: SITE_DIR, timeout: 20000 };
  for (let i = 0; i < argv.length; i += 1) {
    const a = argv[i];
    if (a === '--online') args.online = true;
    else if (a === '--deep') args.deep = true;
    else if (a === '--base') args.base = argv[++i];
    else if (a === '--site') args.siteDir = resolve(argv[++i]);
    else if (a === '--timeout') args.timeout = Number(argv[++i]) || 20000;
    else if (a === '-h' || a === '--help') args.help = true;
  }
  return args;
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  if (args.help) {
    console.log('用法：node ops/validate.mjs [--online] [--deep] [--base URL] [--site DIR]');
    return;
  }
  const report = new Report();
  console.log(`本地站点目录：${args.siteDir}`);
  validateLocal(args.siteDir, report);
  validateRepo(resolve(args.siteDir, '..'), args.siteDir, report);
  if (args.online) {
    console.log(`线上地址：${args.base}${args.deep ? '（含安装包完整哈希核对）' : ''}`);
    await validateOnline({ base: args.base, siteDir: args.siteDir, deep: args.deep, timeout: args.timeout, report });
  }
  const ok = report.print(args.online ? '官网校验（本地 + 线上）' : '官网校验（本地）');
  process.exitCode = ok ? 0 : 1;
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  main().catch((err) => {
    console.error('校验脚本异常：', err);
    process.exitCode = 1;
  });
}
