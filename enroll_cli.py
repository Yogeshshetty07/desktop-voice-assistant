import os
import subprocess
import time
import sys

# Ensure backend package can be imported
sys.path.append(os.path.dirname(__file__))

from backend.voice_id import enroll_voice

def record_sample(filename, duration=2.5):
    """
    Records audio from the default Windows microphone for a set duration
    using native winmm.dll via PowerShell (zero external python packages required).
    """
    # Simply use the local relative filename. MCI will save it to the current working directory,
    # avoiding space-parsing bugs with absolute paths (e.g. user paths with spaces).
    ps_script = f"""
    $code = @"
    using System;
    using System.Runtime.InteropServices;
    public class Winmm {{
        [DllImport("winmm.dll", EntryPoint = "mciSendStringA", CharSet = CharSet.Ansi)]
        public static extern int mciSendString(string lpstrCommand, System.Text.StringBuilder lpstrReturnString, int uReturnLength, IntPtr hwndCallback);
    }}
    "@
    Add-Type -TypeDefinition $code -ErrorAction SilentlyContinue
    
    [Winmm]::mciSendString("open new type waveaudio alias recsound", $null, 0, 0)
    [Winmm]::mciSendString("record recsound", $null, 0, 0)
    Start-Sleep -Seconds {duration}
    [Winmm]::mciSendString("save recsound {filename}", $null, 0, 0)
    [Winmm]::mciSendString("close recsound", $null, 0, 0)
    """
    
    # Run the PowerShell command
    subprocess.run(["powershell", "-Command", ps_script], capture_output=True)

def main():
    print("======================================================")
    print("          ULTRA VOICE ID CLI CALIBRATION TOOL")
    print("======================================================")
    print("This utility records your voice 3 times using Windows Native Audio.")
    print("When prompted, say the wake word 'Ultra' clearly.")
    print("======================================================")
    
    samples_bytes = []
    prompts = ["Hey Ultra", "Ultra open Chrome"]
    
    for i in range(1, 3):
        input(f"\n[Sample {i}/2] Press [ENTER] and say '{prompts[i-1]}' immediately... ")
        print("Recording... Speak now!")
        
        filename = f"temp_enroll_{i}.wav"
        record_sample(filename, duration=2.5)
        print("Recording finished.")
        
        if not os.path.exists(filename) or os.path.getsize(filename) < 1000:
            print("[ERROR] Recording failed or microphone is inactive. Let's restart.")
            cleanup_temps()
            sys.exit(1)
            
        with open(filename, "rb") as f:
            samples_bytes.append(f.read())
            
    cleanup_temps()
            
    print("\n[INFO] Processing voice features...")
    try:
        result = enroll_voice(samples_bytes)
        print("\n" + "=" * 54)
        print("🎉 SUCCESS: VOICE ID PROFILE GENERATED!")
        print(f"  - Rejection Threshold: {result['threshold']:.3f}")
        print(f"  - Voice Consistency Score: {result['max_internal_variance']:.3f}")
        print("=" * 54)
        print("\nYour Voice ID is now calibrated. Refresh the web dashboard to see it active!")
    except Exception as e:
        print(f"\n[FAIL] Registration failed: {e}")

def cleanup_temps():
    for i in range(1, 4):
        filename = f"temp_enroll_{i}.wav"
        if os.path.exists(filename):
            try:
                os.remove(filename)
            except Exception:
                pass

if __name__ == "__main__":
    main()
