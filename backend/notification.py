import subprocess
import threading

def show_notification(title: str, message: str):
    """
    Displays a Windows Desktop Toast Notification in a background thread.
    Non-blocking so it never slows down audio or command execution.
    """
    def _display():
        try:
            # Escape single quotes for PowerShell
            clean_title = title.replace("'", "''").replace('"', '`"')
            clean_msg = message.replace("'", "''").replace('"', '`"')
            
            ps_script = f"""
            [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
            [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
            
            $template = @"
            <toast duration="short">
                <visual>
                    <binding template="ToastGeneric">
                        <text id="1">{clean_title}</text>
                        <text id="2">{clean_msg}</text>
                    </binding>
                </visual>
            </toast>
"@
            $xml = New-Object Windows.Data.Xml.Dom.XmlDocument
            $xml.LoadXml($template)
            $toast = [Windows.UI.Notifications.ToastNotification]::new($xml)
            $notifier = [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("Ultra Desktop Assistant")
            $notifier.Show($toast)
            """
            
            subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
                capture_output=True,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
        except Exception as e:
            print(f"[Notification Error] {e}")

    thread = threading.Thread(target=_display, daemon=True)
    thread.start()
