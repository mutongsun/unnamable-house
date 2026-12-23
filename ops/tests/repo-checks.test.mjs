import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { Report, normalizeVersion, readVersionPy, validateRepo } from '../validate.mjs';
import { buildSparkguardFiles, diffSparkguard, transformAppJs } from '../sync-sparkguard.mjs';
import { checkVersionPy } from '../release.mjs';

function write(root, rel, content) {
  const full = join(root, rel);
  mkdirSync(dirname(full), { recursive: true });
  writeFileSync(full, content);
}

// 最小可用的 火花守护-web/app.js：包含同步脚本要替换/删除的 3 处演示文案
const APP_SOURCE = [
  'function showOfflineBadge() {',
  "  el.textContent = '离线预览 · 未连接本地服务';",
  '  el.title =',
  "    '当前显示的是示例数据。打开「火花守护」桌面版（管理员运行 run.bat），或运行 run_web.bat，再刷新即可读取真实数据。';",
  "  toast('未连接本地服务，当前是离线预览；打开桌面版后刷新即可看到真实数据');",
  '}',
  '',
].join('\n');

const PAGE_SOURCE = [
  '<!DOCTYPE html>',
  '<html lang="zh-CN">',
  '<head>',
  '<meta charset="UTF-8">',
  '<meta name="viewport" content="width=device-width, initial-scale=1">',
  '<title>火花守护 · 演示</title>',
  '<link rel="stylesheet" href="styles.css">',
  '</head>',
  '<body></body>',
  '</html>',
  '',
].join('\n');

function makeRepoFixture() {
  const root = mkdtempSync(join(tmpdir(), 'uh-repo-'));
  write(root, '火花守护-web/api.js', '// api\n');
  write(root, '火花守护-web/styles.css', 'body{margin:0}\n');
  write(root, '火花守护-web/app.js', APP_SOURCE);
  for (const name of ['index.html', 'targets.html', 'logs.html', 'settings.html']) {
    write(root, `火花守护-web/${name}`, PAGE_SOURCE);
  }
  write(root, 'ops/templates/sparkguard-mock.js', 'const MOCK = { targets: [] };\n');
  write(root, '火花守护/app/version.py', 'APP_NAME = "火花守护"\nVERSION = "1.2.1"\n');
  write(root, '课资守护/app/version.py', 'APP_NAME = "课资守护"\nVERSION = "1.3.0"\nVERSION_LABEL = "v1.3"\n');
  write(root, '火花守护/火花守护.spec', "WEB_SRC = os.path.normpath(os.path.join(SPECPATH, '..', '火花守护-web'))\na = Analysis(['main.py'], datas=[('assets', 'assets'), (WEB_SRC, 'web')])\n");

  const site = '火花守护-官网';
  write(root, `${site}/download/version.json`, JSON.stringify({ version: '1.2.1', file: 'sparkguard-v1.2.1-win64.zip' }) + '\n');
  write(root, `${site}/download/kezi.json`, JSON.stringify({ version: '1.3', file: 'kezi-1.3-win64.zip' }) + '\n');
  write(root, `${site}/tools.json`, JSON.stringify([
    { id: 'huohua', version: 'v1.2.1' },
    { id: 'kezi', version: 'v1.3' },
  ], null, 2) + '\n');
  const files = buildSparkguardFiles(root);
  for (const [name, text] of Object.entries(files)) {
    write(root, `${site}/sparkguard/${name}`, text);
  }
  return { root, siteDir: join(root, site) };
}

function repoAudit(fx) {
  const report = new Report();
  validateRepo(fx.root, fx.siteDir, report);
  return report;
}

function failText(report) {
  return report.failures().map((f) => `${f.name} — ${f.detail}`).join('\n');
}

test('基准仓库：版本同源 / spec 含网页版 / sparkguard 同源 全部通过', () => {
  const fx = makeRepoFixture();
  try {
    const report = repoAudit(fx);
    assert.equal(report.failures().length, 0, failText(report));
    const names = report.items.map((i) => i.name).join('\n');
    assert.match(names, /工具版本同源/);
    assert.match(names, /火花守护\.spec/);
    assert.match(names, /sparkguard 与 火花守护-web 同源/);
  } finally {
    rmSync(fx.root, { recursive: true, force: true });
  }
});

