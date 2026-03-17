"""Utility functions for bioinformatics sequences."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

# Valid IUPAC characters for each sequence type
_DNA_CHARS = set("ACGTNacgtn")
_RNA_CHARS = set("ACGUNacgun")
_PROTEIN_CHARS = set("ACDEFGHIKLMNPQRSTVWYXacdefghiklmnpqrstvwyx*")
_IUPAC_DNA_AMBIGUITY = set("RYSWKMBDHVryswkmbdhv")
_EXTENDED_DNA_CHARS = _DNA_CHARS | _IUPAC_DNA_AMBIGUITY

# Average residue molecular weights (daltons)
_AMINO_ACID_WEIGHTS: dict[str, float] = {
    "A": 89.09, "R": 174.20, "N": 132.12, "D": 133.10, "C": 121.16,
    "E": 147.13, "Q": 146.15, "G": 75.03, "H": 155.16, "I": 131.17,
    "L": 131.17, "K": 146.19, "M": 149.21, "F": 165.19, "P": 115.13,
    "S": 105.09, "T": 119.12, "W": 204.23, "Y": 181.19, "V": 117.15,
}

_DNA_NUCLEOTIDE_WEIGHTS: dict[str, float] = {
    "A": 331.22, "C": 307.19, "G": 347.22, "T": 322.21,
}

_RNA_NUCLEOTIDE_WEIGHTS: dict[str, float] = {
    "A": 347.22, "C": 323.19, "G": 363.22, "U": 324.18,
}

_DNA_COMPLEMENT: dict[str, str] = {
    "A": "T", "T": "A", "C": "G", "G": "C",
    "a": "t", "t": "a", "c": "g", "g": "c",
    "N": "N", "n": "n",
    "R": "Y", "Y": "R", "S": "S", "W": "W",
    "K": "M", "M": "K", "B": "V", "V": "B",
    "D": "H", "H": "D",
    "r": "y", "y": "r", "s": "s", "w": "w",
    "k": "m", "m": "k", "b": "v", "v": "b",
    "d": "h", "h": "d",
}

_WATER_WEIGHT = 18.015


@dataclass(frozen=True, slots=True)
class FastaRecord:
    """Represents a single record in a FASTA file."""

    id: str
    description: str
    sequence: str


def validate_fasta(content: str) -> bool:
    """Validate FASTA format.

    Checks that:
    - Content is not empty.
    - At least one header line starts with '>'.
    - Each header is followed by at least one line of sequence data.
    - Sequence lines contain only valid amino acid or nucleotide characters
      (plus whitespace which is stripped).

    Args:
        content: The FASTA content string to validate.

    Returns:
        True if the content is valid FASTA format, False otherwise.
    """
    if not content or not content.strip():
        return False

    lines = content.strip().splitlines()
    if not lines:
        return False

    # Must start with a header line
    if not lines[0].startswith(">"):
        return False

    valid_seq_chars = _PROTEIN_CHARS | _EXTENDED_DNA_CHARS | _RNA_CHARS | {"-", "."}
    found_header = False
    has_sequence_after_header = False
    expecting_sequence = False

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue

        if stripped.startswith(">"):
            if expecting_sequence and not has_sequence_after_header:
                # Previous header had no sequence
                return False
            if not stripped[1:].strip():
                # Empty header (just ">")
                return False
            found_header = True
            expecting_sequence = True
            has_sequence_after_header = False
        else:
            if not expecting_sequence:
                # Sequence data before any header
                return False
            # Validate sequence characters
            seq_chars = set(stripped)
            if not seq_chars.issubset(valid_seq_chars):
                return False
            has_sequence_after_header = True

    # Must have found at least one header and the last header must have sequence
    return found_header and has_sequence_after_header


def parse_fasta(content: str) -> list[FastaRecord]:
    """Parse multi-sequence FASTA content into a list of FastaRecord objects.

    Args:
        content: The FASTA content string to parse.

    Returns:
        List of FastaRecord objects.

    Raises:
        ValueError: If the content is not valid FASTA format.
    """
    if not content or not content.strip():
        raise ValueError("Empty FASTA content")

    records: list[FastaRecord] = []
    current_id: str | None = None
    current_description: str = ""
    current_sequence_parts: list[str] = []

    for line in content.strip().splitlines():
        stripped = line.strip()
        if not stripped:
            continue

        if stripped.startswith(">"):
            # Save previous record
            if current_id is not None:
                sequence = "".join(current_sequence_parts)
                if not sequence:
                    raise ValueError(
                        f"Header '{current_id}' has no sequence data"
                    )
                records.append(
                    FastaRecord(
                        id=current_id,
                        description=current_description,
                        sequence=sequence,
                    )
                )

            # Parse new header
            header = stripped[1:].strip()
            parts = header.split(None, 1)
            current_id = parts[0] if parts else ""
            current_description = parts[1] if len(parts) > 1 else ""
            current_sequence_parts = []
        else:
            if current_id is None:
                raise ValueError("Sequence data found before any header line")
            current_sequence_parts.append(stripped)

    # Save last record
    if current_id is not None:
        sequence = "".join(current_sequence_parts)
        if not sequence:
            raise ValueError(f"Header '{current_id}' has no sequence data")
        records.append(
            FastaRecord(
                id=current_id,
                description=current_description,
                sequence=sequence,
            )
        )

    if not records:
        raise ValueError("No FASTA records found")

    return records


def detect_sequence_type(
    sequence: str,
) -> Literal["protein", "dna", "rna", "unknown"]:
    """Detect whether a sequence is protein, DNA, or RNA.

    Detection logic:
    - If the sequence contains U but not T, it's RNA.
    - If the sequence contains only DNA characters (ACGTN + ambiguity codes),
      it's DNA.
    - If it contains amino acid characters not in the DNA/RNA alphabet, it's
      protein.
    - Otherwise, unknown.

    Args:
        sequence: The sequence string to analyze.

    Returns:
        One of "protein", "dna", "rna", or "unknown".
    """
    if not sequence or not sequence.strip():
        return "unknown"

    cleaned = re.sub(r"\s+", "", sequence).upper()
    if not cleaned:
        return "unknown"

    char_set = set(cleaned)

    # Remove gap/stop characters for classification
    char_set.discard("-")
    char_set.discard(".")
    char_set.discard("*")

    if not char_set:
        return "unknown"

    has_u = "U" in char_set
    has_t = "T" in char_set

    # Characters unique to proteins (not found in DNA/RNA)
    protein_only_chars = char_set - _EXTENDED_DNA_CHARS - _RNA_CHARS
    # Remove uppercase versions we already handle
    protein_only_upper = {c.upper() for c in protein_only_chars}

    if protein_only_upper:
        return "protein"

    if has_u and not has_t:
        return "rna"

    if char_set.issubset({c.upper() for c in _EXTENDED_DNA_CHARS}):
        return "dna"

    return "unknown"


def reverse_complement(sequence: str) -> str:
    """Return the reverse complement of a DNA sequence.

    Supports IUPAC ambiguity codes and preserves case.

    Args:
        sequence: A DNA sequence string.

    Returns:
        The reverse complement string.

    Raises:
        ValueError: If the sequence contains invalid characters.
    """
    if not sequence:
        return ""

    result: list[str] = []
    for char in sequence:
        complement = _DNA_COMPLEMENT.get(char)
        if complement is None:
            raise ValueError(
                f"Invalid DNA character '{char}' — cannot compute complement"
            )
        result.append(complement)

    result.reverse()
    return "".join(result)


def calculate_molecular_weight(
    sequence: str, seq_type: Literal["protein", "dna", "rna"]
) -> float:
    """Calculate the approximate molecular weight of a sequence.

    For proteins, uses average isotopic amino acid residue weights and accounts
    for water loss during peptide bond formation. For nucleic acids, uses average
    nucleotide weights.

    Args:
        sequence: The sequence string (single-letter codes).
        seq_type: One of "protein", "dna", or "rna".

    Returns:
        Molecular weight in daltons (Da).

    Raises:
        ValueError: If the sequence is empty or contains invalid characters for
            the specified type.
    """
    cleaned = re.sub(r"\s+", "", sequence).upper()
    if not cleaned:
        raise ValueError("Empty sequence")

    weight_table: dict[str, float]
    if seq_type == "protein":
        weight_table = _AMINO_ACID_WEIGHTS
    elif seq_type == "dna":
        weight_table = _DNA_NUCLEOTIDE_WEIGHTS
    elif seq_type == "rna":
        weight_table = _RNA_NUCLEOTIDE_WEIGHTS
    else:
        raise ValueError(f"Unknown sequence type: {seq_type}")

    total = 0.0
    for char in cleaned:
        w = weight_table.get(char)
        if w is None:
            raise ValueError(
                f"Invalid character '{char}' for sequence type '{seq_type}'"
            )
        total += w

    # Subtract water lost during bond formation (n-1 peptide/phosphodiester bonds)
    if len(cleaned) > 1:
        total -= (len(cleaned) - 1) * _WATER_WEIGHT

    return round(total, 2)


def gc_content(sequence: str) -> float:
    """Calculate the GC content of a DNA or RNA sequence.

    Args:
        sequence: A DNA or RNA sequence string.

    Returns:
        GC content as a fraction between 0.0 and 1.0.

    Raises:
        ValueError: If the sequence is empty.
    """
    cleaned = re.sub(r"\s+", "", sequence).upper()
    if not cleaned:
        raise ValueError("Empty sequence")

    gc_count = cleaned.count("G") + cleaned.count("C")
    return gc_count / len(cleaned)


# ── VCF parsing ────────────────────────────────────────────────────


_VCF_REQUIRED_COLUMNS = [
    "#CHROM", "POS", "ID", "REF", "ALT", "QUAL", "FILTER", "INFO",
]


@dataclass(frozen=True, slots=True)
class VcfVariant:
    """A single variant record from a VCF file."""

    chrom: str
    pos: int
    id: str
    ref: str
    alt: str
    qual: float | None
    filter: str
    info: dict[str, str]
    genotypes: list[str]  # per-sample GT fields


def parse_vcf(content: str) -> tuple[dict[str, str], list[VcfVariant]]:
    """Parse VCF file content into header metadata and variant records.

    Parses ``##key=value`` meta-information lines into a metadata dict,
    validates the ``#CHROM`` header line, then parses each data row into a
    :class:`VcfVariant`.

    Multi-allelic ALT alleles (comma-separated) are kept as-is in the
    ``alt`` field.  The INFO column is split into a ``dict[str, str]``
    (flags without a value are stored with an empty-string value).
    Genotype columns (FORMAT + per-sample fields) are extracted as a
    list of GT strings; if no FORMAT column is present the list is empty.

    Args:
        content: Full text content of a VCF file.

    Returns:
        A tuple of ``(metadata, variants)`` where *metadata* maps
        meta-information keys to their values and *variants* is a list
        of :class:`VcfVariant` objects.

    Raises:
        ValueError: If the content is empty, lacks the required
            ``##fileformat`` line, or has a malformed ``#CHROM`` header.
    """
    if not content or not content.strip():
        raise ValueError("Empty VCF content")

    lines = content.strip().splitlines()

    metadata: dict[str, str] = {}
    header_columns: list[str] | None = None
    data_start_idx: int = 0
    sample_count: int = 0

    for idx, raw_line in enumerate(lines):
        line = raw_line.strip()
        if not line:
            continue

        if line.startswith("##"):
            # Meta-information line: ##key=value
            eq_pos = line.find("=", 2)
            if eq_pos != -1:
                key = line[2:eq_pos]
                value = line[eq_pos + 1:]
                metadata[key] = value
        elif line.startswith("#CHROM") or line.startswith("#chrom"):
            header_columns = line.split("\t")
            if len(header_columns) < len(_VCF_REQUIRED_COLUMNS):
                raise ValueError(
                    f"#CHROM header has {len(header_columns)} columns, "
                    f"expected at least {len(_VCF_REQUIRED_COLUMNS)}"
                )
            for expected, actual in zip(_VCF_REQUIRED_COLUMNS, header_columns):
                if actual != expected:
                    raise ValueError(
                        f"Expected column '{expected}' but found '{actual}'"
                    )
            # Columns beyond the 8 required + optional FORMAT are sample columns
            if len(header_columns) > 9:
                sample_count = len(header_columns) - 9
            elif len(header_columns) == 9:
                # FORMAT column present but no samples
                sample_count = 0
            data_start_idx = idx + 1
            break
        else:
            raise ValueError(
                "Expected ##fileformat meta-information or #CHROM header, "
                f"got: {line[:80]}"
            )

    if header_columns is None:
        raise ValueError("Missing #CHROM header line")

    if "fileformat" not in metadata:
        raise ValueError("Missing ##fileformat meta-information line")

    # Parse data rows
    variants: list[VcfVariant] = []
    has_format = len(header_columns) >= 9

    for idx in range(data_start_idx, len(lines)):
        line = lines[idx].strip()
        if not line or line.startswith("#"):
            continue

        fields = line.split("\t")
        if len(fields) < 8:
            raise ValueError(
                f"Data row {idx + 1} has {len(fields)} fields, expected at least 8"
            )

        chrom = fields[0]

        try:
            pos = int(fields[1])
        except ValueError:
            raise ValueError(
                f"Invalid POS value '{fields[1]}' on row {idx + 1}"
            )

        variant_id = fields[2]
        ref = fields[3]
        alt = fields[4]  # keep multi-allelic comma-separated as-is

        # QUAL: '.' means missing
        qual_str = fields[5]
        qual: float | None = None
        if qual_str != ".":
            try:
                qual = float(qual_str)
            except ValueError:
                raise ValueError(
                    f"Invalid QUAL value '{qual_str}' on row {idx + 1}"
                )

        filter_val = fields[6]

        # Parse INFO field into dict
        info: dict[str, str] = {}
        info_str = fields[7]
        if info_str != ".":
            for entry in info_str.split(";"):
                if not entry:
                    continue
                if "=" in entry:
                    k, v = entry.split("=", 1)
                    info[k] = v
                else:
                    # Flag field (no value)
                    info[entry] = ""

        # Extract genotype columns
        genotypes: list[str] = []
        if has_format and len(fields) > 9:
            # FORMAT is fields[8], sample data starts at fields[9]
            format_keys = fields[8].split(":")
            gt_index = format_keys.index("GT") if "GT" in format_keys else 0
            for sample_field in fields[9:]:
                sample_values = sample_field.split(":")
                if gt_index < len(sample_values):
                    genotypes.append(sample_values[gt_index])
                else:
                    genotypes.append(".")

        variants.append(
            VcfVariant(
                chrom=chrom,
                pos=pos,
                id=variant_id,
                ref=ref,
                alt=alt,
                qual=qual,
                filter=filter_val,
                info=info,
                genotypes=genotypes,
            )
        )

    return metadata, variants
