# PyInstaller spec: one-dir build (faster startup, fewer AV false positives).
# Build:  pyinstaller packaging/talktype.spec
import os
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, copy_metadata

block_cipher = None
here = os.path.dirname(os.path.abspath(SPECPATH)) if 'SPECPATH' in dir() else os.getcwd()
src = os.path.join(SPECPATH, '..', 'src')

a = Analysis(
    [os.path.join(SPECPATH, '..', 'src', 'talktype', '__main__.py')],
    pathex=[src],
    binaries=collect_dynamic_libs('onnxruntime'),
    datas=[
        (os.path.join(src, 'talktype', 'resources'), 'talktype/resources'),
        (os.path.join(SPECPATH, '..', 'assets', 'icon.ico'), 'assets'),
        # These packages read their own version via importlib.metadata at runtime.
        *collect_data_files('onnx_asr'),
        *collect_data_files('faster_whisper'),  # bundles the Silero VAD model
        *copy_metadata('onnx-asr'),
        *copy_metadata('faster-whisper'),
        *copy_metadata('onnxruntime'),
    ],
    hiddenimports=[
        'pynput.keyboard._win32',
        'pynput.mouse._win32',
        'keyring.backends.Windows',
        # Media pause/resume (WinRT projection) and UIA (comtypes).
        'winrt.windows.media.control',
        'winrt.windows.foundation',
        'winrt.windows.foundation.collections',
        'comtypes',
        'comtypes.client',
        'comtypes.stream',
    ],
    excludes=[
        'tkinter', 'matplotlib', 'IPython', 'jedi',
        'PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets', 'PySide6.Qt3DCore',
        'PySide6.Qt3DRender', 'PySide6.QtCharts', 'PySide6.QtMultimedia',
        'PySide6.QtQml', 'PySide6.QtQuick', 'PySide6.QtQuick3D', 'PySide6.QtPdf',
        'PySide6.QtDataVisualization', 'PySide6.QtWebChannel', 'PySide6.QtWebSockets',
    ],
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='TalkType',
    debug=False,
    strip=False,
    upx=False,  # UPX increases AV false positives
    console=False,
    icon=os.path.join(SPECPATH, '..', 'assets', 'icon.ico'),
    version=os.path.join(SPECPATH, 'version_info.txt'),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    name='TalkType',
)
