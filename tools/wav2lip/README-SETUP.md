# Realistic talking avatar — one-time setup (Wav2Lip, on-device)

The "🎭 Talk Live (realistic)" button lip-syncs an uploaded **family photo** to
Pip's voice. It runs **entirely on this computer** — the photo never leaves the
machine. It uses its **own isolated Python venv** here under `tools/wav2lip/` so
it can never disturb the app's numpy 2.x / mediapipe / camera (same isolation
pattern as `tools/sadtalker/`).

Until this is installed, the app shows *"Realistic-avatar helper isn't installed
yet"* and everything else keeps working. Nothing here is required to run the app.

## Why Wav2Lip (and not SadTalker) for the live avatar
This machine has an Intel Iris Xe iGPU (no CUDA). SadTalker's face renderer uses
3D convolutions the iGPU can't run, so it's ~5 min **per second** of speech — a
keepsake renderer, not "live". Wav2Lip is 2D only, so it runs meaningfully faster
on the CPU: a short line renders in about a minute or two. Keep lines short.

## Layout the app expects
```
tools/wav2lip/
  venv/Scripts/python.exe          <- isolated interpreter (created below)
  Wav2Lip/                         <- the Wav2Lip source repo
    inference.py
    checkpoints/wav2lip.pth        <- the lip-sync model weights
    face_detection/detection/sfd/s3fd.pth   <- face-detector weights
  bin/                             <- (optional) ffmpeg.exe; else the one in
                                      tools/sadtalker/bin is reused automatically
```

## Install (Windows, PowerShell) — run from the repo root
```powershell
cd "tools\wav2lip"

# 1) Get the source
git clone https://github.com/Rudrabha/Wav2Lip.git

# 2) Isolated venv on Python 3.10/3.11 (CPU torch — no CUDA needed)
py -3.11 -m venv venv
.\venv\Scripts\python.exe -m pip install --upgrade pip
.\venv\Scripts\python.exe -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
.\venv\Scripts\python.exe -m pip install numpy==1.23.5 opencv-python librosa==0.9.2 tqdm numba
# (Wav2Lip pins are old; this CPU set is known to import. If librosa/numba
#  complain, `pip install "numba>=0.56" "llvmlite>=0.39"`.)

# 3) Model weights -> Wav2Lip\checkpoints\wav2lip.pth
#    Wav2Lip checkpoints are hosted by the authors; download `wav2lip.pth`
#    (the plain, non-GAN model is fine and a little steadier) and place it at:
#        Wav2Lip\checkpoints\wav2lip.pth
#    Also place the face-detector weights `s3fd.pth` at:
#        Wav2Lip\face_detection\detection\sfd\s3fd.pth
#    (See the Wav2Lip README "Getting the weights" section for the current links.)

# 4) ffmpeg: either drop ffmpeg.exe in tools\wav2lip\bin, or do nothing —
#    the app automatically reuses tools\sadtalker\bin\ffmpeg.exe if present.
```

## Verify
```powershell
python -c "from pip_classroom import live_avatar; print(live_avatar.available())"
# -> (True, 'ready')
```
Then in the app: **Choose Helper → 🎭 Talk Live (realistic)** — pick a face,
type a few words, and it renders + plays the lip-synced clip. Turn the feature on
in **⚙️ Settings → Realistic talking avatar** (it's off by default).

## Notes
- **Privacy:** the photo, the audio, and the rendered video all stay on this
  machine. This helper makes **no** network calls once the weights are in place.
- **Speed:** CPU-bound. A few words ≈ 1–2 min. It is not instant frame-by-frame
  live; it renders a short clip per spoken line.
- The command the app runs (see `pip_classroom/live_avatar.py`):
  `python inference.py --checkpoint_path checkpoints/wav2lip.pth --face <photo>
   --audio <line.wav> --outfile result.mp4 --nosmooth`
