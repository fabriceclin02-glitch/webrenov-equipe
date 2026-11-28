"""Télécharge la voix off française (Kokoro, gratuite, hors ligne ensuite)."""
import sys, urllib.request
from pathlib import Path
V = Path(__file__).resolve().parent.parent / "voix"; V.mkdir(exist_ok=True)
BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
for f in ("kokoro-v1.0.onnx", "voices-v1.0.bin"):
    if (V / f).exists() and (V / f).stat().st_size > 1_000_000:
        print("déjà là :", f); continue
    print("téléchargement :", f, "(quelques minutes)…", flush=True)
    urllib.request.urlretrieve(BASE + f, V / (f + ".part"))
    (V / (f + ".part")).replace(V / f)
print("Voix prête.")
