"""Fetch the two pinned Apache-2.0 MiniLM artifacts during the image build."""

import hashlib
import os
from pathlib import Path
import time
from urllib.request import urlopen

MODEL = "https://huggingface.co/Xenova/all-MiniLM-L6-v2/resolve/751bff37182d3f1213fa05d7196b954e230abad9/"
FILES = {
    "tokenizer.json": "da0e79933b9ed51798a3ae27893d3c5fa4a201126cef75586296df9b4d2c62a0",
    "onnx/model_quantized.onnx": "afdb6f1a0e45b715d0bb9b11772f032c399babd23bfc31fed1c170afc848bdb1",
}


def main():
    folder = Path(os.getenv("MINILM_DIR", "/opt/minilm"))
    folder.mkdir(parents=True, exist_ok=True)
    for name, digest in FILES.items():
        path = folder / Path(name).name
        if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == digest:
            continue
        for attempt in range(3):
            try:
                with urlopen(MODEL + name, timeout=90) as response:
                    data = response.read(26000000)
                if hashlib.sha256(data).hexdigest() != digest:
                    raise ValueError("MiniLM file integrity check failed")
                path.write_bytes(data)
                break
            except (OSError, ValueError):
                if attempt == 2:
                    raise
                time.sleep(1 + attempt)


if __name__ == "__main__":
    main()
