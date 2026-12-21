import { test, expect } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { SITE_DIR } from '../validate.mjs';

const tools = JSON.parse(readFileSync(join(SITE_DIR, 'tools.json'), 'utf8'));
const changelog = JSON.parse(readFileSync(join(SITE_DIR, 'changelog.json'), 'utf8'));
const HOME_LOG_LIMIT = 6;
const HOME_TOOL_LIMIT = 6;
const manifests = Object.fromEntries(
  ['version.json', 'kezi.json', 'banben.json', 'shishua.json', 'zhengli.json'].map((name) => [
    name,
    JSON.parse(readFileSync(join(SITE_DIR, 'download', name), 'utf8')),
  ]),
);

function collectErrors(page) {
  const errors = [];
  page.on('pageerror', (err) => errors.push(`pageerror: ${err.message}`));
  page.on('console', (msg) => {
    if (msg.type() === 'error') errors.push(`console: ${msg.text()}`);
  });
  return errors;
}

test('首页：工具卡、统计、更新日志、屋主与信任声明都渲染正常', async ({ page }) => {
  const errors = collectErrors(page);
  await page.goto('/');
  await expect(page).toHaveTitle(/不可名状之屋/);
  await expect(page.locator('#tool-grid .tool')).toHaveCount(Math.min(HOME_TOOL_LIMIT, tools.length));
  // tools.json 读取后仪表盘数字才回填
  const live = tools.filter((t) => t.status === '已上线').length;
  const win = tools.filter((t) => (t.platform || []).includes('Windows')).length;
  await expect(page.locator('[data-stat-total]')).toHaveText(String(tools.length));
  await expect(page.locator('[data-stat-live]')).toHaveText(String(live));
  await expect(page.locator('[data-stat-win]')).toHaveText(String(win));
  await expect(page.locator('#changelog .log-item').first()).toBeVisible();
  await expect(page.locator('#changelog .log-item')).toHaveCount(Math.min(HOME_LOG_LIMIT, changelog.length));
  await expect(page.locator('#changelog a[href="/changelog/"]')).toBeVisible();
  await expect(page.locator('.about.owner .owner-stack img.owner-photo.face')).toBeVisible();
  await page.click('.owner-stack');
  await expect(page.locator('.owner-stack')).toHaveClass(/swapped/);
  await page.click('.owner-stack');
  await expect(page.locator('.owner-stack')).not.toHaveClass(/swapped/);
  await expect(page.locator('.trust')).toBeVisible();
  await expect(page.locator('.trust-list li')).toHaveCount(4);
  // 首屏仪表盘由 tools.json 渲染（非在线小工具的前 6 个），不再写死；页脚不再挂火花守护版本号
  const dashTools = tools.filter((t) => t.category !== 'web-tool').slice(0, 6);
  await expect(page.locator('#dash-list .drow')).toHaveCount(dashTools.length);
  for (const t of dashTools) await expect(page.locator('#dash-list')).toContainText(t.name);
  await expect(page.locator('footer')).toContainText('不可名状之屋 · 个人工具集');
  await expect(page.locator('footer')).not.toContainText(/不可名状之屋 · v\d/);
  expect(errors).toEqual([]);
});

test('下载与校验页：列出 5 个安装包清单，版本/大小/哈希/日期与清单一致', async ({ page }) => {
  const errors = collectErrors(page);
  await page.goto('/download/');
  await expect(page).toHaveTitle(/下载与校验/);
  const map = { huohua: 'version.json', kezi: 'kezi.json', banben: 'banben.json', shishua: 'shishua.json', zhengli: 'zhengli.json' };
  const entries = Object.entries(map);
  await expect(page.locator('#dl-list .dl-card')).toHaveCount(entries.length);
  for (const [id, name] of entries) {
    const m = manifests[name];
    const card = page.locator(`#dl-list .dl-card[data-tool="${id}"]`);
    await expect(card).toBeVisible();
    await expect(card).toContainText(`v${m.version}`);
    await expect(card).toContainText(m.file);
    await expect(card).toContainText(m.sha256);
    await expect(card).toContainText(m.released);
    await expect(card).toContainText(`${(m.size / 1048576).toFixed(1)} MB`);
    const dl = card.locator('a.btn-primary');
    await expect(dl).toHaveAttribute('href', m.file);
    await expect(dl).toHaveAttribute('download', '');
    await expect(card.locator('a.btn:not(.btn-primary)')).toHaveCount(1);
  }
  // 旧的火花守护专属下载页内容不再占着 /download/
  await expect(page.locator('text=下载 火花守护')).toHaveCount(0);
  expect(errors).toEqual([]);
});

