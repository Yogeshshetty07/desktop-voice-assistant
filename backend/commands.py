import os
import subprocess
import webbrowser
import datetime
import json
import urllib.parse
import psutil
import socket

# Custom command mappings stored in JSON
CUSTOM_COMMANDS_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "custom_commands.json")

def load_custom_commands():
    if os.path.exists(CUSTOM_COMMANDS_PATH):
        try:
            with open(CUSTOM_COMMANDS_PATH, "r") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def save_custom_commands(commands):
    with open(CUSTOM_COMMANDS_PATH, "w") as f:
        json.dump(commands, f, indent=2)

def take_screenshot():
    """Captures a screenshot of the primary monitor using PowerShell and returns the relative file path."""
    frontend_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend")
    screenshots_dir = os.path.join(frontend_dir, "screenshots")
    os.makedirs(screenshots_dir, exist_ok=True)
    
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"screenshot_{timestamp}.png"
    filepath = os.path.join(screenshots_dir, filename)
    
    ps_cmd = f"""
    Add-Type -AssemblyName System.Windows.Forms
    Add-Type -AssemblyName System.Drawing
    $screen = [System.Windows.Forms.Screen]::PrimaryScreen
    $bitmap = New-Object System.Drawing.Bitmap $screen.Bounds.Width, $screen.Bounds.Height
    $graphics = [System.Drawing.Graphics]::FromImage($bitmap)
    $graphics.CopyFromScreen($screen.Bounds.X, $screen.Bounds.Y, 0, 0, $screen.Bounds.Size)
    $bitmap.Save("{filepath}", [System.Drawing.Imaging.ImageFormat]::Png)
    $graphics.Dispose()
    $bitmap.Dispose()
    """
    
    subprocess.run(["powershell", "-Command", ps_cmd], capture_output=True, text=True)
    
    if os.path.exists(filepath):
        return f"screenshots/{filename}"
    return None

def adjust_volume(action):
    """Adjusts Windows system volume (up, down, mute)."""
    char_code = 175 if action == "up" else (174 if action == "down" else 173)
    repeats = 4 if action in ("up", "down") else 1
    
    ps_actions = [f"$wshShell.SendKeys([char]{char_code})" for _ in range(repeats)]
    ps_cmd = "$wshShell = New-Object -ComObject WScript.Shell; " + "; ".join(ps_actions)
    
    subprocess.run(["powershell", "-Command", ps_cmd], capture_output=True)
    return f"Volume adjusted {action}."

def set_volume_percent(percent):
    """Sets system volume to an approximate percentage level."""
    try:
        val = max(0, min(100, int(percent)))
        # Press vol down 50 times to zero out, then vol up val // 2 times
        vol_down_cmd = "$wshShell = New-Object -ComObject WScript.Shell; for ($i=0; $i -lt 50; $i++) { $wshShell.SendKeys([char]174) }"
        subprocess.run(["powershell", "-Command", vol_down_cmd], capture_output=True)
        
        steps = val // 2
        if steps > 0:
            vol_up_cmd = f"$wshShell = New-Object -ComObject WScript.Shell; for ($i=0; $i -lt {steps}; $i++) {{ $wshShell.SendKeys([char]175) }}"
            subprocess.run(["powershell", "-Command", vol_up_cmd], capture_output=True)
        return f"Volume set to approximately {val}%."
    except Exception:
        return "Could not adjust volume."

def adjust_brightness(action_or_percent):
    """Adjusts display brightness using PowerShell WMI / CIM methods."""
    try:
        if action_or_percent == "up":
            target = 80
        elif action_or_percent == "down":
            target = 30
        else:
            target = max(0, min(100, int(action_or_percent)))
            
        ps_cmd = f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1, {target})"
        subprocess.run(["powershell", "-Command", ps_cmd], capture_output=True)
        return f"Screen brightness adjusted to {target}%."
    except Exception:
        return "Brightness control is not supported on this display hardware."

def control_media(action):
    """Controls Windows media playback (play, pause, next, prev, stop)."""
    codes = {
        "play": 179,
        "pause": 179,
        "toggle": 179,
        "next": 176,
        "previous": 177,
        "prev": 177,
        "stop": 178
    }
    code = codes.get(action.lower(), 179)
    ps_cmd = f"$wshShell = New-Object -ComObject WScript.Shell; $wshShell.SendKeys([char]{code})"
    subprocess.run(["powershell", "-Command", ps_cmd], capture_output=True)

