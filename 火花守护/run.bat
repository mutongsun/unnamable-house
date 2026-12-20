@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 火花守护 v1.2.1 —— 需要管理员权限
python main.py
if errorlevel 1 pause
