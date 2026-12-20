import { test, expect } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { SITE_DIR } from '../validate.mjs';

const tools = JSON.parse(readFileSync(join(SITE_DIR, 'tools.json'), 'utf8'));
const smallTools = tools.filter((t) => t.category === 'web-tool');

test('首页：在线小工具分类胶囊筛出 12 个工具，不挤掉守护系列', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('#tool-grid .tool')).toHaveCount(Math.min(6, tools.length));
  await expect(page.locator('#tool-grid .tool.btn.is-disabled')).toHaveCount(0);
  expect(smallTools.length).toBe(12);
  await page.click('#pills [data-cat="web-tool"]');
  await expect(page.locator('#tool-grid .tool')).toHaveCount(6); // 默认只展示前 6 个
  await page.click('#tools-toggle');
  await expect(page.locator('#tool-grid .tool')).toHaveCount(smallTools.length);
  for (const t of smallTools) {
    const card = page.locator('#tool-grid .tool').filter({ has: page.locator('h3', { hasText: t.name }) }).first();
    await expect(card).toBeVisible();
    await expect(card.locator('a.btn-primary')).toHaveAttribute('href', `/tools/${t.id}/`);
  }
  // 守护系列仍排在最前（featured）
  await page.click('#pills [data-cat="windows"]');
  const winCount = tools.filter((t) => t.category === 'windows').length;
  await expect(page.locator('#tool-grid .tool')).toHaveCount(winCount);
});

test('12 个在线小工具页面都能直接打开，无控制台报错', async ({ page }) => {
  const errors = [];
  page.on('pageerror', (err) => errors.push(`pageerror: ${err.message}`));
  page.on('console', (msg) => {
    if (msg.type() === 'error') errors.push(`console: ${msg.text()}`);
  });
  for (const t of smallTools) {
    await page.goto(`/tools/${t.id}/`);
    await expect(page.locator('h1'), t.id).toHaveText(t.name);
    await expect(page.locator('.privacy')).toContainText('本地处理');
    // 顶部返回链接能回首页工具箱
    await expect(page.locator('a.back')).toHaveAttribute('href', '../../#tools');
  }
  expect(errors).toEqual([]);
});

test('移动端 375px：12 个工具页都不横向溢出', async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 375, height: 800 } });
  const page = await ctx.newPage();
  for (const t of smallTools) {
    await page.goto(`/tools/${t.id}/`);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow, `${t.id} 横向溢出 ${overflow}px`).toBeLessThanOrEqual(1);
  }
  await ctx.close();
});

test('JSON 整理器：格式化、压缩、报错定位到行', async ({ page }) => {
  await page.goto('/tools/json-format/');
  await page.fill('#input', '{"name":"不可名状之屋","tools":[1,2,3]}');
  await page.click('#fmt');
  expect(await page.inputValue('#output')).toContain('\n  "name": "不可名状之屋"');
  await page.click('#min');
  await page.click('#swap');
  expect(await page.inputValue('#input')).toBe('{"name":"不可名状之屋","tools":[1,2,3]}');

  await page.fill('#input', '{\n  "a": 1,\n  "b": 2,\n}');
  await page.click('#fmt');
  await expect(page.locator('#err')).toBeVisible();
  await expect(page.locator('#err')).toContainText('第 4 行');
  await expect(page.locator('#err pre')).toBeVisible();
});

test('Base64 / URL / 时间戳：编解码往返正确', async ({ page }) => {
  await page.goto('/tools/base64-codec/');
  await page.fill('#plain', '不可名状之屋 hello');
  await page.click('#enc');
  const b64 = await page.inputValue('#b64');
  expect(b64).toBe(Buffer.from('不可名状之屋 hello', 'utf8').toString('base64'));
  await page.fill('#b64', '');
  await page.click('#swap');
  await page.fill('#b64', b64);
  await page.click('#dec');
  expect(await page.inputValue('#plain')).toBe('不可名状之屋 hello');

  await page.goto('/tools/url-codec/');
  await page.fill('#input', 'a b&c=中文');
  await page.click('#enc');
  expect(await page.inputValue('#output')).toBe('a%20b%26c%3D%E4%B8%AD%E6%96%87');
  await page.fill('#input', 'a%20b%26c%3D%E4%B8%AD%E6%96%87');
  await page.click('#dec');
  expect(await page.inputValue('#output')).toBe('a b&c=中文');
  await page.fill('#input', 'https://example.com/s?q=%E4%B8%8D%E5%8F%AF%E5%90%8D%E7%8A%B6%E4%B9%8B%E5%B1%8B&page=2');
  await page.click('#split');
  await expect(page.locator('.qtable tbody tr')).toHaveCount(2);
  await expect(page.locator('.qtable')).toContainText('不可名状之屋');
  await expect(page.locator('#output')).toHaveValue(/page = 2/);

  await page.goto('/tools/time-convert/');
  await page.fill('#tsIn', '1700000000');
  await page.click('#toDate');
  await expect(page.locator('#dateOut')).toContainText('2023-11-14T22:13:20.000Z');
  await page.fill('#dtIn', '2026-12-20T12:00:00');
  await page.click('#toTs');
  await expect(page.locator('#tsOut')).toContainText('2026-12-20 12:00:00');
});

