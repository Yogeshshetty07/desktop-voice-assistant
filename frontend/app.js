// State variables
let recognition = null;
let isListening = false;
let isSpeaking = false;
let isEnrolling = false;

// Auto-stop & Countdown variables
let autoStopTimer = null;
let countdownInterval = null;
let recordingSecondsLeft = 5;
let latestInterimTranscript = "";
let commandExecutedInSession = false;

// Audio Context & Recording variables
let audioCtx = null;
let micSource = null;
let processorNode = null;
let audioBuffer = []; // Sliding Float32 array of mono audio (16kHz)
const TARGET_SAMPLE_RATE = 16000;
const RECORDING_WINDOW_SEC = 5.0; // Keep last 5 seconds of audio for voice ID verification

// Calibration Wizard Variables
let enrollmentSamples = [null, null];
let activeEnrollStep = null;
let wizardMediaRecorder = null;
let wizardAudioChunks = [];
let wizardStream = null;

// HTML Elements
const micTriggerBtn = document.getElementById("mic-trigger-btn");
const micIcon = document.getElementById("mic-icon");
const assistantStateText = document.getElementById("assistant-state");
const liveTranscriptText = document.getElementById("live-transcript");
const chatFeed = document.getElementById("chat-feed");
const clearFeedBtn = document.getElementById("clear-feed-btn");

// Security Elements
const securityBadge = document.getElementById("security-badge");
const securityIcon = document.getElementById("security-icon");
const securityText = document.getElementById("security-text");
const btnEnrollWizard = document.getElementById("btn-enroll-wizard");

// Metrics elements
const cpuValue = document.getElementById("cpu-value");
const cpuProgress = document.getElementById("cpu-progress");
const ramValue = document.getElementById("ram-value");
const ramProgress = document.getElementById("ram-progress");
const batteryValue = document.getElementById("battery-value");
const batteryProgress = document.getElementById("battery-progress");
const clockTime = document.getElementById("clock-time");
const clockDate = document.getElementById("clock-date");

// Wizard Elements
const enrollmentModal = document.getElementById("enrollment-modal");
const btnCloseModal = document.getElementById("btn-close-modal");
const btnResetCalibration = document.getElementById("btn-reset-calibration");
const btnSaveCalibration = document.getElementById("btn-save-calibration");
const stepRecButtons = document.querySelectorAll(".step-rec-btn");

// Custom shortcuts form elements
const customCommandForm = document.getElementById("custom-command-form");
const customPhraseInput = document.getElementById("custom-phrase");
const customActionInput = document.getElementById("custom-action");
const customKeywordsList = document.getElementById("custom-keywords-list");

// Audio Visualizer setup
const canvas = document.getElementById("waveform-canvas");
const canvasCtx = canvas.getContext("2d");
let animationFrameId = null;

// Initialize Page
window.addEventListener("DOMContentLoaded", () => {
    initClock();
    setupCanvas();
    fetchSystemStatus();
    fetchCustomCommands();
    setupSpeechRecognition();
    setupEventHandlers();
    
    // Poll system status every 4 seconds
    setInterval(fetchSystemStatus, 4000);
});

