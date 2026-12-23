import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fillPrompt, isAllowedAiPath, parsePorcelain, pickIdea, validateIdeas } from '../ideas.mjs';
import { lintWebTool } from '../check-web-tool.mjs';

function write(root, rel, content) {
  const full = join(root, rel);
  mkdirSync(dirname(full), { recursive: true });
  writeFileSync(full, content);
}

const GOOD_PAGE = `<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>JSON 对比工具 · 不可名状之屋</title>
<meta name="description" content="输入两段 JSON，按路径高亮差异，本地处理不上传。">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'><rect width='24' height='24'/></svg>">
<style>body{background:#FFD60A}</style>
</head>
<body>
<header><a class="back" href="../../#tools">← 全部工具</a></header>
<main>
  <h1>JSON 对比工具</h1>
  <textarea id="a"></textarea>
  <button id="run" type="button">对比</button>
  <p class="privacy">本地处理 · 不上传 · 断网可用</p>
</main>
<script>
(function () {
  var btn = document.getElementById('run');
  btn.addEventListener('click', function () { document.title = 'ok'; });
})();
</script>
</body>
</html>
`;

function makeSite(pageHtml = GOOD_PAGE, entryOverride = {}) {
  const root = mkdtempSync(join(tmpdir(), 'uh-tool-'));
  write(root, 'index.html', "<script>\nvar ICONS = {\n  code: '<path/>',\n  diff: '<path/>'\n};\n</script>\n");
  const entry = {
    id: 'json-diff',
    name: 'JSON 对比工具',
    category: 'web-tool',
    status: '已上线',
    platform: ['Web'],
    version: 'v1.0',
    summary: '对比两段 JSON，按路径高亮差异，本地处理不上传。',
    icon: 'diff',
    tags: ['断网不上传', '免安装'],
    actions: [{ label: '打开使用', type: 'primary', href: '/tools/json-diff/' }],
    featured: false,
    ...entryOverride,
  };
  write(root, 'tools.json', JSON.stringify([entry], null, 2) + '\n');
  if (pageHtml !== null) write(root, 'tools/json-diff/index.html', pageHtml);
  return root;
}

test('ideas：校验 / 选第一条 built=N / 指定 id', () => {
  const ideas = [
    { id: 'a-one', title: '工具一', description: '描述文字足够长', built: 'Y' },
    { id: 'b-two', title: '工具二', description: '描述文字足够长', built: 'N' },
    { id: 'c-three', title: '工具三', description: '描述文字足够长' },
  ];
  assert.deepEqual(validateIdeas(ideas), []);
  assert.equal(pickIdea(ideas).id, 'b-two');
  assert.equal(pickIdea(ideas, 'a-one').id, 'a-one');
  assert.equal(pickIdea(ideas, 'nope'), null);
  assert.equal(pickIdea([]), null);

  const bad = [
    { id: 'Bad_ID', title: 'x', description: 'short', built: 'maybe' },
    { id: 'dup', title: '重复 id', description: '描述文字足够长' },
    { id: 'dup', title: '重复 id', description: '描述文字足够长' },
  ];
  assert.ok(validateIdeas(bad).length >= 4);
  assert.ok(validateIdeas({}).length);
});

test('ideas：prompt 模板占位符替换完整', () => {
  const out = fillPrompt('id={{IDEA_ID}}; title={{IDEA_TITLE}}; desc={{IDEA_DESCRIPTION}}', {
    id: 'json-diff', title: 'JSON 对比工具', description: '本地对比 JSON',
  });
  assert.equal(out, 'id=json-diff; title=JSON 对比工具; desc=本地对比 JSON');
});

