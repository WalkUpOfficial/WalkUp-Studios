import os
import sys
import ctypes
import shutil
import subprocess
import importlib.util
import WalkUpTools

# ========== Qt 运行库 : 内核已经把完整组件库解压了, 这里直接用 ==========
project_directory = os.path.dirname(os.path.abspath(sys.argv[0]))
temp_directory = os.path.join(project_directory, 'Temp')
temp_package_path = os.path.join(temp_directory, 'PyQt6')
kernel_package_path = os.path.join(temp_directory, 'Kernel')
package_directory = temp_package_path if os.path.isdir(temp_package_path) else kernel_package_path

def use_qt_package():
    package_spec = importlib.util.spec_from_file_location('PyQt6', os.path.join(package_directory, '__init__.py'), submodule_search_locations=[package_directory])
    package_module = importlib.util.module_from_spec(package_spec)
    sys.modules['PyQt6'] = package_module
    package_spec.loader.exec_module(package_module)

# 组件库是否真的解压出来了：没有就说明没走正常的 boot → 内核 流程，弹窗说清楚再退
startup_notice_path = os.path.join(project_directory, 'Library', 'Kernel', 'startup_notice.py')

def qt_package_is_ready():
    return os.path.isfile(os.path.join(package_directory, '__init__.py'))

def load_startup_notice():
    # 提示文案跟 boot 共用 Library\Kernel\startup_notice.py 里那一份，避免两边说法不一样
    if not os.path.isfile(startup_notice_path):
        return None
    notice_spec = importlib.util.spec_from_file_location('startup_notice', startup_notice_path)
    notice_module = importlib.util.module_from_spec(notice_spec)
    notice_spec.loader.exec_module(notice_module)
    return notice_module

def show_boot_required_dialog():
    notice_module = load_startup_notice()
    if notice_module is not None:
        notice_module.show_error_dialog('启动失败：缺少 Qt 组件库', notice_module.broken_start_message)
        return
    ctypes.windll.user32.MessageBoxW(
        0,
        'Qt 组件库没有解压出来，程序无法启动。\n\n请从 Library\\Kernel\\boot.pyw 启动。',
        '启动失败：缺少 Qt 组件库',
        0x00000010 | 0x00040000,
    )

if not qt_package_is_ready():
    show_boot_required_dialog()
    sys.exit(5)

def remove_temp_packages():
    for directory in (temp_package_path, kernel_package_path):
        if not os.path.isdir(directory): continue
        try:
            shutil.rmtree(directory)
            print('[Temp/CLEAN|ED] 已删除', directory)
            continue
        except OSError: pass
        clean_code = (
            'import shutil, time\n'
            'while True:\n'
            '    try:\n'
            '        shutil.rmtree(r"' + directory + '")\n'
            '        break\n'
            '    except OSError:\n'
            '        time.sleep(0.5)\n'
        )
        subprocess.Popen([sys.executable, '-c', clean_code], creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP, close_fds=True)
        print('[Temp/CLEAN|ED] dll 正被占用，已交给后台进程删除', directory)

use_qt_package()

from PyQt6.QtWidgets import *
from PyQt6.QtCore import *
from PyQt6.QtGui import *

app = QApplication(sys.argv)

# 基础资源开放 API
class assets:
    def get_icon(name):
        return WalkUpTools.file.Self_dir()+f'\\assets\\24-point\\{name}'
    def get_system_icon(name):
        return WalkUpTools.file.Self_dir()+f'\\assets\\SystemIcon\\{name}'

window_config = {
    "title":"24 点 - GW",  # GW 是 Game Window 的缩写
    "icon":{
        "title":assets.get_icon('title_icon.png'), 
        "info icon":assets.get_system_icon('info_icon.png')
    }, 
}

# ========== 主窗口 : 先进液态玻璃选择窗，选完难度和运算再进关卡 ==========
import select_window
import game_window

icon_paths = {
    'title': window_config['icon']['title'],
    'info': window_config['icon']['info icon'],
}
opened_windows = []

def show_level(level):
    level_view = game_window.game_window(level, icon_paths)
    opened_windows.append(level_view)
    level_view.show()

select_view = select_window.mode_select_window(icon_paths, show_level)
opened_windows.append(select_view)
select_view.show()

exit_code = app.exec()
remove_temp_packages()
sys.exit(exit_code)