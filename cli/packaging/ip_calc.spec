# -*- mode: python ; coding: utf-8 -*-
# 单文件控制台 EXE；从 cli/ 运行 uv run pyinstaller packaging/ip_calc.spec。
# 入口使用包的 __main__ 模块，源码与图标路径均由 spec 位置推导，可从任意工作目录重复打包。

from pathlib import Path

project_dir = Path(SPECPATH).parent
entry = project_dir / 'src' / 'ip_calc' / '__main__.py'
icon = project_dir.parent / 'assets' / 'ip_calc.ico'

a = Analysis(
    [str(entry)],
    pathex=[str(project_dir / 'src')],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='ip-calc',
    icon=str(icon),
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
