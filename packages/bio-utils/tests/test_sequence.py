"""Comprehensive tests for bio_utils.sequence module."""

from __future__ import annotations

import pytest

from bio_utils.sequence import (
    FastaRecord,
    calculate_molecular_weight,
    detect_sequence_type,
    gc_content,
    parse_fasta,
    reverse_complement,
    validate_fasta,
)


# ---------------------------------------------------------------------------
# validate_fasta
# ---------------------------------------------------------------------------

class TestValidateFasta:
    def test_valid_single_sequence(self) -> None:
        content = ">seq1 Test sequence\nACGTACGT\n"
        assert validate_fasta(content) is True

    def test_valid_multi_sequence(self) -> None:
        content = ">seq1\nACGT\n>seq2\nMKWV\n"
        assert validate_fasta(content) is True

    def test_valid_protein_sequence(self) -> None:
        content = ">protein1 Example\nMKWVTFISLLFLFSSAYS\n"
        assert validate_fasta(content) is True

    def test_valid_multiline_sequence(self) -> None:
        content = ">seq1\nACGT\nTGCA\nAAAA\n"
        assert validate_fasta(content) is True

    def test_empty_string(self) -> None:
        assert validate_fasta("") is False

    def test_whitespace_only(self) -> None:
        assert validate_fasta("   \n\n  ") is False

    def test_no_header(self) -> None:
        assert validate_fasta("ACGTACGT\n") is False

    def test_header_without_sequence(self) -> None:
        assert validate_fasta(">seq1\n") is False

    def test_empty_header(self) -> None:
        assert validate_fasta(">\nACGT\n") is False

    def test_invalid_characters(self) -> None:
        assert validate_fasta(">seq1\n12345\n") is False

    def test_second_header_missing_sequence(self) -> None:
        content = ">seq1\nACGT\n>seq2\n"
        assert validate_fasta(content) is False

    def test_sequence_with_gaps(self) -> None:
        content = ">seq1\nACG-TGC\n"
        assert validate_fasta(content) is True

    def test_blank_lines_between(self) -> None:
        content = ">seq1\n\nACGT\n"
        assert validate_fasta(content) is True


# ---------------------------------------------------------------------------
# parse_fasta
# ---------------------------------------------------------------------------

class TestParseFasta:
    def test_single_record(self) -> None:
        content = ">seq1 My description\nACGTACGT\n"
        records = parse_fasta(content)
        assert len(records) == 1
        assert records[0] == FastaRecord(
            id="seq1", description="My description", sequence="ACGTACGT"
        )

    def test_multi_record(self) -> None:
        content = ">seq1\nACGT\n>seq2 Protein\nMKWV\n"
        records = parse_fasta(content)
        assert len(records) == 2
        assert records[0].id == "seq1"
        assert records[0].description == ""
        assert records[0].sequence == "ACGT"
        assert records[1].id == "seq2"
        assert records[1].description == "Protein"
        assert records[1].sequence == "MKWV"

    def test_multiline_sequence(self) -> None:
        content = ">seq1\nACGT\nTGCA\nAAAA\n"
        records = parse_fasta(content)
        assert records[0].sequence == "ACGTTGCAAAAA"

    def test_empty_content_raises(self) -> None:
        with pytest.raises(ValueError, match="Empty"):
            parse_fasta("")

    def test_no_header_raises(self) -> None:
        with pytest.raises(ValueError, match="before any header"):
            parse_fasta("ACGT\n")

    def test_header_no_sequence_raises(self) -> None:
        with pytest.raises(ValueError, match="no sequence"):
            parse_fasta(">seq1\n")

    def test_frozen_dataclass(self) -> None:
        records = parse_fasta(">s1\nACGT\n")
        with pytest.raises(AttributeError):
            records[0].id = "changed"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# detect_sequence_type
# ---------------------------------------------------------------------------

