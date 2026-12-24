"""CPU MiniLM encoder for small Docker services. No remote embedding calls."""

from pathlib import Path
import os


class MiniLM:
    def __init__(self):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        root = Path(os.getenv("MINILM_DIR", "/opt/minilm"))
        self.tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = opts.inter_op_num_threads = 1
        opts.enable_cpu_mem_arena = False
        opts.enable_mem_pattern = False
        self.session = ort.InferenceSession(
            str(root / "model_quantized.onnx"),
            sess_options=opts,
            providers=["CPUExecutionProvider"],
        )
        self.inputs = [v.name for v in self.session.get_inputs()]

    def embed_texts(self, texts):
        import numpy as np

        result = []
        for start in range(0, len(texts), 3):
            tokens = self.tokenizer.encode_batch(texts[start : start + 3])
            mask = np.array([t.attention_mask for t in tokens], dtype=np.int64)
            values = {
                "input_ids": np.array([t.ids for t in tokens], dtype=np.int64),
                "attention_mask": mask,
                "token_type_ids": np.zeros_like(mask),
            }
            hidden = self.session.run(None, {k: values[k] for k in self.inputs})[0]
            masked = hidden * mask[:, :, None].astype(np.float32)
            means = masked.sum(axis=1) / mask.sum(axis=1, keepdims=True).clip(min=1)
            normal = means / np.linalg.norm(means, axis=1, keepdims=True).clip(
                min=1e-12
            )
            result.extend(normal.astype(np.float32).tolist())
        return result

    def embed_text(self, query):
        return self.embed_texts([query])[0]