// Setup Clock
function initClock() {
    const updateClock = () => {
        const now = new Date();
        clockTime.textContent = now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
        clockDate.textContent = now.toLocaleDateString([], { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' });
    };
    updateClock();
    setInterval(updateClock, 1000);
}

// Setup Canvas size
function setupCanvas() {
    canvas.width = canvas.parentElement.clientWidth;
    canvas.height = 130;
    
    window.addEventListener("resize", () => {
        canvas.width = canvas.parentElement.clientWidth;
    });
}

// 1. Audio Processing & Microphone Downsampling
async function initAudioCapture() {
    if (audioCtx) return; // Already initialized
    
    try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        audioCtx = new (window.AudioContext || window.webkitAudioContext)();
        micSource = audioCtx.createMediaStreamSource(stream);
        
        // 4096 buffer size, 1 input channel, 1 output channel
        processorNode = audioCtx.createScriptProcessor(4096, 1, 1);
        
        processorNode.onaudioprocess = (e) => {
            const inputData = e.inputBuffer.getChannelData(0);
            const inputSampleRate = audioCtx.sampleRate;
            
            // Downsample to 16kHz
            const downsampled = downsample(inputData, inputSampleRate, TARGET_SAMPLE_RATE);
            
            // Push to sliding buffer
            for (let i = 0; i < downsampled.length; i++) {
                audioBuffer.push(downsampled[i]);
            }
            
            // Keep sliding window size matching 5 seconds
            const maxSamples = TARGET_SAMPLE_RATE * RECORDING_WINDOW_SEC;
            if (audioBuffer.length > maxSamples) {
                audioBuffer = audioBuffer.slice(-maxSamples);
            }
            
            // Draw real-time animation waves
            if (isListening || isSpeaking) {
                drawActiveWaves(inputData);
            } else {
                drawIdleWaves();
            }
        };
        
        micSource.connect(processorNode);
        processorNode.connect(audioCtx.destination);
    } catch (err) {
        console.error("Microphone hardware connection failed:", err);
        appendSystemLog("System Error", "Could not link audio hardware. Check microphone permissions.", "error");
    }
}

// Downsampling logic (linear interpolation)
function downsample(buffer, inputSampleRate, outputSampleRate) {
    if (inputSampleRate === outputSampleRate) {
        return new Float32Array(buffer);
    }
    const ratio = inputSampleRate / outputSampleRate;
    const newLength = Math.round(buffer.length / ratio);
    const result = new Float32Array(newLength);
    let offsetResult = 0;
    let offsetBuffer = 0;
    while (offsetResult < result.length) {
        const nextOffsetBuffer = Math.round((offsetResult + 1) * ratio);
        let accum = 0, count = 0;
        for (let i = offsetBuffer; i < nextOffsetBuffer && i < buffer.length; i++) {
            accum += buffer[i];
            count++;
        }
        result[offsetResult] = count > 0 ? accum / count : 0;
        offsetResult++;
        offsetBuffer = nextOffsetBuffer;
    }
    return result;
}

// WAV encoder to PCM 16-bit WAV bytes
function encodeWav(samples, sampleRate) {
    const buffer = new ArrayBuffer(44 + samples.length * 2);
    const view = new DataView(buffer);
    
    writeString(view, 0, 'RIFF');
    view.setUint32(4, 36 + samples.length * 2, true);
    writeString(view, 8, 'WAVE');
    writeString(view, 12, 'fmt ');
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true); // PCM Format
    view.setUint16(22, 1, true); // Mono
    view.setUint32(24, sampleRate, true);
    view.setUint32(28, sampleRate * 2, true); // Byte rate
    view.setUint16(32, 2, true); // Block align
    view.setUint16(34, 16, true); // Bits per sample
    writeString(view, 36, 'data');
    view.setUint32(40, samples.length * 2, true);
    
    let offset = 44;
    for (let i = 0; i < samples.length; i++) {
        let s = Math.max(-1, Math.min(1, samples[i]));
        view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7FFF, true);
        offset += 2;
    }
    
    return new Blob([view], { type: 'audio/wav' });
}

function writeString(view, offset, string) {
    for (let i = 0; i < string.length; i++) {
        view.setUint8(offset + i, string.charCodeAt(i));
    }
}

// Convert Blob to Base64 String
function blobToBase64(blob) {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onloadend = () => resolve(reader.result);
        reader.onerror = reject;
        reader.readAsDataURL(blob);
    });
}