class TestDetectSequenceType:
    def test_dna(self) -> None:
        assert detect_sequence_type("ACGTACGTN") == "dna"

    def test_rna(self) -> None:
        assert detect_sequence_type("ACGUACGU") == "rna"

    def test_protein(self) -> None:
        assert detect_sequence_type("MKWVTFISLLFLFSSAYS") == "protein"

    def test_protein_with_stop(self) -> None:
        assert detect_sequence_type("MKWV*") == "protein"

    def test_ambiguous_dna(self) -> None:
        # ACGT only could be DNA or RNA, but no U => DNA
        assert detect_sequence_type("ACGT") == "dna"

    def test_empty(self) -> None:
        assert detect_sequence_type("") == "unknown"

    def test_whitespace_only(self) -> None:
        assert detect_sequence_type("   ") == "unknown"

    def test_lowercase(self) -> None:
        assert detect_sequence_type("acgtacgt") == "dna"

    def test_mixed_case_protein(self) -> None:
        assert detect_sequence_type("MkWvTf") == "protein"


# ---------------------------------------------------------------------------
# reverse_complement
# ---------------------------------------------------------------------------

class TestReverseComplement:
    def test_simple(self) -> None:
        assert reverse_complement("ACGT") == "ACGT"

    def test_poly_a(self) -> None:
        assert reverse_complement("AAAA") == "TTTT"

    def test_lowercase(self) -> None:
        assert reverse_complement("acgt") == "acgt"

    def test_mixed_case(self) -> None:
        assert reverse_complement("AcGt") == "aCgT"

    def test_empty(self) -> None:
        assert reverse_complement("") == ""

    def test_with_n(self) -> None:
        assert reverse_complement("ACNGT") == "ACNGT"

    def test_invalid_char_raises(self) -> None:
        with pytest.raises(ValueError, match="Invalid DNA character"):
            reverse_complement("ACGX")

    def test_ambiguity_codes(self) -> None:
        assert reverse_complement("RYSWKM") == "MKWSRY"

    def test_known_sequence(self) -> None:
        assert reverse_complement("AATTCCGG") == "CCGGAATT"


# ---------------------------------------------------------------------------
# calculate_molecular_weight
# ---------------------------------------------------------------------------

class TestCalculateMolecularWeight:
    def test_single_amino_acid(self) -> None:
        # Single residue — no water subtraction
        w = calculate_molecular_weight("A", "protein")
        assert w == pytest.approx(89.09, abs=0.01)

    def test_dipeptide(self) -> None:
        # Two residues — subtract one water
        w = calculate_molecular_weight("AA", "protein")
        expected = 2 * 89.09 - 18.015
        assert w == pytest.approx(expected, abs=0.01)

    def test_dna(self) -> None:
        w = calculate_molecular_weight("ACGT", "dna")
        assert w > 0

    def test_rna(self) -> None:
        w = calculate_molecular_weight("ACGU", "rna")
        assert w > 0

    def test_empty_raises(self) -> None:
        with pytest.raises(ValueError, match="Empty"):
            calculate_molecular_weight("", "protein")

    def test_invalid_char_raises(self) -> None:
        with pytest.raises(ValueError, match="Invalid character"):
            calculate_molecular_weight("ACGX", "dna")

    def test_invalid_type_raises(self) -> None:
        with pytest.raises(ValueError, match="Unknown sequence type"):
            calculate_molecular_weight("ACGT", "pna")  # type: ignore[arg-type]

    def test_whitespace_stripped(self) -> None:
        w1 = calculate_molecular_weight("A C G T", "dna")
        w2 = calculate_molecular_weight("ACGT", "dna")
        assert w1 == w2


# ---------------------------------------------------------------------------
# gc_content
# ---------------------------------------------------------------------------

class TestGCContent:
    def test_all_gc(self) -> None:
        assert gc_content("GGCC") == pytest.approx(1.0)

    def test_no_gc(self) -> None:
        assert gc_content("AATT") == pytest.approx(0.0)

    def test_half(self) -> None:
        assert gc_content("ACGT") == pytest.approx(0.5)

    def test_rna(self) -> None:
        assert gc_content("GCAU") == pytest.approx(0.5)

    def test_empty_raises(self) -> None:
        with pytest.raises(ValueError, match="Empty"):
            gc_content("")

    def test_lowercase(self) -> None:
        assert gc_content("acgt") == pytest.approx(0.5)

    def test_real_sequence(self) -> None:
        seq = "ATGCGATCGATCG"
        expected = (seq.upper().count("G") + seq.upper().count("C")) / len(seq)
        assert gc_content(seq) == pytest.approx(expected)
