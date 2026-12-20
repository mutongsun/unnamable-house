#!/usr/bin/env node
/**
 * 一键发版：算哈希 → 放安装包 → 改清单/tools.json/落地页/更新日志 → 校验 → 提交打标签 → 推送。
 *
 * 用法：
 *   node ops/release.mjs --tool kezi --version 1.4 --zip D:\build\kezi-1.4-win64.zip \
 *     --title "课资守护 v1.4 · 某某改进" --notes "这次改了什么……" [--deploy] [--no-git]
 *
 * 可选参数：
 *   --file 自定义安装包文件名（默认沿用旧文件名，把旧版本号替换成新版本号）
 *   --notes 更新日志说明；--title 更新日志标题
 *   --no-git     只改文件，不提交/不推送
 *   --deploy     提交推送后顺手用 tcb 部署并线上复核
 *   --base URL   线上地址（配合 --deploy 使用）
 */
import { spawnSync } from 'node:child_process';
import { copyFileSync, existsSync, readFileSync, realpathSync, statSync, writeFileSync } from 'node:fs';
import { basename, join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { DEFAULT_BASE, ROOT, SITE_DIR, sha256File } from './validate.mjs';

const TOOL_MANIFEST = { huohua: 'version.json', kezi: 'kezi.json', banben: 'banben.json', shishua: 'shishua.json' };
const CLOUDBASE_ENV = 'curved-barracuda-d3e5huo3346f130';

function parseArgs(argv) {
  const opts = { tool: '', version: '', zip: '', file: '', title: '', notes: '', noGit: false, deploy: false, base: DEFAULT_BASE };
  for (let i = 0; i < argv.length; i += 1) {
    const a = argv[i];
    if (a === '--tool') opts.tool = argv[++i];
    else if (a === '--version') opts.version = String(argv[++i] || '').replace(/^v/i, '');
    else if (a === '--zip') opts.zip = resolve(argv[++i] || '');
    else if (a === '--file') opts.file = argv[++i];
    else if (a === '--title') opts.title = argv[++i];
    else if (a === '--notes') opts.notes = argv[++i];
    else if (a === '--no-git') opts.noGit = true;
    else if (a === '--deploy') opts.deploy = true;
    else if (a === '--base') opts.base = argv[++i];
    else if (a === '-h' || a === '--help') opts.help = true;
    else throw new Error(`不认识的参数：${a}`);
  }
  return opts;
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
}

function run(cmd, args, opts = {}) {
  const res = spawnSync(cmd, args, { cwd: ROOT, stdio: 'inherit', ...opts });
  if (res.error) throw res.error;
  if (res.status !== 0) throw new Error(`${cmd} ${args.join(' ')} 退出码 ${res.status}`);
}

function today() {
  const d = new Date();
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

function main() {
  const opts = parseArgs(process.argv.slice(2));
  if (opts.help) {
    console.log(readFileSync(new URL(import.meta.url), 'utf8').split('*/')[0]);
    return;
  }
  if (!opts.tool || !opts.version || !opts.zip) {
    throw new Error('必须提供 --tool / --version / --zip，例如：node ops/release.mjs --tool kezi --version 1.4 --zip ./kezi-1.4-win64.zip');
  }
  if (!/^\d+\.\d+(?:\.\d+)?$/.test(opts.version)) throw new Error(`版本号格式不对：${opts.version}（要 x.y 或 x.y.z）`);
  if (!existsSync(opts.zip)) throw new Error(`找不到安装包：${opts.zip}`);

  const toolsPath = join(SITE_DIR, 'tools.json');
  const toolsText = readFileSync(toolsPath, 'utf8');
  const tools = JSON.parse(toolsText);
  const tool = tools.find((t) => t.id === opts.tool);
  if (!tool) throw new Error(`tools.json 里没有工具：${opts.tool}`);

  const dlDir = join(SITE_DIR, 'download');
  const manifestName = TOOL_MANIFEST[tool.id] || `${tool.id}.json`;
  const manifestPath = join(dlDir, manifestName);
  const oldManifest = existsSync(manifestPath) ? JSON.parse(readFileSync(manifestPath, 'utf8')) : null;
  const oldVersion = oldManifest ? oldManifest.version : String(tool.version || '').replace(/^v/, '');
  const downloadAction = (tool.actions || []).find((a) => a && /\.zip($|\?)/.test(String(a.href || '')))
    || (tool.actions || []).find((a) => a && a.label && a.label.includes('下载'));
  const oldFile = oldManifest ? oldManifest.file : (downloadAction ? basename(String(downloadAction.href)) : '');
  if (!oldFile) throw new Error(`找不到 ${tool.id} 原来的安装包名，请用 --file 指定`);

  let targetFile = opts.file || (oldFile.includes(oldVersion) ? oldFile.split(oldVersion).join(opts.version) : `${tool.id}-${opts.version}-win64.zip`);
  if (!/^[A-Za-z0-9._-]+\.zip$/.test(targetFile)) throw new Error(`安装包文件名不合法：${targetFile}`);

  const targetPath = join(dlDir, targetFile);
  const same = existsSync(targetPath) && realpathSync(targetPath).toLowerCase() === opts.zip.toLowerCase();
  if (!same) copyFileSync(opts.zip, targetPath);

  const size = statSync(targetPath).size;
  const sha256 = sha256File(targetPath);
  const newTag = `v${opts.version}`;
  const oldTag = `v${oldVersion}`;
  const released = today();
  const mb = (n) => `${(n / 1048576).toFixed(1)} MB`;

  // 1) 更新清单（download/<tool>.json，同时充当客户端更新检查用的 updates json）
  const manifest = { ...(oldManifest || {}) };
  manifest.version = opts.version;
  manifest.file = targetFile;
  manifest.size = size;
  manifest.sha256 = sha256;
  manifest.released = released;
  if (!manifest.platform) manifest.platform = 'Windows 10/11 x64';
  if (opts.notes) manifest.notes = opts.notes;
  writeFileSync(manifestPath, JSON.stringify(manifest, null, 2) + '\n');

  // 2) 更新 tools.json
  tool.version = newTag;
  if (tool.status !== '已上线') tool.status = '已上线';
  if (downloadAction) {
    downloadAction.href = `/download/${targetFile}`;
    downloadAction.download = true;
    downloadAction.type = 'primary';
    if (!downloadAction.label || !downloadAction.label.includes('下载')) downloadAction.label = '下载 Windows 版';
  } else {
    tool.actions = [{ label: '下载 Windows 版', type: 'primary', href: `/download/${targetFile}`, download: true }, ...(tool.actions || [])];
  }
  // 详情链接上的缓存参数 ?v=旧版本 → 新版本
  for (const a of tool.actions) {
    if (a && a !== downloadAction && typeof a.href === 'string' && a.href.includes('?v=')) {
      a.href = a.href.replace(/\?v=[^&#]+/, `?v=${opts.version}`);
    }
  }
  writeFileSync(toolsPath, JSON.stringify(tools, null, 2) + '\n');

  // 3) 更新落地页里写死的文件名 / 版本 / 大小 / 哈希（其余由 JS 从清单动态回填）
  const changed = [manifestPath, toolsPath];
  const detailRaw = (tool.actions || []).map((a) => a && a.href).find((h) => h && h.startsWith('/') && !h.includes('.zip'));
  const detailPath = detailRaw ? detailRaw.split('?')[0].split('#')[0] : '';
  const pageFiles = new Set();
  if (detailPath) {
    const page = join(detailPath.replace(/^\/+|\/+$/g, ''), 'index.html');
    if (existsSync(join(SITE_DIR, page))) pageFiles.add(page);
  }
  if (tool.id === 'huohua' && existsSync(join(SITE_DIR, 'download/index.html'))) pageFiles.add('download/index.html');
  const indexPage = join(SITE_DIR, 'index.html');
  for (const page of [...pageFiles, indexPage]) {
    const full = join(SITE_DIR, page);
    if (!existsSync(full)) continue;
    let text = readFileSync(full, 'utf8');
    const before = text;
    const isIndex = page === 'index.html';
    if (!isIndex && oldTag !== newTag) text = text.split(oldTag).join(newTag);
    if (oldFile !== targetFile) text = text.split(oldFile).join(targetFile);
    if (oldManifest && oldManifest.sha256 && oldManifest.sha256 !== sha256) {
      text = text.split(oldManifest.sha256).join(sha256);
    }
    if (oldManifest && oldManifest.size && oldManifest.size !== size) {
      text = text.split(mb(oldManifest.size)).join(mb(size));
    }
    if (text !== before) {
      writeFileSync(full, text);
      changed.push(full);
    }
  }

  // 4) 首页更新日志追加一条（插在最上面）
  {
    let html = readFileSync(indexPage, 'utf8');
    const title = escapeHtml(opts.title || `${tool.name} ${newTag} 发布`);
    const notes = escapeHtml(opts.notes || `${tool.name} 更新到 ${newTag}，安装包已更新，附大小与 SHA-256 校验。`);
    const item = [
      '        <div class="log-item">',
      `          <div class="log-date">${released}</div>`,
      `          <h3>${title}</h3>`,
      `          <p>${notes}</p>`,
      '        </div>',
      '',
    ].join('\n');
    const anchor = '<div class="log-line">\n';
    if (!html.includes(anchor)) throw new Error('首页里找不到更新日志容器 <div class="log-line">');
    html = html.replace(anchor, anchor + item);
    writeFileSync(indexPage, html);
    if (!changed.includes(indexPage)) changed.push(indexPage);
  }

  // 5) 本地校验（失败就停在这里，不提交）
  run(process.execPath, ['ops/validate.mjs']);

  // 6) git 提交 + 标签 + 推送
  const tag = `${tool.id}-${newTag}`;
  if (!opts.noGit) {
    const tracked = changed.filter((f) => !f.endsWith('.zip')).map((f) => f.replace(SITE_DIR + '\\', '').replace(SITE_DIR + '/', ''));
    run('git', ['add', '--', ...tracked]);
    run('git', ['commit', '-m', `release(${tool.id}): ${newTag} 上线`]);
    run('git', ['tag', '-a', tag, '-m', `${tool.name} ${newTag}`]);
    run('git', ['push', 'origin', 'HEAD']);
    run('git', ['push', 'origin', tag]);
  }

  // 7) 可选：本地直接部署并复核
  if (opts.deploy) {
    run('tcb', ['hosting', 'deploy', '火花守护-官网', '--env-id', CLOUDBASE_ENV, '--verify', '--concurrency', '20'], { shell: true });
    run(process.execPath, ['ops/validate.mjs', '--online', '--base', opts.base]);
  }

  console.log('\n=== 发版完成 ===');
  console.log(`工具：${tool.name}（${tool.id}） ${oldTag} → ${newTag}`);
  console.log(`安装包：download/${targetFile} · ${mb(size)} · ${size} 字节`);
  console.log(`SHA-256：${sha256}`);
  console.log(`清单：download/${manifestName}${opts.noGit ? '（未提交）' : ` · 已提交并打标签 ${tag}`}`);
  if (!opts.deploy) console.log('部署：推到 main 后由 GitHub Actions 自动上线（未配置 secrets 时用 --deploy 或手动 tcb hosting deploy）');
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  try {
    main();
  } catch (err) {
    console.error('发版失败：' + (err.message || err));
    process.exitCode = 1;
  }
}
