"""Variant Effect Agent — ClinVar annotation, pathogenicity prediction,
ESM-1v zero-shot scoring, population frequencies, and integrated functional impact."""

from variant_effect.agent import build_variant_effect_graph
from variant_effect.state import VariantEffectState

__all__ = ["VariantEffectState", "build_variant_effect_graph"]
