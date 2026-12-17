Option Explicit
Dim ws, fso, root, py, launcher, cmd
Set ws = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

root = fso.GetParentFolderName(WScript.ScriptFullName)
launcher = root & "\launcher.py"

' Locate python: prefer bundled WorkBuddy interpreter, fall back to PATH
py = "D:\WorkBuddyData\binaries\python\versions\3.13.12\python.exe"
If Not fso.FileExists(py) Then py = "python"

' Write a marker so we can confirm the launcher was triggered
Dim logFile
Set logFile = fso.OpenTextFile(root & "\launch.log", 8, True)
logFile.WriteLine "[" & Now & "] [VBS] triggered, python=" & py
logFile.Close

ws.CurrentDirectory = root
cmd = """" & py & """ """ & launcher & """"
ws.Run cmd, 0, False
