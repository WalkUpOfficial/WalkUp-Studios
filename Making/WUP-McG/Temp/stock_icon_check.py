import ctypes
import os
from ctypes import wintypes

from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import QApplication, QStyle


class SHSTOCKICONINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hIcon", wintypes.HICON),
        ("iSysImageIndex", ctypes.c_int),
        ("iIcon", ctypes.c_int),
        ("szPath", ctypes.c_wchar * 260),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class ICONINFO(ctypes.Structure):
    _fields_ = [
        ("fIcon", wintypes.BOOL),
        ("xHotspot", wintypes.DWORD),
        ("yHotspot", wintypes.DWORD),
        ("hbmMask", wintypes.HBITMAP),
        ("hbmColor", wintypes.HBITMAP),
    ]


class BITMAP(ctypes.Structure):
    _fields_ = [
        ("bmType", wintypes.LONG),
        ("bmWidth", wintypes.LONG),
        ("bmHeight", wintypes.LONG),
        ("bmWidthBytes", wintypes.LONG),
        ("bmPlanes", wintypes.WORD),
        ("bmBitsPixel", wintypes.WORD),
        ("bmBits", ctypes.c_void_p),
    ]


user32 = ctypes.WinDLL("user32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

user32.DestroyIcon.argtypes = [wintypes.HICON]
user32.DestroyIcon.restype = wintypes.BOOL
user32.GetIconInfo.argtypes = [wintypes.HICON, ctypes.POINTER(ICONINFO)]
user32.GetIconInfo.restype = wintypes.BOOL
user32.DrawIconEx.argtypes = [
    wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.HICON,
    ctypes.c_int, ctypes.c_int, wintypes.UINT, wintypes.HBRUSH, wintypes.UINT,
]
user32.DrawIconEx.restype = wintypes.BOOL

shell32.SHGetStockIconInfo.argtypes = [ctypes.c_int, wintypes.UINT, ctypes.POINTER(SHSTOCKICONINFO)]
shell32.SHGetStockIconInfo.restype = ctypes.c_long

gdi32.GetObjectW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p]
gdi32.GetObjectW.restype = ctypes.c_int
gdi32.CreateDIBSection.argtypes = [
    wintypes.HDC, ctypes.POINTER(BITMAPINFOHEADER), wintypes.UINT,
    ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD,
]
gdi32.CreateDIBSection.restype = wintypes.HBITMAP
gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HANDLE]
gdi32.SelectObject.restype = wintypes.HANDLE
gdi32.DeleteObject.argtypes = [wintypes.HANDLE]
gdi32.DeleteObject.restype = wintypes.BOOL
gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.DeleteDC.restype = wintypes.BOOL

SHGSI_ICON = 0x00000100
SHGSI_LARGEICON = 0x00000000
SHGSI_SMALLICON = 0x00000001
SHGSI_SHELLICONSIZE = 0x00000004

SIID_INFO = 78
SIID_WARNING = 77
SIID_ERROR = 79

DI_NORMAL = 0x0003


def get_stock_icon_image(siid, size_flag=SHGSI_LARGEICON):
    info = SHSTOCKICONINFO()
    info.cbSize = ctypes.sizeof(SHSTOCKICONINFO)
    result = shell32.SHGetStockIconInfo(siid, SHGSI_ICON | size_flag, ctypes.byref(info))
    if result != 0:
        raise OSError(result, "SHGetStockIconInfo 失败")
    hicon = info.hIcon
    icon_info = ICONINFO()
    if not user32.GetIconInfo(hicon, ctypes.byref(icon_info)):
        raise OSError(ctypes.get_last_error(), "GetIconInfo 失败")
    bitmap = BITMAP()
    gdi32.GetObjectW(icon_info.hbmColor, ctypes.sizeof(BITMAP), ctypes.byref(bitmap))
    width = bitmap.bmWidth
    height = abs(bitmap.bmHeight)

    header = BITMAPINFOHEADER()
    header.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    header.biWidth = width
    header.biHeight = -height
    header.biPlanes = 1
    header.biBitCount = 32
    header.biCompression = 0
    bits = ctypes.c_void_p()
    dib = gdi32.CreateDIBSection(None, ctypes.byref(header), 0, ctypes.byref(bits), None, 0)
    memory_dc = gdi32.CreateCompatibleDC(None)
    old_object = gdi32.SelectObject(memory_dc, dib)
    user32.DrawIconEx(memory_dc, 0, 0, hicon, width, height, 0, None, DI_NORMAL)
    image = QImage(bits.value, width, height, width * 4, QImage.Format.Format_ARGB32_Premultiplied).copy()
    gdi32.SelectObject(memory_dc, old_object)
    gdi32.DeleteObject(dib)
    gdi32.DeleteDC(memory_dc)
    gdi32.DeleteObject(icon_info.hbmColor)
    gdi32.DeleteObject(icon_info.hbmMask)
    user32.DestroyIcon(hicon)
    return image


app = QApplication([])
output_directory = os.path.dirname(os.path.abspath(__file__))   # 一律按脚本所在目录落盘，避免跟着工作目录跑到别处
for siid, name in ((SIID_INFO, "info"), (SIID_WARNING, "warning"), (SIID_ERROR, "error")):
    large = get_stock_icon_image(siid, SHGSI_LARGEICON)
    small = get_stock_icon_image(siid, SHGSI_SMALLICON)
    print(f"[校验/ING] {name}: large={large.width()}x{large.height()} small={small.width()}x{small.height()}")
    large.save(os.path.join(output_directory, f"stock_icon_{name}.png"))

standard = app.style().standardIcon(QStyle.StandardPixmap.SP_MessageBoxInformation)
standard_pixmap = QPixmap(standard.pixmap(64, 64))
print(f"[校验/ED] Qt 标准图标 SP_MessageBoxInformation = {standard_pixmap.width()}x{standard_pixmap.height()}")
standard_pixmap.save(os.path.join(output_directory, "qt_standard_info.png"))
