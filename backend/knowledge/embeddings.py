"""Optional semantic retrieval through the existing loopback Ollama service."""
import asyncio
from math import isfinite, sqrt

import httpx

from backend.reasoning.ollama import ReasoningError, loopback_client

MODEL = "nomic-embed-text:latest"


def normalized(values):
    if not isinstance(values, list) or not 1 <= len(values) <= 4096:
        raise ValueError("Invalid embedding shape.")
    if any(not isinstance(value, (int, float)) or not isfinite(value) for value in values):
        raise ValueError("Invalid embedding values.")
    norm = sqrt(sum(value * value for value in values))
    if not isfinite(norm) or not norm:
        raise ValueError("Invalid embedding magnitude.")
    return [value / norm for value in values]


async def embed(provider, texts, *, query=False):
    prefix = "search_query: " if query else "search_document: "
    try:
        async with asyncio.timeout(35), loopback_client(provider.port, provider.transport) as client:
            models = await provider.model_list(client, "/api/tags")
            model = next((row for row in models if row["name"] == MODEL), None)
            if not model:
                return None
            vectors = []
            for start in range(0, len(texts), 12):
                batch = texts[start:start + 12]
                response = await client.post("/api/embed", json={
                    "model": MODEL, "input": [prefix + text for text in batch], "truncate": False,
                    "keep_alive": 0 if start + len(batch) == len(texts) else "45s",
                })
                response.raise_for_status()
                rows = response.json()["embeddings"]
                if not isinstance(rows, list) or len(rows) != len(batch):
                    raise ValueError("Invalid embedding count.")
                vectors.extend(normalized(row) for row in rows)
            if not vectors or any(len(vector) != len(vectors[0]) for vector in vectors):
                raise ValueError("Embedding dimensions changed.")
            return MODEL + "@" + model["digest"], vectors
    except (httpx.HTTPError, ReasoningError, TimeoutError, ValueError, KeyError, TypeError, OverflowError):
        return None

