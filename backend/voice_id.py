import os
import io
import json
import wave
import numpy as np

# Path to save/load voice profile
PROFILE_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "voice_profile.json")

def extract_mfcc(audio_bytes):
    """
    Extracts L2-normalized MFCC features from raw WAV audio bytes.
    Returns:
        np.ndarray: Normalized feature vector (shape: (24,)) combining mean and 
                    std dev of MFCC coefficients 1-12 across active frames.
    """
    # 1. Load WAV from bytes using wave module
    f = wave.open(io.BytesIO(audio_bytes), "rb")
    params = f.getparams()
    nchannels, sampwidth, framerate, nframes = params[:4]
    raw_data = f.readframes(nframes)
    f.close()

    if len(raw_data) == 0:
        # Fallback dummy zero vector if empty audio
        return np.zeros(24, dtype=np.float32)

    # Convert bytes to numpy float array
    if sampwidth == 1:
        signal = np.frombuffer(raw_data, dtype=np.uint8).astype(np.float32)
        signal = (signal - 128.0) / 128.0
    elif sampwidth == 2:
        signal = np.frombuffer(raw_data, dtype=np.int16).astype(np.float32)
        signal = signal / 32768.0
    else:
        raise ValueError(f"Unsupported sample width: {sampwidth}")

    # Convert stereo to mono
    if nchannels == 2:
        signal = signal.reshape(-1, 2).mean(axis=1)

    # 2. Pre-emphasis
    signal = np.append(signal[0], signal[1:] - 0.97 * signal[:-1])

    # 3. Framing (25ms frame size, 10ms frame step)
    frame_len_s = 0.025
    frame_step_s = 0.010
    frame_length = int(round(frame_len_s * framerate))
    frame_step = int(round(frame_step_s * framerate))
    signal_len = len(signal)

    if signal_len <= frame_length:
        num_frames = 1
    else:
        num_frames = 1 + int(np.ceil((signal_len - frame_length) / frame_step))

    pad_signal_len = num_frames * frame_step + frame_length
    pad_signal = np.append(signal, np.zeros(pad_signal_len - signal_len))

    # Index matrix for framing
    indices = np.tile(np.arange(0, frame_length), (num_frames, 1)) + \
              np.tile(np.arange(0, num_frames * frame_step, frame_step), (frame_length, 1)).T
    frames = pad_signal[indices.astype(np.int32)]

    # 4. Windowing (Hamming)
    frames = frames * np.hamming(frame_length)

    # 5. Power Spectrum (FFT)
    nfft = 512
    mag_frames = np.absolute(np.fft.rfft(frames, nfft))
    pow_frames = ((1.0 / nfft) * (mag_frames ** 2))

    # 6. Mel Filterbank (26 filters)
    low_mel = 1127.0 * np.log(1.0 + 0 / 700.0)
    high_mel = 1127.0 * np.log(1.0 + (framerate / 2) / 700.0)
    mel_points = np.linspace(low_mel, high_mel, 28)  # 26 filters + 2 boundaries
    hz_points = 700.0 * (np.exp(mel_points / 1127.0) - 1.0)
    bins = np.floor((nfft + 1) * hz_points / framerate).astype(np.int32)

    fbank = np.zeros((26, int(nfft / 2 + 1)))
    for m in range(1, 27):
        f_m_minus = bins[m - 1]
        f_m = bins[m]
        f_m_plus = bins[m + 1]

        for k in range(f_m_minus, f_m):
            if f_m != f_m_minus:
                fbank[m - 1, k] = (k - f_m_minus) / (f_m - f_m_minus)
        for k in range(f_m, f_m_plus):
            if f_m_plus != f_m:
                fbank[m - 1, k] = (f_m_plus - k) / (f_m_plus - f_m)

    # Filterbank energies
    filter_energies = np.dot(pow_frames, fbank.T)
    filter_energies = np.where(filter_energies == 0, np.finfo(float).eps, filter_energies)
    log_filter_energies = np.log(filter_energies)

    # 7. Discrete Cosine Transform (DCT-II)
    num_ceps = 13
    num_filters = 26
    dct_matrix = np.zeros((num_filters, num_ceps))
    for k in range(num_ceps):
        for n in range(num_filters):
            dct_matrix[n, k] = np.cos(np.pi * k * (2 * n + 1) / (2.0 * num_filters))
    
    cepstra = np.dot(log_filter_energies, dct_matrix) * 2.0

    # 8. Voice Activity Detection (VAD)
    frame_energies = np.sum(frames ** 2, axis=1)
    frame_energies = np.where(frame_energies == 0, np.finfo(float).eps, frame_energies)
    frame_energies_db = 10 * np.log10(frame_energies)
    
    max_energy_db = np.max(frame_energies_db)
    active_mask = frame_energies_db > (max_energy_db - 22) # 22dB dynamic voice threshold
    
    active_cepstra = cepstra[active_mask]
    if len(active_cepstra) < 3:
        active_cepstra = cepstra

    # Take coefficients 1 to 12
    mfcc_coeffs = active_cepstra[:, 1:13]

    # 9. Extract mean and std dev to form 24-D feature vector
    mean_vector = np.mean(mfcc_coeffs, axis=0)
    std_vector = np.std(mfcc_coeffs, axis=0)
    
    feature_vector = np.concatenate([mean_vector, std_vector]).astype(np.float32)
    
    # 10. Apply L2 normalization to bound feature vector onto unit sphere
    norm = np.linalg.norm(feature_vector)
    if norm > 1e-10:
        feature_vector = feature_vector / norm
        
    return feature_vector