test('更新日志页：展示全部条目，按月分组，搜索与标签筛选生效', async ({ page }) => {
  const errors = collectErrors(page);
  await page.goto('/changelog/');
  await expect(page.locator('#log-full .log-item')).toHaveCount(changelog.length);
  const months = new Set(changelog.map((e) => e.date.slice(0, 7)));
  await expect(page.locator('#log-full .log-month')).toHaveCount(months.size);

  // 关键词搜索（标题 / 说明 / 日期 / 标签）
  await page.fill('#log-search', '番茄钟');
  const keyword = changelog.filter((e) => [e.date, e.tag || '', e.title, e.body].join(' ').includes('番茄钟'));
  expect(keyword.length).toBeGreaterThan(0);
  await expect(page.locator('#log-full .log-item')).toHaveCount(keyword.length);

  // 无结果提示
  await page.fill('#log-search', '不存在的关键词xyz');
  await expect(page.locator('#log-empty')).toBeVisible();
  await expect(page.locator('#log-full .log-item')).toHaveCount(0);
  await page.fill('#log-search', '');
  await expect(page.locator('#log-full .log-item')).toHaveCount(changelog.length);

  // 按标签筛选
  const tag = changelog[0].tag;
  const tagCount = changelog.filter((e) => e.tag === tag).length;
  await page.click(`#log-tags .pill[data-tag="${tag}"]`);
  await expect(page.locator('#log-full .log-item')).toHaveCount(tagCount);
  await page.click('#log-tags .pill[data-tag="all"]');
  await expect(page.locator('#log-full .log-item')).toHaveCount(changelog.length);
  expect(errors).toEqual([]);
});

test('首页：工具网格默认展示 6 张紧凑卡片，可展开全部并收起', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('#tool-grid .tool')).toHaveCount(HOME_TOOL_LIMIT);
  const toggle = page.locator('#tools-toggle');
  await expect(toggle).toBeVisible();
  await expect(toggle).toHaveText(`展开全部 ${tools.length} 个工具`);

  // 卡片瘦身：描述单行省略但保留 title 悬停全文；标签最多 2 个 + 「+N」；只保留一个主按钮，详情降级为文字链接
  const first = page.locator('#tool-grid .tool').first();
  await expect(first.locator('p')).toHaveAttribute('title', /续火花/);
  await expect(first.locator('.tool-tags span')).toHaveCount(3); // 2 个标签 + +1
  await expect(first.locator('.tool-tags span.more')).toHaveText('+1');
  await expect(first.locator('a.btn')).toHaveCount(1);
  await expect(first.locator('.tool-link')).toContainText('查看详情');

  await toggle.click();
  await expect(page.locator('#tool-grid .tool')).toHaveCount(tools.length);
  await expect(toggle).toHaveText(`收起，只看前 ${HOME_TOOL_LIMIT} 个`);
  await toggle.click();
  await expect(page.locator('#tool-grid .tool')).toHaveCount(HOME_TOOL_LIMIT);
  await expect(toggle).toHaveText(`展开全部 ${tools.length} 个工具`);
});

test('首页：搜索能按名称/说明过滤，清空后恢复', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('#tool-grid .tool')).toHaveCount(HOME_TOOL_LIMIT);
  await page.fill('#tool-search', '课资');
  await expect(page.locator('#tool-grid .tool')).toHaveCount(1);
  await expect(page.locator('#tool-grid .tool-name h3')).toHaveText('课资守护');
  await page.fill('#tool-search', '不存在的关键词xyz');
  await expect(page.locator('#tool-grid .empty')).toBeVisible();
  await page.fill('#tool-search', '');
  await expect(page.locator('#tool-grid .tool')).toHaveCount(HOME_TOOL_LIMIT);
});

