"""Tests for bio_utils.file_formats module."""

from __future__ import annotations

from bio_utils.file_formats import detect_file_format, validate_vcf_header


# ---------------------------------------------------------------------------
# detect_file_format
# ---------------------------------------------------------------------------

class TestDetectFileFormat:
    def test_fasta_by_extension(self) -> None:
        assert detect_file_format("sequences.fasta") == "fasta"

    def test_fa_extension(self) -> None:
        assert detect_file_format("genome.fa") == "fasta"

    def test_fna_extension(self) -> None:
        assert detect_file_format("genome.fna") == "fasta"

    def test_faa_extension(self) -> None:
        assert detect_file_format("proteins.faa") == "fasta"

    def test_vcf_by_extension(self) -> None:
        assert detect_file_format("variants.vcf") == "vcf"

    def test_bam_by_extension(self) -> None:
        assert detect_file_format("aligned.bam") == "bam"

    def test_csv_by_extension(self) -> None:
        assert detect_file_format("data.csv") == "csv"

    def test_tsv_by_extension(self) -> None:
        assert detect_file_format("data.tsv") == "csv"

    def test_pdf_by_extension(self) -> None:
        assert detect_file_format("paper.pdf") == "pdf"

    def test_unknown_extension(self) -> None:
        assert detect_file_format("data.xyz") == "unknown"

    def test_case_insensitive_extension(self) -> None:
        assert detect_file_format("DATA.FASTA") == "fasta"

    def test_fasta_by_content(self) -> None:
        content = b">seq1\nACGT\n"
        assert detect_file_format("unknown.txt", content) == "fasta"

    def test_vcf_by_content(self) -> None:
        content = b"##fileformat=VCFv4.3\n"
        assert detect_file_format("unknown.txt", content) == "vcf"

    def test_pdf_by_magic_bytes(self) -> None:
        content = b"%PDF-1.4 some content"
        assert detect_file_format("unknown.txt", content) == "pdf"

    def test_bam_by_gzip_magic(self) -> None:
        content = b"\x1f\x8b\x08\x04"
        assert detect_file_format("unknown.txt", content) == "bam"

    def test_magic_bytes_priority_over_extension(self) -> None:
        # Content says PDF, extension says CSV
        content = b"%PDF-1.4 some content"
        assert detect_file_format("data.csv", content) == "pdf"

    def test_empty_content(self) -> None:
        assert detect_file_format("data.fasta", b"") == "fasta"

    def test_no_filename_no_content(self) -> None:
        assert detect_file_format("") == "unknown"

    def test_path_with_directories(self) -> None:
        assert detect_file_format("/data/experiments/run1/output.vcf") == "vcf"


# ---------------------------------------------------------------------------
# validate_vcf_header
# ---------------------------------------------------------------------------

class TestValidateVcfHeader:
    _VALID_VCF = (
        "##fileformat=VCFv4.3\n"
        '##INFO=<ID=DP,Number=1,Type=Integer,Description="Total Depth">\n'
        "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
    )

    def test_valid_header(self) -> None:
        assert validate_vcf_header(self._VALID_VCF) is True

    def test_valid_with_sample_columns(self) -> None:
        header = (
            "##fileformat=VCFv4.3\n"
            "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tSample1\n"
        )
        assert validate_vcf_header(header) is True

    def test_empty(self) -> None:
        assert validate_vcf_header("") is False

    def test_missing_fileformat(self) -> None:
        content = "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
        assert validate_vcf_header(content) is False

    def test_missing_chrom_line(self) -> None:
        content = "##fileformat=VCFv4.3\n##INFO=<ID=DP>\n"
        assert validate_vcf_header(content) is False

    def test_wrong_column_order(self) -> None:
        content = (
            "##fileformat=VCFv4.3\n"
            "#CHROM\tID\tPOS\tREF\tALT\tQUAL\tFILTER\tINFO\n"
        )
        assert validate_vcf_header(content) is False

    def test_too_few_columns(self) -> None:
        content = (
            "##fileformat=VCFv4.3\n"
            "#CHROM\tPOS\tID\n"
        )
        assert validate_vcf_header(content) is False

    def test_fileformat_no_version(self) -> None:
        content = (
            "##fileformat=VCFv\n"
            "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
        )
        # VCFv is present but no version number after it — still passes since
        # version_part is not empty (but empty string check would fail if just "VCFv")
        # Actually "##fileformat=VCFv" -> version_part = "" which should fail
        assert validate_vcf_header(content) is False

    def test_vcf_42(self) -> None:
        content = (
            "##fileformat=VCFv4.2\n"
            "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
        )
        assert validate_vcf_header(content) is True
