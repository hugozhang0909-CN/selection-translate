# launcher.py —— 无黑框启动主程序，并把运行日志/错误落盘，便于排障。
# 由「一键启动.bat」调用；也可直接 python launcher.py
import ctypes
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MAIN = ROOT / "main.py"
LOG = ROOT / "launch.log"
PID_FILE = ROOT / ".app.pid"
PY = sys.executable  # 用启动本脚本的同一个解释器，避免 PATH 差异

CREATE_NO_WINDOW = 0x08000000


def log(msg: str) -> None:
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(f"[{stamp}] {msg}\n")


def pid_alive(pid: int) -> bool:
    if not pid:
        return False
    h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED_INFO
    if not h:
        return False
    ctypes.windll.kernel32.CloseHandle(h)
    return True


def main() -> None:
    log("=== 收到启动请求 ===")
    log(f"解释器: {PY}")

    if not MAIN.exists():
        log(f"错误：找不到主程序 {MAIN}")
        return

    # 防重复：PID 文件里的进程还活着就跳过
    if PID_FILE.exists():
        try:
            old = int(PID_FILE.read_text(encoding="utf-8").strip() or 0)
        except ValueError:
            old = 0
        if pid_alive(old):
            log(f"已有实例在运行 (PID={old})，跳过重复启动")
            return
        log(f"旧 PID={old} 已不存在，清理后继续启动")

    # 以无窗口方式启动主程序，stdout/stderr 追加写入日志
    fh = LOG.open("a", encoding="utf-8")
    proc = subprocess.Popen(
        [PY, str(MAIN)],
        stdout=fh,
        stderr=fh,
        cwd=str(ROOT),
        creationflags=CREATE_NO_WINDOW,
    )
    PID_FILE.write_text(str(proc.pid), encoding="utf-8")

    # 等 3 秒确认没有秒崩
    time.sleep(3)
    rc = proc.poll()
    if rc is None:
        log(f"启动成功，主程序 PID={proc.pid}，正在常驻")
    else:
        log(f"启动失败：主程序秒退，退出码={rc}（详见上方日志）")
    fh.close()


if __name__ == "__main__":
    main()
