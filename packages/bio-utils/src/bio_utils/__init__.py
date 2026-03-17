"""Shared bioinformatics utility library for Deep Genome Research."""

from bio_utils.file_formats import detect_file_format, validate_vcf_header
from bio_utils.identifiers import (
    is_valid_gene_symbol,
    normalize_sequence_id,
    parse_uniprot_id,
)
from bio_utils.sequence import (
    FastaRecord,
    VcfVariant,
    calculate_molecular_weight,
    detect_sequence_type,
    gc_content,
    parse_fasta,
    parse_vcf,
    reverse_complement,
    validate_fasta,
)

__all__ = [
    "FastaRecord",
    "VcfVariant",
    "calculate_molecular_weight",
    "detect_file_format",
    "detect_sequence_type",
    "gc_content",
    "is_valid_gene_symbol",
    "normalize_sequence_id",
    "parse_fasta",
    "parse_uniprot_id",
    "parse_vcf",
    "reverse_complement",
    "validate_fasta",
    "validate_vcf_header",
]
