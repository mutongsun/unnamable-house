import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { PAGE_BY_MANIFEST, Report, extractIconKeys, sha256File, validateLocal } from '../validate.mjs';

function write(root, rel, content) {
  const full = join(root, rel);
  mkdirSync(dirname(full), { recursive: true });
  writeFileSync(full, content);
}

function page(title, body) {
  return `<!DOCTYPE html>\n<html lang="zh-CN">\n<head>\n<meta charset="UTF-8">\n<title>${title}</title>\n<link rel="stylesheet" href="/site.css">\n</head>\n<body>\n${body || '<a href="/">首页</a>'}\n</body>\n</html>\n`;
}

function makeFixture() {
  const root = mkdtempSync(join(tmpdir(), 'uh-validate-'));
  const manifests = {
    'version.json': { version: '1.2.1', file: 'sparkguard-v1.2.1-win64.zip' },
    'kezi.json': { version: '1.3', file: 'kezi-1.3-win64.zip' },
    'banben.json': { version: '1.0', file: 'banben-1.0-win64.zip' },
    'shishua.json': { version: '1.0', file: 'shishua-1.0-win64.zip' },
    'zhengli.json': { version: '1.0', file: 'zhengli-1.0-win64.zip' },
  };
  const toolByManifest = { 'version.json': 'huohua', 'kezi.json': 'kezi', 'banben.json': 'banben', 'shishua.json': 'shishua', 'zhengli.json': 'zhengli' };

  for (const [name, m] of Object.entries(manifests)) {
    const payload = Buffer.from(`PK dummy zip for ${m.file}`);
    write(root, `download/${m.file}`, payload);
    Object.assign(m, {
      size: payload.length,
      sha256: createHash('sha256').update(payload).digest('hex'),
      released: '2026-12-20',
      platform: 'Windows 10/11 x64',
    });
    write(root, `download/${name}`, JSON.stringify(m, null, 2) + '\n');
    for (const p of PAGE_BY_MANIFEST[name]) {
      write(
        root,
        p,
        page(`${name} 页面`, `<a href="../download/${name}">${name}</a> ${m.file} ${m.sha256} v${m.version} <a href="../download/${m.file}" download>下载</a>`),
      );
    }
  }

  const tools = [
    ...Object.entries(manifests).map(([name, m]) => ({
      id: toolByManifest[name],
      name: `${toolByManifest[name]} 工具`,
      category: 'windows',
      status: '已上线',
      platform: ['Windows'],
      version: `v${m.version}`,
      summary: '这是一个用于校验脚本的示例工具。',
      icon: 'flame',
      tags: ['本地运行'],
      actions: [
        { label: '下载 Windows 版', type: 'primary', href: `/download/${m.file}`, download: true },
        { label: '查看详情', type: 'secondary', href: '/download/' },
      ],
      featured: true,
    })),
    {
      id: 'demo',
      name: '演示工具',
      category: 'web',
      status: '已上线',
      platform: ['Web'],
      version: 'v1.0',
      summary: '这是一个网页演示工具示例。',
      icon: 'monitor',
      tags: ['纯前端'],
      actions: [{ label: '在线打开', type: 'primary', href: '/sparkguard/' }],
      featured: false,
    },
    {
      id: 'planned',
      name: '规划中工具',
      category: 'web',
      status: '规划中',
      version: 'v0.1',
      platform: ['Web'],
      summary: '这是一个还在规划里的工具示例。',
      icon: 'play',
      tags: ['规划'],
      actions: [{ label: '敬请期待', type: 'ghost', disabled: true }],
      featured: false,
    },
  ];
  write(root, 'tools.json', JSON.stringify(tools, null, 2) + '\n');

  const changelog = ['2026-12-20', '2026-12-19', '2026-12-18'].map((d, i) => ({
    date: d,
    tag: '官网',
    title: `示例更新 v1.${2 - i}`,
    body: '这是一条用于测试的更新日志说明文字。',
  }));
  write(root, 'changelog.json', JSON.stringify(changelog, null, 2) + '\n');
  write(
    root,
    'index.html',
    page(
      '不可名状之屋',
      `<div class="trust">OUR PROMISE</div>\n<section id="changelog"><div class="log-line" id="log-line" data-limit="2"></div><a href="/changelog/">查看全部更新日志</a></section>\n<script>\nvar ICONS = {\n    flame: '<path/>',\n    monitor: '<path/>',\n    "folder-check": '<path/>',\n    layers: '<path/>',\n    play: '<path/>',\n    bolt: '<path/>'\n  };\nfetch('changelog.json');\n</script>\n<a href="/tools.json">tools</a>`,
    ),
  );
  write(root, 'changelog/index.html', page('全部更新日志', '<div id="log-full"></div><script>fetch("../changelog.json")</script>'));
  write(root, 'site.css', 'body{color:#111}\n');
  for (const p of ['huohua/index.html', 'kezi/index.html', 'banben/index.html', 'shishua/index.html']) {
    if (!existsSync(join(root, p))) write(root, p, page(p));
  }
  write(
    root,
    'download/index.html',
    page(
      '下载与校验',
      '<div id="dl-list"></div><script>fetch("../tools.json");\nvar M = ["version.json", "kezi.json", "banben.json", "shishua.json", "zhengli.json"];</script>',
    ),
  );
  for (const p of ['sparkguard/index.html', 'sparkguard/targets.html', 'sparkguard/logs.html', 'sparkguard/settings.html']) {
    write(root, p, page('sparkguard'));
  }
  write(root, 'assets/owner.png', 'png');
  write(root, 'assets/owner-calligraphy.jpg', 'jpg');
  return root;
}

