#!/usr/bin/env node
/**
 * ideas.json 选题池工具（供 idea-tool.yml 与本地使用）。
 *
 * 用法：
 *   node ops/ideas.mjs list
 *   node ops/ideas.mjs pick [--idea <id>] [--github-output]
 *   node ops/ideas.mjs prompt [--id <id>]
 *   node ops/ideas.mjs guard --id <id>
 *   node ops/ideas.mjs mark --id <id> [--built Y]
 *   node ops/ideas.mjs pr-body --id <id>
 */
import { execFileSync } from 'node:child_process';
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

export const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
export const IDEAS_PATH = join(ROOT, 'ideas.json');
export const PROMPT_PATH = join(ROOT, '.github', 'prompts', 'new-web-tool.md');

const ID_RE = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;

export function validateIdeas(data) {
  const issues = [];
  if (!Array.isArray(data)) return ['ideas.json 顶层必须是数组'];
  const seen = new Set();
  data.forEach((it, i) => {
    const label = `第 ${i + 1} 条`;
    if (!it || typeof it !== 'object' || Array.isArray(it)) {
      issues.push(`${label}不是对象`);
      return;
    }
    if (!ID_RE.test(String(it.id || ''))) issues.push(`${label} id 非法：${it.id}`);
    if (seen.has(it.id)) issues.push(`${label} id 重复：${it.id}`);
    seen.add(it.id);
    if (typeof it.title !== 'string' || it.title.trim().length < 2) issues.push(`${label} 缺少 title`);
    if (typeof it.description !== 'string' || it.description.trim().length < 6) issues.push(`${label} 缺少 description`);
    if (it.built != null && !['N', 'Y'].includes(it.built)) issues.push(`${label} built 只能是 "N" 或 "Y"`);
  });
  return issues;
}

export function loadIdeas(path = IDEAS_PATH) {
  const data = JSON.parse(readFileSync(path, 'utf8'));
  const issues = validateIdeas(data);
  if (issues.length) throw new Error(`ideas.json 格式有问题：${issues.join('；')}`);
  return data.map((it) => ({ ...it, built: it.built || 'N' }));
}

/** 指定 id 时返回该条（允许重新生成）；否则返回第一条 built=N。 */
export function pickIdea(ideas, id = '') {
  if (id) return ideas.find((it) => it.id === id) || null;
  return ideas.find((it) => it.built !== 'Y') || null;
}

export function fillPrompt(template, idea) {
  return String(template)
    .replaceAll('{{IDEA_ID}}', idea.id)
    .replaceAll('{{IDEA_TITLE}}', idea.title)
    .replaceAll('{{IDEA_DESCRIPTION}}', idea.description || '');
}

/**
 * AI 允许改动的文件白名单：只允许新建 tools/<id>/index.html，以及在 tools.json 追加注册。
 * 其余任何文件（部署配置、workflow、依赖、其他工具、ideas.json 本身）都必须拒绝。
 */
