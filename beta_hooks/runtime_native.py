"""Load Torch's base DLL before PyInstaller's Qt runtime hook imports QtCore."""
import os
import sys

if sys.platform == 'win32':
    import ctypes
    _torch_lib = os.path.join(sys._MEIPASS, 'torch', 'lib')
    _torch_dll_directory = os.add_dll_directory(_torch_lib)
    _torch_c10 = ctypes.CDLL(os.path.join(_torch_lib, 'c10.dll'))
