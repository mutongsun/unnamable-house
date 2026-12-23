# -*- mode: python ; coding: utf-8 -*-
import os

# 网页版前端必须随包打进去（目标路径 web），否则启动后找不到 WEB_DIR 会退回旧桌面界面
WEB_SRC = os.path.normpath(os.path.join(SPECPATH, '..', '火花守护-web'))

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[('assets', 'assets'), (WEB_SRC, 'web')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['rapidocr_onnxruntime', 'onnxruntime', 'pytest', 'matplotlib', 'pandas', 'scipy', 'uiautomation'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='火花守护',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='火花守护',
)
