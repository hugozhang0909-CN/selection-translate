# launcher.py —— 无黑框启动主程序，并把运行日志/错误落盘，便于排障。
# 由「一键启动.bat」或「启动.vbs」调用；也可直接 python launcher.py
# 单实例判断已交给 main.py 用命名 Mutex 处理，这里只负责拉起 + 日志。
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MAIN = ROOT / "main.py"
LOG = ROOT / "launch.log"
PY = sys.executable  # 用启动本脚本的同一个解释器，避免 PATH 差异

CREATE_NO_WINDOW = 0x08000000


def log(msg: str) -> None:
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(f"[{stamp}] {msg}\n")


def main() -> None:
    log("=== 收到启动请求 ===")
    log(f"解释器: {PY}")

    if not MAIN.exists():
        log(f"错误：找不到主程序 {MAIN}")
        return

    # 以无窗口方式启动主程序，stdout/stderr 追加写入日志。
    # 单实例由 main.py 的命名 Mutex 保证：若已有实例，主程序会立即自行退出。
    fh = LOG.open("a", encoding="utf-8")
    proc = subprocess.Popen(
        [PY, str(MAIN)],
        stdout=fh,
        stderr=fh,
        cwd=str(ROOT),
        creationflags=CREATE_NO_WINDOW,
    )

    time.sleep(3)
    rc = proc.poll()
    if rc is None:
        log(f"启动成功，主程序 PID={proc.pid}，正在常驻")
    elif rc == 0:
        log("主程序以退出码 0 结束（通常表示已有实例在运行，本次为重复启动）")
    else:
        log(f"主程序秒退，退出码={rc}（详见上方错误日志）")
    fh.close()


if __name__ == "__main__":
    main()
