import os
import sys

# 不许在项目里落 __pycache__：后面 import 的模块都不写 .pyc
sys.dont_write_bytecode = True

import ctypes
import shutil
import subprocess

# 启动失败的提示文案和消息框都放在 startup_notice.py 里，主程序也用同一份
sys.path.insert(0, os.path.dirname(os.path.abspath(sys.argv[0])))
import startup_notice

# ========== 引导（boot）：解压内核 → 拉起内核加载窗 → 全程盯着进程，谁崩了就接住 ==========
# boot 自己住在 Library\Kernel 下面，所以路径都从自己身上往上推
boot_directory = os.path.dirname(os.path.abspath(sys.argv[0]))
library_directory = os.path.dirname(boot_directory)
project_directory = os.path.dirname(library_directory)
kernel_archive_path = os.path.join(library_directory, 'Kernel.7z')
temp_directory = os.path.join(project_directory, 'Temp')
kernel_directory = os.path.join(temp_directory, 'Kernel')
loading_window_path = os.path.join(kernel_directory, 'loading_window.pyw')
boot_log_path = os.path.join(temp_directory, 'boot.log')
main_pid_path = os.path.join(temp_directory, 'main_program.pid')
main_log_path = os.path.join(temp_directory, 'main_program.log')

# 内核里必须有的最小组件库，缺一个就算没解压完整
kernel_essential_files = (
    '__init__.py',
    'py.typed',
    'QtCore.pyd',
    'QtGui.pyd',
    'QtWidgets.pyd',
    'sip.cp313-win_amd64.pyd',
    os.path.join('Qt6', 'bin', 'Qt6Core.dll'),
    os.path.join('Qt6', 'bin', 'Qt6Gui.dll'),
    os.path.join('Qt6', 'bin', 'Qt6Widgets.dll'),
    os.path.join('Qt6', 'bin', 'd3dcompiler_47.dll'),
    os.path.join('Qt6', 'bin', 'vcruntime140.dll'),
    os.path.join('Qt6', 'bin', 'vcruntime140_1.dll'),
    os.path.join('Qt6', 'bin', 'vcruntime140_threads.dll'),
    os.path.join('Qt6', 'bin', 'msvcp140.dll'),
    os.path.join('Qt6', 'bin', 'msvcp140_1.dll'),
    os.path.join('Qt6', 'bin', 'msvcp140_2.dll'),
    os.path.join('Qt6', 'bin', 'msvcp140_atomic_wait.dll'),
    os.path.join('Qt6', 'bin', 'msvcp140_codecvt_ids.dll'),
    os.path.join('Qt6', 'plugins', 'platforms', 'qwindows.dll'),
    os.path.join('Qt6', 'plugins', 'styles', 'qmodernwindowsstyle.dll'),
)

broken_start_message = startup_notice.broken_start_message

class functions:
    def show_error_dialog(title, message):
        # boot 是纯标准库，不能依赖 Qt，所以借用系统的消息框
        startup_notice.show_error_dialog(title, message)

    def read_log_tail(log_path, line_count=12):
        if not os.path.isfile(log_path):
            return '（没有日志文件）'
        try:
            with open(log_path, 'r', encoding='utf-8', errors='replace') as log_file:
                all_lines = [line.rstrip() for line in log_file if line.strip()]
        except OSError:
            return '（日志读不出来）'
        return '\n'.join(all_lines[-line_count:])

    def kernel_is_complete():
        for relative_path in kernel_essential_files:
            if not os.path.isfile(os.path.join(kernel_directory, relative_path)):
                return False
        return True

    def unpack_kernel():
        # 已经解压完整就不要再动；半截的（上次崩在半路）要清掉重解
        if functions.kernel_is_complete():
            print('[Boot/KERNEL|ED] 内核已在 Temp\\Kernel，跳过解压')
            return True
        if os.path.isdir(kernel_directory):
            shutil.rmtree(kernel_directory, ignore_errors=True)
        os.makedirs(kernel_directory, exist_ok=True)
        archive_tool = shutil.which('tar') or os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32', 'tar.exe')
        unpack_result = subprocess.run(
            [archive_tool, '-xf', kernel_archive_path, '-C', kernel_directory],
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        print('[Boot/KERNEL|ED] 解压返回码', unpack_result.returncode)
        return functions.kernel_is_complete()

    def start_loading_window():
        # 加载窗的输出全部落到 Temp\boot.log，崩了就从这份日志里读原因
        boot_log_file = open(boot_log_path, 'w', encoding='utf-8', errors='replace')
        loading_process = subprocess.Popen(
            [sys.executable, '-X', 'utf8', loading_window_path],
            cwd=project_directory,
            stdout=boot_log_file,
            stderr=subprocess.STDOUT,
        )
        print('[Boot/BOOT|ED] 已拉起内核加载窗，进程号', loading_process.pid)
        loading_exit_code = loading_process.wait()
        boot_log_file.close()
        print('[Boot/BOOT|ED] 加载窗退出码', loading_exit_code)
        return loading_exit_code

    def wait_main_program():
        # 加载窗会把主程序进程号写进 Temp\main_program.pid，这里等它退出
        if not os.path.isfile(main_pid_path):
            return None
        try:
            with open(main_pid_path, 'r', encoding='utf-8') as pid_file:
                main_pid = int(pid_file.read().strip())
        except (OSError, ValueError):
            return None
        kernel32 = ctypes.windll.kernel32
        process_handle = kernel32.OpenProcess(0x00100000, False, main_pid)
        if not process_handle:
            return None
        kernel32.WaitForSingleObject(process_handle, 0xFFFFFFFF)
        exit_code = ctypes.c_ulong()
        kernel32.GetExitCodeProcess(process_handle, ctypes.byref(exit_code))
        kernel32.CloseHandle(process_handle)
        print('[Boot/MONITOR|ED] 主程序退出码', exit_code.value)
        return exit_code.value

    def clean_temp_packages():
        for directory in (os.path.join(temp_directory, 'PyQt6'), kernel_directory):
            if os.path.isdir(directory):
                shutil.rmtree(directory, ignore_errors=True)

if not functions.unpack_kernel():
    functions.clean_temp_packages()
    functions.show_error_dialog(
        '启动失败：内核不完整',
        '内核组件库没能从 Library\\Kernel.7z 解压出来，程序无法启动。\n\n'
        '可能是 Kernel.7z 损坏或丢失，也可能 Tar 解压到一半被中断。\n\n'
        '日志：Temp\\boot.log\n'
        + functions.read_log_tail(boot_log_path),
    )
    sys.exit(2)

loading_exit_code = functions.start_loading_window()

if loading_exit_code != 0:
    functions.clean_temp_packages()
    functions.show_error_dialog(
        '启动失败：内核没有正常启动',
        broken_start_message
        + '\n\n加载窗退出码：' + str(loading_exit_code) + '\n\n'
        + '启动日志（Temp\\boot.log）：\n'
        + functions.read_log_tail(boot_log_path),
    )
    sys.exit(loading_exit_code)

main_exit_code = functions.wait_main_program()

if main_exit_code not in (None, 0):
    functions.show_error_dialog(
        '主程序异常退出',
        '主程序退出码：' + str(main_exit_code) + '\n\n'
        + '主程序日志（Temp\\main_program.log）：\n'
        + functions.read_log_tail(main_log_path),
    )

sys.exit(0)
