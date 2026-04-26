import cv2
import numpy as np
import onnxruntime as ort
from pathlib import Path

MODEL_PATH = Path("models/w600k_r50.onnx")
INPUT_SIZE = (112, 112)

session = ort.InferenceSession(
    MODEL_PATH.as_posix(),
    providers=["CPUExecutionProvider"]
)

input_name = session.get_inputs()[0].name
output_name = session.get_outputs()[0].name

def preprocess_arcface(face_bgr):
    
    h, w, _ = face_bgr.shape
    if h < 112 or w < 112:
        raise ValueError(f"Face too small: {face_bgr.shape}")

    face = cv2.resize(face_bgr, (112, 112))
    face = cv2.cvtColor(face, cv2.COLOR_BGR2RGB)
    face = face.astype(np.float32)
    face = (face - 127.5) / 128.0
    face = np.transpose(face, (2, 0, 1))
    face = np.expand_dims(face, axis=0)
    return face

def get_face_embedding(face_bgr: np.ndarray) -> np.ndarray:
    face_input = preprocess_arcface(face_bgr)

    emb = session.run(
        [output_name],
        {input_name: face_input}
    )[0]

    return emb[0]
