#!/usr/bin/env node
/**
 * 线上定时巡检：跑一遍 validateOnline，失败时通过 Webhook 告警。
 *
 * 用法：node ops/monitor.mjs [--base URL] [--deep] [--timeout MS]
 * 告警：设置环境变量 ALERT_WEBHOOK_URL（飞书 / 钉钉 / 企微机器人均可，发送 text 消息）
 * 退出码：0 正常；1 有失败项。
 */
import { appendFileSync, mkdirSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { DEFAULT_BASE, ROOT, Report, validateOnline } from './validate.mjs';

const args = process.argv.slice(2);
let base = DEFAULT_BASE;
let deep = false;
let timeout = 20000;
for (let i = 0; i < args.length; i += 1) {
  if (args[i] === '--base') base = args[++i];
  else if (args[i] === '--deep') deep = true;
  else if (args[i] === '--timeout') timeout = Number(args[++i]) || 20000;
}

async function sendWebhook(webhook, text) {
  if (!webhook) return false;
  try {
    const res = await fetch(webhook, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ msgtype: 'text', text: { content: text } }),
      signal: AbortSignal.timeout(12000),
    });
    if (!res.ok) console.error(`Webhook 返回 HTTP ${res.status}`);
    else console.log('已发送 Webhook 告警');
    return res.ok;
  } catch (err) {
    console.error('Webhook 发送失败：' + (err.message || err));
    return false;
  }
}

async function main() {
  const started = Date.now();
  const report = new Report();
  console.log(`巡检地址：${base}${deep ? '（深查安装包哈希）' : ''}`);
  try {
    await validateOnline({ base, siteDir: join(ROOT, '火花守护-官网'), deep, timeout, report });
  } catch (err) {
    report.fail('巡检执行', String(err.message || err));
  }
  const ok = report.print('线上巡检');
  const failed = report.failures();
  const seconds = ((Date.now() - started) / 1000).toFixed(1);

  const stamp = new Date().toISOString();
  const summary = {
    time: stamp,
    base,
    deep,
    ok,
    seconds: Number(seconds),
    total: report.items.length,
    failed: failed.map((f) => ({ name: f.name, detail: f.detail })),
  };

  // 本机留一份最近的巡检结果（ops/logs 已在 .gitignore 里）
  try {
    const logDir = join(ROOT, 'ops', 'logs');
    mkdirSync(logDir, { recursive: true });
    writeFileSync(join(logDir, 'latest.json'), JSON.stringify(summary, null, 2));
    appendFileSync(
      join(logDir, 'monitor.log'),
      `${stamp} ${ok ? 'OK' : 'FAIL'} ${seconds}s failed=${failed.length}\n`,
    );
  } catch {
    // 写本地日志失败不影响巡检结论
  }

  // GitHub Actions 的任务摘要
  if (process.env.GITHUB_STEP_SUMMARY) {
    const lines = [
      `## 线上巡检 · ${ok ? '通过' : '失败'}`,
      '',
      `- 地址：${base}`,
      `- 时间：${stamp}（${seconds}s）`,
      `- 结果：共 ${report.items.length} 项，失败 ${failed.length} 项`,
      '',
    ];
    if (failed.length) {
      lines.push('| 失败项 | 说明 |', '|---|---|');
      for (const f of failed) lines.push(`| ${f.name} | ${String(f.detail).replace(/\|/g, '\\|')} |`);
      lines.push('');
    }
    try {
      appendFileSync(process.env.GITHUB_STEP_SUMMARY, lines.join('\n'));
    } catch {
      // 忽略写入摘要失败
    }
  }

  if (!ok) {
    const webhook = process.env.ALERT_WEBHOOK_URL || process.env.WEBHOOK_URL || '';
    if (webhook) {
      const lines = failed.slice(0, 8).map((f) => `· ${f.name}：${f.detail}`).join('\n');
      await sendWebhook(
        webhook,
        `【不可名状之屋】官网巡检失败（${stamp}）\n${lines}\n详情：${base}`,
      );
    } else {
      console.log('未设置 ALERT_WEBHOOK_URL，跳过 Webhook 告警（失败项见上方清单）');
    }
    process.exitCode = 1;
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  main().catch((err) => {
    console.error('巡检脚本异常：', err);
    process.exitCode = 1;
  });
}