// 2. Speech Recognition Pipeline & 5s Auto-Stop Timers
function setupSpeechRecognition() {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
        liveTranscriptText.textContent = "Web Speech API is not supported in this browser. Please use Chrome or Edge.";
        return;
    }
    
    recognition = new SpeechRecognition();
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.lang = "en-US";
    
    recognition.onstart = () => {
        isListening = true;
        commandExecutedInSession = false;
        latestInterimTranscript = "";
        micTriggerBtn.classList.add("listening");
        
        startAutoStopTimer();
    };
    
    recognition.onresult = (e) => {
        let interimTranscript = "";
        let finalTranscript = "";
        
        for (let i = e.resultIndex; i < e.results.length; ++i) {
            if (e.results[i].isFinal) {
                finalTranscript += e.results[i][0].transcript;
            } else {
                interimTranscript += e.results[i][0].transcript;
            }
        }
        
        if (interimTranscript) {
            latestInterimTranscript = interimTranscript;
            liveTranscriptText.textContent = interimTranscript;
        }
        
        if (finalTranscript) {
            latestInterimTranscript = finalTranscript;
            liveTranscriptText.textContent = finalTranscript;
            if (!commandExecutedInSession) {
                commandExecutedInSession = true;
                stopAutoStopTimer();
                processSpeechCommand(finalTranscript);
            }
        }
    };
    
    recognition.onend = () => {
        if (!isListening) {
            micTriggerBtn.classList.remove("listening");
            assistantStateText.textContent = "Click to Activate Ultra";
        }
    };
    
    recognition.onerror = (e) => {
        console.error("Speech Recognition Error:", e);
        if (e.error === "not-allowed") {
            appendSystemLog("System Error", "Microphone access blocked by browser settings.", "error");
            toggleListening(false);
        }
    };
}

// Start 5-second recording auto-stop timer
function startAutoStopTimer() {
    stopAutoStopTimer(); // Reset any existing timer
    
    recordingSecondsLeft = 5;
    assistantStateText.textContent = `Recording... Auto-stop in ${recordingSecondsLeft}s`;
    liveTranscriptText.textContent = "Say 'open Chrome', 'take screenshot', 'open desktop assistant', or give standard command...";
    
    countdownInterval = setInterval(() => {
        recordingSecondsLeft--;
        if (recordingSecondsLeft > 0) {
            assistantStateText.textContent = `Recording... Auto-stop in ${recordingSecondsLeft}s`;
        } else {
            clearInterval(countdownInterval);
            countdownInterval = null;
        }
    }, 1000);
    
    autoStopTimer = setTimeout(() => {
        autoStopAndExecute();
    }, 5000);
}

function stopAutoStopTimer() {
    if (autoStopTimer) {
        clearTimeout(autoStopTimer);
        autoStopTimer = null;
    }
    if (countdownInterval) {
        clearInterval(countdownInterval);
        countdownInterval = null;
    }
}

// Auto-stop at 5 seconds and navigate to task
async function autoStopAndExecute() {
    stopAutoStopTimer();
    
    if (!isListening) return;
    
    // Auto-stop recording
    toggleListening(false);
    
    const candidateText = latestInterimTranscript.trim();
    if (candidateText && !commandExecutedInSession) {
        commandExecutedInSession = true;
        assistantStateText.textContent = "5s Recording Auto-Stopped. Navigating to task...";
        await processSpeechCommand(candidateText);
    } else if (!candidateText) {
        assistantStateText.textContent = "Auto-Stopped (No voice input heard)";
        liveTranscriptText.textContent = "Click mic to record again (5s max limit).";
    }
}

// Trigger Command Execution
async function processSpeechCommand(transcriptText) {
    stopAutoStopTimer();
    
    // Stop audio capture momentarily to freeze the 5s sliding buffer
    const capturedSamples = [...audioBuffer];
    
    // Indicate working status
    document.querySelector(".status-dot").className = "status-dot working";
    assistantStateText.textContent = "Processing Voice ID & Navigating Task...";
    
    // Encode raw audio to WAV
    const wavBlob = encodeWav(capturedSamples, TARGET_SAMPLE_RATE);
    const base64Audio = await blobToBase64(wavBlob);
    
    // Append user chat item to screen
    appendUserChat(transcriptText);
    
    try {
        const res = await fetch("/api/execute", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                command: transcriptText,
                audio: base64Audio
            })
        });
        
        const data = await res.json();
        handleExecutionResponse(data);
    } catch (err) {
        console.error("API execute failed:", err);
        appendSystemLog("Connection Error", "Could not reach local FastAPI server.", "error");
    } finally {
        document.querySelector(".status-dot").className = "status-dot online";
        if (!isListening) {
            assistantStateText.textContent = "Click to Activate Ultra (5s limit)";
        }
    }
}

