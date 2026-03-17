"""File format detection utilities for bioinformatics files."""

from __future__ import annotations

from typing import Literal

# Magic bytes for common bioinformatics/general file formats
_MAGIC_BYTES: dict[bytes, str] = {
    b"\x1f\x8b": "bam",        # gzip magic (BAM is bgzipped)
    b"%PDF": "pdf",
    b"BAM\x01": "bam",
}

# File extension to format mapping
_EXTENSION_MAP: dict[str, str] = {
    ".fasta": "fasta",
    ".fa": "fasta",
    ".fna": "fasta",
    ".faa": "fasta",
    ".ffn": "fasta",
    ".frn": "fasta",
    ".fas": "fasta",
    ".vcf": "vcf",
    ".bam": "bam",
    ".csv": "csv",
    ".tsv": "csv",
    ".pdf": "pdf",
}

_VALID_FORMATS = {"fasta", "vcf", "bam", "csv", "pdf", "unknown"}


def detect_file_format(
    filename: str, content_peek: bytes | None = None
) -> Literal["fasta", "vcf", "bam", "csv", "pdf", "unknown"]:
    """Detect bioinformatics file format from filename extension and/or magic bytes.

    When both filename and content_peek are provided, magic bytes take precedence
    for formats that have reliable magic byte signatures (BAM, PDF). For other
    formats, extension-based detection is used.

    Args:
        filename: The filename or path to detect format from.
        content_peek: Optional first bytes of the file for magic byte detection.

    Returns:
        Detected format string.
    """
    detected_from_magic: str | None = None
    detected_from_ext: str | None = None

    # Check magic bytes
    if content_peek is not None and len(content_peek) >= 2:
        for magic, fmt in _MAGIC_BYTES.items():
            if content_peek[: len(magic)] == magic:
                detected_from_magic = fmt
                break

        # Check for text-based format signatures
        if detected_from_magic is None:
            try:
                text_start = content_peek[:512].decode("utf-8", errors="ignore")
                stripped = text_start.lstrip()
                if stripped.startswith(">"):
                    detected_from_magic = "fasta"
                elif stripped.startswith("##fileformat=VCF"):
                    detected_from_magic = "vcf"
            except Exception:
                pass

    # Check extension
    if filename:
        lower = filename.lower()
        for ext, fmt in _EXTENSION_MAP.items():
            if lower.endswith(ext):
                detected_from_ext = fmt
                break

    # Magic bytes take priority for binary formats
    if detected_from_magic is not None:
        return detected_from_magic  # type: ignore[return-value]

    if detected_from_ext is not None:
        return detected_from_ext  # type: ignore[return-value]

    return "unknown"


def validate_vcf_header(content: str) -> bool:
    """Validate VCF file header format.

    Checks that:
    - The first line starts with ##fileformat=VCFv (meta-information line).
    - A #CHROM header line exists with the required columns.

    Args:
        content: The VCF file content (or at least the header portion).

    Returns:
        True if the header is valid VCF format, False otherwise.
    """
    if not content or not content.strip():
        return False

    lines = content.strip().splitlines()
    if not lines:
        return False

    # First line must be the fileformat meta-information
    first_line = lines[0].strip()
    if not first_line.startswith("##fileformat=VCFv"):
        return False

    # Check for version number after VCFv
    version_part = first_line[len("##fileformat=VCFv"):]
    if not version_part:
        return False

    # Must have a #CHROM header line
    required_columns = [
        "#CHROM", "POS", "ID", "REF", "ALT", "QUAL", "FILTER", "INFO",
    ]

    chrom_line_found = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("#CHROM"):
            columns = stripped.split("\t")
            if len(columns) < len(required_columns):
                return False
            for expected, actual in zip(required_columns, columns):
                if actual != expected:
                    return False
            chrom_line_found = True
            break

    return chrom_line_found
