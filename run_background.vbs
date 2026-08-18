Set WshShell = CreateObject("WScript.Shell")
WshShell.Run """" & WshShell.CurrentDirectory & "\.venv\Scripts\python.exe"" -m backend.main", 0, False
