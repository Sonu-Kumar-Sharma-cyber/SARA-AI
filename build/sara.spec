# -*- mode: python ; coding: utf-8 -*-
# PyInstaller specification for SARA Python Autonomous Agent (Windows 64-bit)
# SECURITY: Never bundle .env or user API keys into the executable.

block_cipher = None

a = Analysis(
    ['../main.py'],
    pathex=['..'],
    binaries=[],
    datas=[
        ('../assets/icon.ico', 'assets'),
        ('../assets/icon.png', 'assets'),
        ('../.env.example', '.'),
    ],
    hiddenimports=[
        'config', 'brain', 'brain.providers', 'executor', 'vision',
        'voice', 'media', 'automation', 'integrations',
        'integrations.application_profiles', 'ui', 'system',
    ],
    hookspath=[],
    runtime_hooks=[],
    excludes=['pytest', 'unittest'],
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='SARA-Agent',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon='../assets/icon.ico',
)
