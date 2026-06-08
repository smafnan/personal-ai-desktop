<p align="center">
  <img src="docs/banner.png" alt="Personal AI" width="100%">
</p>

<h1 align="center">Personal AI — Desktop</h1>

<p align="center">
  A lightweight Windows chat app powered by <b>NVIDIA's free AI models</b>.<br>
  Chat, read your files, see images, and generate pictures and video — in a nostalgic
  <b>Windows&nbsp;98</b> interface (with Dark &amp; Light themes too).
</p>

<p align="center">
  <img alt="Platform" src="https://img.shields.io/badge/platform-Windows%2010%20%2F%2011-0078D6">
  <img alt="Python" src="https://img.shields.io/badge/python-3.10%2B-3776AB">
  <img alt="Powered by" src="https://img.shields.io/badge/AI-NVIDIA%20NIM-76B900">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-green">
</p>

---

## ✨ What it does

Personal AI is a desktop client for [NVIDIA's free NIM API](https://build.nvidia.com).
You bring your own free API key; the app gives you a clean, fast chat experience with a
few extra tricks.

| | Feature |
|---|---|
| 💬 | **Streaming chat** with any NVIDIA-hosted model (Llama, Mistral, Gemma, DeepSeek, …) |
| 🖼️ | **Image understanding** — drop in a picture and ask about it (vision models) |
| 📄 | **File upload** — PDFs, text, code and CSV are read and used as context |
| 🎨 | **Image generation** — FLUX / Stable Diffusion from a text prompt |
| 🎬 | **Video generation** *(experimental)* — NVIDIA Cosmos text-to-video |
| 🔑 | **Per-model API keys** — one general key, plus optional separate keys for vision/image/video |
| 🪟 | **Three themes** — Windows 98 (default), Dark, Light |

---

## 🖥️ Screenshots

<p align="center">
  <img src="docs/screenshot-win98.png" alt="Windows 98 theme" width="80%">
  <br><em>Windows 98 theme — the default look, with a working Start menu and taskbar.</em>
</p>

<p align="center">
  <img src="docs/screenshot-dark.png" alt="Dark theme" width="80%">
  <br><em>Dark theme — switch any time from the Start menu or the theme button.</em>
</p>

---

## 🚀 Install (for users — no coding needed)

1. Go to the [**Releases**](../../releases/latest) page.
2. Download **`PersonalAI-Setup.exe`**.
3. Run it. If Windows SmartScreen warns you (the app isn't code-signed), click
   **More info → Run anyway**.
4. Launch **Personal AI** from the Start menu or desktop shortcut.
5. On first launch, paste a **free NVIDIA API key** (see below) and start chatting.

> The app is self-contained — **Python is not required** to run the installed app.

### Getting your free NVIDIA API key

1. Sign in at **[build.nvidia.com](https://build.nvidia.com)** (free).
2. Open any model and click **“Get API Key”**.
3. Copy the key (it starts with `nvapi-`) and paste it into Personal AI.

Your key is stored **only on your computer** (`%USERPROFILE%\.personal_ai\config.json`)
and is sent directly to NVIDIA — never to anyone else.

---

## 🎛️ Using the app

- **Start button** (bottom-left, Win98 mode) → switch themes or open Settings.
- **Chat / Image / Video** buttons pick what you’re generating.
- **📎** attaches files (PDF, text, images).
- **Settings (⚙)** lets you choose models and set **per-model API keys**:
  a general key for chat, and optional separate keys for the vision, image and video
  models (each falls back to the general key if left blank).

---

## 🛠️ Build it yourself (for developers)

Requirements: **Windows**, **Python 3.10+** ([python.org](https://www.python.org/downloads/),
tick *Add to PATH*), and **[Inno Setup 6](https://jrsoftware.org/isdl.php)** (only for the installer).

### Run from source
```bat
pip install -r requirements.txt
python app.py
```

### Build a standalone .exe
```bat
build_exe.bat
:: output -> dist\PersonalAI.exe
```

### Build the shareable installer
```bat
build_installer.bat
:: output -> Output\PersonalAI-Setup.exe
```

| File | Purpose |
|------|---------|
| `app.py` | The whole application (pywebview UI + NVIDIA API logic) |
| `requirements.txt` | Python dependencies |
| `run.bat` | Install deps + run from source |
| `build_exe.bat` | PyInstaller → single `.exe` |
| `build_installer.bat` | PyInstaller + Inno Setup → `Setup.exe` |
| `installer.iss` | Inno Setup configuration |
| `icon.ico` / `icon.png` | App icon |

Change default models near the top of `app.py` (`DEFAULT_MODEL`, `DEFAULT_IMAGE_MODEL`, …).

---

## ❓ Troubleshooting

| Problem | Fix |
|---------|-----|
| **401 error** | API key is wrong/expired — paste a fresh one in Settings. |
| **404 / model not found** | That model isn’t on your account — pick another from the dropdown. |
| **Blank white window** | Install the free **Microsoft Edge WebView2 Runtime** (ships with Win 10/11). |
| **Antivirus flags the .exe** | Common PyInstaller false positive — allow it, or build without `--onefile`. |
| **Video never finishes** | NVIDIA Cosmos is slow / may need a paid tier — expected on free accounts. |

---

## 🔒 Privacy

Personal AI has no backend of its own. Your messages and API keys go **straight from
your PC to NVIDIA**. Nothing is collected or stored anywhere else.

---

## 📄 License

Released under the MIT License. Not affiliated with or endorsed by NVIDIA or Anthropic.

> Looking for the browser version? See **[personal-ai-web](https://github.com/smafnan/personal-ai-web)**.
