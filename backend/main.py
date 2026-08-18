import os
import base64
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import List, Dict

from backend.voice_id import enroll_voice, verify_voice, PROFILE_PATH
from backend.commands import parse_and_execute, get_system_stats, get_desktop_folders, load_custom_commands, save_custom_commands
from backend.listener import listener_instance
from backend.tts import speak
from backend.notification import show_notification

app = FastAPI(title="Ultra Desktop Voice Assistant API")

# Configure CORS for local development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
async def startup_event():
    """Starts the continuous background voice listener when FastAPI app starts."""
    try:
        listener_instance.start()
        show_notification("Ultra Voice Assistant", "System-wide background voice mode ACTIVE. Say 'Ultra' on any screen!")
    except Exception as e:
        print(f"[ULTRA Startup Listener Error] {e}")

@app.on_event("shutdown")
async def shutdown_event():
    """Stops the background voice listener gracefully."""
    try:
        listener_instance.stop()
    except Exception as e:
        print(f"[ULTRA Shutdown Listener Error] {e}")

# Request Models
class EnrollRequest(BaseModel):
    samples: List[str] # List of Base64-encoded WAV samples

class ExecuteRequest(BaseModel):
    command: str
    audio: str # Base64-encoded WAV audio sample of the command

class CustomCommandsRequest(BaseModel):
    commands: Dict[str, str]

# API Endpoints
@app.post("/api/enroll")
async def api_enroll(payload: EnrollRequest):
    if len(payload.samples) < 2:
        raise HTTPException(status_code=400, detail="At least 2 voice samples are required for enrollment.")
    
    try:
        wav_samples = []
        for s in payload.samples:
            if "," in s:
                s = s.split(",")[1]
            wav_samples.append(base64.b64decode(s))
        
        result = enroll_voice(wav_samples)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Enrollment failed: {str(e)}")

@app.post("/api/execute")
async def api_execute(payload: ExecuteRequest):
    try:
        # 1. Decode WAV bytes
        audio_str = payload.audio
        if "," in audio_str:
            audio_str = audio_str.split(",")[1]
        audio_bytes = base64.b64decode(audio_str)
        
        # 2. Perform Voice ID Verification
        verify_result = verify_voice(audio_bytes)
        
        # 3. If Voice ID fails and profile is enrolled, reject the action
        if verify_result.get("enrolled", False) and not verify_result.get("verified", False):
            msg = "Access denied. Speaker voice print does not match the enrolled profile."
            speak(msg)
            show_notification("Ultra Security", msg)
            return {
                "status": "denied",
                "message": msg,
                "verified": False,
                "distance": verify_result["distance"],
                "threshold": verify_result["threshold"],
                "category": "security"
            }
            
        # 4. If voice print is verified (or voice enrollment not completed yet), execute command
        execution_result = parse_and_execute(payload.command)
        
        # Speak response & show desktop notification
        msg = execution_result.get("message", "")
        if msg:
            speak(msg)
            show_notification("Ultra Assistant", msg)
        
        # Append verification metadata
        execution_result["verified"] = verify_result["verified"]
        execution_result["distance"] = verify_result["distance"]
        execution_result["threshold"] = verify_result["threshold"]
        execution_result["enrolled"] = verify_result["enrolled"]
        
        return execution_result
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Command execution error: {str(e)}")

@app.get("/api/listener/status")
async def get_listener_status():
    return {
        "is_running": listener_instance.is_running,
        "status": listener_instance.last_status
    }

@app.post("/api/listener/toggle")
async def toggle_listener():
    if listener_instance.is_running:
        listener_instance.stop()
        msg = "Background system-wide voice listening turned OFF."
        show_notification("Ultra Assistant", msg)
        speak(msg)
    else:
        listener_instance.start()
        msg = "Background system-wide voice listening turned ON. Say 'Ultra' on any screen!"
        show_notification("Ultra Assistant", msg)
        speak(msg)
        
    return {
        "is_running": listener_instance.is_running,
        "status": listener_instance.last_status
    }

@app.get("/api/status")
async def api_status():
    try:
        stats = get_system_stats()
        folders = get_desktop_folders()
        enrolled = os.path.exists(PROFILE_PATH)
        
        return {
            "stats": stats,
            "desktop_folders": folders,
            "voice_enrolled": enrolled,
            "listener_running": listener_instance.is_running
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch system status: {str(e)}")

@app.get("/api/custom-commands")
async def api_get_custom_commands():
    return load_custom_commands()

@app.post("/api/custom-commands")
async def api_post_custom_commands(payload: CustomCommandsRequest):
    try:
        save_custom_commands(payload.commands)
        return {"status": "success", "message": "Custom commands updated."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save custom commands: {str(e)}")

# Mount static frontend files
frontend_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend")
os.makedirs(frontend_dir, exist_ok=True)
app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")

if __name__ == "__main__":
    import uvicorn
    print("\n[ULTRA] Starting FastAPI server at http://127.0.0.1:8000")
    print("[ULTRA] System-Wide Always-On Voice Listener is ACTIVE.")
    print("[ULTRA] Simply say 'Ultra' on ANY screen or application to execute commands!")
    print("[ULTRA] Open your browser to http://localhost:8000 for the dashboard control panel.\n")
    uvicorn.run("backend.main:app", host="127.0.0.1", port=8000, reload=True)