def send_key_combination(shortcut):
    """Executes system and browser key combinations via PowerShell SendKeys."""
    keys_map = {
        "close_window": "%{F4}",
        "maximize": "%{SPACE}x",
        "minimize": "%{SPACE}n",
        "switch_window": "%{TAB}",
        "new_tab": "^t",
        "close_tab": "^w",
        "reopen_tab": "^+t",
        "next_tab": "^{TAB}",
        "prev_tab": "^+{TAB}",
        "copy": "^c",
        "paste": "^v",
        "select_all": "^a",
        "undo": "^z",
        "redo": "^y",
        "save": "^s"
    }
    key_str = keys_map.get(shortcut)
    if key_str:
        ps_cmd = f"$wshShell = New-Object -ComObject WScript.Shell; $wshShell.SendKeys('{key_str}')"
        subprocess.run(["powershell", "-Command", ps_cmd], capture_output=True)
        return True
    return False

def control_window(action):
    """Controls Windows Desktop windows."""
    if action in ["desktop", "minimize_all"]:
        ps_cmd = "(New-Object -ComObject Shell.Application).ToggleDesktop()"
        subprocess.run(["powershell", "-Command", ps_cmd], capture_output=True)
    else:
        send_key_combination(action)

def empty_recycle_bin():
    """Empties the Windows Recycle Bin."""
    try:
        ps_cmd = "Clear-RecycleBin -Force -ErrorAction SilentlyContinue"
        subprocess.run(["powershell", "-Command", ps_cmd], capture_output=True)
        return "Recycle Bin cleared successfully."
    except Exception:
        return "Could not clear Recycle Bin."

def get_disk_space():
    """Returns primary storage disk usage info."""
    try:
        usage = psutil.disk_usage('C:')
        total_gb = round(usage.total / (1024**3), 1)
        free_gb = round(usage.free / (1024**3), 1)
        used_percent = usage.percent
        return f"Drive C has {free_gb} GB free out of {total_gb} GB ({used_percent}% used)."
    except Exception:
        return "Could not retrieve disk space metrics."

def get_ip_info():
    """Returns local IP address of the machine."""
    try:
        hostname = socket.gethostname()
        local_ip = socket.gethostbyname(hostname)
        return f"Computer name is {hostname} and local IP address is {local_ip}."
    except Exception:
        return "Could not determine local IP address."

def get_system_stats():
    """Returns dynamic system performance parameters."""
    cpu_percent = psutil.cpu_percent(interval=None)
    ram = psutil.virtual_memory()
    ram_percent = ram.percent
    
    battery = psutil.sensors_battery()
    battery_percent = battery.percent if battery else 100
    is_charging = battery.power_plugged if battery else True

    now = datetime.datetime.now()
    time_str = now.strftime("%I:%M %p")
    date_str = now.strftime("%A, %B %d, %Y")
    
    return {
        "cpu": cpu_percent,
        "ram": ram_percent,
        "battery": battery_percent,
        "charging": is_charging,
        "time": time_str,
        "date": date_str
    }

def get_desktop_folders():
    """Scans user Desktop for subdirectories to support dynamic folder matching."""
    desktop_path = os.path.expanduser("~/Desktop")
    try:
        entries = os.listdir(desktop_path)
        folders = [e for e in entries if os.path.isdir(os.path.join(desktop_path, e))]
        return folders
    except Exception:
        return []

def match_and_open_desktop_folder(folder_query):
    """Searches Desktop subfolders for fuzzy or exact matches and opens it in Explorer."""
    desktop_path = os.path.expanduser("~/Desktop")
    folders = get_desktop_folders()
    
    # 1. Exact case-insensitive match
    for f in folders:
        if f.lower() == folder_query.lower():
            os.startfile(os.path.join(desktop_path, f))
            return f
            
    # 2. Substring match
    for f in folders:
        if folder_query.lower() in f.lower():
            os.startfile(os.path.join(desktop_path, f))
            return f
            
    return None

