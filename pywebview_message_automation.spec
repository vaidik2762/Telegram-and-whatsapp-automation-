# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['pywebview_message_automation.py'],
    pathex=[],
    binaries=[],
    datas=[('automessage.html', '.'), ('automessage.js', '.'), ('data.db', '.'),                      # template DB → root of bundle
        ('whatsapp_main_runner.exe', '.'),     # helper exe → root
        ('testing.vbs', '.'),     # helper exe → root
        ('telegram_main_runner.exe', '.')],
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
    name='AutoVaidik',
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
    icon='AutoVaidik.ico',
)
