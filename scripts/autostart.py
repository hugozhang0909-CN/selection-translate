# autostart.py —— 开机自启管理（Windows）
# 走已验证可靠的链路：Startup VBS -> launcher.py -> main.py
# 用法：
#   python scripts/autostart.py install    # 安装开机自启
#   python scripts/autostart.py remove     # 移除开机自启
#   python scripts/autostart.py status     # 查看当前状态
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAUNCHER = ROOT / "launcher.py"
STARTUP = Path(os.environ["APPDATA"]) / r"Microsoft\Windows\Start Menu\Programs\Startup"
VBS = STARTUP / "selection-translate.vbs"


def find_python() -> str:
    """优先用当前解释器（最可靠），否则回退内置路径 / PATH。"""
    current = Path(sys.executable)
    if current.name.lower() in ("python.exe", "pythonw.exe") and current.exists():
        return str(current)
    bundled = Path(r"D:\WorkBuddyData\binaries\python\versions\3.13.12\python.exe")
    if bundled.exists():
        return str(bundled)
    return "python"


def build_vbs(python_exe: str) -> str:
    # 三个引号 = VBS 字符串里含一个字面双引号；这是带空格/中文路径的标准写法。
    return (
        "Option Explicit\r\n"
        "Dim ws, cmd\r\n"
        "Set ws = CreateObject(\"WScript.Shell\")\r\n"
        f'cmd = """{python_exe}"" ""{LAUNCHER}"""\r\n'
        "ws.Run cmd, 0, False\r\n"
    )


def install() -> None:
    if not LAUNCHER.exists():
        print(f"错误：找不到 launcher.py ({LAUNCHER})")
        sys.exit(1)
    py = find_python()
    # 用 UTF-16 LE + BOM 存储，Windows 脚本宿主才能正确解析中文路径
    VBS.write_text(build_vbs(py), encoding="utf-16")
    print(f"已安装开机自启: {VBS}")
    print(f"  Python : {py}")
    print(f"  启动器 : {LAUNCHER}")
    print("下次登录 Windows 后会自动在托盘运行；也可现在双击「启动.vbs」立即启动。")


def remove() -> None:
    if VBS.exists():
        VBS.unlink()
        print(f"已移除开机自启: {VBS}")
    else:
        print("当前没有安装开机自启项。")


def status() -> None:
    if VBS.exists():
        print(f"已安装开机自启: {VBS}")
        try:
            content = VBS.read_text(encoding="utf-16")
            print("  内容:")
            for line in content.splitlines():
                print("   ", line)
        except Exception:
            pass
    else:
        print("未安装开机自启。")


if __name__ == "__main__":
    action = sys.argv[1].lower() if len(sys.argv) > 1 else "status"
    {"install": install, "remove": remove, "status": status}.get(action, status)()
