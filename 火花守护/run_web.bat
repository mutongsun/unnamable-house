@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 火花守护 · 本地网页接口（127.0.0.1:8787）
echo 注意：想用「立即续火花」需要以管理员身份运行本脚本
python -m app.webapi
if errorlevel 1 pause