// Handle Command Responses
function handleExecutionResponse(data) {
    if (data.status === "denied") {
        // Voice ID failed
        appendDeniedChat(data);
        speakResponse("Access denied. Speaker voice mismatch.");
    } else {
        // Success or Unrecognized
        appendSystemChat(data);
        speakResponse(data.message);
    }
}

// Text-to-Speech synthesis
function speakResponse(text, onEndCallback = null) {
    if (!window.speechSynthesis) {
        if (onEndCallback) onEndCallback();
        return;
    }
    
    // Stop any ongoing speech
    window.speechSynthesis.cancel();
    
    const utterance = new SpeechSynthesisUtterance(text);
    
    utterance.rate = 1.0;
    utterance.pitch = 1.0;
    
    const voices = window.speechSynthesis.getVoices();
    const targetVoice = voices.find(v => v.lang.includes("en-US") && v.name.includes("Google")) || 
                        voices.find(v => v.lang.includes("en-GB")) || 
                        voices[0];
    if (targetVoice) {
        utterance.voice = targetVoice;
    }
    
    utterance.onstart = () => {
        isSpeaking = true;
        micTriggerBtn.classList.add("speaking");
        assistantStateText.textContent = "Ultra is Speaking...";
    };
    
    utterance.onend = () => {
        isSpeaking = false;
        micTriggerBtn.classList.remove("speaking");
        if (isListening) {
            assistantStateText.textContent = "Ultra is Listening...";
        } else {
            assistantStateText.textContent = "Click to Activate Ultra";
        }
        if (onEndCallback) {
            onEndCallback();
        }
    };

    utterance.onerror = () => {
        if (onEndCallback) {
            onEndCallback();
        }
    };
    
    window.speechSynthesis.speak(utterance);
}


// 3. UI Events & Handlers
function setupEventHandlers() {
    // Microphone circle trigger
    micTriggerBtn.addEventListener("click", () => {
        initAudioCapture();
        if (isListening) {
            toggleListening(false);
        } else {
            toggleListening(true);
        }
    });
    
    // Clear feed
    clearFeedBtn.addEventListener("click", () => {
        chatFeed.innerHTML = "";
    });
    
    // Calibration wizard button
    btnEnrollWizard.addEventListener("click", () => {
        openWizard();
    });
    
    btnCloseModal.addEventListener("click", () => {
        closeWizard();
    });
    
    // Custom keywords shortcuts submission
    customCommandForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const phrase = customPhraseInput.value.trim();
        const action = customActionInput.value.trim();
        if (!phrase || !action) return;
        
        try {
            // Get current list
            const currentRes = await fetch("/api/custom-commands");
            const currentCmds = await currentRes.json();
            
            // Add new key-value
            currentCmds[phrase] = action;
            
            const saveRes = await fetch("/api/custom-commands", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ commands: currentCmds })
            });
            
            if (saveRes.ok) {
                customPhraseInput.value = "";
                customActionInput.value = "";
                fetchCustomCommands();
                appendSystemLog("Shortcut Created", `Voice shortcut for "${phrase}" was added.`, "success");
            }
        } catch (err) {
            console.error("Failed to save custom shortcut:", err);
        }
    });
    
    // Calibration steps
    stepRecButtons.forEach(btn => {
        btn.addEventListener("click", (e) => {
            const stepNum = parseInt(btn.getAttribute("data-step"));
            startWizardRecording(stepNum);
        });
    });
    
    btnResetCalibration.addEventListener("click", resetWizard);
    btnSaveCalibration.addEventListener("click", uploadCalibrationSamples);

    // Command Directory Modal
    const btnOpenCommands = document.getElementById("btn-open-commands");
    const btnCloseCommandsModal = document.getElementById("btn-close-commands-modal");
    const commandsModal = document.getElementById("commands-modal");
    const btnToggleListener = document.getElementById("btn-toggle-listener");

    if (btnToggleListener) {
        btnToggleListener.addEventListener("click", async () => {
            try {
                const res = await fetch("/api/listener/toggle", { method: "POST" });
                const data = await res.json();
                updateListenerButtonUI(data.is_running);
            } catch (err) {
                console.error("Failed to toggle voice listener:", err);
            }
        });
    }

    if (btnOpenCommands && commandsModal) {
        btnOpenCommands.addEventListener("click", () => {
            commandsModal.classList.add("active");
        });
    }
    if (btnCloseCommandsModal && commandsModal) {
        btnCloseCommandsModal.addEventListener("click", () => {
            commandsModal.classList.remove("active");
        });
    }
}

