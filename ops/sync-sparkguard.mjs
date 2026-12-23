/**
 * 从「火花守护-web」生成官网在线演示副本「火花守护-官网/sparkguard」。
 *
 * 两份前端只允许存在这几处固定差异：
 *   - mock.js 换成脱敏模板 ops/templates/sparkguard-mock.js
 *   - 4 个 HTML 多一行 <meta name="description">
 *   - app.js 把「离线预览」文案改成「演示数据」并去掉一条离线 toast
 * 其余文件（api.js / styles.css）逐字节一致。
 *
 * 用法：
 *   node ops/sync-sparkguard.mjs          # 生成/覆盖官网副本
 *   node ops/sync-sparkguard.mjs --check  # 只检查是否一致（不一致退出码 1）
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

export const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
export const TARGET_DIR = join(ROOT, '火花守护-官网', 'sparkguard');

const COPY_FILES = ['api.js', 'styles.css'];

export const PAGE_META = {
  'index.html': '火花守护在线演示：脱敏静态界面，点按钮只走模拟动画，不会操作真实账号。',
  'targets.html': '火花守护在线演示 · 续火花名单页：用示例数据展示名单与启用状态。',
  'logs.html': '火花守护在线演示 · 运行记录页：用示例数据展示每天的执行记录。',
  'settings.html': '火花守护在线演示 · 设置与说明页：用示例数据展示时间、间隔等选项。',
};

const APP_REPLACEMENTS = [
  [
    "  el.textContent = '离线预览 · 未连接本地服务';",
    "  el.textContent = '演示数据 · 示例内容';",
  ],
  [
    "    '当前显示的是示例数据。打开「火花守护」桌面版（管理员运行 run.bat），或运行 run_web.bat，再刷新即可读取真实数据。';",
    "    '这是静态演示站，数据均为示例；真实名单与发送在本地桌面版里运行。';",
  ],
];

const APP_DROP_LINES = [
  "  toast('未连接本地服务，当前是离线预览；打开桌面版后刷新即可看到真实数据');\n",
];

export function normalizeEol(text) {
  return String(text).replace(/\r\n/g, '\n');
}

export function transformAppJs(text) {
  let out = normalizeEol(text);
  for (const [from, to] of APP_REPLACEMENTS) {
    if (!out.includes(from)) {
      throw new Error('火花守护-web/app.js 结构变了：找不到要替换的演示文案，请同步更新 ops/sync-sparkguard.mjs');
    }
    out = out.replace(from, to);
  }
  for (const line of APP_DROP_LINES) {
    if (!out.includes(line)) {
      throw new Error('火花守护-web/app.js 结构变了：找不到要删除的离线 toast 行，请同步更新 ops/sync-sparkguard.mjs');
    }
    out = out.replace(line, '');
  }
  return out;
}

export function transformPage(name, text) {
  const meta = PAGE_META[name];
  if (!meta) return normalizeEol(text);
  const out = normalizeEol(text);
  if (out.includes('<meta name="description"')) return out;
  const m = out.match(/<title>[^<\n]*<\/title>\n/);
  if (!m) throw new Error(`火花守护-web/${name} 结构变了：找不到 <title> 行`);
  return out.replace(m[0], `${m[0]}<meta name="description" content="${meta}">\n`);
}

export function buildSparkguardFiles(repoRoot = ROOT) {
  const srcDir = join(repoRoot, '火花守护-web');
  const tpl = join(repoRoot, 'ops', 'templates', 'sparkguard-mock.js');
  if (!existsSync(srcDir)) throw new Error('找不到源目录：' + srcDir);
  if (!existsSync(tpl)) throw new Error('找不到脱敏 mock 模板：' + tpl);
  const files = {};
  for (const name of COPY_FILES) {
    files[name] = normalizeEol(readFileSync(join(srcDir, name), 'utf8'));
  }
  files['app.js'] = transformAppJs(readFileSync(join(srcDir, 'app.js'), 'utf8'));
  for (const name of Object.keys(PAGE_META)) {
    files[name] = transformPage(name, readFileSync(join(srcDir, name), 'utf8'));
  }
  files['mock.js'] = normalizeEol(readFileSync(tpl, 'utf8'));
  return files;
}

export function diffSparkguard(repoRoot = ROOT, targetDir = join(repoRoot, '火花守护-官网', 'sparkguard')) {
  const expected = buildSparkguardFiles(repoRoot);
  const issues = [];
  for (const [name, text] of Object.entries(expected)) {
    const p = join(targetDir, name);
    if (!existsSync(p)) {
      issues.push(`缺少 ${name}`);
      continue;
    }
    if (normalizeEol(readFileSync(p, 'utf8')) !== text) {
      issues.push(`${name} 与 火花守护-web 不一致（运行 npm run sync:sparkguard 可同步）`);
    }
  }
  return issues;
}

function main() {
  const check = process.argv.includes('--check');
  if (check) {
    const issues = diffSparkguard();
    if (issues.length) {
      console.log('火花演示副本需要同步：\n' + issues.map((i) => ' ✘ ' + i).join('\n'));
      process.exitCode = 1;
      return;
    }
    console.log('✔ 官网 sparkguard 与 火花守护-web 同源一致');
    return;
  }
  const files = buildSparkguardFiles();
  let changed = 0;
  for (const [name, text] of Object.entries(files)) {
    const p = join(TARGET_DIR, name);
    mkdirSync(dirname(p), { recursive: true });
    const old = existsSync(p) ? readFileSync(p, 'utf8') : null;
    if (old !== null && normalizeEol(old) === text) continue;
    writeFileSync(p, text);
    changed += 1;
  }
  console.log(`已同步官网 sparkguard：${Object.keys(files).length} 个文件，更新 ${changed} 个`);
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  try {
    main();
  } catch (err) {
    console.error('同步失败：' + (err.message || err));
    process.exitCode = 1;
  }
}
