import ctypes, ctypes.wintypes, time
user32 = ctypes.windll.user32
def find_windows(title_part):
    result = []
    t = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def cb(hwnd, lparam):
        n = user32.GetWindowTextLengthW(hwnd)
        if n:
            b = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, b, n + 1)
            if title_part in b.value and user32.IsWindowVisible(hwnd):
                result.append((hwnd, b.value))
        return True
    user32.EnumWindows(t(cb), 0)
    return result
for hwnd, title in find_windows('24 点'):
    print('关闭残留窗口', hwnd, title)
    user32.PostMessageW(ctypes.c_void_p(hwnd), 0x0010, 0, 0)
time.sleep(2)
print('剩余:', find_windows('24 点'))