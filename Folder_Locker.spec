# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec file for Folder Locker v9.0.0
One-folder distribution configuration
"""

import sys
import os

block_cipher = None

# Base directory of the project
base_dir = os.path.dirname(os.path.abspath(SPEC))

a = Analysis(
    ['folder_locker_webview.py'],
    pathex=[base_dir],
    binaries=[],
    datas=[
        # Include the entire ui directory (HTML, CSS, JS)
        (os.path.join(base_dir, 'ui'), 'ui'),
        # Include the Assets directory (icon)
        (os.path.join(base_dir, 'Assets'), 'Assets'),
    ],
    hiddenimports=[
        # PyWebView and Windows-specific platform backends
        'webview',
        'webview.platforms',
        'webview.platforms.edgechromium',
        'webview.platforms.winforms',
        # Cryptography and its submodules
        'cryptography',
        'cryptography.fernet',
        'cryptography.hazmat',
        'cryptography.hazmat.primitives',
        'cryptography.hazmat.primitives.hashes',
        'cryptography.hazmat.primitives.kdf',
        'cryptography.hazmat.primitives.kdf.pbkdf2',
        'cryptography.hazmat.backends',
        # Standard library modules that may need explicit inclusion
        'sqlite3',
        'hmac',
        'hashlib',
        'secrets',
        'ctypes',
        'ctypes.wintypes',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Exclude development/testing modules
        'pytest',
        'unittest',
        'test',
        'tests',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Folder Locker',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # Disabled for initial build; enable after UPX is confirmed installed
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,  # No console window for GUI application
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=os.path.join(base_dir, 'Assets', 'Folder Locker - icon.ico'),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,  # Disabled for initial build; enable after UPX is confirmed installed
    upx_exclude=[],
    name='Folder Locker',
)