function updateListenerButtonUI(isRunning) {
    const btnToggleListener = document.getElementById("btn-toggle-listener");
    if (!btnToggleListener) return;
    
    if (isRunning) {
        btnToggleListener.style.borderColor = "var(--text-success)";
        btnToggleListener.style.color = "var(--text-success)";
        btnToggleListener.innerHTML = '<i class="fa-solid fa-ear-listen"></i> Voice Mode: ACTIVE';
    } else {
        btnToggleListener.style.borderColor = "var(--accent)";
        btnToggleListener.style.color = "var(--accent)";
        btnToggleListener.innerHTML = '<i class="fa-solid fa-ear-deaf"></i> Voice Mode: OFF';
    }
}

function toggleListening(state) {
    if (state) {
        isListening = true;
        if (recognition) {
            try {
                recognition.start();
            } catch (err) {
                // Ignore if already running
            }
        }
    } else {
        isListening = false;
        if (recognition) {
            recognition.stop();
        }
        micTriggerBtn.classList.remove("listening");
        assistantStateText.textContent = "Click to Activate Ultra";
    }
}

// 4. API communication helpers
async function fetchSystemStatus() {
    try {
        const res = await fetch("/api/status");
        if (!res.ok) return;
        const data = await res.json();
        
        // Update stats
        cpuValue.textContent = `${data.stats.cpu}%`;
        cpuProgress.style.width = `${data.stats.cpu}%`;
        ramValue.textContent = `${data.stats.ram}%`;
        ramProgress.style.width = `${data.stats.ram}%`;
        batteryValue.textContent = `${data.stats.battery}%`;
        batteryProgress.style.width = `${data.stats.battery}%`;
        
        // Update security lock state
        if (data.voice_enrolled) {
            securityBadge.className = "badge authorized";
            securityIcon.className = "fa-solid fa-shield-halved";
            securityText.textContent = "Voice ID Secured";
            btnEnrollWizard.innerHTML = '<i class="fa-solid fa-arrows-spin"></i> Recalibrate Voice ID';
        } else {
            securityBadge.className = "badge unauthorized";
            securityIcon.className = "fa-solid fa-lock-open";
            securityText.textContent = "Voice ID: Uncalibrated";
            btnEnrollWizard.innerHTML = '<i class="fa-solid fa-key"></i> Calibrate Voice ID';
        }

        if (data.listener_running !== undefined) {
            updateListenerButtonUI(data.listener_running);
        }
    } catch (err) {
        console.warn("Failed to contact FastAPI backend metrics.");
    }
}

async function fetchCustomCommands() {
    try {
        const res = await fetch("/api/custom-commands");
        if (!res.ok) return;
        const data = await res.json();
        
        customKeywordsList.innerHTML = "";
        
        Object.entries(data).forEach(([phrase, action]) => {
            const item = document.createElement("div");
            item.className = "keyword-item";
            
            const info = document.createElement("div");
            info.className = "keyword-info";
            
            const nameSpan = document.createElement("span");
            nameSpan.className = "keyword-name";
            nameSpan.textContent = `"${phrase}"`;
            
            const actionSpan = document.createElement("span");
            actionSpan.className = "keyword-action";
            actionSpan.textContent = action;
            actionSpan.title = action;
            
            info.appendChild(nameSpan);
            info.appendChild(actionSpan);
            
            const delBtn = document.createElement("button");
            delBtn.className = "btn-delete-keyword";
            delBtn.innerHTML = '<i class="fa-solid fa-trash"></i>';
            delBtn.addEventListener("click", () => deleteCustomCommand(phrase));
            
            item.appendChild(info);
            item.appendChild(delBtn);
            customKeywordsList.appendChild(item);
        });
    } catch (err) {
        console.error("Failed to load custom commands:", err);
    }
}

