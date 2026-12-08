import os
import time
import System32
import tkinter as tk
from tkinter import ttk
import subprocess
import sys

def restart_self(): subprocess.Popen([sys.executable, *sys.argv]);os._exit(0)

System32.OnSystemTray(title='自动防开机辅助器', 
                      icon=r"E:\文件\图标\Windows\此电脑\Windows 7 此电脑.ico", 
                      on_exit=lambda:os._exit(0), 
                      menus={'重新启动程序':restart_self}
                      )

def show_dialog(timeout_sec=10):
    root = tk.Tk()
    root.title("时间已到")
    root.attributes("-topmost", True)
    root.resizable(False, False)

    res = {"value": None}
    remain = [timeout_sec]

    label = ttk.Label(root, text=f"是否要执行休眠？\n剩余 {remain[0]} 秒", font=("SimSun", 12))
    label.pack(padx=60, pady=30)

    def on_yes():
        res["value"] = True
        root.destroy()

    def on_no():
        res["value"] = False
        root.destroy()

    btn_frame = ttk.Frame(root)
    btn_frame.pack(pady=10)
    ttk.Button(btn_frame, text="取消休眠", command=on_yes).grid(row=0, column=0, padx=12, ipadx=10)
    ttk.Button(btn_frame, text="立即休眠", command=on_no).grid(row=0, column=1, padx=12, ipadx=10)

    def count_down():
        remain[0] -= 1
        if remain[0] <= 0:
            if res["value"] is None:
                root.destroy()
            return
        label.config(text=f"是否要执行休眠？\n剩余 {remain[0]} 秒")
        root.after(1000, count_down)

    root.update()
    w = root.winfo_width()
    h = root.winfo_height()
    sw = root.winfo_screenwidth()
    sh = root.winfo_screenheight()
    x = (sw - w) // 2
    y = (sh - h) // 2
    root.geometry(f"+{x}+{y}")

    root.after(1000, count_down)
    root.mainloop()
    return res["value"]


skip_today = False
last_day = System32.date.day()
hour_triggered = -1

while True:
    current_day = System32.date.day()
    current_hour = System32.date.hour()

    if current_day != last_day:
        skip_today = False
        hour_triggered = -1
        last_day = current_day

    if skip_today:
        System32.time.sleep(10)
        continue

    target_hours = [0, 1, 2, 3, 4, 5, 6, 7]
    if current_hour in target_hours and hour_triggered != current_hour:
        hour_triggered = current_hour
        ret = show_dialog(10)

        if ret is None:
            time.sleep(2)
            os.system("shutdown /h")
        elif ret is True:
            skip_today = True
        else:
            time.sleep(1)
            os.system("shutdown /h")

    System32.time.sleep(10)