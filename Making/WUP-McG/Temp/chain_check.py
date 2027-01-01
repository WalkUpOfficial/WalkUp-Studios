import ctypes
import ctypes.wintypes
import os
import subprocess
import time

project_directory = r'E:\WalkUp-Studios\Making\WUP-McG'
temp_directory = os.path.join(project_directory, 'Temp')
python_path = r'D:\ProgramData\Python 3.13.7\python.exe'
user32 = ctypes.windll.user32

def find_windows(title_part):
    found_windows = []
    enum_callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def on_window(hwnd, lparam):
        length = user32.GetWindowTextLengthW(hwnd)
        if length:
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            if title_part in buffer.value and user32.IsWindowVisible(hwnd):
                found_windows.append((hwnd, buffer.value))
        return True
    user32.EnumWindows(enum_callback_type(on_window), 0)
    return found_windows

def window_rect(hwnd):
    rect = ctypes.wintypes.RECT()
    user32.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(rect))
    return rect.left, rect.top, rect.right, rect.bottom

def wait_for_window(title_part, timeout):
    deadline = time.time() + timeout
    while time.time() < deadline:
        windows = find_windows(title_part)
        if windows:
            return windows[0]
        time.sleep(0.3)
    return None

def click_at(x, y):
    user32.SetCursorPos(int(x), int(y))
    time.sleep(0.08)
    user32.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(0.08)
    user32.mouse_event(0x0004, 0, 0, 0, 0)

def click_in_window(hwnd, logical_width, logical_x, logical_y):
    user32.SetForegroundWindow(ctypes.c_void_p(hwnd))
    time.sleep(0.2)
    left, top, right, bottom = window_rect(hwnd)
    scale = (right - left) / float(logical_width)
    click_at(left + logical_x * scale, top + logical_y * scale)

started_time = time.time()
process = subprocess.Popen([python_path, '-X', 'utf8', os.path.join(project_directory, 'Library', 'Kernel', 'boot.pyw')])

select_window_found = wait_for_window('选择模式', 25)
print('[链路/ED] 选择窗出现耗时 %.1f 秒:' % (time.time() - started_time), select_window_found)
if select_window_found is None:
    process.kill()
    raise SystemExit(1)

select_hwnd, select_title = select_window_found
print('[链路/ED] 选择窗矩形', window_rect(select_hwnd))

click_in_window(select_hwnd, 820, 410, 534)
print('[链路/ED] 已点击「开始生成」')

game_window_found = wait_for_window('24 点 - GW', 20)
print('[链路/ED] 关卡窗出现耗时 %.1f 秒:' % (time.time() - started_time), game_window_found)
if game_window_found is None:
    user32.PostMessageW(ctypes.c_void_p(select_hwnd), 0x0010, 0, 0)
    process.wait(timeout=40)
    raise SystemExit(2)

game_hwnd, game_title = game_window_found
print('[链路/ED] 关卡窗矩形', window_rect(game_hwnd))
click_in_window(game_hwnd, 900, 286, 267)
time.sleep(0.2)
click_in_window(game_hwnd, 900, 271, 486)
time.sleep(0.2)
click_in_window(game_hwnd, 900, 310, 267)
time.sleep(0.2)
click_in_window(game_hwnd, 900, 450, 557)
time.sleep(0.5)
print('[链路/ED] 已点两下数字、一个加号、提交')
ctypes.windll.user32.PostMessageW(ctypes.c_void_p(game_hwnd), 0x0010, 0, 0)

exit_code = process.wait(timeout=40)
print('[链路/ED] boot 退出码', exit_code)
time.sleep(1.0)
print('[链路/ED] Temp 里还剩:', sorted(os.listdir(temp_directory)))
