# -*- coding: utf-8 -*-
"""鑫煜系统看门狗：检测 localhost:8501，若未运行则自动重启 Streamlit。"""
import os, subprocess, time, urllib.request

WORK = os.environ.get("XINYU_WORK", r"E:\投资\xinyu_hedge_quant_system")
PY = os.environ.get("XINYU_PY", r"C:\Users\Young\AppData\Local\Programs\Python\Python312\python.exe")
URL = "http://localhost:8501"

def is_up():
    try:
        urllib.request.urlopen(URL, timeout=3)
        return True
    except Exception:
        return False

def log(msg):
    try:
        with open(os.path.join(WORK, "watchdog.log"), "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S") + " " + msg + "\n")
    except Exception:
        pass

def start():
    log("检测到 8501 未运行，正在重启 Streamlit ...")
    out = open(os.path.join(WORK, "streamlit.log"), "ab")
    err = open(os.path.join(WORK, "streamlit.log.err"), "ab")
    return subprocess.Popen([PY, "-m", "streamlit", "run", "app.py", "--server.port", "8501", "--server.headless", "true"], cwd=WORK, stdout=out, stderr=err, creationflags=0x08000000)

def main():
    log("watchdog 已启动")
    while True:
        if not is_up():
            p = start()
            for _ in range(30):
                time.sleep(2)
                if is_up():
                    log("重启成功")
                    break
        time.sleep(30)

if __name__ == "__main__":
    main()