test('首页：分类胶囊能筛出对应工具，超过 6 个时可展开', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('#tool-grid .tool')).toHaveCount(HOME_TOOL_LIMIT);
  const win = tools.filter((t) => t.category === 'windows').length;
  const web = tools.filter((t) => t.category === 'web').length;
  const small = tools.filter((t) => t.category === 'web-tool').length;
  await page.click('#pills [data-cat="windows"]');
  await expect(page.locator('#tool-grid .tool')).toHaveCount(Math.min(HOME_TOOL_LIMIT, win));
  await expect(page.locator('#tools-more')).toBeHidden();
  await page.click('#pills [data-cat="web"]');
  await expect(page.locator('#tool-grid .tool')).toHaveCount(web);
  await page.click('#pills [data-cat="web-tool"]');
  await expect(page.locator('#tool-grid .tool')).toHaveCount(HOME_TOOL_LIMIT);
  await expect(page.locator('#tools-toggle')).toHaveText(`展开全部 ${small} 个工具`);
  await page.click('#tools-toggle');
  await expect(page.locator('#tool-grid .tool')).toHaveCount(small);
  // 切回全部后恢复默认折叠
  await page.click('#pills [data-cat="all"]');
  await expect(page.locator('#tool-grid .tool')).toHaveCount(HOME_TOOL_LIMIT);
});

test('首页：已上线工具都有可用按钮，下载按钮指向清单里的安装包', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('#tool-grid .tool')).toHaveCount(HOME_TOOL_LIMIT);
  await page.click('#tools-toggle'); // 展开全部再逐个检查
  await expect(page.locator('#tool-grid .tool')).toHaveCount(tools.length);
  // 现在没有占位/禁用按钮
  await expect(page.locator('#tool-grid .btn.is-disabled')).toHaveCount(0);
  for (const t of tools) {
    const card = page.locator('#tool-grid .tool').filter({ has: page.locator('h3', { hasText: t.name }) }).first();
    await expect(card).toBeVisible();
    await expect(card.locator('.st')).toHaveText(t.status);
    const links = card.locator('a.btn');
    expect(await links.count()).toBeGreaterThanOrEqual(1);
    const zipAction = (t.actions || []).find((a) => a && /\.zip$/.test(String(a.href || '')));
    if (zipAction) {
      const btn = card.locator(`a.btn[href="${zipAction.href}"]`);
      await expect(btn).toHaveAttribute('download', '');
      await expect(btn).toHaveClass(/btn-primary/);
    }
  }
});

test('首页：在线演示入口能跳转并加载示例数据', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('#tool-grid .tool')).toHaveCount(HOME_TOOL_LIMIT);
  await page.click('#tool-grid a[href="/sparkguard/"]');
  await expect(page).toHaveURL(/\/sparkguard\/$/);
  await expect(page.getByText('演示数据').first()).toBeVisible();
  // 离线时 api.js 会退回内置 mock，目标表格应渲染出示例对象
  await expect(page.locator('tbody tr').first()).toBeVisible({ timeout: 10000 });
  await expect(page.locator('tbody tr')).not.toHaveCount(0);
});

test('首页：精选卡片合并展示火花守护与视刷守护，右侧预览可点击切换', async ({ page }) => {
  const errors = collectErrors(page);
  await page.goto('/');
  const card = page.locator('#featured .feature');
  // 默认是火花守护
  await expect(card.locator('.feat-copy h2:visible')).toHaveText('火花守护');
  await expect(card.locator('.pv-table:visible .pv-tr')).toHaveCount(6); // 表头 + 5 行示例
  await expect(card.locator('.feat-swap')).toContainText('视刷守护');
  // 精选卡预览条的版本号跟着清单走，不再写死
  await expect(card.locator('.feat-slide:not([hidden]) .pv-bar em[data-dl-version]')).toHaveText(`v${manifests['version.json'].version}`);

  // 点击右侧预览 → 切到视刷守护，左侧内容与预览一起换
  await page.click('#feat-stage');
  await expect(card.locator('.feat-copy h2:visible')).toHaveText('视刷守护');
  await expect(card.locator('.feat-points:visible li')).toHaveCount(3);
  await expect(card.locator('a.btn-primary:visible')).toHaveAttribute('href', '/download/shishua-1.0-win64.zip');
  await expect(card.locator('.pv-table.ss:visible .pv-tr')).toHaveCount(4); // 表头 + 3 行示例
  await expect(card.locator('.feat-swap')).toContainText('火花守护');

  // 再点一次切回火花守护
  await page.click('#feat-stage');
  await expect(card.locator('.feat-copy h2:visible')).toHaveText('火花守护');

  // 首屏「看看 · 视刷守护」入口直接切到视刷守护
  await page.click('.hero-cta a[data-feat="1"]');
  await expect(card.locator('.feat-copy h2:visible')).toHaveText('视刷守护');

  await page.goto('/shishua/');
  const m = manifests['shishua.json'];
  await expect(page.locator('.hash-box')).toContainText(`v${m.version}`);
  await expect(page.locator('.hash-box')).toContainText(m.file);
  await expect(page.locator('.hash-box')).toContainText(m.sha256);
  await expect(page.locator('.hash-box')).toContainText(m.released);
  expect(errors).toEqual([]);
});

