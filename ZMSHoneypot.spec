# -*- mode: python ; coding: utf-8 -*-
# 資料助秘蜜罐觀測打包設定
#   ZMSHoneypot.exe — 視窗程式（釋放空間、移除程式、掃毒、常駐偵測、蜜罐實驗室、攻擊地圖）
# 建置：python tools\build_windows.py（會先準備 build/site、build/version.txt）
import os
import sys
MAC = sys.platform == 'darwin'
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

datas = [('build/site', 'site')]
binaries = []
hiddenimports = ['pymysql', 'certifi', 'psutil'] + collect_submodules('PIL') + collect_submodules('paramiko')
for pkg in (('webview',) if MAC else ('webview', 'clr_loader', 'pythonnet')) + ('kicomav', 'paramiko', 'cryptography'):
    d, b, h = collect_all(pkg)
    datas += d; binaries += b; hiddenimports += h
datas += collect_data_files('certifi')
EXCL = ['tkinter', 'test', 'matplotlib', 'IPython', 'numpy']
WINOPT = dict(icon=['build-mac/icon.icns']) if MAC else dict(version='build/version.txt', icon=['packaging/icon.ico'])

a = Analysis(['main.py'], pathex=[], binaries=binaries, datas=datas, hiddenimports=hiddenimports,
             hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=EXCL, noarchive=False, optimize=0)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='ZMSHoneypot', debug=False, bootloader_ignore_signals=False,
          strip=False, upx=False, console=False, disable_windowed_traceback=False, argv_emulation=False, target_arch=None,
          codesign_identity=None, entitlements_file=None, **WINOPT)

coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, upx_exclude=[], name='ZMSHoneypot')

if MAC:   # macOS：包成 .app
    app = BUNDLE(coll, name='ZMSHoneypot.app', icon='build-mac/icon.icns', bundle_identifier='com.achir.zmshoneypot',
                 info_plist={'NSHighResolutionCapable': True, 'LSMinimumSystemVersion': '12.0'})
