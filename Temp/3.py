import System32
import time as tm
import os

logs = []

def display_logs():
    with open(System32.file.Self_dir()+'\\logs diplayer.bat', 'w', encoding='utf-8') as f:
        f.write('@echo off\nchcp 65001 >nul\n')
        for i in logs: f.write(f'echo {System32.date.now()} 已清理 {i}\n')
        f.write('\npause')
    os.startfile(System32.file.Self_dir()+'\\logs diplayer.bat')

System32.OnSystemTray(icon=r"E:\文件\图标\Windows\Win.ico", menus={
    '打开已有的日志':lambda:display_logs(), 
    }, on_exit=lambda:os._exit(0))


while True:
    logs.append('开始清理...')
    tm.sleep(600)