export function isAllowedAiPath(relPath, id) {
  if (!ID_RE.test(String(id || ''))) return false;
  const p = String(relPath || '').replace(/\\/g, '/').replace(/^\.\//, '');
  if (p.includes('..')) return false;
  return p === '火花守护-官网/tools.json' || p === `火花守护-官网/tools/${id}/index.html`;
}

/** 解析 `git status --porcelain` 输出里的路径列表。 */
export function parsePorcelain(out) {
  const paths = [];
  for (const line of String(out || '').split(/\r?\n/)) {
    if (!line.trim()) continue;
    let p = line.slice(3).trim();
    if (p.includes(' -> ')) p = p.split(' -> ').pop();
    if (p.startsWith('"') && p.endsWith('"')) p = p.slice(1, -1);
    paths.push(p);
  }
  return paths;
}

export function changedPaths(cwd = ROOT) {
  const out = execFileSync('git', ['-c', 'core.quotepath=false', 'status', '--porcelain=v1', '-uall'], {
    cwd,
    encoding: 'utf8',
  });
  return parsePorcelain(out);
}

export function guardChanges(id, cwd = ROOT) {
  if (!ID_RE.test(String(id || ''))) {
    return { ok: false, issues: [`想法 id 不合法：${id}`], paths: [] };
  }
  const paths = changedPaths(cwd);
  const bad = paths.filter((p) => !isAllowedAiPath(p, id));
  return { ok: bad.length === 0 && paths.length > 0, issues: bad, paths };
}

function parseArgs(argv) {
  const [cmd = '', ...rest] = argv;
  const opts = { cmd, id: '', idea: '', githubOutput: false, built: 'Y' };
  for (let i = 0; i < rest.length; i += 1) {
    const a = rest[i];
    if (a === '--id') opts.id = rest[++i] || '';
    else if (a === '--idea') opts.idea = rest[++i] || '';
    else if (a === '--built') opts.built = rest[++i] || 'Y';
    else if (a === '--github-output') opts.githubOutput = true;
    else if (a === '-h' || a === '--help') opts.cmd = 'help';
    else throw new Error(`不认识的参数：${a}`);
  }
  return opts;
}

function writeOutputs(pairs) {
  const target = process.env.GITHUB_OUTPUT;
  if (!target) return;
  const body = Object.entries(pairs)
    .map(([k, v]) => `${k}=${String(v).replace(/[\r\n]+/g, ' ')}\n`)
    .join('');
  writeFileSync(target, body, { flag: 'a' });
}

function main() {
  const opts = parseArgs(process.argv.slice(2));
  if (!opts.cmd || opts.cmd === 'help') {
    console.log('用法：node ops/ideas.mjs <list|pick|prompt|guard|mark|pr-body> [参数]');
    return;
  }
  if (opts.cmd === 'list') {
    const ideas = loadIdeas();
    for (const it of ideas) console.log(`${it.built === 'Y' ? '[已生成]' : '[待生成]'} ${it.id} · ${it.title}`);
    return;
  }
  if (opts.cmd === 'pick') {
    const idea = pickIdea(loadIdeas(), opts.idea);
    if (opts.githubOutput) {
      writeOutputs({
        has_idea: idea ? 'true' : 'false',
        idea_id: idea ? idea.id : '',
        idea_title: idea ? idea.title : '',
      });
    }
    console.log(idea ? `选中想法：${idea.id} · ${idea.title}` : '没有可用的待办想法（可检查 ideas.json）');
    return;
  }
  if (opts.cmd === 'prompt') {
    const ideas = loadIdeas();
    const idea = pickIdea(ideas, opts.id);
    if (!idea) throw new Error(`ideas.json 里没有可用的想法：${opts.id || '（没有 built=N 的条目）'}`);
    const template = readFileSync(PROMPT_PATH, 'utf8');
    process.stdout.write(fillPrompt(template, idea));
    return;
  }
  if (opts.cmd === 'guard') {
    if (!opts.id) throw new Error('guard 需要 --id <id>');
    const res = guardChanges(opts.id);
    if (!res.ok) {
      if (!res.issues.length) console.log('没有检测到任何改动（AI 可能没有生成文件）。');
      else console.log('检测到白名单之外的改动：\n' + res.issues.map((p) => ' ✘ ' + p).join('\n'));
      process.exitCode = 1;
      return;
    }
    console.log(`✔ 改动都在白名单内：${res.paths.join('、')}`);
    return;
  }
  if (opts.cmd === 'mark') {
    if (!opts.id) throw new Error('mark 需要 --id <id>');
    const path = opts.ideasPath || IDEAS_PATH;
    const data = JSON.parse(readFileSync(path, 'utf8'));
    const idea = data.find((it) => it.id === opts.id);
    if (!idea) throw new Error(`ideas.json 里没有这个想法：${opts.id}`);
    idea.built = opts.built === 'N' ? 'N' : 'Y';
    writeFileSync(path, JSON.stringify(data, null, 2) + '\n');
    console.log(`已标记想法 ${opts.id} → built=${idea.built}`);
    return;
  }
  if (opts.cmd === 'pr-body') {
    const idea = pickIdea(loadIdeas(), opts.id);
    if (!idea) throw new Error(`ideas.json 里没有这个想法：${opts.id}`);
    console.log([
      '## AI 生成的新在线小工具（待人工审核）',
      '',
      `- 想法：\`${idea.id}\` · ${idea.title}`,
      `- 说明：${idea.description}`,
      `- 改动范围（白名单已自动校验）：\`火花守护-官网/tools/${idea.id}/index.html\`、\`火花守护-官网/tools.json\`、\`ideas.json\`（built 标记为 Y）`,
      '- 生成方式：`.github/workflows/idea-tool.yml` 调用 Claude Code headless 生成，未直接写入 main。',
      '',
      '### 合并前请看一眼',
      '- [ ] 页面是单文件、无外部依赖、无联网请求（`node ops/check-web-tool.mjs --id ' + idea.id + '` 已自动检查）',
      '- [ ] 功能符合想法描述，试一下主流程和错误输入',
      '- [ ] `tools.json` 的 name / summary / tags 描述准确',
      '- [ ] 合并后 `ci.yml` 会跑校验 + Playwright + 自动部署；要撤销直接 revert 本 PR',
      '',
      '> 本 PR 不开启自动合并，确认无误后由人工 Merge。',
      '',
    ].join('\n'));
    return;
  }
  throw new Error(`不认识的动作：${opts.cmd}`);
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  try {
    main();
  } catch (err) {
    console.error('ideas 工具失败：' + (err.message || err));
    process.exitCode = 1;
  }
}