async function deleteCustomCommand(phrase) {
    try {
        const currentRes = await fetch("/api/custom-commands");
        const currentCmds = await currentRes.json();
        
        delete currentCmds[phrase];
        
        const saveRes = await fetch("/api/custom-commands", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ commands: currentCmds })
        });
        
        if (saveRes.ok) {
            fetchCustomCommands();
            appendSystemLog("Shortcut Deleted", `Keyword "${phrase}" removed.`, "warning");
        }
    } catch (err) {
        console.error("Failed to delete custom shortcut:", err);
    }
}

// Chat UI Appenders
function appendUserChat(text) {
    const msg = document.createElement("div");
    msg.className = "chat-message user";
    msg.innerHTML = `
        <div class="chat-sender">
            <span class="sender-name">User</span>
            <span class="badge badge-user">Audio Feed</span>
        </div>
        <div class="chat-text">${escapeHtml(text)}</div>
    `;
    chatFeed.appendChild(msg);
    scrollChat();
}

function appendSystemChat(data) {
    const msg = document.createElement("div");
    msg.className = "chat-message system";
    
    // Voice ID details string if available
    let securityMeta = "";
    if (data.enrolled) {
        securityMeta = `<span class="badge badge-voice-verified" title="MFCC Distance: ${data.distance} / Threshold: ${data.threshold}">
            <i class="fa-solid fa-fingerprint"></i> Voice Match (${data.distance})
        </span>`;
    } else {
        securityMeta = `<span class="badge badge-system"><i class="fa-solid fa-circle-exclamation"></i> Unsecured Mode</span>`;
    }
    
    let textContent = escapeHtml(data.message);
    
    // If it's a screenshot, display the image directly in the chat!
    if (data.action === "screenshot" && data.data) {
        textContent += `<br><img src="${data.data}" class="screenshot-preview" onclick="window.open('${data.data}', '_blank')">`;
    }
    
    msg.innerHTML = `
        <div class="chat-sender">
            <span class="sender-name">Ultra</span>
            ${securityMeta}
        </div>
        <div class="chat-text">${textContent}</div>
    `;
    chatFeed.appendChild(msg);
    scrollChat();
}

function appendDeniedChat(data) {
    const msg = document.createElement("div");
    msg.className = "chat-message denied";
    msg.innerHTML = `
        <div class="chat-sender">
            <span class="sender-name">Security Shield</span>
            <span class="badge badge-voice-failed" title="Distance: ${data.distance} / Threshold: ${data.threshold}">
                <i class="fa-solid fa-triangle-exclamation"></i> Voice Mismatch (${data.distance})
            </span>
        </div>
        <div class="chat-text">${escapeHtml(data.message)}</div>
    `;
    chatFeed.appendChild(msg);
    scrollChat();
}

function appendSystemLog(title, desc, type="system") {
    const msg = document.createElement("div");
    msg.className = "chat-message system";
    
    let colorClass = "badge-system";
    if (type === "success") colorClass = "badge-voice-verified";
    if (type === "error" || type === "warning") colorClass = "badge-voice-failed";
    
    msg.innerHTML = `
        <div class="chat-sender">
            <span class="sender-name">${escapeHtml(title)}</span>
            <span class="badge ${colorClass}">Notify</span>
        </div>
        <div class="chat-text">${escapeHtml(desc)}</div>
    `;
    chatFeed.appendChild(msg);
    scrollChat();
}

function scrollChat() {
    chatFeed.scrollTop = chatFeed.scrollHeight;
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.innerText = text;
    return div.innerHTML;
}

// 5. Voice ID calibration step-by-step
function openWizard() {
    toggleListening(false); // Stop main listening
    enrollmentModal.classList.add("active");
    resetWizard();
}

function closeWizard() {
    enrollmentModal.classList.remove("active");
    // Stop recording streams if active
    if (wizardStream) {
        wizardStream.getTracks().forEach(t => t.stop());
    }
}

