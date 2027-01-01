import ctypes

# ========== 启动失败提示 : boot 与主程序共用这一份文案，两边说法必须一致 ==========
broken_start_message = (
    'Qt 组件库没有解压出来，程序无法启动。\n\n'
    '这说明没有走正常的启动流程：\n'
    '    Library\\Kernel\\boot.pyw（引导）\n'
    '        → 解压内核 → 内核拉起加载窗\n'
    '        → 加载窗解压完整组件库 → 拉起主程序\n\n'
    '跳过 boot 直接双击 24-point.pyw（或别的入口），就会少掉“解压组件库”这一步，\n'
    'Temp 下没有完整的 Qt 组件库，导入必然失败。\n\n'
    '请从 Library\\Kernel\\boot.pyw 启动。'
)

def show_error_dialog(title, message):
    # 出错的时候 Qt 可能还不可用，所以走系统的消息框
    ctypes.windll.user32.MessageBoxW(0, message, title, 0x00000010 | 0x00040000)
