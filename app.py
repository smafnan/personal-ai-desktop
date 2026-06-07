"""
Personal AI - a desktop chat app powered by NVIDIA's free API.

Features
- General NVIDIA API key for chat, plus OPTIONAL separate keys for the vision,
  image and video models (each falls back to the general key if left blank).
- Streaming chat; file upload (PDF / text / images); image and (experimental)
  video generation.
- Three looks: Windows 98 (default), Dark, and Light - switchable from the
  Win98 Start menu or the theme button.

Run from source:   python app.py
Build a .exe:       see README.md
"""

import base64
import json
import os
import threading
import time

import requests
import webview

# ---------------------------------------------------------------------------
# Config / storage
# ---------------------------------------------------------------------------
APP_NAME = "Personal AI"
CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".personal_ai")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")

DEFAULT_BASE_URL = "https://integrate.api.nvidia.com/v1"
GENAI_BASE = "https://ai.api.nvidia.com/v1/genai"
NVCF_STATUS = "https://api.nvcf.nvidia.com/v2/nvcf/pexec/status"

DEFAULT_MODEL = "meta/llama-3.1-8b-instruct"
DEFAULT_VISION_MODEL = "meta/llama-3.2-11b-vision-instruct"
DEFAULT_IMAGE_MODEL = "black-forest-labs/flux.1-schnell"
DEFAULT_VIDEO_MODEL = "nvidia/cosmos-predict1-7b"

KNOWN_MODELS = [
    "meta/llama-3.1-8b-instruct",
    "meta/llama-3.3-70b-instruct",
    "meta/llama-3.1-70b-instruct",
    "mistralai/mistral-7b-instruct-v0.3",
    "google/gemma-2-9b-it",
    "deepseek-ai/deepseek-r1",
]
KNOWN_VISION = [
    "meta/llama-3.2-11b-vision-instruct",
    "meta/llama-3.2-90b-vision-instruct",
    "microsoft/phi-3.5-vision-instruct",
]
KNOWN_IMAGE = [
    "black-forest-labs/flux.1-schnell",
    "black-forest-labs/flux.1-dev",
    "stabilityai/stable-diffusion-3.5-large",
    "stabilityai/stable-diffusion-3-medium",
]
KNOWN_VIDEO = [
    "nvidia/cosmos-predict1-7b",
    "nvidia/cosmos3-nano",
]

IMG_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
        ".gif": "image/gif", ".webp": "image/webp", ".bmp": "image/bmp"}

DEFAULT_CONFIG = {
    "api_key": "",
    "vision_key": "",
    "image_key": "",
    "video_key": "",
    "model": DEFAULT_MODEL,
    "vision_model": DEFAULT_VISION_MODEL,
    "image_model": DEFAULT_IMAGE_MODEL,
    "video_model": DEFAULT_VIDEO_MODEL,
    "base_url": DEFAULT_BASE_URL,
    "system_prompt": "You are a helpful assistant.",
    "theme": "win98",
}


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    try:
        if os.path.exists(CONFIG_PATH):
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                cfg.update(json.load(f))
    except Exception:
        pass
    return cfg


def save_config(cfg):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


def extract_pdf_text(path):
    try:
        from pypdf import PdfReader
        reader = PdfReader(path)
        parts = [(pg.extract_text() or "") for pg in reader.pages]
        return "\n".join(parts).strip()
    except Exception as e:  # noqa: BLE001
        return f"[Could not read PDF '{os.path.basename(path)}': {e}]"