test('UUID / 密码机 / 字数统计：规则正确', async ({ page }) => {
  await page.goto('/tools/uuid-gen/');
  const uuidRe = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
  let lines = (await page.inputValue('#output')).split('\n');
  expect(lines).toHaveLength(5);
  lines.forEach((l) => expect(l).toMatch(uuidRe));
  await page.fill('#count', '3');
  await page.click('#gen');
  expect((await page.inputValue('#output')).split('\n')).toHaveLength(3);

  await page.goto('/tools/password-gen/');
  const pwd1 = await page.textContent('#pwd');
  expect(pwd1).toHaveLength(16);
  await expect(page.locator('#strength')).toContainText('bit');
  for (const sel of ['#cUpper', '#cLower', '#cDigit']) await page.uncheck(sel);
  await expect(page.locator('#err')).toContainText('至少勾选一种字符类型');
  await page.check('#cLower');
  await page.fill('#len', '12');
  await page.locator('#len').dispatchEvent('change');
  const pwd2 = await page.textContent('#pwd');
  expect(pwd2).toHaveLength(12);
  expect(pwd2).toMatch(/^[a-z]+$/);

  await page.goto('/tools/text-count/');
  await page.fill('#txt', '你好 world\n\n第二段 test');
  await expect(page.locator('#sChars')).toHaveText('18');
  await expect(page.locator('#sNoSpace')).toHaveText('14');
  await expect(page.locator('#sCjk')).toHaveText('5');
  await expect(page.locator('#sWords')).toHaveText('2');
  await expect(page.locator('#sLines')).toHaveText('3');
  await expect(page.locator('#sParas')).toHaveText('2');
  await expect(page.locator('#sRead')).toHaveText('1');
});

test('文本对比与二维码生成：结果正确且可下载 PNG', async ({ page }) => {
  await page.goto('/tools/diff-lite/');
  await page.fill('#oldText', 'a\nb\nc');
  await page.fill('#newText', 'a\nB\nc\nd');
  await page.click('#run');
  await expect(page.locator('#stats')).toHaveText('新增 2 行 · 删除 1 行 · 相同 2 行');
  await expect(page.locator('.drow.add')).toHaveCount(2);
  await expect(page.locator('.drow.del')).toHaveCount(1);
  await expect(page.locator('.drow.eq')).toHaveCount(2);

  await page.goto('/tools/qrcode-gen/');
  await page.fill('#qrText', 'https://example.com');
  await page.click('#gen');
  await expect(page.locator('#genState')).toContainText('已生成');
  await expect(page.locator('#err')).not.toHaveClass(/on/);
  const canvasOk = await page.evaluate(() => {
    const c = document.getElementById('qr');
    const ctx = c.getContext('2d');
    const data = ctx.getImageData(0, 0, c.width, c.height).data;
    let dark = 0;
    for (let i = 0; i < data.length; i += 4) if (data[i] < 80) dark++;
    return { w: c.width, h: c.height, dark };
  });
  expect(canvasOk.w).toBeGreaterThan(100);
  expect(canvasOk.dark).toBeGreaterThan(500);
  const [download] = await Promise.all([page.waitForEvent('download'), page.click('#download')]);
  expect(download.suggestedFilename()).toBe('qrcode.png');
  await page.fill('#qrText', 'x'.repeat(400));
  await page.click('#gen');
  await expect(page.locator('#err')).toContainText('内容太长了');
});

test('番茄钟 / 随机抽签 / 键盘屏幕检测：交互正常', async ({ page }) => {
  await page.goto('/tools/pomodoro/');
  await expect(page.locator('#time')).toHaveText('25:00');
  await page.click('#toggle');
  await expect(page.locator('#toggle')).toHaveText('暂停');
  await expect(page.locator('#state')).toContainText('专注中');
  await page.click('#toggle');
  await expect(page.locator('#toggle')).toHaveText('开始');
  await page.click('#modeBreak');
  await expect(page.locator('#time')).toHaveText('05:00');
  await page.click('#reset');
  await expect(page.locator('#time')).toHaveText('05:00');

  await page.goto('/tools/random-picker/');
  await page.fill('#names', '张三\n李四\n王五');
  for (let i = 0; i < 3; i += 1) await page.click('#pick');
  await expect(page.locator('#history span')).toHaveCount(3);
  const picked = await page.locator('#history span').allTextContents();
  const uniq = new Set(picked.map((s) => s.replace(/^\d+\.\s*/, '')));
  expect(uniq.size).toBe(3);
  await page.click('#reset');
  await expect(page.locator('#result')).toHaveText('—');

  await page.goto('/tools/key-tester/');
  await page.keyboard.press('a');
  await expect(page.locator('#keyName')).toContainText('KeyA');
  await expect(page.locator('#keyMeta')).toContainText('keyCode');
  await page.click('#openOverlay');
  await expect(page.locator('#overlay')).toHaveClass(/on/);
  const firstColor = await page.getAttribute('#overlay', 'data-color');
  await page.click('#overlay');
  const secondColor = await page.getAttribute('#overlay', 'data-color');
  expect(secondColor).not.toBe(firstColor);
  await page.keyboard.press('Escape');
  await expect(page.locator('#overlay')).not.toHaveClass(/on/);
});
