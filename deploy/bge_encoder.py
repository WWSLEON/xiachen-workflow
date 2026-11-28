"""Local encoder used for both the lyric index and natural-language queries."""
from pathlib import Path

MODEL_ID = "BAAI/bge-small-zh-v1.5"
MODEL_REVISION = "7999e1d3359715c523056ef9478215996d62a620"
MODEL_KEY = f"{MODEL_ID}@{MODEL_REVISION}:flagembedding-1.3.5:cls-l2-fp32:zh-query-v1:512"
MODEL_DIR = Path(__file__).resolve().parents[1] / "local_data/lyric-tools/semantic/model"
QUERY_INSTRUCTION = "为这个句子生成表示以用于检索相关文章："


class Encoder:
    def __init__(self):
        import torch
        from FlagEmbedding import FlagModel

        self.device = "mps" if torch.backends.mps.is_available() else "cpu"
        self.model = FlagModel(
            str(MODEL_DIR),
            devices=self.device,
            use_fp16=False,
            normalize_embeddings=True,
            query_instruction_for_retrieval=QUERY_INSTRUCTION,
            pooling_method="cls",
            batch_size=64,
        )

    def encode(self, texts: list[str], *, query=False):
        import numpy as np

        if not texts:
            return np.empty((0, 512), dtype=np.float32)
        method = self.model.encode_queries if query else self.model.encode_corpus
        return np.asarray(method(texts), dtype=np.float32)
