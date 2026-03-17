"""Utilities for parsing and validating biological identifiers."""

from __future__ import annotations

import re

# UniProt accession pattern: 6 or 10 alphanumeric characters
# Format: [OPQ][0-9][A-Z0-9]{3}[0-9] or [A-NR-Z][0-9]([A-Z][A-Z0-9]{2}[0-9]){1,2}
_UNIPROT_ACCESSION_RE = re.compile(
    r"^(?:[OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9](?:[A-Z][A-Z0-9]{2}[0-9]){1,2})$"
)

# UniProt entry name pattern: e.g. BRCA1_HUMAN
_UNIPROT_ENTRY_NAME_RE = re.compile(
    r"^[A-Z0-9]{1,5}_[A-Z0-9]{1,5}$"
)

# Full UniProt identifier: db|accession|entry_name  (e.g., sp|P12345|AATM_RABIT)
_UNIPROT_FULL_RE = re.compile(
    r"^(?P<db>sp|tr)\|(?P<accession>[A-Z0-9]+)\|(?P<entry_name>[A-Z0-9_]+)$"
)

# HGNC gene symbol: starts with a letter, followed by letters, digits, or hyphens
# Typically uppercase but some approved symbols include lowercase or numbers
_GENE_SYMBOL_RE = re.compile(r"^[A-Z][A-Z0-9\-]{0,}[A-Z0-9]$|^[A-Z]$")

# Common ID prefixes to strip during normalization
_STRIP_PREFIXES = [
    "ref|", "gb|", "emb|", "dbj|", "sp|", "tr|", "gi|",
    "lcl|", "gnl|", "pdb|", "prf|", "pat|", "bbs|",
]


def parse_uniprot_id(identifier: str) -> dict[str, str]:
    """Parse a UniProt identifier string.

    Supports three formats:
    1. Full format: ``sp|P12345|AATM_RABIT``
    2. Bare accession: ``P12345``
    3. Accession with entry name after space or pipe: ``P12345 AATM_RABIT``

    Args:
        identifier: The UniProt identifier string.

    Returns:
        Dictionary with keys ``db``, ``accession``, ``entry_name``.
        Missing components are empty strings.

    Raises:
        ValueError: If the identifier cannot be parsed as a UniProt ID.
    """
    identifier = identifier.strip()
    if not identifier:
        raise ValueError("Empty identifier")

    # Try full format: db|accession|entry_name
    full_match = _UNIPROT_FULL_RE.match(identifier)
    if full_match:
        return {
            "db": full_match.group("db"),
            "accession": full_match.group("accession"),
            "entry_name": full_match.group("entry_name"),
        }

    # Try bare accession or accession with entry name
    parts = re.split(r"[\s|]+", identifier)
    accession_candidate = parts[0]

    if not _UNIPROT_ACCESSION_RE.match(accession_candidate):
        raise ValueError(
            f"Invalid UniProt accession format: '{accession_candidate}'"
        )

    entry_name = ""
    if len(parts) > 1 and parts[1]:
        entry_name = parts[1]

    return {
        "db": "",
        "accession": accession_candidate,
        "entry_name": entry_name,
    }


def is_valid_gene_symbol(symbol: str) -> bool:
    """Validate whether a string is a valid HGNC gene symbol.

    HGNC gene symbols are typically uppercase Latin letters and Arabic numerals,
    possibly including hyphens. Symbols start with a letter and are generally
    2-20 characters.

    Args:
        symbol: The gene symbol string to validate.

    Returns:
        True if the symbol matches HGNC gene symbol conventions.
    """
    if not symbol or not symbol.strip():
        return False

    symbol = symbol.strip()

    # Length check: HGNC symbols are typically 1-20 characters
    if len(symbol) > 20:
        return False

    return bool(_GENE_SYMBOL_RE.match(symbol))


def normalize_sequence_id(raw_id: str) -> str:
    """Normalize a sequence identifier by stripping version numbers, whitespace,
    and common database prefixes.

    Examples:
        - ``NM_001301717.2`` -> ``NM_001301717``
        - ``  sp|P12345|AATM_RABIT  `` -> ``P12345``
        - ``gi|12345|ref|NP_001234.1|`` -> ``NP_001234``
        - ``lcl|MySeq`` -> ``MySeq``

    Args:
        raw_id: The raw sequence identifier.

    Returns:
        Normalized identifier string.
    """
    if not raw_id:
        return ""

    normalized = raw_id.strip()

    # If it's a pipe-delimited NCBI-style ID, extract the meaningful accession
    if "|" in normalized:
        parts = [p for p in normalized.split("|") if p.strip()]
        # Find the most accession-like part (skip known database prefixes)
        db_prefixes = {"sp", "tr", "ref", "gb", "emb", "dbj", "gi",
                       "lcl", "gnl", "pdb", "prf", "pat", "bbs"}
        accession_parts = [p for p in parts if p.lower() not in db_prefixes]

        if accession_parts:
            # Prefer parts that look like accessions (contain letters and digits)
            for part in accession_parts:
                if any(c.isalpha() for c in part) and not part.replace("_", "").replace("-", "").isalpha():
                    normalized = part
                    break
            else:
                # Fall back to last non-prefix part
                normalized = accession_parts[-1]
        elif parts:
            normalized = parts[-1]

    # Strip version number (e.g., .1, .2) from accessions like NP_001234.1
    version_match = re.match(r"^(.+)\.\d+$", normalized)
    if version_match:
        normalized = version_match.group(1)

    return normalized.strip()
