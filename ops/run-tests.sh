#!/usr/bin/env bash
# 本地一键跑完整测试：官网校验 + 校验脚本自测 + 5 个守护的 pytest + Playwright 冒烟。
# 用法：bash ops/run-tests.sh          # 全跑
#       SKIP_E2E=1 bash ops/run-tests.sh  # 跳过浏览器冒烟
set -uo pipefail
cd "$(dirname "$0")/.."

fail=0
step() {
  echo
  echo "▶ $*"
  "$@" || { fail=1; echo "✗ 失败：$*"; }
}

step node ops/validate.mjs
step node --test ops/tests/validate.test.mjs ops/tests/repo-checks.test.mjs ops/tests/ideas-tool.test.mjs
step bash -c 'cd 火花守护 && python -m pytest tests -q'
step bash -c 'cd 课资守护 && python -m pytest tests -q'
step bash -c 'cd 版本守护 && python -m pytest tests -q'
step bash -c 'cd 视刷守护 && python -m pytest tests -q'
step bash -c 'cd 整理守护 && python -m pytest tests -q'
if [ "${SKIP_E2E:-0}" != "1" ]; then
  step npx playwright test
fi

echo
if [ "$fail" = "0" ]; then
  echo "✔ 全部测试通过"
else
  echo "✘ 有测试失败，见上方输出"
fi
exit "$fail"