def open_user_folder(folder_name):
    """Opens standard Windows user directories (Downloads, Documents, Desktop, Temp, etc.)."""
    user_home = os.path.expanduser("~")
    paths = {
        "downloads": os.path.join(user_home, "Downloads"),
        "documents": os.path.join(user_home, "Documents"),
        "desktop": os.path.join(user_home, "Desktop"),
        "pictures": os.path.join(user_home, "Pictures"),
        "music": os.path.join(user_home, "Music"),
        "videos": os.path.join(user_home, "Videos"),
        "user": user_home,
        "home": user_home,
        "temp": os.environ.get("TEMP", os.path.join(user_home, "AppData", "Local", "Temp"))
    }
    
    target = paths.get(folder_name.lower())
    if target and os.path.exists(target):
        os.startfile(target)
        return True
    return False

def open_system_app(app_name):
    """Launches default Windows tools & installed applications."""
    app_map = {
        "chrome": "start chrome",
        "browser": "start chrome",
        "edge": "start msedge",
        "firefox": "start firefox",
        "brave": "start brave",
        "notepad": "notepad.exe",
        "calculator": "calc.exe",
        "calc": "calc.exe",
        "paint": "mspaint.exe",
        "task manager": "taskmgr.exe",
        "explorer": "explorer.exe",
        "file explorer": "explorer.exe",
        "my computer": "explorer.exe",
        "this pc": "explorer.exe",
        "cmd": "cmd.exe",
        "command prompt": "cmd.exe",
        "powershell": "powershell.exe",
        "vs code": "code",
        "vscode": "code",
        "code": "code",
        "spotify": "start spotify",
        "discord": "start discord",
        "snipping tool": "snippingtool.exe",
        "snip": "snippingtool.exe",
        "camera": "start microsoft.windows.camera:",
        "settings": "start ms-settings:",
        "control panel": "control.exe",
        "device manager": "devmgmt.msc",
        "word": "winword.exe",
        "excel": "excel.exe",
        "powerpoint": "powerpnt.exe",
        "zoom": "start zoom",
        "teams": "start ms-teams:"
    }
    
    cmd = app_map.get(app_name.lower())
    if cmd:
        try:
            if cmd.startswith("start "):
                subprocess.Popen(cmd, shell=True)
            else:
                subprocess.Popen(cmd)
            return True
        except Exception:
            return False
    return False

def close_system_app(app_name):
    """Closes running Windows applications by process name or query."""
    process_map = {
        "chrome": "chrome.exe",
        "browser": "chrome.exe",
        "edge": "msedge.exe",
        "firefox": "firefox.exe",
        "brave": "brave.exe",
        "notepad": "notepad.exe",
        "calculator": "CalculatorApp.exe",
        "calc": "CalculatorApp.exe",
        "paint": "mspaint.exe",
        "task manager": "taskmgr.exe",
        "explorer": "explorer.exe",
        "cmd": "cmd.exe",
        "powershell": "powershell.exe",
        "vs code": "Code.exe",
        "vscode": "Code.exe",
        "code": "Code.exe",
        "spotify": "Spotify.exe",
        "discord": "Discord.exe",
        "word": "WINWORD.EXE",
        "excel": "EXCEL.EXE",
        "powerpoint": "POWERPNT.EXE",
        "zoom": "Zoom.exe",
        "teams": "ms-teams.exe"
    }
    proc_name = process_map.get(app_name.lower(), f"{app_name}.exe")
    try:
        res = subprocess.run(["taskkill", "/IM", proc_name, "/F"], capture_output=True, text=True)
        if "SUCCESS" in res.stdout or res.returncode == 0:
            return True
        return False
    except Exception:
        return False