# ---------------------------------------------------------------------------
# Python <-> JS bridge
# ---------------------------------------------------------------------------
class Api:
    def __init__(self):
        self.config = load_config()
        self._cancel = False

    # --- settings ---------------------------------------------------------
    def get_settings(self):
        return {
            "has_key": bool(self.config.get("api_key")),
            "has_vision_key": bool(self.config.get("vision_key")),
            "has_image_key": bool(self.config.get("image_key")),
            "has_video_key": bool(self.config.get("video_key")),
            "model": self.config.get("model", DEFAULT_MODEL),
            "vision_model": self.config.get("vision_model", DEFAULT_VISION_MODEL),
            "image_model": self.config.get("image_model", DEFAULT_IMAGE_MODEL),
            "video_model": self.config.get("video_model", DEFAULT_VIDEO_MODEL),
            "base_url": self.config.get("base_url", DEFAULT_BASE_URL),
            "system_prompt": self.config.get("system_prompt", ""),
            "theme": self.config.get("theme", "win98"),
            "known_models": KNOWN_MODELS,
            "known_vision": KNOWN_VISION,
            "known_image": KNOWN_IMAGE,
            "known_video": KNOWN_VIDEO,
        }

    def save_settings(self, s):
        # Keys: a non-empty value updates; blank means "keep what's stored".
        for key in ("api_key", "vision_key", "image_key", "video_key"):
            if s.get(key):
                self.config[key] = s[key].strip()
        self.config["model"] = (s.get("model") or DEFAULT_MODEL).strip()
        self.config["vision_model"] = (s.get("vision_model") or DEFAULT_VISION_MODEL).strip()
        self.config["image_model"] = (s.get("image_model") or DEFAULT_IMAGE_MODEL).strip()
        self.config["video_model"] = (s.get("video_model") or DEFAULT_VIDEO_MODEL).strip()
        self.config["base_url"] = (s.get("base_url") or DEFAULT_BASE_URL).strip().rstrip("/")
        self.config["system_prompt"] = (s.get("system_prompt") or "").strip()
        if s.get("theme"):
            self.config["theme"] = s["theme"]
        save_config(self.config)
        return {"ok": True, "has_key": bool(self.config.get("api_key"))}

    def save_theme(self, theme):
        self.config["theme"] = theme if theme in ("dark", "light", "win98") else "win98"
        save_config(self.config)
        return {"ok": True}

    def _key_for(self, kind):
        """Return the model-specific key for kind in {vision,image,video},
        falling back to the general api_key when blank."""
        specific = (self.config.get(kind + "_key", "") or "").strip()
        return specific or self.config.get("api_key", "")

    # --- file upload ------------------------------------------------------
    def pick_files(self):
        window = webview.windows[0]
        file_types = (
            "Supported files (*.pdf;*.txt;*.md;*.csv;*.json;*.py;*.js;*.html;*.png;*.jpg;*.jpeg;*.gif;*.webp)",
            "All files (*.*)",
        )
        try:
            paths = window.create_file_dialog(
                webview.OPEN_DIALOG, allow_multiple=True, file_types=file_types)
        except Exception:
            paths = window.create_file_dialog(webview.OPEN_DIALOG, allow_multiple=True)
        out = []
        for p in (paths or []):
            try:
                out.append(self._read_attachment(p))
            except Exception as e:  # noqa: BLE001
                out.append({"name": os.path.basename(p), "kind": "text",
                            "text": f"[Could not read file: {e}]", "data_url": ""})
        return out

    def _read_attachment(self, path):
        name = os.path.basename(path)
        ext = os.path.splitext(path)[1].lower()
        if ext in IMG_EXT:
            with open(path, "rb") as f:
                b = f.read()
            data = "data:%s;base64,%s" % (MIME.get(ext, "image/png"),
                                          base64.b64encode(b).decode())
            return {"name": name, "kind": "image", "data_url": data, "text": ""}
        if ext == ".pdf":
            return {"name": name, "kind": "text",
                    "text": extract_pdf_text(path)[:12000], "data_url": ""}
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                txt = f.read()
        except Exception as e:  # noqa: BLE001
            txt = f"[Could not read file: {e}]"
        return {"name": name, "kind": "text", "text": txt[:12000], "data_url": ""}

    # --- chat -------------------------------------------------------------
    def stop(self):
        self._cancel = True
        return {"ok": True}

    def _headers(self, accept, key):
        return {
            "Authorization": f"Bearer {key}",
            "Accept": accept,
            "Content-Type": "application/json",
        }

    def _emit(self, fn, payload):
        webview.windows[0].evaluate_js(f"window.{fn}({json.dumps(payload)})")

    def send_message(self, messages, attachments):
        self._cancel = False
        threading.Thread(target=self._stream, args=(messages, attachments or []),
                         daemon=True).start()
        return {"started": True}

    def _stream(self, messages, attachments):
        key = self.config.get("api_key", "")  # general key for chat
        sys_prompt = self.config.get("system_prompt", "").strip()
        full = ([{"role": "system", "content": sys_prompt}] if sys_prompt else []) + \
               [dict(m) for m in messages]

        model = self.config.get("model", DEFAULT_MODEL)
        images = [a for a in attachments if a.get("kind") == "image"]
        texts = [a for a in attachments if a.get("kind") == "text" and a.get("text")]

        if attachments and full and full[-1]["role"] == "user":
            base_text = full[-1]["content"]
            if texts:
                joined = "\n\n".join(
                    f"--- Attached file: {a['name']} ---\n{a['text']}" for a in texts)
                base_text = f"{base_text}\n\n{joined}" if base_text else joined
            if images:
                content = [{"type": "text", "text": base_text or "Describe the attached image(s)."}]
                for a in images:
                    content.append({"type": "image_url", "image_url": {"url": a["data_url"]}})
                full[-1]["content"] = content
                model = self.config.get("vision_model", DEFAULT_VISION_MODEL)
                key = self._key_for("vision")  # vision uses its own key (or general)

        if not key:
            self._emit("onError", "No API key set. Open Settings and paste your NVIDIA key.")
            return

        url = self.config.get("base_url", DEFAULT_BASE_URL).rstrip("/") + "/chat/completions"
        payload = {"model": model, "messages": full, "temperature": 0.7,
                   "top_p": 0.9, "max_tokens": 1024, "stream": True}
        try:
            with requests.post(url, headers=self._headers("text/event-stream", key),
                               json=payload, stream=True, timeout=180) as r:
                if r.status_code != 200:
                    self._emit("onError", f"API error {r.status_code}: {r.text[:400]}")
                    return
                for raw in r.iter_lines(decode_unicode=True):
                    if self._cancel:
                        break
                    if not raw or not raw.startswith("data: "):
                        continue
                    data = raw[6:]
                    if data.strip() == "[DONE]":
                        break
                    try:
                        delta = json.loads(data)["choices"][0]["delta"].get("content", "")
                        if delta:
                            self._emit("onToken", delta)
                    except (json.JSONDecodeError, KeyError, IndexError):
                        continue
            self._emit("onDone", "")
        except requests.exceptions.Timeout:
            self._emit("onError", "Request timed out. Try again.")
        except requests.exceptions.ConnectionError:
            self._emit("onError", "Could not reach NVIDIA. Check your internet connection.")
        except Exception as e:  # noqa: BLE001
            self._emit("onError", f"Unexpected error: {e}")

    # --- polling helper for async (NVCF) endpoints ------------------------
    def _invoke_polling(self, url, payload, key, max_wait):
        headers = self._headers("application/json", key)
        r = requests.post(url, headers=headers, json=payload, timeout=60)
        waited = 0
        while r.status_code == 202:
            reqid = r.headers.get("NVCF-REQID")
            if not reqid or waited >= max_wait:
                break
            time.sleep(2)
            waited += 2
            r = requests.get(f"{NVCF_STATUS}/{reqid}", headers=headers, timeout=60)
        return r

    @staticmethod
    def _find_b64(obj):
        """Search a JSON response for the first plausible base64 media blob."""
        if isinstance(obj, dict):
            for k in ("b64_json", "base64", "image", "video", "b64"):
                v = obj.get(k)
                if isinstance(v, str) and len(v) > 200:
                    return v
            for v in obj.values():
                found = Api._find_b64(v)
                if found:
                    return found
        elif isinstance(obj, list):
            for v in obj:
                found = Api._find_b64(v)
                if found:
                    return found
        return None

    @staticmethod
    def _find_url(obj, exts):
        if isinstance(obj, dict):
            for v in obj.values():
                f = Api._find_url(v, exts)
                if f:
                    return f
        elif isinstance(obj, list):
            for v in obj:
                f = Api._find_url(v, exts)
                if f:
                    return f
        elif isinstance(obj, str) and obj.startswith("http") and any(e in obj for e in exts):
            return obj
        return None

    # --- image generation -------------------------------------------------
    def generate_image(self, prompt):
        self._cancel = False
        threading.Thread(target=self._do_image, args=(prompt,), daemon=True).start()
        return {"started": True}

    def _do_image(self, prompt):
        key = self._key_for("image")
        if not key:
            self._emit("onError", "No API key set for image generation.")
            return
        model = self.config.get("image_model", DEFAULT_IMAGE_MODEL)
        try:
            url = self.config.get("base_url", DEFAULT_BASE_URL).rstrip("/") + "/images/generations"
            payload = {"model": model, "prompt": prompt, "size": "1024x1024",
                       "n": 1, "response_format": "b64_json"}
            r = requests.post(url, headers=self._headers("application/json", key),
                              json=payload, timeout=120)
            if r.status_code == 200:
                j = r.json()
                b64 = self._find_b64(j)
                if b64:
                    self._emit("onImage", "data:image/png;base64," + b64)
                    return
                u = self._find_url(j, [".png", ".jpg", ".jpeg", ".webp"])
                if u:
                    self._emit("onImage", u)
                    return
        except Exception:
            pass
        try:
            url = f"{GENAI_BASE}/{model}"
            payload = {"prompt": prompt, "cfg_scale": 3.5, "width": 1024,
                       "height": 1024, "seed": 0, "steps": 4, "mode": "base"}
            r = self._invoke_polling(url, payload, key, 120)
            if r.status_code == 200:
                j = r.json()
                b64 = self._find_b64(j)
                if b64:
                    self._emit("onImage", "data:image/png;base64," + b64)
                    return
                u = self._find_url(j, [".png", ".jpg", ".jpeg", ".webp"])
                if u:
                    self._emit("onImage", u)
                    return
                self._emit("onError", "Image generated but the response format was unexpected.")
                return
            self._emit("onError", f"Image API error {r.status_code}: {r.text[:300]}")
        except Exception as e:  # noqa: BLE001
            self._emit("onError", f"Image generation failed: {e}")

    # --- video generation (EXPERIMENTAL: NVIDIA Cosmos) -------------------
    def generate_video(self, prompt):
        self._cancel = False
        threading.Thread(target=self._do_video, args=(prompt,), daemon=True).start()
        return {"started": True}

    def _do_video(self, prompt):
        key = self._key_for("video")
        if not key:
            self._emit("onError", "No API key set for video generation.")
            return
        model = self.config.get("video_model", DEFAULT_VIDEO_MODEL)
        try:
            url = f"{GENAI_BASE}/{model}"
            payload = {"prompt": prompt}
            r = self._invoke_polling(url, payload, key, 300)
            if r.status_code == 200:
                ctype = r.headers.get("Content-Type", "")
                if "video" in ctype:
                    b64 = base64.b64encode(r.content).decode()
                    self._emit("onVideo", "data:video/mp4;base64," + b64)
                    return
                try:
                    j = r.json()
                except ValueError:
                    self._emit("onError", "Video returned in an unsupported format.")
                    return
                b64 = self._find_b64(j)
                if b64:
                    self._emit("onVideo", "data:video/mp4;base64," + b64)
                    return
                u = self._find_url(j, [".mp4", ".webm", ".mov"])
                if u:
                    self._emit("onVideo", u)
                    return
                self._emit("onError",
                           "The video model responded, but no video was found. Your key/tier "
                           f"may not support '{model}'. Try a different video model in Settings.")
                return
            self._emit("onError",
                       f"Video API error {r.status_code}: {r.text[:300]}  "
                       f"(text-to-video often needs a paid tier; change the model in Settings.)")
        except requests.exceptions.Timeout:
            self._emit("onError", "Video generation timed out (these models are slow / may be queued).")
        except Exception as e:  # noqa: BLE001
            self._emit("onError", f"Video generation failed: {e}")


