from pathlib import Path
import os, sys

BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
MODELS = BASE / "models"
PROFILE = Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "PhantomCam"
WIDTH, HEIGHT = 1280, 720
