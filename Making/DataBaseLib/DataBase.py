import os
import time as tm
import sys
import atexit

class DataBase:
    def __init__(self, path:str):
        self.library = os.path.abspath(path)
        self.cache_path = os.path.dirname(os.path.abspath(path))+f"\\{self.library.split('\\')[-1].split('.')[0]}.cache"
        self.cache = False
        if not self.library.endswith('.lib'): self.library = '\\'.join(self.library.split('\\')[:-1])+'\\'+self.library.split('\\')[-1].split('.')[0]+'.lib'
        if not os.path.exists(self.library): open(self.library, 'w', encoding='utf-8').write('')
        atexit.register(lambda:self.exit(mode = 'normal')) # 退出保底
    
    def push(self, data):
        with open(self.cache_path, 'r', encoding='utf-8') as f:cache = f.read()
        with open(self.library, 'a', encoding='utf-8') as f: f.write(cache);f.flush();os.fsync(f.fileno())
        with open(self.cache_path, 'w', encoding='utf-8') as f:f.write('')
    
    def submit(self, data):
        if self.cache == False: raise AttributeError('When the code was attempting to advance the cache, the user refused (self.cache is false).')
        if not os.path.exists(self.cache_path): open(self.cache_path, 'w', encoding='utf-8').write('')
        with open(self.cache_path, 'a', encoding='utf-8') as f: f.write(data);f.flush();os.fsync(f.fileno())
    
    def exit(self, mode="normal"):
        if mode == 'normal': # 正常退出，保好数据
            with open(self.cache_path, 'r', encoding='utf-8') as f:cache = f.read()
            with open(self.library, 'a', encoding='utf-8') as f: f.write(cache);f.flush();os.fsync(f.fileno())
            if os.path.exists(self.cache_path): os.remove(self.cache_path)
        if mode == "Force": # 硬杀自己，不做任何提交
            pid = os.getpid()
            os.kill(pid, 9)
        if mode == "Elegance":sys.exit(0) # 优雅退出，什么都不做

if __name__ == "__main__":
    a = DataBase(os.path.dirname(os.path.abspath(__file__))+'\\0')
    tm.sleep(1)
    a.cache = True
    tm.sleep(1)
    a.submit('你好')
    tm.sleep(1)
    a.exit()