def parse_and_execute(transcript):
    """
    Main parsing engine. Matches text transcript to backend system actions.
    Returns dict packet with status, spoken response message, category badge, and metadata.
    All web navigation commands return action: 'navigate_url' to open directly in current tab!
    """
    cmd = transcript.lower().strip()
    
    # Strip optional wake word prefix (and common voice-to-text variations)
    for wake in ["ultra", "altra", "oltra", "antra", "infra", "oltr", "altr"]:
        if cmd.startswith(wake + " "):
            cmd = cmd[len(wake) + 1:].strip()
            break
        elif cmd.startswith(wake + ", "):
            cmd = cmd[len(wake) + 2:].strip()
            break
            
    if cmd in ["ultra", "altra", "oltra", "antra", "infra", "oltr", "altr"]:
        return {
            "status": "success",
            "message": "Yes? I am listening.",
            "category": "system",
            "action": "wake"
        }

    # 1. Custom Command Checks
    custom = load_custom_commands()
    for phrase, action_path in custom.items():
        if phrase.lower() in cmd:
            try:
                if action_path.startswith("http://") or action_path.startswith("https://"):
                    webbrowser.open(action_path)
                    return {
                        "status": "success",
                        "message": f"Opening custom web shortcut for {phrase}.",
                        "category": "custom",
                        "action": "navigate_url",
                        "url": action_path,
                        "data": action_path
                    }
                else:
                    if os.path.isdir(action_path):
                        os.startfile(action_path)
                    else:
                        subprocess.Popen(action_path, shell=True)
                return {
                    "status": "success",
                    "message": f"Executing custom shortcut for {phrase}.",
                    "category": "custom",
                    "action": "custom_shortcut"
                }
            except Exception as e:
                return {
                    "status": "error",
                    "message": f"Failed to run custom command: {str(e)}",
                    "category": "error"
                }

    # 2. System Power & Session Controls
    if "shutdown computer" in cmd or "shutdown pc" in cmd or "turn off computer" in cmd:
        subprocess.run(["shutdown", "/s", "/t", "15"])
        return {
            "status": "success",
            "message": "Shutting down workstation in 15 seconds. Say cancel shutdown to abort.",
            "category": "system",
            "action": "power"
        }
    if "abort shutdown" in cmd or "cancel shutdown" in cmd:
        subprocess.run(["shutdown", "/a"])
        return {
            "status": "success",
            "message": "Computer shutdown cancelled.",
            "category": "system",
            "action": "power"
        }
    if "restart computer" in cmd or "restart pc" in cmd or "reboot computer" in cmd or "reboot pc" in cmd:
        subprocess.run(["shutdown", "/r", "/t", "15"])
        return {
            "status": "success",
            "message": "Restarting workstation in 15 seconds.",
            "category": "system",
            "action": "power"
        }
    if "sleep computer" in cmd or "put pc to sleep" in cmd or "sleep pc" in cmd:
        subprocess.run(["powershell", "-Command", "Add-Type -Assembly System.Windows.Forms; [System.Windows.Forms.Application]::SetSuspendState('Suspend', $false, $false)"])
        return {
            "status": "success",
            "message": "Putting computer to sleep mode.",
            "category": "system",
            "action": "power"
        }
    if "lock computer" in cmd or "lock screen" in cmd or "lock my pc" in cmd or "lock workstation" in cmd:
        subprocess.run(["rundll32.exe", "user32.dll,LockWorkStation"])
        return {
            "status": "success",
            "message": "Locking your workstation.",
            "category": "system",
            "action": "lock"
        }
    if "sign out" in cmd or "log off" in cmd:
        subprocess.run(["shutdown", "/l"])
        return {
            "status": "success",
            "message": "Signing out of user account.",
            "category": "system",
            "action": "power"
        }
    if "hibernate" in cmd:
        subprocess.run(["shutdown", "/h"])
        return {
            "status": "success",
            "message": "Hibernating system.",
            "category": "system",
            "action": "power"
        }

    # 3. System Maintenance & Cleanup
    if "empty recycle bin" in cmd or "empty bin" in cmd or "clean recycle bin" in cmd:
        msg = empty_recycle_bin()
        return {"status": "success", "message": msg, "category": "system", "action": "recycle_bin"}

    # 4. Brightness Controls
    if "increase brightness" in cmd or "brightness up" in cmd or "brighter" in cmd:
        msg = adjust_brightness("up")
        return {"status": "success", "message": msg, "category": "system", "action": "brightness"}
    if "decrease brightness" in cmd or "brightness down" in cmd or "dim screen" in cmd or "darker" in cmd:
        msg = adjust_brightness("down")
        return {"status": "success", "message": msg, "category": "system", "action": "brightness"}
    if "brightness" in cmd and ("percent" in cmd or "%" in cmd or any(char.isdigit() for char in cmd)):
        # Extract digits
        digits = ''.join(filter(str.isdigit, cmd))
        if digits:
            msg = adjust_brightness(digits)
            return {"status": "success", "message": msg, "category": "system", "action": "brightness"}

    # 5. Media & Volume Controls
    if "volume" in cmd and ("percent" in cmd or "%" in cmd or any(char.isdigit() for char in cmd)):
        digits = ''.join(filter(str.isdigit, cmd))
        if digits:
            msg = set_volume_percent(digits)
            return {"status": "success", "message": msg, "category": "system", "action": "volume"}
    if "volume up" in cmd or "increase volume" in cmd or "louder" in cmd:
        adjust_volume("up")
        return {"status": "success", "message": "Increasing volume.", "category": "system", "action": "volume"}
    if "volume down" in cmd or "decrease volume" in cmd or "quieter" in cmd:
        adjust_volume("down")
        return {"status": "success", "message": "Decreasing volume.", "category": "system", "action": "volume"}
    if "mute" in cmd or "unmute" in cmd:
        adjust_volume("mute")
        return {"status": "success", "message": "Toggled volume mute.", "category": "system", "action": "volume"}
        
    if "play music" in cmd or "pause music" in cmd or "play media" in cmd or "pause media" in cmd or cmd == "play" or cmd == "pause":
        control_media("play")
        return {"status": "success", "message": "Toggled media playback.", "category": "media", "action": "media"}
    if "next song" in cmd or "next track" in cmd or "skip song" in cmd:
        control_media("next")
        return {"status": "success", "message": "Skipped to next track.", "category": "media", "action": "media"}
    if "previous song" in cmd or "previous track" in cmd or "prev song" in cmd:
        control_media("prev")
        return {"status": "success", "message": "Switched to previous track.", "category": "media", "action": "media"}
    if "stop music" in cmd or "stop media" in cmd:
        control_media("stop")
        return {"status": "success", "message": "Stopped media playback.", "category": "media", "action": "media"}

    # 6. Window & Tab Shortcuts
    if "show desktop" in cmd or "minimize all" in cmd or "minimize windows" in cmd:
        control_window("desktop")
        return {"status": "success", "message": "Showing Desktop.", "category": "window", "action": "window"}
    if "close window" in cmd or "close active window" in cmd:
        control_window("close_window")
        return {"status": "success", "message": "Closing active window.", "category": "window", "action": "window"}
    if "maximize window" in cmd or cmd == "maximize":
        send_key_combination("maximize")
        return {"status": "success", "message": "Maximizing active window.", "category": "window", "action": "window"}
    if "minimize window" in cmd or cmd == "minimize":
        send_key_combination("minimize")
        return {"status": "success", "message": "Minimizing active window.", "category": "window", "action": "window"}
    if "switch window" in cmd or "switch app" in cmd:
        send_key_combination("switch_window")
        return {"status": "success", "message": "Switching active application window.", "category": "window", "action": "window"}

    # Browser Tab Shortcuts
    if "new tab" in cmd or "open tab" in cmd:
        send_key_combination("new_tab")
        return {"status": "success", "message": "Opened new browser tab.", "category": "browser", "action": "shortcut"}
    if "close tab" in cmd:
        send_key_combination("close_tab")
        return {"status": "success", "message": "Closed active browser tab.", "category": "browser", "action": "shortcut"}
    if "reopen tab" in cmd or "restore tab" in cmd:
        send_key_combination("reopen_tab")
        return {"status": "success", "message": "Reopened closed browser tab.", "category": "browser", "action": "shortcut"}
    if "next tab" in cmd:
        send_key_combination("next_tab")
        return {"status": "success", "message": "Switched to next tab.", "category": "browser", "action": "shortcut"}
    if "previous tab" in cmd or "prev tab" in cmd:
        send_key_combination("prev_tab")
        return {"status": "success", "message": "Switched to previous tab.", "category": "browser", "action": "shortcut"}

    # Clipboard Shortcuts
    if cmd in ["copy", "copy text", "copy that"]:
        send_key_combination("copy")
        return {"status": "success", "message": "Copied selection to clipboard.", "category": "clipboard", "action": "shortcut"}
    if cmd in ["paste", "paste text"]:
        send_key_combination("paste")
        return {"status": "success", "message": "Pasted clipboard content.", "category": "clipboard", "action": "shortcut"}
    if cmd in ["select all"]:
        send_key_combination("select_all")
        return {"status": "success", "message": "Selected all content.", "category": "clipboard", "action": "shortcut"}
    if cmd in ["undo"]:
        send_key_combination("undo")
        return {"status": "success", "message": "Undo last action.", "category": "action", "action": "shortcut"}

    # 7. Screenshot Capture
    if "take screenshot" in cmd or "take a screenshot" in cmd or "capture screen" in cmd:
        path = take_screenshot()
        if path:
            return {
                "status": "success",
                "message": "Screenshot captured successfully.",
                "category": "screenshot",
                "action": "screenshot",
                "data": path
            }
        else:
            return {"status": "error", "message": "Failed to capture screenshot.", "category": "error"}

    # 8. Web Search & Navigation Commands (Opens in Web Browser)
    if cmd.startswith("search google for ") or cmd.startswith("google "):
        query = cmd.replace("search google for ", "").replace("google ", "").strip()
        url = f"https://www.google.com/search?q={urllib.parse.quote(query)}"
        webbrowser.open(url)
        return {
            "status": "success",
            "message": f"Searching Google for '{query}'...",
            "category": "web",
            "action": "navigate_url",
            "url": url,
            "data": url
        }
    
    if cmd.startswith("search youtube for ") or cmd.startswith("play ") or "on youtube" in cmd:
        query = cmd.replace("search youtube for ", "").replace("play ", "").replace("on youtube", "").strip()
        url = f"https://www.youtube.com/results?search_query={urllib.parse.quote(query)}"
        webbrowser.open(url)
        return {
            "status": "success",
            "message": f"Searching YouTube for '{query}'...",
            "category": "web",
            "action": "navigate_url",
            "url": url,
            "data": url
        }

    if cmd.startswith("search wikipedia for ") or cmd.startswith("wikipedia "):
        query = cmd.replace("search wikipedia for ", "").replace("wikipedia ", "").strip()
        url = f"https://en.wikipedia.org/wiki/Special:Search?search={urllib.parse.quote(query)}"
        webbrowser.open(url)
        return {
            "status": "success",
            "message": f"Searching Wikipedia for '{query}'...",
            "category": "web",
            "action": "navigate_url",
            "url": url,
            "data": url
        }

    if cmd.startswith("search amazon for ") or cmd.startswith("amazon "):
        query = cmd.replace("search amazon for ", "").replace("amazon ", "").strip()
        url = f"https://www.amazon.com/s?k={urllib.parse.quote(query)}"
        webbrowser.open(url)
        return {
            "status": "success",
            "message": f"Searching Amazon for '{query}'...",
            "category": "web",
            "action": "navigate_url",
            "url": url,
            "data": url
        }

    if cmd.startswith("open website ") or cmd.startswith("open site ") or cmd.startswith("go to "):
        target_site = cmd.replace("open website ", "").replace("open site ", "").replace("go to ", "").strip()
        if not target_site.startswith("http://") and not target_site.startswith("https://"):
            url = "https://" + target_site
        else:
            url = target_site
        webbrowser.open(url)
        return {
            "status": "success",
            "message": f"Navigating to {target_site}...",
            "category": "web",
            "action": "navigate_url",
            "url": url,
            "data": url
        }

    # Open standard URLs
    url_map = {
        "youtube": "https://youtube.com",
        "google": "https://google.com",
        "github": "https://github.com",
        "gmail": "https://mail.google.com",
        "stackoverflow": "https://stackoverflow.com",
        "facebook": "https://facebook.com",
        "twitter": "https://x.com",
        "x": "https://x.com",
        "wikipedia": "https://wikipedia.org",
        "reddit": "https://reddit.com",
        "linkedin": "https://linkedin.com",
        "amazon": "https://amazon.com",
        "netflix": "https://netflix.com",
        "chatgpt": "https://chatgpt.com",
        "maps": "https://maps.google.com",
        "google maps": "https://maps.google.com",
        "instagram": "https://instagram.com",
        "whatsapp": "https://web.whatsapp.com",
        "whatsapp web": "https://web.whatsapp.com"
    }
    for site, url in url_map.items():
        if f"open {site}" in cmd:
            webbrowser.open(url)
            return {
                "status": "success",
                "message": f"Opening {site.capitalize()}...",
                "category": "web",
                "action": "navigate_url",
                "url": url,
                "data": url
            }

    # 9. Disk Space & Network IP Diagnostics
    if "disk space" in cmd or "storage space" in cmd or "hard drive" in cmd or "free space" in cmd:
        disk_msg = get_disk_space()
        return {"status": "success", "message": disk_msg, "category": "system", "action": "disk_info"}
    if "ip address" in cmd or "my ip" in cmd or "network status" in cmd or "network ip" in cmd:
        ip_msg = get_ip_info()
        return {"status": "success", "message": ip_msg, "category": "system", "action": "ip_info"}

    # 10. Open standard user folders
    user_folders = ["downloads", "documents", "desktop", "pictures", "music", "videos", "user", "home", "temp"]
    for folder in user_folders:
        if f"open {folder}" in cmd or f"open my {folder}" in cmd or f"open {folder} folder" in cmd:
            if open_user_folder(folder):
                return {
                    "status": "success",
                    "message": f"Opening your {folder.capitalize()} folder.",
                    "category": "system",
                    "action": "open_folder",
                    "data": folder
                }

    # 11. Close running applications
    if cmd.startswith("close "):
        app_to_close = cmd.replace("close ", "").replace("app ", "").replace("application ", "").strip()
        if app_to_close and app_to_close not in ["window", "active window", "tab"]:
            close_system_app(app_to_close)
            return {
                "status": "success",
                "message": f"Closed {app_to_close.capitalize()} application.",
                "category": "system",
                "action": "close_app",
                "data": app_to_close
            }

    # 12. Open system apps & installed tools
    apps = ["chrome", "browser", "edge", "firefox", "brave", "notepad", "calculator", "calc", "paint", "task manager", "explorer", "file explorer", "my computer", "this pc", "cmd", "command prompt", "powershell", "vs code", "vscode", "code", "spotify", "discord", "snipping tool", "snip", "camera", "settings", "control panel", "device manager", "word", "excel", "powerpoint", "zoom", "teams"]
    for app in apps:
        if f"open {app}" in cmd or f"launch {app}" in cmd:
            if open_system_app(app):
                return {
                    "status": "success",
                    "message": f"Opening {app.capitalize()}.",
                    "category": "system",
                    "action": "launch_app",
                    "data": app
                }

    # 13. Open dynamic desktop folders (fuzzy match)
    if cmd.startswith("open folder ") or cmd.startswith("open "):
        folder_query = cmd.replace("open folder ", "").replace("open ", "").strip()
        matched = match_and_open_desktop_folder(folder_query)
        if matched:
            return {
                "status": "success",
                "message": f"Opening Desktop folder '{matched}'.",
                "category": "system",
                "action": "open_folder",
                "data": matched
            }

    # 14. Get system stats / time / date
    if "system status" in cmd or "battery" in cmd or "cpu usage" in cmd or "ram usage" in cmd or "pc status" in cmd:
        stats = get_system_stats()
        msg = f"Your CPU usage is {stats['cpu']}%, RAM usage is {stats['ram']}%, and battery is at {stats['battery']}%."
        if stats['charging']:
            msg += " The computer is charging."
        return {
            "status": "success",
            "message": msg,
            "category": "stats",
            "action": "system_stats",
            "data": stats
        }
        
    if "time" in cmd and "date" not in cmd:
        stats = get_system_stats()
        return {
            "status": "success",
            "message": f"The current time is {stats['time']}.",
            "category": "system",
            "action": "time"
        }
        
    if "date" in cmd:
        stats = get_system_stats()
        return {
            "status": "success",
            "message": f"Today is {stats['date']}.",
            "category": "system",
            "action": "date"
        }

    # 15. Conversational fallbacks
    conversational_replies = {
        "hello": "Hello! I am Ultra. How can I help you today?",
        "hi": "Hi there! I am Ultra. Ready for your commands.",
        "who are you": "I am Ultra, your secure voice assistant, trained to control your Windows system.",
        "how are you": "I am operating at full capacity. Thank you for asking!",
        "what is your name": "My name is Ultra."
    }
    
    for query, reply in conversational_replies.items():
        if query in cmd:
            return {
                "status": "success",
                "message": reply,
                "category": "chat",
                "action": "chat"
            }

    # Fallback response
    return {
        "status": "unrecognized",
        "message": "Command not recognized. Try 'open Google', 'search YouTube for music', 'volume 50%', 'brightness up', 'empty recycle bin', or 'close Notepad'.",
        "category": "unrecognized"
    }
