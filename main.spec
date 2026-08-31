# -*- mode: python ; coding: utf-8 -*-

block_cipher = None

a = Analysis(
    ['src/main.py'],
    pathex=['.'], # The root of the project
    binaries=[],
    datas=[],
    hiddenimports=[
        'pynput.keyboard._win32', 
        'pynput.mouse._win32', 
        'keyboard',
        'cv2',
        'mss',
        'pyautogui',
        'pydirectinput',
        'PIL',
        'PIL.ImageTk',
        'src.GUI',
        'src.MouseMacro',
        'src.KeyboardMacro',
        'src.PositionMacro',
        'src.MatchController',
        'src.Matcher',
        'src.ScreenCapturer',
        'src.RegionPicker',
        'src.ConfigManager'
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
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
    name='GameHack',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False, # Set to False for GUI
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)
