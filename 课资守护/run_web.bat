@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在启动课资守护（面板会打开在内嵌窗口里）...
python main.py
if errorlevel 1 (
  echo.
  echo 启动失败。可以试着直接用浏览器打开面板：
  echo   python -m app.webapi
  pause
)