# ---------------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------------
LOGO = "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"

HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Personal AI</title>
<style>
  :root{
    --bg:#1b1c20; --bg2:#141519; --panel:#26272d; --panel2:#31333a;
    --text:#f3f4f6; --muted:#9aa0aa; --border:#34363d;
    --accent:#7c5cff; --accent2:#a855f7; --accent-hover:#6a4ae0; --radius:9px;
    --font:"Segoe UI",system-ui,-apple-system,sans-serif;
  }
  *{box-sizing:border-box}
  html,body{height:100%;margin:0}
  body{display:flex;background:var(--bg);color:var(--text);font-family:var(--font);
       font-size:15px;line-height:1.55;overflow:hidden;transition:background .2s,color .2s}
  .sidebar{width:240px;flex-shrink:0;background:var(--bg2);border-right:1px solid var(--border);
           display:flex;flex-direction:column;padding:14px 12px}
  .brand{display:flex;align-items:center;gap:10px;padding:6px 8px 14px}
  .brand img{width:30px;height:30px;border-radius:8px}
  .brand-name{font-weight:600;font-size:15px}
  .new-chat{display:flex;align-items:center;gap:8px;width:100%;padding:9px 10px;margin-bottom:14px;
            background:var(--panel);border:1px solid var(--border);border-radius:var(--radius);color:var(--text);
            cursor:pointer;font-size:14px;text-align:left}
  .new-chat:hover{background:var(--panel2)}
  .side-label{font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.5px;padding:6px 10px}
  .history{flex:1;overflow-y:auto}
  .side-foot{border-top:1px solid var(--border);padding-top:10px;margin-top:8px}
  .side-btn{display:flex;align-items:center;gap:8px;width:100%;padding:8px 10px;background:none;
            border:none;color:var(--muted);cursor:pointer;border-radius:7px;font-size:13px;text-align:left}
  .side-btn:hover{background:var(--panel);color:var(--text)}
  .main{flex:1;display:flex;flex-direction:column;min-width:0}
  .topbar{height:48px;display:flex;align-items:center;justify-content:space-between;
          padding:0 18px;border-bottom:1px solid var(--border)}
  .topbar-right{display:flex;align-items:center;gap:8px}
  .model-pill{font-size:13px;color:var(--muted);background:var(--panel);border:1px solid var(--border);
              padding:5px 11px;border-radius:20px}
  .theme-btn{background:none;border:1px solid var(--border);color:var(--muted);cursor:pointer;
             border-radius:8px;padding:5px 11px;font-size:14px}
  .theme-btn:hover{color:var(--text)}
  .chat{flex:1;overflow-y:auto;padding:26px 0}
  .wrap{max-width:760px;margin:0 auto;padding:0 24px}
  .welcome{display:flex;flex-direction:column;align-items:center;justify-content:center;
           height:100%;text-align:center;gap:14px;color:var(--muted)}
  .welcome .big{font-size:30px;color:var(--text);font-weight:600}
  .welcome img{width:64px;height:64px;border-radius:16px}
  .msg{display:flex;gap:14px;margin-bottom:26px}
  .avatar{width:28px;height:28px;border-radius:7px;flex-shrink:0;display:flex;align-items:center;
          justify-content:center;font-size:13px;font-weight:700;overflow:hidden}
  .avatar.ai{background:linear-gradient(135deg,var(--accent),var(--accent2));color:#fff}
  .avatar.user{background:#48506a;color:#fff}
  .avatar img{width:100%;height:100%}
  .bubble{flex:1;min-width:0}
  .role{font-size:12px;color:var(--muted);margin-bottom:3px}
  .content{white-space:pre-wrap;word-wrap:break-word}
  .content img,.content video{max-width:100%;border-radius:12px;margin-top:6px;border:1px solid var(--border)}
  .cursor{display:inline-block;width:7px;height:15px;background:var(--accent);margin-left:2px;
          vertical-align:middle;animation:blink 1s steps(1) infinite}
  @keyframes blink{50%{opacity:0}}
  .spinner{display:inline-block;width:16px;height:16px;border:2px solid var(--border);
           border-top-color:var(--accent);border-radius:50%;animation:spin .8s linear infinite;
           vertical-align:middle;margin-right:8px}
  @keyframes spin{to{transform:rotate(360deg)}}
  .attachs{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:8px}
  .chip{display:flex;align-items:center;gap:6px;background:var(--panel);border:1px solid var(--border);
        border-radius:8px;padding:5px 9px;font-size:12px;color:var(--text)}
  .chip .x{cursor:pointer;color:var(--muted);font-weight:700}
  .modes{display:flex;gap:6px;margin-bottom:8px}
  .mode{padding:5px 12px;border-radius:18px;border:1px solid var(--border);background:var(--panel);
        color:var(--muted);cursor:pointer;font-size:13px}
  .mode.active{background:linear-gradient(135deg,var(--accent),var(--accent2));color:#fff;border-color:transparent}
  .composer{padding:10px 0 18px}
  .composer .wrap{display:flex;flex-direction:column}
  .input-box{background:var(--panel);border:1px solid var(--border);border-radius:16px;
             padding:8px 10px;display:flex;align-items:flex-end;gap:8px}
  .input-box:focus-within{border-color:var(--accent)}
  .icon-btn{width:34px;height:34px;border-radius:9px;border:1px solid var(--border);background:var(--bg2);
            color:var(--muted);cursor:pointer;font-size:16px;flex-shrink:0}
  .icon-btn:hover{color:var(--text)}
  textarea{flex:1;background:none;border:none;color:var(--text);font-family:var(--font);font-size:15px;
           resize:none;outline:none;max-height:180px;line-height:1.5}
  .send{width:34px;height:34px;border-radius:9px;border:none;
        background:linear-gradient(135deg,var(--accent),var(--accent2));color:#fff;cursor:pointer;
        font-size:16px;flex-shrink:0}
  .send:disabled{opacity:.4;cursor:default}
  .hint{font-size:11px;color:var(--muted);text-align:center;margin-top:8px}
  .overlay{position:fixed;inset:0;background:rgba(0,0,0,.6);display:none;align-items:center;
           justify-content:center;z-index:50}
  .overlay.show{display:flex}
  .modal{background:var(--panel);border:1px solid var(--border);border-radius:16px;width:540px;
         max-width:92vw;max-height:90vh;overflow-y:auto;padding:24px}
  .modal h2{margin:0 0 6px;font-size:19px}
  .modal p.sub{margin:0 0 18px;color:var(--muted);font-size:13px}
  .field{margin-bottom:13px}
  .field label{display:block;font-size:12px;color:var(--muted);margin-bottom:5px}
  .field input,.field select,.field textarea{width:100%;background:var(--bg2);border:1px solid var(--border);
         border-radius:9px;color:var(--text);padding:9px 11px;font-size:14px;font-family:var(--font)}
  .field textarea{resize:vertical;min-height:54px}
  .keyline{margin-top:8px}
  .row{display:flex;gap:10px;justify-content:flex-end;margin-top:18px}
  .btn{padding:9px 16px;border-radius:9px;border:1px solid var(--border);background:var(--panel2);
       color:var(--text);cursor:pointer;font-size:14px}
  .btn.primary{background:linear-gradient(135deg,var(--accent),var(--accent2));border-color:transparent;color:#fff}
  .link{color:var(--accent2);text-decoration:none}
  .err{background:#3a2230;border:1px solid #6b3350;color:#f0a4c4;padding:8px 11px;border-radius:8px;
       font-size:13px;margin-bottom:12px;display:none}
  .custom-input{margin-top:8px}
  .info{margin-top:7px;font-size:12px;color:var(--muted);background:var(--bg2);border:1px solid var(--border);
        border-left:3px solid var(--accent);border-radius:8px;padding:8px 11px;line-height:1.5}
  .info b{color:var(--text)}

  /* ---- Light theme ---- */
  body.light{--bg:#ffffff;--bg2:#f3f4f6;--panel:#f6f7f9;--panel2:#e9eaee;
             --text:#16181d;--muted:#5f6675;--border:#dde0e6;}
  body.light .overlay{background:rgba(20,22,30,.35)}

  /* ====================  WINDOWS 98 THEME  ==================== */
  #taskbar{display:none}
  body.win98{
    --bg:#008080; --bg2:#c0c0c0; --panel:#c0c0c0; --panel2:#c0c0c0;
    --text:#000000; --muted:#000080; --border:#808080;
    --accent:#000080; --accent2:#1084d0; --radius:0px;
    font-family:"Tahoma","MS Sans Serif","Segoe UI",sans-serif; font-size:12px;
    height:calc(100vh - 30px);
  }
  body.win98 #taskbar{display:flex}
  body.win98 *{border-radius:0 !important}
  /* raised 3D bevel */
  body.win98 .sidebar{background:#c0c0c0;border-right:none;
    box-shadow:inset -1px -1px #0a0a0a, inset 1px 1px #fff, inset -2px -2px #808080, inset 2px 2px #dfdfdf;}
  body.win98 .brand-name{font-weight:700}
  body.win98 .new-chat,
  body.win98 .side-btn,
  body.win98 .btn,
  body.win98 .icon-btn,
  body.win98 .theme-btn,
  body.win98 .mode{
    background:#c0c0c0;color:#000;border:none;
    box-shadow:inset -1px -1px #0a0a0a, inset 1px 1px #fff, inset -2px -2px #808080, inset 2px 2px #dfdfdf;}
  body.win98 .new-chat:active,
  body.win98 .btn:active,
  body.win98 .icon-btn:active,
  body.win98 .mode:active{
    box-shadow:inset 1px 1px #0a0a0a, inset -1px -1px #fff, inset 2px 2px #808080, inset -2px -2px #dfdfdf;}
  body.win98 .mode.active,
  body.win98 .btn.primary{
    background:#c0c0c0;color:#000;font-weight:700;
    box-shadow:inset 1px 1px #0a0a0a, inset -1px -1px #fff, inset 2px 2px #808080, inset -2px -2px #dfdfdf;}
  body.win98 .topbar{
    background:linear-gradient(90deg,#000080,#1084d0);border-bottom:none;height:32px;margin:3px;color:#fff;}
  body.win98 .model-pill{background:transparent;border:none;color:#fff;font-weight:700}
  body.win98 .theme-btn{color:#000}
  /* sunken inputs / chat area */
  body.win98 .input-box,
  body.win98 textarea,
  body.win98 .field input,
  body.win98 .field select,
  body.win98 .field textarea,
  body.win98 .chat{
    background:#fff;border:none;
    box-shadow:inset 1px 1px #808080, inset -1px -1px #fff, inset 2px 2px #0a0a0a, inset -2px -2px #dfdfdf;}
  body.win98 .input-box{padding:6px}
  body.win98 textarea{box-shadow:none;background:transparent}
  body.win98 .send{background:#c0c0c0;color:#000;font-weight:700;
    box-shadow:inset -1px -1px #0a0a0a, inset 1px 1px #fff, inset -2px -2px #808080, inset 2px 2px #dfdfdf;}
  body.win98 .avatar.ai,body.win98 .avatar.user{background:#000080;border-radius:0}
  body.win98 .modal{background:#c0c0c0;color:#000;border:none;
    box-shadow:inset -1px -1px #0a0a0a, inset 1px 1px #dfdfdf, inset -2px -2px #808080, inset 2px 2px #fff,
    2px 2px 0 #000;}
  body.win98 .info{background:#fff;border:none;border-left:3px solid #000080;
    box-shadow:inset 1px 1px #808080, inset -1px -1px #fff;}
  body.win98 .hint{color:#000}
  body.win98 .link{color:#0000ff}
  body.win98 .overlay{background:rgba(0,0,0,.25)}

  /* Taskbar */
  #taskbar{position:fixed;left:0;right:0;bottom:0;height:30px;background:#c0c0c0;z-index:100;
           align-items:center;padding:2px 4px;gap:6px;
           box-shadow:inset 0 1px #fff, inset 0 2px #dfdfdf;border-top:1px solid #fff}
  #startBtn{display:flex;align-items:center;gap:6px;font-weight:700;font-size:12px;color:#000;
            background:#c0c0c0;border:none;padding:3px 9px 3px 5px;cursor:pointer;font-family:"Tahoma",sans-serif;
            box-shadow:inset -1px -1px #0a0a0a, inset 1px 1px #fff, inset -2px -2px #808080, inset 2px 2px #dfdfdf;}
  #startBtn.open{box-shadow:inset 1px 1px #0a0a0a, inset -1px -1px #fff, inset 2px 2px #808080, inset -2px -2px #dfdfdf;}
  #startBtn .flag{width:18px;height:16px;display:inline-block;
     background:
       linear-gradient(135deg,#ff3b30 0 50%,transparent 0) top left/9px 8px no-repeat,
       linear-gradient(135deg,#34c759 0 50%,transparent 0) top right/9px 8px no-repeat,
       linear-gradient(135deg,#0a84ff 0 50%,transparent 0) bottom left/9px 8px no-repeat,
       linear-gradient(135deg,#ffd60a 0 50%,transparent 0) bottom right/9px 8px no-repeat;
     transform:perspective(12px) rotateY(-12deg)}
  #clock{margin-left:auto;font-size:12px;color:#000;padding:3px 10px;
         box-shadow:inset 1px 1px #808080, inset -1px -1px #fff}
  #startMenu{display:none;position:fixed;left:4px;bottom:32px;width:230px;background:#c0c0c0;z-index:101;
             box-shadow:inset -1px -1px #0a0a0a, inset 1px 1px #fff, inset -2px -2px #808080, inset 2px 2px #dfdfdf;
             padding:3px;}
  #startMenu.show{display:flex}
  #startMenu .sm-side{width:26px;background:linear-gradient(#000080,#1084d0);color:#fff;font-weight:700;
     writing-mode:vertical-rl;transform:rotate(180deg);text-align:center;padding:8px 4px;letter-spacing:1px;
     font-family:"Tahoma",sans-serif}
  #startMenu .sm-items{flex:1}
  #startMenu .sm-item{padding:7px 10px;font-size:12px;color:#000;cursor:pointer;display:flex;gap:8px;align-items:center}
  #startMenu .sm-item:hover{background:#000080;color:#fff}
  #startMenu .sm-sep{height:1px;margin:3px 6px;background:#808080;box-shadow:0 1px #fff}

  ::-webkit-scrollbar{width:10px}
  ::-webkit-scrollbar-thumb{background:#41434b;border-radius:6px}
  body.light ::-webkit-scrollbar-thumb{background:#c7c9d1}
  body.win98 ::-webkit-scrollbar-thumb{background:#c0c0c0;border-radius:0;
     box-shadow:inset -1px -1px #0a0a0a, inset 1px 1px #fff, inset -2px -2px #808080, inset 2px 2px #dfdfdf}
</style>
</head>
<body>
  <aside class="sidebar">
    <div class="brand">
      <img id="brandLogo" alt="logo">
      <div><div class="brand-name">Personal AI</div></div>
    </div>
    <button class="new-chat" onclick="newChat()">+&nbsp; New chat</button>
    <div class="side-label">Recents</div>
    <div class="history" id="history"></div>
    <div class="side-foot"><button class="side-btn" onclick="openSettings()">&#9881;&nbsp; Settings</button></div>
  </aside>

  <main class="main">
    <div class="topbar">
      <div class="model-pill" id="modelPill">model</div>
      <div class="topbar-right">
        <button class="theme-btn" id="themeBtn" title="Switch theme" onclick="toggleTheme()">&#128421;&#65039;</button>
        <button class="side-btn" style="width:auto" onclick="openSettings()">&#9881;</button>
      </div>
    </div>
    <div class="chat" id="chat">
      <div class="welcome" id="welcome">
        <img id="welcomeLogo" alt="logo">
        <div class="big">Personal AI</div>
        <div>Chat, upload files, or generate images and video. Ask anything to begin.</div>
      </div>
    </div>
    <div class="composer">
      <div class="wrap">
        <div class="modes">
          <div class="mode active" data-mode="chat" onclick="setMode('chat')">&#128172; Chat</div>
          <div class="mode" data-mode="image" onclick="setMode('image')">&#127912; Image</div>
          <div class="mode" data-mode="video" onclick="setMode('video')">&#127909; Video</div>
        </div>
        <div class="attachs" id="attachs"></div>
        <div class="input-box">
          <button class="icon-btn" id="attachBtn" title="Attach files" onclick="pickFiles()">&#128206;</button>
          <textarea id="input" rows="1" placeholder="Message Personal AI&#8230;"
                    oninput="autosize(this)" onkeydown="onKey(event)"></textarea>
          <button class="send" id="sendBtn" onclick="onSend()">&#8593;</button>
        </div>
        <div class="hint" id="hint">Personal AI &middot; responses may be inaccurate</div>
      </div>
    </div>
  </main>

  <!-- Windows 98 taskbar -->
  <div id="taskbar">
    <button id="startBtn" onclick="toggleStart(event)"><span class="flag"></span>Start</button>
    <div id="clock"></div>
  </div>
  <div id="startMenu">
    <div class="sm-side">Personal&nbsp;AI</div>
    <div class="sm-items">
      <div class="sm-item" onclick="pickTheme('win98')">&#128421;&#65039; Windows&nbsp;98 mode</div>
      <div class="sm-item" onclick="pickTheme('dark')">&#127769; Dark mode</div>
      <div class="sm-item" onclick="pickTheme('light')">&#9728;&#65039; Light mode</div>
      <div class="sm-sep"></div>
      <div class="sm-item" onclick="openSettings();closeStart()">&#9881; Settings</div>
    </div>
  </div>

  <div class="overlay" id="overlay">
    <div class="modal">
      <h2 id="modalTitle">Welcome to Personal AI</h2>
      <p class="sub">Paste your free NVIDIA API key to begin. Get one at
        <a class="link" href="https://build.nvidia.com" target="_blank">build.nvidia.com</a>.</p>
      <div class="err" id="modalErr"></div>

      <div class="field">
        <label>General NVIDIA API key (used for chat &amp; as the fallback for everything)</label>
        <input id="apiKey" type="password" placeholder="nvapi-..." autocomplete="off">
      </div>
      <div class="field">
        <label>Chat model</label>
        <select id="modelSelect" onchange="onSelectChange('model')"></select>
        <input id="modelCustom" class="custom-input" type="text" style="display:none"
               placeholder="Type a model id, e.g. meta/llama-3.1-8b-instruct">
        <div class="info">&#128161; <b>For chatting &amp; study help.</b> Best all-round:
          <b>meta/llama-3.3-70b-instruct</b>. Fastest: <b>meta/llama-3.1-8b-instruct</b>.
          Hard reasoning: <b>deepseek-ai/deepseek-r1</b>. Uses the general key above.</div>
      </div>

      <details>
        <summary style="cursor:pointer;color:var(--muted);font-size:13px;margin:6px 0 12px">Models, keys &amp; advanced</summary>

        <div class="field">
          <label>Vision model (used when you upload an image)</label>
          <select id="visionSelect" onchange="onSelectChange('vision')"></select>
          <input id="visionCustom" class="custom-input" type="text" style="display:none"
                 placeholder="Type a vision model id">
          <input id="visionKey" class="keyline" type="password" placeholder="API key for vision (optional - uses general key if blank)" autocomplete="off">
          <div class="info">&#128161; <b>For reading images &amp; scanned PDFs.</b> Best:
            <b>meta/llama-3.2-90b-vision-instruct</b>. Faster:
            <b>meta/llama-3.2-11b-vision-instruct</b>.</div>
        </div>

        <div class="field">
          <label>Image-generation model</label>
          <select id="imageSelect" onchange="onSelectChange('image')"></select>
          <input id="imageCustom" class="custom-input" type="text" style="display:none"
                 placeholder="Type an image model id">
          <input id="imageKey" class="keyline" type="password" placeholder="API key for image generation (optional - uses general key if blank)" autocomplete="off">
          <div class="info">&#128161; <b>For making pictures.</b> Fastest:
            <b>black-forest-labs/flux.1-schnell</b>. Best quality:
            <b>black-forest-labs/flux.1-dev</b> / <b>stabilityai/stable-diffusion-3.5-large</b>.</div>
        </div>

        <div class="field">
          <label>Video model (experimental)</label>
          <select id="videoSelect" onchange="onSelectChange('video')"></select>
          <input id="videoCustom" class="custom-input" type="text" style="display:none"
                 placeholder="Type a video model id">
          <input id="videoKey" class="keyline" type="password" placeholder="API key for video (optional - uses general key if blank)" autocomplete="off">
          <div class="info">&#128161; <b>For text-to-video (experimental).</b> Recommended:
            <b>nvidia/cosmos-predict1-7b</b>. Lighter: <b>nvidia/cosmos3-nano</b>.
            Slow / may be unavailable on the free tier.</div>
        </div>

        <div class="field"><label>API base URL</label><input id="baseUrl" type="text"></div>
        <div class="field"><label>System prompt</label><textarea id="systemPrompt"></textarea></div>
      </details>

      <div class="row">
        <button class="btn" id="cancelBtn" onclick="closeSettings()">Cancel</button>
        <button class="btn primary" onclick="saveSettings()">Save &amp; continue</button>
      </div>
    </div>
  </div>

<script>
  const LOGO_SRC = "data:image/png;base64,__LOGO_B64__";
  let messages = [];
  let attachments = [];
  let streaming = false;
  let curAi = null;
  let settings = {};
  let mode = "chat";
  let themeName = "win98";

  document.getElementById('brandLogo').src = LOGO_SRC;
  document.getElementById('welcomeLogo').src = LOGO_SRC;

  window.addEventListener('pywebviewready', init);
  async function init(){
    settings = await window.pywebview.api.get_settings();
    applyTheme(settings.theme||'win98');
    fillSelect('model', settings.known_models, settings.model);
    fillSelect('vision', settings.known_vision, settings.vision_model);
    fillSelect('image', settings.known_image, settings.image_model);
    fillSelect('video', settings.known_video, settings.video_model);
    updateModelPill();
    if(!settings.has_key) openSettings(true);
  }

  function fillSelect(prefix, list, current){
    const sel=document.getElementById(prefix+'Select');
    const custom=document.getElementById(prefix+'Custom');
    sel.innerHTML='';
    (list||[]).forEach(m=>{const o=document.createElement('option');o.value=m;o.textContent=m;sel.appendChild(o);});
    const c=document.createElement('option');c.value='__custom__';c.textContent='Custom (type your own)…';sel.appendChild(c);
    if(list && list.includes(current)){
      sel.value=current; custom.style.display='none'; custom.value='';
    }else{
      sel.value='__custom__'; custom.style.display='block'; custom.value=current||'';
    }
  }
  function onSelectChange(prefix){
    const sel=document.getElementById(prefix+'Select');
    const custom=document.getElementById(prefix+'Custom');
    const isCustom = sel.value==='__custom__';
    custom.style.display = isCustom ? 'block' : 'none';
    if(isCustom) custom.focus();
  }
  function readSelect(prefix){
    const sel=document.getElementById(prefix+'Select');
    if(sel.value==='__custom__'){return document.getElementById(prefix+'Custom').value.trim();}
    return sel.value.trim();
  }
  function updateModelPill(){document.getElementById('modelPill').textContent=settings.model||'model';}

  // ---- theme ----
  function applyTheme(theme){
    themeName=theme;
    document.body.classList.remove('light','win98');
    if(theme==='light') document.body.classList.add('light');
    else if(theme==='win98') document.body.classList.add('win98');
    const icons={win98:'\u{1F5A5}️',dark:'\u{1F319}',light:'☀️'};
    document.getElementById('themeBtn').textContent = icons[theme]||'\u{1F319}';
    document.getElementById('taskbar').style.display = theme==='win98' ? 'flex':'none';
    if(theme!=='win98') closeStart();
    startClock();
  }
  function setTheme(theme){
    applyTheme(theme);
    settings.theme=theme;
    if(window.pywebview) window.pywebview.api.save_theme(theme);
  }
  function toggleTheme(){
    const order=['win98','dark','light'];
    setTheme(order[(order.indexOf(themeName)+1)%order.length]);
  }
  function pickTheme(t){setTheme(t);closeStart();}

  // ---- Windows 98 start menu ----
  function toggleStart(e){
    if(e) e.stopPropagation();
    const m=document.getElementById('startMenu');
    const open=m.classList.toggle('show');
    document.getElementById('startBtn').classList.toggle('open',open);
  }
  function closeStart(){
    document.getElementById('startMenu').classList.remove('show');
    document.getElementById('startBtn').classList.remove('open');
  }
  document.addEventListener('click',function(e){
    const m=document.getElementById('startMenu'), b=document.getElementById('startBtn');
    if(m.classList.contains('show') && !m.contains(e.target) && !b.contains(e.target)) closeStart();
  });
  let clockTimer=null;
  function startClock(){
    function tick(){
      const d=new Date();
      let h=d.getHours(), m=d.getMinutes();
      const ap=h>=12?'PM':'AM'; h=h%12; if(h===0)h=12;
      const el=document.getElementById('clock');
      if(el) el.textContent=h+':'+(m<10?'0':'')+m+' '+ap;
    }
    tick(); if(clockTimer) clearInterval(clockTimer); clockTimer=setInterval(tick,15000);
  }

  // ---- settings ----
  function openSettings(firstRun){
    document.getElementById('apiKey').value='';
    document.getElementById('visionKey').value='';
    document.getElementById('imageKey').value='';
    document.getElementById('videoKey').value='';
    document.getElementById('baseUrl').value=settings.base_url||'';
    document.getElementById('systemPrompt').value=settings.system_prompt||'';
    document.getElementById('modalErr').style.display='none';
    document.getElementById('modalTitle').textContent=firstRun===true?'Welcome to Personal AI':'Settings';
    document.getElementById('cancelBtn').style.display=settings.has_key?'inline-block':'none';
    document.getElementById('apiKey').placeholder=settings.has_key?'•••••• (leave blank to keep current key)':'nvapi-...';
    const keep=' (set - leave blank to keep)';
    if(settings.has_vision_key) document.getElementById('visionKey').placeholder='••••••'+keep;
    if(settings.has_image_key) document.getElementById('imageKey').placeholder='••••••'+keep;
    if(settings.has_video_key) document.getElementById('videoKey').placeholder='••••••'+keep;
    document.getElementById('overlay').classList.add('show');
  }
  function closeSettings(){if(settings.has_key)document.getElementById('overlay').classList.remove('show');}
  async function saveSettings(){
    const payload={
      api_key:document.getElementById('apiKey').value.trim(),
      vision_key:document.getElementById('visionKey').value.trim(),
      image_key:document.getElementById('imageKey').value.trim(),
      video_key:document.getElementById('videoKey').value.trim(),
      model:readSelect('model'),
      vision_model:readSelect('vision'),
      image_model:readSelect('image'),
      video_model:readSelect('video'),
      base_url:document.getElementById('baseUrl').value.trim(),
      system_prompt:document.getElementById('systemPrompt').value
    };
    if(!settings.has_key && !payload.api_key){
      const e=document.getElementById('modalErr');e.textContent='Please paste your general NVIDIA API key.';e.style.display='block';return;
    }
    if(!payload.model){
      const e=document.getElementById('modalErr');e.textContent='Please choose or type a chat model.';e.style.display='block';return;
    }
    await window.pywebview.api.save_settings(payload);
    settings=await window.pywebview.api.get_settings();
    updateModelPill();
    document.getElementById('overlay').classList.remove('show');
  }

  // ---- attachments ----
  async function pickFiles(){
    const files=await window.pywebview.api.pick_files();
    (files||[]).forEach(f=>attachments.push(f));
    renderAttachs();
  }
  function renderAttachs(){
    const box=document.getElementById('attachs');box.innerHTML='';
    attachments.forEach((a,i)=>{
      const c=document.createElement('div');c.className='chip';
      c.innerHTML=(a.kind==='image'?'\u{1F5BC} ':'\u{1F4C4} ')+escapeHtml(a.name)+' <span class="x">×</span>';
      c.querySelector('.x').onclick=()=>{attachments.splice(i,1);renderAttachs();};
      box.appendChild(c);
    });
  }

  // ---- composer ----
  function autosize(el){el.style.height='auto';el.style.height=Math.min(el.scrollHeight,180)+'px';}
  function onKey(e){if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();onSend();}}
  function newChat(){
    messages=[];attachments=[];renderAttachs();
    document.getElementById('chat').innerHTML='<div class="welcome" id="welcome"><img src="'+LOGO_SRC+'" style="width:64px;height:64px;border-radius:16px"><div class="big">Personal AI</div><div>Chat, upload files, or generate images and video. Ask anything to begin.</div></div>';
  }
  function escapeHtml(s){return (s||'').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));}

  function addMsg(role){
    const w=document.getElementById('welcome'); if(w) w.remove();
    const chat=document.getElementById('chat');
    const msg=document.createElement('div');msg.className='msg';
    const isAi=role==='assistant';
    msg.innerHTML='<div class="wrap" style="display:flex;gap:14px;width:100%">'
      +'<div class="avatar '+(isAi?'ai':'user')+'">'+(isAi?'<img src="'+LOGO_SRC+'">':'Y')+'</div>'
      +'<div class="bubble"><div class="role">'+(isAi?'Personal AI':'You')+'</div>'
      +'<div class="content"></div></div></div>';
    chat.appendChild(msg);
    const content=msg.querySelector('.content');
    chat.scrollTop=chat.scrollHeight;
    return content;
  }
  function scrollDown(){const c=document.getElementById('chat');c.scrollTop=c.scrollHeight;}

  async function onSend(){
    if(streaming) return;
    const input=document.getElementById('input');
    const text=input.value.trim();
    if(!text && attachments.length===0) return;
    if(!settings.has_key){openSettings(true);return;}

    let label=text;
    if(attachments.length){label+=(text?'\n':'')+attachments.map(a=>'['+a.name+']').join(' ');}
    const uc=addMsg('user');uc.textContent=label||'(files)';

    input.value='';autosize(input);
    streaming=true;document.getElementById('sendBtn').disabled=true;

    if(mode==='image'){return runMedia('image',text);}
    if(mode==='video'){return runMedia('video',text);}

    messages.push({role:'user',content:text||'Please look at the attached file(s).'});
    curAi=addMsg('assistant');curAi.innerHTML='<span class="cursor"></span>';curAi._raw='';
    const atts=attachments.slice();attachments=[];renderAttachs();
    await window.pywebview.api.send_message(messages,atts);
  }

  async function runMedia(kind,prompt){
    if(!prompt){finishMedia();const c=addMsg('assistant');c.innerHTML='<span style="color:#f0a4c4">Please type a prompt describing the '+kind+'.</span>';return;}
    curAi=addMsg('assistant');
    curAi.innerHTML='<span class="spinner"></span>Generating '+kind+'…'+(kind==='video'?' (this can take a while)':'');
    if(kind==='image'){await window.pywebview.api.generate_image(prompt);}
    else{await window.pywebview.api.generate_video(prompt);}
  }
  function finishMedia(){streaming=false;curAi=null;document.getElementById('sendBtn').disabled=false;}

  function setMode(m){
    mode=m;
    document.querySelectorAll('.mode').forEach(e=>e.classList.toggle('active', e.dataset.mode===m));
    const i=document.getElementById('input');
    i.placeholder = m==='chat' ? 'Message Personal AI…'
      : m==='image' ? 'Describe an image to generate…'
      : 'Describe a video to generate (experimental)…';
    document.getElementById('attachBtn').style.display = m==='chat' ? 'block':'none';
    document.getElementById('hint').textContent = m==='video'
      ? 'Video is experimental (NVIDIA Cosmos) — may be slow or unavailable on free tier'
      : 'Personal AI · responses may be inaccurate';
  }

  // ---- callbacks from Python ----
  window.onToken=function(tok){
    if(!curAi)return;
    curAi._raw=(curAi._raw||'')+tok;
    curAi.innerHTML=escapeHtml(curAi._raw)+'<span class="cursor"></span>';
    scrollDown();
  };
  window.onDone=function(){
    if(curAi){curAi.innerHTML=escapeHtml(curAi._raw||'');messages.push({role:'assistant',content:curAi._raw||''});}
    streaming=false;curAi=null;document.getElementById('sendBtn').disabled=false;
  };
  window.onImage=function(src){
    if(curAi){curAi.innerHTML='<img src="'+src+'" alt="generated image">';}
    finishMedia();scrollDown();
  };
  window.onVideo=function(src){
    if(curAi){curAi.innerHTML='<video controls autoplay loop src="'+src+'"></video>';}
    finishMedia();scrollDown();
  };
  window.onError=function(err){
    if(curAi){curAi.innerHTML='<span style="color:#f0a4c4">⚠ '+escapeHtml(err)+'</span>';}
    streaming=false;curAi=null;document.getElementById('sendBtn').disabled=false;scrollDown();
  };
</script>
</body>
</html>
"""


def main():
    api = Api()
    webview.create_window(
        APP_NAME,
        html=HTML.replace("__LOGO_B64__", LOGO),
        js_api=api,
        width=1080,
        height=720,
        min_size=(720, 520),
        background_color="#008080",
    )
    webview.start()


if __name__ == "__main__":
    main()