test('version.py 与清单版本不一致会被拦下', () => {
  const fx = makeRepoFixture();
  try {
    write(fx.root, '课资守护/app/version.py', 'VERSION = "1.4.0"\nVERSION_LABEL = "v1.4"\n');
    const report = repoAudit(fx);
    assert.match(failText(report), /工具版本同源/);
    assert.match(failText(report), /课资守护\/version\.py VERSION=1\.4\.0/);
  } finally {
    rmSync(fx.root, { recursive: true, force: true });
  }
});

test('VERSION_LABEL 与 tools.json 版本不一致会被拦下', () => {
  const fx = makeRepoFixture();
  try {
    write(fx.root, '课资守护/app/version.py', 'VERSION = "1.3.0"\nVERSION_LABEL = "v1.9"\n');
    const report = repoAudit(fx);
    assert.match(failText(report), /VERSION_LABEL=v1\.9/);
  } finally {
    rmSync(fx.root, { recursive: true, force: true });
  }
});

test('火花守护.spec 没把网页版打进包会被拦下', () => {
  const fx = makeRepoFixture();
  try {
    write(fx.root, '火花守护/火花守护.spec', "a = Analysis(['main.py'], datas=[('assets', 'assets')])\n");
    const report = repoAudit(fx);
    assert.match(failText(report), /火花守护\.spec 打包内容含网页版/);
  } finally {
    rmSync(fx.root, { recursive: true, force: true });
  }
});

test('官网 sparkguard 被改动后校验失败', () => {
  const fx = makeRepoFixture();
  try {
    write(fx.root, '火花守护-官网/sparkguard/api.js', '// 手工改过，和源码不一致\n');
    const report = repoAudit(fx);
    assert.match(failText(report), /sparkguard 与 火花守护-web 同源/);
    assert.match(failText(report), /api\.js/);
  } finally {
    rmSync(fx.root, { recursive: true, force: true });
  }
});

test('sync-sparkguard：app.js 保留演示文案差异，源码结构变化会明确报错', () => {
  const out = transformAppJs(APP_SOURCE);
  assert.match(out, /演示数据 · 示例内容/);
  assert.doesNotMatch(out, /未连接本地服务/);
  assert.doesNotMatch(out, /离线预览/);
  assert.throws(() => transformAppJs('function x() {}\n'), /结构变了/);

  const fx = makeRepoFixture();
  try {
    // 改一下源文件但不跑同步：diff 应给出 api.js 或 app.js 的差异提示
    write(fx.root, '火花守护-web/api.js', '// api changed\n');
    const issues = diffSparkguard(fx.root, join(fx.root, '火花守护-官网', 'sparkguard'));
    assert.ok(issues.some((i) => i.includes('api.js')), issues.join('\n'));
  } finally {
    rmSync(fx.root, { recursive: true, force: true });
  }
});

test('readVersionPy / normalizeVersion：版本口径兼容 1.3.0 与 1.3', () => {
  const py = readVersionPy('VERSION = "1.3.0"\nVERSION_LABEL = "v1.3"\n');
  assert.equal(py.version, '1.3.0');
  assert.equal(py.label, 'v1.3');
  assert.equal(normalizeVersion('1.3.0'), '1.3');
  assert.equal(normalizeVersion('v1.0'), '1.0');
  assert.equal(normalizeVersion('1.2.1'), '1.2.1');
});

test('release：version.py 与发布版本不一致时会拒绝', () => {
  const fx = makeRepoFixture();
  try {
    assert.equal(checkVersionPy('kezi', '1.3', fx.root).ok, true);
    assert.equal(checkVersionPy('kezi', '1.3.0', fx.root).ok, true);
    assert.equal(checkVersionPy('kezi', '1.4', fx.root).ok, false);
    assert.match(checkVersionPy('kezi', '1.4', fx.root).message, /不一致/);
    assert.equal(checkVersionPy('', '1.0', fx.root).skipped, true);
  } finally {
    rmSync(fx.root, { recursive: true, force: true });
  }
});

// 读文件确保 fixture 生成逻辑本身没有写坏路径
test('fixture 自检：站点清单文件存在', () => {
  const fx = makeRepoFixture();
  try {
    const manifest = JSON.parse(readFileSync(join(fx.siteDir, 'download', 'kezi.json'), 'utf8'));
    assert.equal(manifest.version, '1.3');
  } finally {
    rmSync(fx.root, { recursive: true, force: true });
  }
});
