# Personal AI

A desktop chat app powered by **NVIDIA's free API**. On first launch it asks for
your NVIDIA API key, saves it locally, then works as a full chat box. You can chat,
**upload files**, and ask for replies as **images** or **video**.

> Personal project — not affiliated with any company.

---

## Features

- **Chat** — streaming replies. Default model **Llama 3.1 8B**; switch to any
  NVIDIA-hosted model in Settings.
- **File upload (📎)** — attach **PDF, text, code, CSV** (read as context) or
  **images** (sent to a vision model so the AI can "see" them).
- **Image replies (🖼)** — switch to *Image* mode and describe a picture; it's
  generated with FLUX / Stable Diffusion.
- **Video replies (🎬)** — *experimental* text-to-video via **NVIDIA Cosmos**
  (see the caveat below).
- Custom app **name and icon** baked into the `.exe`.

---

## Step 1 — Get your free NVIDIA API key

1. Go to **https://build.nvidia.com** and sign in (free).
2. Open any model and click **"Get API Key"**.
3. Copy the key — it starts with `nvapi-...`. Keep it private.

The same key works for chat, vision, and image models.

---

## Step 2 — Install Python (one time)

Get Python 3.10+ from https://www.python.org/downloads/ and tick
**"Add Python to PATH"** during install.

---

## Step 3 — Try it from source (quick test)

Put `app.py`, `requirements.txt`, `icon.ico`, `run.bat`, `build_exe.bat` in one
folder and **double-click `run.bat`**. Paste your `nvapi-...` key and start.

---

## Step 4 — Build the .exe

Double-click **`build_exe.bat`** (or run the command below) on Windows:

```
pyinstaller --onefile --windowed --name "PersonalAI" --icon icon.ico --collect-all webview app.py
```

Result: **`dist\PersonalAI.exe`** — double-click to run, or share it. The NVIDIA
key is **not** baked in; each person enters their own on first launch.

---

## Using the app

- **Mode buttons** (above the text box): **Chat / Image / Video**.
- **Chat:** type and press **Enter** (Shift+Enter = new line).
- **Attach files:** click **📎** in Chat mode, pick PDFs/images/text. They appear
  as chips; click **×** to remove. Then send your message.
- **Generate an image:** click **🖼 Image**, describe it, press send.
- **Generate a video:** click **🎬 Video**, describe it, press send (experimental).
- **Settings (⚙):** change key, chat model, vision model, image model, video
  model, base URL, and a system prompt (e.g. *"You are a patient tutor."*).

Settings are stored at `C:\Users\<you>\.personal_ai\config.json`.

---

## ⚠️ About video (read this)

NVIDIA's free API does host **text-to-video models (the Cosmos family:
`nvidia/cosmos-predict1-7b`, `nvidia/cosmos3-nano`)**, and the app wires to them.
But be aware:

- These are **physics/world-simulation** models aimed at robotics & autonomous-
  vehicle research — not polished "cinematic clip" generators.
- They run **asynchronously** (the app submits the job and polls for the result),
  so a clip can take **minutes**, and may be **queued or unavailable** on the free
  tier. If it returns nothing usable, the app tells you and you can switch the
  video model in Settings.

Image generation, by contrast, is fast and reliable.

---

## How it works

```
[ UI: Chat / Image / Video, file upload ]
                |  pywebview bridge
[ Python backend (app.py) ]
   ├─ chat / vision  -> https://integrate.api.nvidia.com/v1/chat/completions   (streaming)
   ├─ image          -> /v1/images/generations  (or ai.api.nvidia.com/v1/genai/<model>)
   └─ video          -> ai.api.nvidia.com/v1/genai/<cosmos>  + NVCF status polling
```

---

## Troubleshooting

- **401** → bad/expired key. Settings → paste a new key.
- **404 / model not found** → that model isn't on your account; pick another.
- **Image upload ignored** → make sure the **vision model** (Settings) is a
  vision-capable one (the defaults are).
- **Video error / timeout** → expected on free tier; try `nvidia/cosmos3-nano`
  or skip video.
- **Blank window in the .exe** → install Microsoft **Edge WebView2 Runtime**
  (ships with Win10/11; free "Evergreen" installer from Microsoft otherwise).
- **Antivirus flags the one-file .exe** → common PyInstaller false positive; allow
  it, or build without `--onefile` to ship a folder instead.

---

## Change the defaults

Edit the top of `app.py`:

```python
DEFAULT_MODEL        = "meta/llama-3.1-8b-instruct"
DEFAULT_VISION_MODEL = "meta/llama-3.2-11b-vision-instruct"
DEFAULT_IMAGE_MODEL  = "black-forest-labs/flux.1-schnell"
DEFAULT_VIDEO_MODEL  = "nvidia/cosmos-predict1-7b"
```

then rebuild.
