#!/usr/bin/env node
/**
 * 检查一个在线小工具是否满足站点接入规范（AI 生成 PR 前 / 本地自检都可跑）。
 *
 * 用法：node ops/check-web-tool.mjs --id json-diff [--site 火花守护-官网]
 */
import { existsSync, readFileSync, statSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { extractIconKeys } from './validate.mjs';

export const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
export const DEFAULT_SITE = join(ROOT, '火花守护-官网');
const MAX_PAGE_BYTES = 300 * 1024;
const ID_RE = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const VERSION_RE = /^v\d+\.\d+(?:\.\d+)?$/;

const FORBIDDEN = [
  [/\b(?:src|href|action|poster)\s*=\s*["']\s*(?:https?:)?\/\//i, '页面引用了外部 http(s)/协议相对资源'],
  [/@import\s+(?:url\()?\s*["']?\s*(?:https?:)?\/\//i, 'CSS 里有外部 @import'],
  [/url\(\s*["']?\s*(?:https?:)?\/\//i, 'CSS 里有外部 url(...) 资源'],
  [/\bfetch\s*\(/, 'JS 里调用了 fetch（静态工具不应联网）'],
  [/\bXMLHttpRequest\b/, 'JS 里用了 XMLHttpRequest（静态工具不应联网）'],
  [/\bWebSocket\b|\bEventSource\b|\bsendBeacon\b/, 'JS 里有网络连接 API'],
  [/\beval\s*\(|\bnew\s+Function\b/, 'JS 里用了 eval / new Function'],
  [/<\s*(?:iframe|object|embed)\b/i, '页面里嵌入了 iframe/object/embed'],
  [/<\s*base\b/i, '页面里用了 <base>'],
  [/\bdocument\.cookie\b/, '页面访问了 document.cookie'],
];

export function lintWebTool({ siteDir = DEFAULT_SITE, id } = {}) {
  const checks = [];
  const add = (name, ok, detail = '') => checks.push({ name, ok: !!ok, detail });
  const result = () => {
    const issues = checks.filter((c) => !c.ok).map((c) => `${c.name}：${c.detail}`);
    return { ok: issues.length === 0, checks, issues };
  };

  if (!ID_RE.test(String(id || ''))) {
    add('工具 id', false, 'id 需为小写短横线格式');
    return result();
  }

  let tools = [];
  let toolsErr = '';
  try {
    tools = JSON.parse(readFileSync(join(siteDir, 'tools.json'), 'utf8'));
    if (!Array.isArray(tools)) throw new Error('顶层不是数组');
  } catch (err) {
    toolsErr = String(err.message || err);
  }
  add('tools.json 可解析', !toolsErr, toolsErr);
  const entry = Array.isArray(tools) ? tools.find((t) => t && t.id === id) : null;
  add('tools.json 有对应条目', !!entry, entry ? `name=${entry.name}` : `缺少 id=${id} 的条目`);

  if (entry) {
    const issues = [];
    if (entry.category !== 'web-tool') issues.push(`category=${entry.category}（应为 web-tool）`);
    if (!['已上线', '内测中'].includes(entry.status)) issues.push(`status=${entry.status}`);
    if (!Array.isArray(entry.platform) || !entry.platform.includes('Web')) issues.push('platform 应包含 Web');
    if (!VERSION_RE.test(String(entry.version || ''))) issues.push(`version 格式不对：${entry.version}`);
    if (typeof entry.summary !== 'string' || entry.summary.trim().length < 8) issues.push('summary 太短');
    if (!Array.isArray(entry.tags) || !entry.tags.length || entry.tags.length > 6) issues.push('tags 应为 1~6 个');
    const actions = Array.isArray(entry.actions) ? entry.actions : [];
    const open = actions.some((a) => a && !a.disabled && a.type !== 'ghost'
      && String(a.href || '').replace(/\/+$/, '') === `/tools/${id}`);
    if (!open) issues.push(`actions 缺少指向 /tools/${id}/ 的可点按钮`);
    add('tools.json 条目字段', issues.length === 0, issues.join('；') || '字段齐全');
  }

  // icon 必须在首页 ICONS 里（首页没有 ICONS 时跳过，交给 validate.mjs 统一查）
  if (entry && existsSync(join(siteDir, 'index.html'))) {
    const icons = extractIconKeys(readFileSync(join(siteDir, 'index.html'), 'utf8'));
    if (icons.size) {
      add('tools.json icon 可用', icons.has(entry.icon),
        icons.has(entry.icon) ? String(entry.icon) : `icon "${entry.icon}" 不在首页 ICONS 里`);
    }
  }

  const pagePath = join(siteDir, 'tools', id, 'index.html');
  let html = '';
  if (!existsSync(pagePath)) {
    add('页面文件存在', false, `缺少 tools/${id}/index.html`);
  } else {
    const st = statSync(pagePath);
    html = readFileSync(pagePath, 'utf8');
    add('单文件页面', st.isFile() && st.size <= MAX_PAGE_BYTES,
      `${(st.size / 1024).toFixed(1)} KB（上限 ${MAX_PAGE_BYTES / 1024} KB）`);
  }

  if (html) {
    const name = entry ? String(entry.name || '').trim() : '';
    add('viewport meta',
      /<meta[^>]+name=["']viewport["'][^>]*>/i.test(html) && /width=device-width/i.test(html),
      '缺少移动端 viewport');
    add('description meta',
      /<meta[^>]+name=["']description["'][^>]*content=["'][^"']{8,}["']/i.test(html),
      '缺少 meta description');
    add('title', /<title>[^<]{2,}<\/title>/i.test(html), '缺少 <title>');
    const h1 = (html.match(/<h1[^>]*>([\s\S]*?)<\/h1>/i) || [])[1] || '';
    const h1Text = h1.replace(/<[^>]+>/g, '').replace(/\s+/g, ' ').trim();
    add('h1 与工具名一致', !!h1Text && (!name || h1Text === name),
      `h1="${h1Text}"，tools.json name="${name}"`);
    const backA = /<a\b[^>]*class=["'][^"']*\bback\b[^"']*["'][^>]*href=["']\.\.\/\.\.\/#tools["']/i;
    const backB = /<a\b[^>]*href=["']\.\.\/\.\.\/#tools["'][^>]*class=["'][^"']*\bback\b[^"']*["']/i;
    add('返回工具柜链接', backA.test(html) || backB.test(html),
      '缺少 <a class="back" href="../../#tools">');
    add('本地处理声明',
      /class=["'][^"']*\bprivacy\b[^"']*["']/i.test(html) && html.includes('本地处理'),
      '缺少 class="privacy" 的「本地处理」声明');
    const bad = FORBIDDEN.filter(([re]) => re.test(html)).map(([, msg]) => msg);
    add('零外链 / 无网络请求 / 无动态代码', bad.length === 0, bad.join('；') || '未发现外链与网络 API');
    add('页面含交互元素',
      /<(button|input|textarea|select|canvas)\b/i.test(html), '未发现 button/input/textarea 等交互元素');
  }

  return result();
}

function parseArgs(argv) {
  const opts = { id: '', site: DEFAULT_SITE };
  for (let i = 0; i < argv.length; i += 1) {
    const a = argv[i];
    if (a === '--id') opts.id = argv[++i] || '';
    else if (a === '--site') opts.site = resolve(argv[++i] || DEFAULT_SITE);
    else if (a === '-h' || a === '--help') opts.id = '';
    else throw new Error(`不认识的参数：${a}`);
  }
  return opts;
}

function main() {
  const opts = parseArgs(process.argv.slice(2));
  if (!opts.id) {
    console.log('用法：node ops/check-web-tool.mjs --id <工具 id> [--site 火花守护-官网]');
    process.exitCode = 1;
    return;
  }
  const res = lintWebTool({ siteDir: opts.site, id: opts.id });
  console.log(`\n=== 在线小工具规范检查 · ${opts.id} ===`);
  for (const c of res.checks) console.log(`${c.ok ? '✔' : '✘'} ${c.name}${c.detail ? ' — ' + c.detail : ''}`);
  console.log(res.ok ? '\n全部通过' : `\n未通过 ${res.issues.length} 项`);
  process.exitCode = res.ok ? 0 : 1;
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  try {
    main();
  } catch (err) {
    console.error('检查失败：' + (err.message || err));
    process.exitCode = 1;
  }
}
