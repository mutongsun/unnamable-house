import { test, expect } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { SITE_DIR } from '../validate.mjs';

const tools = JSON.parse(readFileSync(join(SITE_DIR, 'tools.json'), 'utf8'));
const manifests = Object.fromEntries(
  ['version.json', 'kezi.json', 'banben.json', 'shishua.json'].map((name) => [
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
  await expect(page.locator('#tool-grid .tool')).toHaveCount(tools.length);
  // tools.json 读取后仪表盘数字才回填
  const live = tools.filter((t) => t.status === '已上线').length;
  const win = tools.filter((t) => (t.platform || []).includes('Windows')).length;
  await expect(page.locator('[data-stat-total]')).toHaveText(String(tools.length));
  await expect(page.locator('[data-stat-live]')).toHaveText(String(live));
  await expect(page.locator('[data-stat-win]')).toHaveText(String(win));
  await expect(page.locator('#changelog .log-item').first()).toBeVisible();
  expect(await page.locator('#changelog .log-item').count()).toBeGreaterThanOrEqual(3);
  await expect(page.locator('.about.owner .owner-stack img.owner-photo.face')).toBeVisible();
  await expect(page.locator('.trust')).toBeVisible();
  await expect(page.locator('.trust-list li')).toHaveCount(4);
  expect(errors).toEqual([]);
});

test('首页：搜索能按名称/说明过滤，清空后恢复', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('#tool-grid .tool')).toHaveCount(tools.length);
  await page.fill('#tool-search', '课资');
  await expect(page.locator('#tool-grid .tool')).toHaveCount(1);
  await expect(page.locator('#tool-grid .tool-name h3')).toHaveText('课资守护');
  await page.fill('#tool-search', '不存在的关键词xyz');
  await expect(page.locator('#tool-grid .empty')).toBeVisible();
  await page.fill('#tool-search', '');
  await expect(page.locator('#tool-grid .tool')).toHaveCount(tools.length);
});

test('首页：分类胶囊能筛出对应工具', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('#tool-grid .tool')).toHaveCount(tools.length);
  const win = tools.filter((t) => t.category === 'windows').length;
  const web = tools.filter((t) => t.category === 'web').length;
  await page.click('#pills [data-cat="windows"]');
  await expect(page.locator('#tool-grid .tool')).toHaveCount(win);
  await page.click('#pills [data-cat="web"]');
  await expect(page.locator('#tool-grid .tool')).toHaveCount(web);
  await page.click('#pills [data-cat="all"]');
  await expect(page.locator('#tool-grid .tool')).toHaveCount(tools.length);
});

test('首页：已上线工具都有可用按钮，下载按钮指向清单里的安装包', async ({ page }) => {
  await page.goto('/');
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
  await expect(page.locator('#tool-grid .tool')).toHaveCount(tools.length);
  await page.click('#tool-grid a[href="/sparkguard/"]');
  await expect(page).toHaveURL(/\/sparkguard\/$/);
  await expect(page.getByText('演示数据').first()).toBeVisible();
  // 离线时 api.js 会退回内置 mock，目标表格应渲染出示例对象
  await expect(page.locator('tbody tr').first()).toBeVisible({ timeout: 10000 });
  await expect(page.locator('tbody tr')).not.toHaveCount(0);
});

test('首页：视刷守护展示区块与 /shishua/ 下载校验信息一致', async ({ page }) => {
  const errors = collectErrors(page);
  await page.goto('/');
  await page.click('.hero-cta a[href="#featured-ss"]');
  await expect(page).toHaveURL(/#featured-ss$/);
  const section = page.locator('#featured-ss');
  await expect(section.locator('h2')).toHaveText('视刷守护');
  await expect(section.locator('.feat-points li')).toHaveCount(3);
  await expect(section.locator('a.btn-primary')).toHaveAttribute('href', '/download/shishua-1.0-win64.zip');
  await expect(section.locator('.pv-table.ss .pv-tr')).toHaveCount(4); // 表头 + 3 行示例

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
  for (const path of ['/', '/shishua/', '/banben/', '/kezi/', '/huohua/', '/download/']) {
    await page.goto(path);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow, `${path} 横向溢出 ${overflow}px`).toBeLessThanOrEqual(1);
  }
  await page.goto('/');
  const middleWidths = await page.locator('#featured-ss .pv-table.ss .pv-tr span:nth-child(2)').evaluateAll(
    (els) => els.map((el) => el.clientWidth),
  );
  expect(middleWidths.length).toBeGreaterThan(0);
  expect(Math.min(...middleWidths)).toBeGreaterThan(40);
  await ctx.close();
});