def enroll_voice(wav_samples):
    """
    Enrolls the speaker using WAV audio samples.
    Calculates L2-normalized voice print template and adaptive threshold.
    """
    features = []
    for sample in wav_samples:
        feat = extract_mfcc(sample)
        features.append(feat)

    features = np.array(features) # Shape: (N, 24)
    
    # Calculate template (mean feature vector) and L2 normalize
    template = np.mean(features, axis=0)
    norm = np.linalg.norm(template)
    if norm > 1e-10:
        template = template / norm

    # Compute distance and cosine similarity between enrollment samples
    internal_dist = np.linalg.norm(features[0] - features[1])
    cos_sim = float(np.dot(features[0], features[1]))
    
    # Set adaptive threshold bounded in unit sphere metric space (0.0 - 2.0)
    threshold = max(internal_dist * 2.2, 0.55)
    threshold = min(threshold, 0.75)

    profile = {
        "enrolled": True,
        "template": template.tolist(),
        "threshold": float(threshold),
        "cosine_baseline": float(cos_sim)
    }

    with open(PROFILE_PATH, "w") as f:
        json.dump(profile, f, indent=2)

    return {
        "status": "success",
        "threshold": float(threshold),
        "max_internal_variance": float(internal_dist),
        "cosine_similarity": float(cos_sim)
    }

def verify_voice(audio_bytes):
    """
    Verifies if the audio bytes match the enrolled speaker profile.
    Returns:
        dict: containing verification status, calculated distance, and threshold.
    """
    if not os.path.exists(PROFILE_PATH):
        return {
            "verified": True,
            "distance": 0.0,
            "threshold": 0.0,
            "enrolled": False
        }

    try:
        with open(PROFILE_PATH, "r") as f:
            profile = json.load(f)
    except Exception:
        return {
            "verified": True,
            "distance": 0.0,
            "threshold": 0.0,
            "enrolled": False
        }

    if not profile.get("enrolled", False):
        return {
            "verified": True,
            "distance": 0.0,
            "threshold": 0.0,
            "enrolled": False
        }

    # Extract L2-normalized query features
    query_features = extract_mfcc(audio_bytes)
    template = np.array(profile["template"])
    
    # Normalize template if old un-normalized profile was loaded
    template_norm = np.linalg.norm(template)
    if template_norm > 1.5:
        template = template / template_norm

    threshold = profile["threshold"]
    if threshold > 2.0:
        threshold = 0.65 # Fallback to normalized threshold scale if old profile present
        
    cosine_baseline = profile.get("cosine_baseline", 0.75)

    # Calculate Euclidean distance and Cosine similarity
    distance = float(np.linalg.norm(query_features - template))
    cos_sim = float(np.dot(query_features, template))
    
    # Speaker verification logic:
    # Passes if Euclidean distance is within adaptive threshold OR cosine similarity >= 0.50
    euclidean_pass = distance <= threshold
    cosine_pass = cos_sim >= max(cosine_baseline * 0.6, 0.50)
    
    verified = euclidean_pass or cosine_pass
    
    # Round for clean UI display
    distance_rounded = round(distance, 3)
    threshold_rounded = round(float(threshold), 3)

    return {
        "verified": verified,
        "distance": distance_rounded,
        "threshold": threshold_rounded,
        "enrolled": True,
        "cosine_similarity": round(cos_sim, 3)
    }

