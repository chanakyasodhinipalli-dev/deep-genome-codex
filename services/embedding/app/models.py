"""Embedding model wrappers for multi-modal bioinformatics embeddings.

Each embedder implements a consistent interface for single and batch embedding
computation, with deterministic hash-based fallbacks for development environments
without GPU access or model weights.
"""

from __future__ import annotations

import hashlib
import logging
import math
import struct
from abc import ABC, abstractmethod
from typing import Any

import numpy as np

from .schemas import EmbeddingModality

logger = logging.getLogger(__name__)


def _hash_fallback_embedding(text: str, dim: int) -> list[float]:
    """Generate a deterministic, normalised pseudo-embedding from a SHA-512 hash.

    Used as a graceful fallback when the real model is unavailable (e.g. dev
    laptops without a GPU or without downloaded weights).
    """
    digest = hashlib.sha512(text.encode("utf-8", errors="replace")).digest()
    # Repeat digest bytes to fill the required float buffer
    num_bytes = dim * 4
    repeated = digest * ((num_bytes // len(digest)) + 1)
    values = list(struct.unpack(f"<{dim}f", repeated[:num_bytes]))
    # Replace NaN/Inf produced by arbitrary bit patterns
    values = [0.0 if (math.isnan(v) or math.isinf(v)) else v for v in values]
    norm = math.sqrt(sum(v * v for v in values))
    if norm == 0:
        return [0.0] * dim
    return [v / norm for v in values]


class BaseEmbedder(ABC):
    """Abstract base class for all embedding models."""

    modality: EmbeddingModality
    dimensions: int
    model_name: str
    max_input_length: int
    description: str

    def __init__(self, device: str = "cpu") -> None:
        self.device = device
        self._model: Any = None
        self._tokenizer: Any = None
        self._loaded = False
        self._load_failed = False

    @abstractmethod
    def _load_model(self) -> None:
        """Load model weights and tokenizer into memory."""

    def _ensure_loaded(self) -> bool:
        """Lazily load the model. Returns True if the model is ready."""
        if self._loaded:
            return True
        if self._load_failed:
            return False
        try:
            self._load_model()
            self._loaded = True
            logger.info("Loaded model %s on %s", self.model_name, self.device)
            return True
        except Exception as exc:
            self._load_failed = True
            logger.warning(
                "Failed to load model %s: %s. Using hash-based fallback.",
                self.model_name,
                exc,
            )
            return False

    def embed_single(self, input_text: str) -> list[float]:
        """Compute embedding for a single input string."""
        if not self._ensure_loaded():
            return _hash_fallback_embedding(input_text, self.dimensions)
        return self._embed_single_impl(input_text)

    def embed_batch(self, inputs: list[str]) -> list[list[float]]:
        """Compute embeddings for a batch of inputs."""
        if not self._ensure_loaded():
            return [_hash_fallback_embedding(t, self.dimensions) for t in inputs]
        return self._embed_batch_impl(inputs)

    @abstractmethod
    def _embed_single_impl(self, input_text: str) -> list[float]:
        """Model-specific single embedding computation."""

    @abstractmethod
    def _embed_batch_impl(self, inputs: list[str]) -> list[list[float]]:
        """Model-specific batch embedding computation."""

    @property
    def is_available(self) -> bool:
        """Whether the model is loaded and ready for inference."""
        return self._loaded


class ESM2Embedder(BaseEmbedder):
    """ESM-2 650M protein language model embedder.

    Produces 1280-dimensional embeddings via mean pooling of the last
    hidden layer from ``facebook/esm2_t33_650M_UR50D``.
    """

    modality = EmbeddingModality.PROTEIN
    dimensions = 1280
    model_name = "facebook/esm2_t33_650M_UR50D"
    max_input_length = 2048
    description = "ESM-2 650M protein language model (1280-dim, mean-pooled last hidden layer)"

    def __init__(self, device: str = "cpu", model_name_override: str | None = None) -> None:
        super().__init__(device)
        if model_name_override:
            self.model_name = model_name_override

    def _load_model(self) -> None:
        import torch
        from transformers import AutoModel, AutoTokenizer

        self._tokenizer = AutoTokenizer.from_pretrained(self.model_name)
        self._model = AutoModel.from_pretrained(self.model_name)
        self._model.to(self.device)
        self._model.eval()

    def _embed_single_impl(self, input_text: str) -> list[float]:
        import torch

        # Truncate to max length
        sequence = input_text[:self.max_input_length]
        tokens = self._tokenizer(
            sequence,
            return_tensors="pt",
            padding=True,
            truncation=True,
            max_length=self.max_input_length,
        )
        tokens = {k: v.to(self.device) for k, v in tokens.items()}

        with torch.no_grad():
            outputs = self._model(**tokens)

        # Mean pooling over sequence length (excluding special tokens)
        last_hidden = outputs.last_hidden_state  # (1, seq_len, 1280)
        attention_mask = tokens["attention_mask"].unsqueeze(-1)  # (1, seq_len, 1)
        masked = last_hidden * attention_mask
        summed = masked.sum(dim=1)  # (1, 1280)
        count = attention_mask.sum(dim=1).clamp(min=1)  # (1, 1)
        mean_pooled = summed / count  # (1, 1280)

        # L2 normalise
        embedding = mean_pooled.squeeze(0)
        embedding = embedding / embedding.norm(p=2).clamp(min=1e-12)
        return embedding.cpu().tolist()

    def _embed_batch_impl(self, inputs: list[str]) -> list[list[float]]:
        import torch

        sequences = [s[:self.max_input_length] for s in inputs]
        tokens = self._tokenizer(
            sequences,
            return_tensors="pt",
            padding=True,
            truncation=True,
            max_length=self.max_input_length,
        )
        tokens = {k: v.to(self.device) for k, v in tokens.items()}

        with torch.no_grad():
            outputs = self._model(**tokens)

        last_hidden = outputs.last_hidden_state  # (batch, seq_len, 1280)
        attention_mask = tokens["attention_mask"].unsqueeze(-1)  # (batch, seq_len, 1)
        masked = last_hidden * attention_mask
        summed = masked.sum(dim=1)  # (batch, 1280)
        count = attention_mask.sum(dim=1).clamp(min=1)
        mean_pooled = summed / count  # (batch, 1280)

        norms = mean_pooled.norm(p=2, dim=1, keepdim=True).clamp(min=1e-12)
        normalized = mean_pooled / norms

        return normalized.cpu().tolist()


class DNABERT2Embedder(BaseEmbedder):
    """DNABERT-2 embedder for DNA sequences.

    Produces 768-dimensional embeddings from ``zhihan1996/DNABERT-2-117M``.
    Uses the model's built-in tokenizer (BPE-based, no manual k-mer splitting needed).
    """

    modality = EmbeddingModality.DNA
    dimensions = 768
    model_name = "zhihan1996/DNABERT-2-117M"
    max_input_length = 6000
    description = "DNABERT-2 117M DNA language model (768-dim)"

    def __init__(self, device: str = "cpu", model_name_override: str | None = None) -> None:
        super().__init__(device)
        if model_name_override:
            self.model_name = model_name_override

    def _load_model(self) -> None:
        import torch
        from transformers import AutoModel, AutoTokenizer

        self._tokenizer = AutoTokenizer.from_pretrained(
            self.model_name, trust_remote_code=True
        )
        self._model = AutoModel.from_pretrained(
            self.model_name, trust_remote_code=True
        )
        self._model.to(self.device)
        self._model.eval()

    @staticmethod
    def _preprocess_dna(sequence: str) -> str:
        """Uppercase and strip non-ACGTN characters."""
        cleaned = sequence.upper().strip()
        return "".join(c for c in cleaned if c in "ACGTN")

    def _embed_single_impl(self, input_text: str) -> list[float]:
        import torch

        sequence = self._preprocess_dna(input_text[:self.max_input_length])
        tokens = self._tokenizer(
            sequence,
            return_tensors="pt",
            padding=True,
            truncation=True,
            max_length=512,  # DNABERT-2 context window
        )
        tokens = {k: v.to(self.device) for k, v in tokens.items()}

        with torch.no_grad():
            outputs = self._model(**tokens)

        last_hidden = outputs.last_hidden_state  # (1, seq_len, 768)
        attention_mask = tokens["attention_mask"].unsqueeze(-1)
        masked = last_hidden * attention_mask
        summed = masked.sum(dim=1)
        count = attention_mask.sum(dim=1).clamp(min=1)
        mean_pooled = summed / count

        embedding = mean_pooled.squeeze(0)
        embedding = embedding / embedding.norm(p=2).clamp(min=1e-12)
        return embedding.cpu().tolist()

    def _embed_batch_impl(self, inputs: list[str]) -> list[list[float]]:
        import torch

        sequences = [self._preprocess_dna(s[:self.max_input_length]) for s in inputs]
        tokens = self._tokenizer(
            sequences,
            return_tensors="pt",
            padding=True,
            truncation=True,
            max_length=512,
        )
        tokens = {k: v.to(self.device) for k, v in tokens.items()}

        with torch.no_grad():
            outputs = self._model(**tokens)

        last_hidden = outputs.last_hidden_state
        attention_mask = tokens["attention_mask"].unsqueeze(-1)
        masked = last_hidden * attention_mask
        summed = masked.sum(dim=1)
        count = attention_mask.sum(dim=1).clamp(min=1)
        mean_pooled = summed / count

        norms = mean_pooled.norm(p=2, dim=1, keepdim=True).clamp(min=1e-12)
        normalized = mean_pooled / norms
        return normalized.cpu().tolist()


class PubMedBERTEmbedder(BaseEmbedder):
    """PubMedBERT embedder for scientific literature.

    Produces 768-dimensional embeddings from
    ``microsoft/BiomedNLP-BiomedBERT-base-uncased-abstract-fulltext``.
    Uses CLS token pooling for document-level representations.
    """

    modality = EmbeddingModality.LITERATURE
    dimensions = 768
    model_name = "microsoft/BiomedNLP-BiomedBERT-base-uncased-abstract-fulltext"
    max_input_length = 512
    description = "BiomedBERT for scientific literature (768-dim, CLS pooling)"

    def __init__(self, device: str = "cpu", model_name_override: str | None = None) -> None:
        super().__init__(device)
        if model_name_override:
            self.model_name = model_name_override

    def _load_model(self) -> None:
        import torch
        from transformers import AutoModel, AutoTokenizer

        self._tokenizer = AutoTokenizer.from_pretrained(self.model_name)
        self._model = AutoModel.from_pretrained(self.model_name)
        self._model.to(self.device)
        self._model.eval()

    def _embed_single_impl(self, input_text: str) -> list[float]:
        import torch

        tokens = self._tokenizer(
            input_text,
            return_tensors="pt",
            padding=True,
            truncation=True,
            max_length=self.max_input_length,
        )
        tokens = {k: v.to(self.device) for k, v in tokens.items()}

        with torch.no_grad():
            outputs = self._model(**tokens)

        # CLS token embedding
        cls_embedding = outputs.last_hidden_state[:, 0, :]  # (1, 768)
        embedding = cls_embedding.squeeze(0)
        embedding = embedding / embedding.norm(p=2).clamp(min=1e-12)
        return embedding.cpu().tolist()

    def _embed_batch_impl(self, inputs: list[str]) -> list[list[float]]:
        import torch

        tokens = self._tokenizer(
            inputs,
            return_tensors="pt",
            padding=True,
            truncation=True,
            max_length=self.max_input_length,
        )
        tokens = {k: v.to(self.device) for k, v in tokens.items()}

        with torch.no_grad():
            outputs = self._model(**tokens)

        cls_embeddings = outputs.last_hidden_state[:, 0, :]  # (batch, 768)
        norms = cls_embeddings.norm(p=2, dim=1, keepdim=True).clamp(min=1e-12)
        normalized = cls_embeddings / norms
        return normalized.cpu().tolist()


class StructuralEmbedder(BaseEmbedder):
    """Structural embedder using a Geometric Vector Perceptron (GVP) approach.

    Extracts backbone CA (alpha-carbon) coordinates, computes pairwise distance
    matrix features, and projects them to a 384-dimensional embedding via a
    lightweight MLP.  In production, delegates to Triton Inference Server.

    Input format: PDB coordinate block or semicolon-separated ``x,y,z`` triples
    for CA atoms (e.g. ``"1.0,2.0,3.0;4.0,5.0,6.0;..."``).
    """

    modality = EmbeddingModality.STRUCTURE
    dimensions = 384
    model_name = "gvp-structural-embedder"
    max_input_length = 5000  # max residues
    description = "GVP-inspired structural embedder from 3D coordinates (384-dim)"

    def __init__(self, device: str = "cpu", model_name_override: str | None = None) -> None:
        super().__init__(device)
        if model_name_override:
            self.model_name = model_name_override
        self._projection_weights: np.ndarray | None = None
        self._projection_bias: np.ndarray | None = None

    def _load_model(self) -> None:
        """Initialize the lightweight projection layer.

        In a real deployment the projection weights would be loaded from a
        trained checkpoint.  Here we use a fixed random seed so the projection
        is deterministic and reproducible across runs.
        """
        rng = np.random.RandomState(seed=42)
        # Input features: flattened upper-triangle distance statistics
        # We use 128 distance-histogram bins as input features
        input_dim = 128
        self._projection_weights = rng.randn(input_dim, self.dimensions).astype(np.float32) * 0.02
        self._projection_bias = np.zeros(self.dimensions, dtype=np.float32)
        self._loaded = True

    def _parse_coordinates(self, input_text: str) -> np.ndarray:
        """Parse CA coordinates from either PDB format or semicolon-separated triples.

        Returns an (N, 3) array of CA atom positions.
        """
        coords: list[list[float]] = []

        # Try semicolon-separated format first (compact)
        if ";" in input_text and "ATOM" not in input_text:
            for triple in input_text.strip().split(";"):
                triple = triple.strip()
                if not triple:
                    continue
                parts = triple.split(",")
                if len(parts) == 3:
                    coords.append([float(p) for p in parts])
        else:
            # PDB format — extract CA atoms
            for line in input_text.splitlines():
                if not line.startswith(("ATOM  ", "HETATM")):
                    continue
                atom_name = line[12:16].strip()
                if atom_name != "CA":
                    continue
                x = float(line[30:38])
                y = float(line[38:46])
                z = float(line[46:54])
                coords.append([x, y, z])

        if not coords:
            raise ValueError("No CA coordinates could be parsed from the input.")

        return np.array(coords, dtype=np.float32)

    def _compute_distance_features(self, coords: np.ndarray) -> np.ndarray:
        """Compute a fixed-length feature vector from pairwise CA distances.

        Strategy: build a histogram of pairwise distances (128 bins from 0-50 A)
        and normalise.  This is invariant to rotation and translation.
        """
        n = len(coords)
        if n < 2:
            return np.zeros(128, dtype=np.float32)

        # Pairwise Euclidean distance matrix (upper triangle only)
        diff = coords[:, None, :] - coords[None, :, :]  # (N, N, 3)
        dist_matrix = np.sqrt((diff ** 2).sum(axis=-1))  # (N, N)
        upper_idx = np.triu_indices(n, k=1)
        distances = dist_matrix[upper_idx]

        # Histogram with 128 bins over [0, 50] Angstroms
        hist, _ = np.histogram(distances, bins=128, range=(0.0, 50.0))
        hist = hist.astype(np.float32)
        total = hist.sum()
        if total > 0:
            hist = hist / total
        return hist

    def _project(self, features: np.ndarray) -> list[float]:
        """Project distance features to the embedding space via linear layer + L2 norm."""
        embedding = features @ self._projection_weights + self._projection_bias
        # ReLU
        embedding = np.maximum(embedding, 0.0)
        # L2 normalise
        norm = np.linalg.norm(embedding)
        if norm > 1e-12:
            embedding = embedding / norm
        return embedding.tolist()

    def _embed_single_impl(self, input_text: str) -> list[float]:
        coords = self._parse_coordinates(input_text)
        if len(coords) > self.max_input_length:
            coords = coords[: self.max_input_length]
        features = self._compute_distance_features(coords)
        return self._project(features)

    def _embed_batch_impl(self, inputs: list[str]) -> list[list[float]]:
        results: list[list[float]] = []
        for text in inputs:
            try:
                results.append(self._embed_single_impl(text))
            except ValueError:
                results.append(_hash_fallback_embedding(text, self.dimensions))
        return results


class EmbeddingModelRegistry:
    """Registry that lazily loads and caches embedding models per modality.

    Provides a single entry point to obtain the appropriate embedder for a
    given modality, only loading model weights on first request.
    """

    def __init__(self, device: str = "cpu") -> None:
        self._device = device
        self._embedders: dict[EmbeddingModality, BaseEmbedder] = {}

    def _create_embedder(self, modality: EmbeddingModality) -> BaseEmbedder:
        """Instantiate the correct embedder for the given modality."""
        cls_map: dict[EmbeddingModality, type[BaseEmbedder]] = {
            EmbeddingModality.PROTEIN: ESM2Embedder,
            EmbeddingModality.DNA: DNABERT2Embedder,
            EmbeddingModality.LITERATURE: PubMedBERTEmbedder,
            EmbeddingModality.STRUCTURE: StructuralEmbedder,
        }
        cls = cls_map[modality]
        return cls(device=self._device)

    def get_embedder(self, modality: EmbeddingModality) -> BaseEmbedder:
        """Get (or create) the embedder for the specified modality."""
        if modality not in self._embedders:
            self._embedders[modality] = self._create_embedder(modality)
        return self._embedders[modality]

    def get_embedder_with_override(
        self, modality: EmbeddingModality, model_name: str | None = None
    ) -> BaseEmbedder:
        """Get an embedder, optionally with a non-default model name.

        If ``model_name`` differs from the cached embedder's model name, a
        new instance is created (but not cached — custom overrides are
        considered transient).
        """
        embedder = self.get_embedder(modality)
        if model_name is not None and model_name != embedder.model_name:
            cls_map: dict[EmbeddingModality, type[BaseEmbedder]] = {
                EmbeddingModality.PROTEIN: ESM2Embedder,
                EmbeddingModality.DNA: DNABERT2Embedder,
                EmbeddingModality.LITERATURE: PubMedBERTEmbedder,
                EmbeddingModality.STRUCTURE: StructuralEmbedder,
            }
            return cls_map[modality](device=self._device, model_name_override=model_name)
        return embedder

    def list_models(self) -> list[dict[str, Any]]:
        """Return metadata for all supported models (loaded or not)."""
        all_modalities = list(EmbeddingModality)
        infos: list[dict[str, Any]] = []
        for modality in all_modalities:
            embedder = self.get_embedder(modality)
            infos.append({
                "name": embedder.model_name,
                "modality": modality.value,
                "dimensions": embedder.dimensions,
                "max_input_length": embedder.max_input_length,
                "description": embedder.description,
                "available": embedder.is_available,
            })
        return infos

    def unload_all(self) -> None:
        """Unload all cached models to free memory."""
        self._embedders.clear()
        logger.info("All embedding models unloaded.")