test('ideas：白名单只允许 tools/<id>/index.html 与 tools.json', () => {
  assert.equal(isAllowedAiPath('火花守护-官网/tools/json-diff/index.html', 'json-diff'), true);
  assert.equal(isAllowedAiPath('火花守护-官网/tools.json', 'json-diff'), true);
  assert.equal(isAllowedAiPath('./火花守护-官网/tools.json', 'json-diff'), true);
  assert.equal(isAllowedAiPath('ideas.json', 'json-diff'), false);
  assert.equal(isAllowedAiPath('.github/workflows/ci.yml', 'json-diff'), false);
  assert.equal(isAllowedAiPath('package.json', 'json-diff'), false);
  assert.equal(isAllowedAiPath('火花守护-官网/tools/other/index.html', 'json-diff'), false);
  assert.equal(isAllowedAiPath('火花守护-官网/tools/json-diff/../evil.js', 'json-diff'), false);
  assert.equal(isAllowedAiPath('火花守护-官网/download/kezi.json', 'json-diff'), false);
  assert.equal(isAllowedAiPath('火花守护-官网/tools/json-diff/index.html', '../bad'), false);
});

test('ideas：git status 解析（含改名与中文路径）', () => {
  const out = [
    ' M 火花守护-官网/tools.json',
    '?? 火花守护-官网/tools/json-diff/index.html',
    'R  old.txt -> 火花守护-官网/new.txt',
    '',
  ].join('\n');
  assert.deepEqual(parsePorcelain(out), [
    '火花守护-官网/tools.json',
    '火花守护-官网/tools/json-diff/index.html',
    '火花守护-官网/new.txt',
  ]);
});

test('check-web-tool：规范页面全部通过', () => {
  const root = makeSite();
  try {
    const res = lintWebTool({ siteDir: root, id: 'json-diff' });
    assert.equal(res.ok, true, res.issues.join('\n'));
    assert.ok(res.checks.length >= 10);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('check-web-tool：缺隐私声明 / 返回链接 / 交互元素会被拦下', () => {
  const root = makeSite(GOOD_PAGE
    .replace('<p class="privacy">本地处理 · 不上传 · 断网可用</p>', '')
    .replace('<a class="back" href="../../#tools">← 全部工具</a>', '<a href="../../">首页</a>'));
  try {
    const res = lintWebTool({ siteDir: root, id: 'json-diff' });
    assert.equal(res.ok, false);
    const text = res.issues.join('\n');
    assert.match(text, /本地处理声明/);
    assert.match(text, /返回工具柜链接/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('check-web-tool：外链脚本 / fetch / eval / iframe 会被拦下', () => {
  const dirty = GOOD_PAGE
    .replace('</head>', '<script src="https://cdn.example.com/x.js"></script>\n</head>')
    .replace("document.title = 'ok';", "fetch('/api'); eval('1');");
  const root = makeSite(dirty);
  try {
    const res = lintWebTool({ siteDir: root, id: 'json-diff' });
    assert.equal(res.ok, false);
    const text = res.issues.join('\n');
    assert.match(text, /外部 http\(s\)/);
    assert.match(text, /fetch/);
    assert.match(text, /eval/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('check-web-tool：h1 与 tools.json name 不一致、缺条目会被拦下', () => {
  const root = makeSite(GOOD_PAGE.replace('<h1>JSON 对比工具</h1>', '<h1>别的小工具</h1>'));
  try {
    const res = lintWebTool({ siteDir: root, id: 'json-diff' });
    assert.equal(res.ok, false);
    assert.match(res.issues.join('\n'), /h1 与工具名一致/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }

  const root2 = makeSite(GOOD_PAGE, { id: 'other-tool' });
  try {
    const res2 = lintWebTool({ siteDir: root2, id: 'json-diff' });
    assert.equal(res2.ok, false);
    assert.match(res2.issues.join('\n'), /tools\.json 有对应条目/);
  } finally {
    rmSync(root2, { recursive: true, force: true });
  }
});

test('check-web-tool：icon 不在首页 ICONS、按钮不指向工具页会被拦下', () => {
  const root = makeSite(GOOD_PAGE, {
    icon: 'not-an-icon',
    actions: [{ label: '打开使用', type: 'primary', href: '/tools/other/' }],
  });
  try {
    const res = lintWebTool({ siteDir: root, id: 'json-diff' });
    assert.equal(res.ok, false);
    const text = res.issues.join('\n');
    assert.match(text, /icon/);
    assert.match(text, /actions 缺少指向/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});
