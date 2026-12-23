"""Offline installer validation, without device enumeration, windows or model tasks."""
import hashlib
from .paths import MODELS, BASE

SHADER_SHA256 = "8d94e1fbc5e16e0df47b8340ca312cefe68a81ed88bfad4c03ea933f8bbd29f7"
MODELS_SHA256 = {
    "face_landmarker.task": "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff",
    "hand_landmarker.task": "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1",
    "selfie_segmenter_landscape.tflite": "490e9ea734313e0de10fa0cd9e3c6133e36ea4db2b7a49bde9ef019f72796b8e",
}


def verify():
    try:
        for name, expected in MODELS_SHA256.items():
            with (MODELS/name).open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                    return 2
        shader = BASE/"assets"/"composite.glsl"
        if not shader.is_file():
            return 3
        with shader.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != SHADER_SHA256:
                return 3
        import cv2, numpy, mediapipe, moderngl, glcontext
        from .ui import Panel
        from PySide6 import QtSvgWidgets, QtNetwork
        return 0
    except Exception as error:
        import sys
        if sys.stderr is not None:
            print(error,file=sys.stderr)
        return 1