test('移动端 375px：首页与各落地页不横向溢出，预览表格不塌列', async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 375, height: 800 } });
  const page = await ctx.newPage();
  for (const path of ['/', '/changelog/', '/shishua/', '/banben/', '/kezi/', '/huohua/', '/zhengli/', '/download/']) {
    await page.goto(path);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow, `${path} 横向溢出 ${overflow}px`).toBeLessThanOrEqual(1);
  }
  await page.goto('/');
  // 点右侧预览切到视刷守护，再量它的三列表格
  await page.locator('#feat-stage').scrollIntoViewIfNeeded();
  await page.click('#feat-stage');
  await expect(page.locator('#featured .feat-copy h2:visible')).toHaveText('视刷守护');
  const middleWidths = await page.locator('#featured .pv-table.ss .pv-tr span:nth-child(2)').evaluateAll(
    (els) => els.map((el) => el.clientWidth),
  );
  expect(middleWidths.length).toBeGreaterThan(0);
  expect(Math.min(...middleWidths)).toBeGreaterThan(40);
  // 展开全部工具后，手机端紧凑卡片也不横向溢出
  await page.goto('/');
  await page.click('#tools-toggle');
  await expect(page.locator('#tool-grid .tool')).toHaveCount(tools.length);
  const overflowExpanded = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflowExpanded).toBeLessThanOrEqual(1);
  await ctx.close();
});

test('手机端 320/375px：首页顶栏不折行、不超视口，导航入口可切换分类', async ({ browser }) => {
  for (const width of [320, 375]) {
    const ctx = await browser.newContext({ viewport: { width, height: 800 } });
    const page = await ctx.newPage();
    await page.goto('/');
    await expect(page.locator('#tool-grid .tool')).toHaveCount(HOME_TOOL_LIMIT);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow, `${width}px 横向溢出 ${overflow}px`).toBeLessThanOrEqual(1);
    const items = await page.evaluate(() => {
      const vw = document.documentElement.clientWidth;
      return [...document.querySelectorAll('.top-in > *')]
        .filter((el) => getComputedStyle(el).display !== 'none')
        .map((el) => {
          const r = el.getBoundingClientRect();
          return {
            name: el.className || el.id || el.tagName,
            left: r.left, right: r.right, height: r.height, vw,
            sw: el.scrollWidth, cw: el.clientWidth,
          };
        });
    });
    for (const item of items) {
      expect(item.left, `${width}px ${item.name} 超出左侧`).toBeGreaterThanOrEqual(0);
      expect(item.right, `${width}px ${item.name} 超出右侧`).toBeLessThanOrEqual(item.vw + 1);
      expect(item.height, `${width}px ${item.name} 被挤成多行`).toBeLessThanOrEqual(48);
      expect(item.sw, `${width}px ${item.name} 被横向压扁`).toBeLessThanOrEqual(item.cw + 1);
    }
    // 小屏隐藏顶栏搜索和导航：搜索框在 #tools 区块里，分类胶囊也可用
    await expect(page.locator('#search-jump')).toBeHidden();
    await expect(page.locator('.top .nav')).toBeHidden();
    await ctx.close();
  }
});

test('平板窄宽 768px：首页 / 落地页 / 更新日志 / 下载页顶栏不折行不超视口', async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 768, height: 900 } });
  const page = await ctx.newPage();
  for (const path of ['/', '/huohua/', '/zhengli/', '/changelog/', '/download/']) {
    await page.goto(path);
    await page.waitForLoadState('networkidle');
    const bad = await page.evaluate(() => {
      const vw = document.documentElement.clientWidth;
      return [...document.querySelectorAll('.top-in > *')]
        .filter((el) => getComputedStyle(el).display !== 'none')
        .map((el) => {
          const r = el.getBoundingClientRect();
          return {
            name: el.className || el.id || el.tagName,
            left: r.left, right: r.right, height: r.height, vw,
            sw: el.scrollWidth, cw: el.clientWidth,
          };
        })
        .filter((x) => x.left < 0 || x.right > x.vw + 1 || x.height > 48 || (x.cw > 0 && x.sw > x.cw + 1));
    });
    expect(bad, `${path} 顶栏异常：${JSON.stringify(bad)}`).toEqual([]);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow, `${path} 横向溢出`).toBeLessThanOrEqual(1);
  }
  await ctx.close();
});