function editJson(root, rel, fn) {
  const p = join(root, rel);
  const data = JSON.parse(readFileSync(p, 'utf8'));
  fn(data);
  writeFileSync(p, JSON.stringify(data, null, 2) + '\n');
}

function runAudit(root) {
  const report = new Report();
  validateLocal(root, report);
  return report;
}

function failText(report) {
  return report.failures().map((f) => `${f.name} — ${f.detail}`).join('\n');
}

test('基准站点应当全部通过', () => {
  const root = makeFixture();
  try {
    const report = runAudit(root);
    assert.equal(report.failures().length, 0, failText(report));
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('tools.json：id 重复会被拦下', () => {
  const root = makeFixture();
  try {
    editJson(root, 'tools.json', (tools) => tools.push({ ...tools[0] }));
    const report = runAudit(root);
    assert.match(failText(report), /id 重复/);
    assert.match(failText(report), /id 唯一/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('tools.json：规划中工具不能挂可点下载链接', () => {
  const root = makeFixture();
  try {
    editJson(root, 'tools.json', (tools) => {
      const t = tools.find((x) => x.id === 'planned');
      t.actions = [{ label: '下载 Windows 版', type: 'primary', href: '/download/kezi-1.3-win64.zip', download: true }];
    });
    const report = runAudit(root);
    assert.match(failText(report), /非「已上线」工具不能挂可点下载链接/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('tools.json：未知 icon / 非法 status 会被拦下', () => {
  const root = makeFixture();
  try {
    editJson(root, 'tools.json', (tools) => {
      tools[0].icon = 'not-exist-icon';
      tools[1].status = '已发布';
    });
    const report = runAudit(root);
    assert.match(failText(report), /icon "not-exist-icon"/);
    assert.match(failText(report), /status 非法/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('版本不一致：tools.json 与清单版本不符会被拦下', () => {
  const root = makeFixture();
  try {
    editJson(root, 'tools.json', (tools) => {
      tools.find((x) => x.id === 'kezi').version = 'v1.4';
    });
    const report = runAudit(root);
    assert.match(failText(report), /工具 kezi 版本与清单一致/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('安装包：本地 zip 被改动（大小不变）会被 SHA-256 校验拦下', () => {
  const root = makeFixture();
  try {
    const p = join(root, 'download/kezi-1.3-win64.zip');
    const buf = Buffer.from(readFileSync(p));
    buf[0] = buf[0] === 0x41 ? 0x42 : 0x41;
    writeFileSync(p, buf);
    const report = runAudit(root);
    assert.match(failText(report), /清单 kezi\.json 安装包 SHA-256/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('落地页：写死的 SHA-256 与清单不一致会被拦下', () => {
  const root = makeFixture();
  try {
    const p = join(root, 'kezi/index.html');
    const sha = JSON.parse(readFileSync(join(root, 'download/kezi.json'), 'utf8')).sha256;
    writeFileSync(p, readFileSync(p, 'utf8').split(sha).join('0'.repeat(64)));
    const report = runAudit(root);
    assert.match(failText(report), /页面 kezi\/index\.html ↔ kezi\.json/);
    assert.match(failText(report), /SHA-256 与清单不一致/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('站内链接：指向不存在的页面会被拦下', () => {
  const root = makeFixture();
  try {
    const p = join(root, 'kezi/index.html');
    writeFileSync(p, readFileSync(p, 'utf8').replace('</body>', '<a href="/missing-page/">坏链接</a></body>'));
    const report = runAudit(root);
    assert.match(failText(report), /站内链接与资源引用/);
    assert.match(failText(report), /missing-page/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('站内链接：锚点找不到目标 id 会被拦下', () => {
  const root = makeFixture();
  try {
    const p = join(root, 'kezi/index.html');
    writeFileSync(p, readFileSync(p, 'utf8').replace('</body>', '<a href="/#not-exist-anchor">坏锚点</a></body>'));
    const report = runAudit(root);
    assert.match(failText(report), /站内链接与资源引用/);
    assert.match(failText(report), /#not-exist-anchor/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('下载总览页：缺少清单引用会被拦下', () => {
  const root = makeFixture();
  try {
    const p = join(root, 'download/index.html');
    writeFileSync(p, readFileSync(p, 'utf8').replace('"zhengli.json"', '""'));
    const report = runAudit(root);
    assert.match(failText(report), /下载总览页引用/);
    assert.match(failText(report), /zhengli\.json/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('更新日志：日期非法会被拦下', () => {
  const root = makeFixture();
  try {
    editJson(root, 'changelog.json', (list) => { list[0].date = '2026-13-40'; });
    const report = runAudit(root);
    assert.match(failText(report), /更新日志/);
    assert.match(failText(report), /日期非法/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('更新日志：日期不是从新到旧会被拦下', () => {
  const root = makeFixture();
  try {
    editJson(root, 'changelog.json', (list) => { list[0].date = '2026-12-17'; });
    const report = runAudit(root);
    assert.match(failText(report), /日期不是从新到旧/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('更新日志：首页缺少完整日志入口会被拦下', () => {
  const root = makeFixture();
  try {
    const p = join(root, 'index.html');
    writeFileSync(p, readFileSync(p, 'utf8').replace('href="/changelog/"', 'href="/missing-log/"'));
    const report = runAudit(root);
    assert.match(failText(report), /更新日志页面引用/);
    assert.match(failText(report), /\/changelog\//);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('更新日志：最新一条日期晚于今天会被拦下', () => {
  const root = makeFixture();
  try {
    editJson(root, 'changelog.json', (list) => {
      list[0].date = '2999-01-01';
    });
    const report = runAudit(root);
    assert.match(failText(report), /晚于今天/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('icon 提取：能读出 ICONS 里的带引号 key', () => {
  const keys = extractIconKeys(`<script>\nvar ICONS = {\n  flame: '<path/>',\n  "folder-check": '<path/>',\n  play: '<path/>'\n};\n</script>`);
  assert.ok(keys.has('flame'));
  assert.ok(keys.has('folder-check'));
  assert.ok(keys.has('play'));
});

test('sha256File：分块读取结果与一次性计算一致', () => {
  const root = mkdtempSync(join(tmpdir(), 'uh-sha-'));
  try {
    const data = Buffer.alloc(2.5 * 1024 * 1024, 7);
    const p = join(root, 'big.bin');
    writeFileSync(p, data);
    const expect = createHash('sha256').update(data).digest('hex');
    assert.equal(sha256File(p), expect);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});
