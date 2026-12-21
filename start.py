import ctypes
import os
from pathlib import Path
import runpy
import sys
import traceback

def report(kind, error, tb):
    details = ''.join(traceback.format_exception(kind, error, tb))
    ctypes.windll.user32.MessageBoxW(None, details[-1800:], 'KotoLens', 16)

sys.excepthook = report
root = Path(__file__).resolve().parent
dlls = os.add_dll_directory(str(root / 'runtime/Lib/site-packages/PySide6'))
runpy.run_path(str(root / 'app.py'), run_name='__main__')