function resetWizard() {
    enrollmentSamples = [null, null];
    activeEnrollStep = null;
    wizardAudioChunks = [];
    
    // Reset wizard cards styling
    document.getElementById("step-1").className = "step-card active";
    document.getElementById("step-2").className = "step-card lock-step";
    
    document.getElementById("step-status-1").textContent = "Ready to record";
    document.getElementById("step-status-2").textContent = "Locked";
    
    // Reset buttons
    document.querySelector('[data-step="1"]').disabled = false;
    document.querySelector('[data-step="2"]').disabled = true;
    
    document.querySelector('[data-step="1"]').innerHTML = '<i class="fa-solid fa-microphone"></i>';
    document.querySelector('[data-step="2"]').innerHTML = '<i class="fa-solid fa-microphone"></i>';
    
    btnSaveCalibration.disabled = true;
}

async function startWizardRecording(stepNum) {
    const btn = document.querySelector(`[data-step="${stepNum}"]`);
    const statusText = document.getElementById(`step-status-${stepNum}`);
    
    if (activeEnrollStep !== null) return; // Already recording
    
    // Start recording
    activeEnrollStep = stepNum;
    wizardAudioChunks = [];
    btn.classList.add("recording");
    btn.innerHTML = '<i class="fa-solid fa-circle-stop"></i>';
    btn.disabled = true;
    statusText.textContent = "🎙️ Speak 'Ultra' now... (5s)";
    
    try {
        wizardStream = await navigator.mediaDevices.getUserMedia({ audio: true });
        
        const wizardCtx = new (window.AudioContext || window.webkitAudioContext)();
        const wizardSource = wizardCtx.createMediaStreamSource(wizardStream);
        const wizardProcessor = wizardCtx.createScriptProcessor(4096, 1, 1);
        let sampleData = [];
        
        wizardProcessor.onaudioprocess = (e) => {
            const input = e.inputBuffer.getChannelData(0);
            const downsampled = downsample(input, wizardCtx.sampleRate, TARGET_SAMPLE_RATE);
            for (let i = 0; i < downsampled.length; i++) {
                sampleData.push(downsampled[i]);
            }
        };
        
        wizardSource.connect(wizardProcessor);
        wizardProcessor.connect(wizardCtx.destination);
        
        // Visual countdown
        let countdown = 5;
        const wizardCountdownInterval = setInterval(() => {
            countdown--;
            if (countdown > 0) {
                statusText.textContent = `🎙️ Recording... (${countdown}s)`;
            } else {
                clearInterval(wizardCountdownInterval);
            }
        }, 1000);
        
        // Auto-stop after 5.0 seconds
        setTimeout(() => {
            clearInterval(wizardCountdownInterval);
            if (wizardStream) {
                wizardStream.getTracks().forEach(track => track.stop());
            }
            wizardProcessor.disconnect();
            wizardSource.disconnect();
            wizardCtx.close();
            
            btn.classList.remove("recording");
            btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i>';
            statusText.textContent = "Processing sample...";
            
            // WAV Encode
            const wavBlob = encodeWav(sampleData, TARGET_SAMPLE_RATE);
            saveCalibrationStep(stepNum, wavBlob);
        }, 5000);
        
    } catch (err) {
        console.error("Mic access denied for calibration:", err);
        statusText.textContent = "⚠️ Microphone Error - Check Permissions";
        btn.classList.remove("recording");
        btn.innerHTML = '<i class="fa-solid fa-microphone"></i>';
        btn.disabled = false;
        activeEnrollStep = null;
    }
}

async function saveCalibrationStep(stepNum, wavBlob) {
    const base64 = await blobToBase64(wavBlob);
    enrollmentSamples[stepNum - 1] = base64;
    
    const card = document.getElementById(`step-${stepNum}`);
    const statusText = document.getElementById(`step-status-${stepNum}`);
    const btn = document.querySelector(`[data-step="${stepNum}"]`);
    
    card.className = "step-card completed";
    statusText.textContent = "Sample Captured ✅";
    btn.disabled = true;
    btn.innerHTML = '<i class="fa-solid fa-circle-check" style="color: var(--text-success)"></i>';
    
    activeEnrollStep = null;
    
    // Unlock next step
    if (stepNum < 2) {
        const nextStep = stepNum + 1;
        const nextCard = document.getElementById(`step-${nextStep}`);
        const nextStatus = document.getElementById(`step-status-${nextStep}`);
        const nextBtn = document.querySelector(`[data-step="${nextStep}"]`);
        
        nextCard.className = "step-card active";
        nextStatus.textContent = "Ready to record";
        nextBtn.disabled = false;
    } else {
        // All steps completed, enable Save
        btnSaveCalibration.disabled = false;
    }
}

async function uploadCalibrationSamples() {
    btnSaveCalibration.disabled = true;
    btnSaveCalibration.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Saving Voice Profile...';
    
    try {
        const res = await fetch("/api/enroll", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                samples: enrollmentSamples
            })
        });
        
        if (res.ok) {
            const data = await res.json();
            appendSystemLog("Voice ID Calibrated", `Enrollment complete! Rejection threshold set to: ${data.threshold.toFixed(2)}`, "success");
            closeWizard();
            fetchSystemStatus(); // Update badge
        } else {
            const err = await res.json();
            alert("Enrollment failed: " + err.detail);
            btnSaveCalibration.disabled = false;
            btnSaveCalibration.innerHTML = '<i class="fa-solid fa-floppy-disk"></i> Register Voice Print';
        }
    } catch (err) {
        console.error("API enroll post error:", err);
        alert("Could not reach local server to save calibration.");
        btnSaveCalibration.disabled = false;
        btnSaveCalibration.innerHTML = '<i class="fa-solid fa-floppy-disk"></i> Register Voice Print';
    }
}

// 6. Waves Canvas Animation Visualizer
function drawIdleWaves() {
    canvasCtx.clearRect(0, 0, canvas.width, canvas.height);
    canvasCtx.beginPath();
    canvasCtx.strokeStyle = 'rgba(42, 161, 152, 0.35)'; // Solarized Cyan
    canvasCtx.lineWidth = 2;
    
    const mid = canvas.height / 2;
    canvasCtx.moveTo(0, mid);
    
    // Draw simple flat line with tiny noise
    for (let x = 0; x < canvas.width; x++) {
        const y = mid + Math.sin(x * 0.03 + Date.now() * 0.005) * 1.5;
        canvasCtx.lineTo(x, y);
    }
    canvasCtx.stroke();
}

function drawActiveWaves(audioFrameData) {
    canvasCtx.clearRect(0, 0, canvas.width, canvas.height);
    
    const waveCount = 3;
    const colors = [
        isSpeaking ? 'rgba(211, 54, 130, 0.85)' : 'rgba(42, 161, 152, 0.85)', // Solarized Magenta / Solarized Cyan
        'rgba(181, 137, 0, 0.55)', // Solarized Yellow
        'rgba(38, 139, 210, 0.25)' // Solarized Blue
    ];
    
    const mid = canvas.height / 2;
    
    for (let w = 0; w < waveCount; w++) {
        canvasCtx.beginPath();
        canvasCtx.strokeStyle = colors[w];
        canvasCtx.lineWidth = w === 0 ? 3 : 1.5;
        canvasCtx.moveTo(0, mid);
        
        const frequencyScale = 0.05 + w * 0.02;
        const speed = Date.now() * (0.006 + w * 0.002);
        const amplitudeFactor = w === 0 ? 35 : (w === 1 ? 20 : 10);
        
        for (let x = 0; x < canvas.width; x++) {
            // Sample input index matching coordinate
            const sampleIdx = Math.floor((x / canvas.width) * audioFrameData.length);
            const val = audioFrameData[sampleIdx] || 0;
            
            // Draw sinusoidal wave modulating by microphone amplitude
            const y = mid + Math.sin(x * frequencyScale + speed) * (val * amplitudeFactor + Math.abs(val) * 10);
            canvasCtx.lineTo(x, y);
        }
        canvasCtx.stroke();
    }
}
