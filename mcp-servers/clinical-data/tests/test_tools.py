"""Tests for clinical data MCP server tools with mocked HTTP responses."""

from __future__ import annotations

import json

import pytest
import respx
from httpx import Response

from ..schemas import (
    AnalyzeBiomarkersInput,
    ExportREDCapRecordsInput,
    GetPatientGenomicDataInput,
    MapVariantsToClinicalInput,
    QueryFHIRPatientsInput,
    ValidateCDISCSDTMInput,
    VariantInput,
)
from ..tools import (
    analyze_biomarkers,
    export_redcap_records,
    get_patient_genomic_data,
    map_variants_to_clinical,
    query_fhir_patients,
    validate_cdisc_sdtm,
    _median,
    _welch_t_test,
    _normal_sf,
    _is_valid_iso8601_date,
)


# ── FHIR Patient Query ──────────────────────────────────────────────────────


@pytest.mark.asyncio
@respx.mock
async def test_query_fhir_patients():
    """Test FHIR Patient search with mocked server."""
    respx.get("https://fhir.example.org/r4/Patient").mock(
        return_value=Response(200, json={
            "resourceType": "Bundle",
            "total": 2,
            "entry": [
                {
                    "resource": {
                        "resourceType": "Patient",
                        "id": "p001",
                        "name": [{"family": "Smith", "given": ["Jane"]}],
                        "birthDate": "1985-03-15",
                        "gender": "female",
                        "active": True,
                        "identifier": [
                            {"type": {"coding": [{"code": "MR"}]}, "value": "MRN-12345"},
                        ],
                        "address": [{"city": "Boston", "state": "MA", "country": "US"}],
                        "telecom": [
                            {"system": "phone", "value": "555-0100"},
                            {"system": "email", "value": "jane@example.com"},
                        ],
                    }
                },
                {
                    "resource": {
                        "resourceType": "Patient",
                        "id": "p002",
                        "name": [{"family": "Doe", "given": ["John"]}],
                        "birthDate": "1990-07-22",
                        "gender": "male",
                        "active": True,
                        "identifier": [{"value": "EXT-999"}],
                        "address": [],
                        "telecom": [],
                    }
                },
            ],
            "link": [
                {"relation": "next", "url": "https://fhir.example.org/r4/Patient?_offset=2"},
            ],
        })
    )

    params = QueryFHIRPatientsInput(
        endpoint="https://fhir.example.org/r4",
        search_params={"gender": "female", "_count": "10"},
    )
    result = await query_fhir_patients(params)

    assert result.total == 2
    assert len(result.patients) == 2
    assert result.patients[0].family_name == "Smith"
    assert result.patients[0].given_name == "Jane"
    assert result.patients[0].identifier == "MRN-12345"
    assert result.patients[0].gender == "female"
    assert result.patients[0].phone == "555-0100"
    assert result.patients[0].email == "jane@example.com"
    assert result.next_link != ""


@pytest.mark.asyncio
@respx.mock
async def test_query_fhir_patients_empty():
    """Test FHIR Patient search with no results."""
    respx.get("https://fhir.example.org/r4/Patient").mock(
        return_value=Response(200, json={
            "resourceType": "Bundle",
            "total": 0,
            "entry": [],
            "link": [],
        })
    )

    params = QueryFHIRPatientsInput(
        endpoint="https://fhir.example.org/r4",
        search_params={"name": "Nonexistent"},
    )
    result = await query_fhir_patients(params)

    assert result.total == 0
    assert len(result.patients) == 0


# ── Patient Genomic Data ────────────────────────────────────────────────────


@pytest.mark.asyncio
@respx.mock
async def test_get_patient_genomic_data():
    """Test FHIR genomic data retrieval with mocked endpoints."""
    # Mock MolecularSequence endpoint
    respx.get("https://fhir.example.org/r4/MolecularSequence").mock(
        return_value=Response(200, json={
            "resourceType": "Bundle",
            "entry": [
                {
                    "resource": {
                        "resourceType": "MolecularSequence",
                        "id": "ms001",
                        "type": "dna",
                        "coordinateSystem": 0,
                        "referenceSeq": {
                            "chromosome": {"coding": [{"display": "chr17"}]},
                            "windowStart": 43044295,
                            "windowEnd": 43044395,
                        },
                        "observedSeq": "ACGTACGT",
                    }
                },
            ],
        })
    )

    # Mock DiagnosticReport endpoint
    respx.get("https://fhir.example.org/r4/DiagnosticReport").mock(
        return_value=Response(200, json={
            "resourceType": "Bundle",
            "entry": [
                {
                    "resource": {
                        "resourceType": "DiagnosticReport",
                        "id": "dr001",
                        "status": "final",
                        "category": [{"coding": [{"code": "GE"}]}],
                        "issued": "2024-01-15T10:30:00Z",
                        "conclusion": "Pathogenic variant detected in BRCA1",
                        "performer": [{"display": "Genomics Lab"}],
                        "contained": [
                            {
                                "resourceType": "Observation",
                                "id": "obs1",
                                "component": [
                                    {
                                        "code": {"coding": [{"code": "48018-6"}]},
                                        "valueCodeableConcept": {
                                            "coding": [{"display": "BRCA1"}]
                                        },
                                    },
                                    {
                                        "code": {"coding": [{"code": "53037-8"}]},
                                        "valueCodeableConcept": {
                                            "coding": [{"display": "pathogenic"}]
                                        },
                                    },
                                ],
                            },
                        ],
                    }
                },
            ],
        })
    )

    params = GetPatientGenomicDataInput(
        endpoint="https://fhir.example.org/r4",
        patient_id="p001",
    )
    result = await get_patient_genomic_data(params)

    assert result.patient_id == "p001"
    assert len(result.molecular_sequences) == 1
    assert result.molecular_sequences[0].type == "dna"
    assert result.molecular_sequences[0].chromosome == "chr17"
    assert len(result.diagnostic_reports) == 1
    assert result.diagnostic_reports[0].status == "final"
    assert result.diagnostic_reports[0].performing_lab == "Genomics Lab"
    assert result.n_variants_total == 1
    assert result.diagnostic_reports[0].variants[0].gene_symbol == "BRCA1"


# ── REDCap Export ───────────────────────────────────────────────────────────


@pytest.mark.asyncio
@respx.mock
async def test_export_redcap_records():
    """Test REDCap record export with mocked API."""
    # Mock record export
    respx.post("https://redcap.example.org/api/").mock(
        side_effect=[
            # First call: records
            Response(200, json=[
                {"record_id": "1", "name": "John Doe", "age": "45", "diagnosis": "CML"},
                {"record_id": "2", "name": "Jane Smith", "age": "62", "diagnosis": "AML"},
            ]),
            # Second call: project metadata
            Response(200, json={
                "project_title": "Leukemia Cohort Study",
                "creation_time": "2024-01-01 10:00:00",
                "is_longitudinal": 0,
                "surveys_enabled": 1,
            }),
        ],
    )

    params = ExportREDCapRecordsInput(
        api_url="https://redcap.example.org/api/",
        token="ABCDEF123456",
        forms=["demographics"],
    )
    result = await export_redcap_records(params)

    assert result.n_records == 2
    assert result.n_fields > 0
    assert result.records[0]["record_id"] == "1"
    assert result.metadata.get("project_title") == "Leukemia Cohort Study"


# ── CDISC SDTM Validation ──────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_validate_cdisc_dm_compliant():
    """Test CDISC SDTM validation for a compliant DM domain."""
    dataset = [
        {
            "STUDYID": "STUDY001",
            "DOMAIN": "DM",
            "USUBJID": "STUDY001-001",
            "SUBJID": "001",
            "RFSTDTC": "2024-01-15",
            "RFENDTC": "2024-06-15",
            "SITEID": "SITE01",
            "AGE": 45,
            "AGEU": "YEARS",
            "SEX": "M",
            "RACE": "WHITE",
            "ARMCD": "TRT",
            "ARM": "Treatment",
            "COUNTRY": "USA",
        },
    ]

    params = ValidateCDISCSDTMInput(dataset=dataset, domain="DM")
    result = await validate_cdisc_sdtm(params)

    assert result.domain == "DM"
    assert result.n_records == 1
    assert result.is_compliant is True
    assert result.n_errors == 0


@pytest.mark.asyncio
async def test_validate_cdisc_dm_missing_vars():
    """Test CDISC validation catches missing required variables."""
    dataset = [
        {
            "STUDYID": "STUDY001",
            "DOMAIN": "DM",
            "USUBJID": "STUDY001-001",
            # Missing SUBJID, RFSTDTC, etc.
        },
    ]

    params = ValidateCDISCSDTMInput(dataset=dataset, domain="DM")
    result = await validate_cdisc_sdtm(params)

    assert result.is_compliant is False
    assert result.n_errors > 0
    error_vars = [i.variable for i in result.validation_results if i.severity == "ERROR"]
    assert "SUBJID" in error_vars


@pytest.mark.asyncio
async def test_validate_cdisc_invalid_controlled_term():
    """Test CDISC validation warns on invalid controlled terminology."""
    dataset = [
        {
            "STUDYID": "STUDY001",
            "DOMAIN": "DM",
            "USUBJID": "STUDY001-001",
            "SUBJID": "001",
            "RFSTDTC": "2024-01-15",
            "RFENDTC": "2024-06-15",
            "SITEID": "SITE01",
            "AGE": 45,
            "AGEU": "YEARS",
            "SEX": "INVALID_VALUE",  # Not in controlled terminology
            "RACE": "WHITE",
            "ARMCD": "TRT",
            "ARM": "Treatment",
            "COUNTRY": "USA",
        },
    ]

    params = ValidateCDISCSDTMInput(dataset=dataset, domain="DM")
    result = await validate_cdisc_sdtm(params)

    assert result.n_warnings > 0
    warning_vars = [i.variable for i in result.validation_results if i.severity == "WARNING"]
    assert "SEX" in warning_vars


@pytest.mark.asyncio
async def test_validate_cdisc_invalid_date():
    """Test CDISC validation catches invalid date formats."""
    dataset = [
        {
            "STUDYID": "STUDY001",
            "DOMAIN": "DM",
            "USUBJID": "STUDY001-001",
            "SUBJID": "001",
            "RFSTDTC": "15/01/2024",  # Wrong format
            "RFENDTC": "2024-06-15",
            "SITEID": "SITE01",
            "AGE": 45,
            "AGEU": "YEARS",
            "SEX": "F",
            "RACE": "WHITE",
            "ARMCD": "TRT",
            "ARM": "Treatment",
            "COUNTRY": "USA",
        },
    ]

    params = ValidateCDISCSDTMInput(dataset=dataset, domain="DM")
    result = await validate_cdisc_sdtm(params)

    date_warnings = [
        i for i in result.validation_results
        if i.severity == "WARNING" and "ISO 8601" in i.message
    ]
    assert len(date_warnings) > 0


@pytest.mark.asyncio
async def test_validate_cdisc_negative_age():
    """Test CDISC validation catches negative AGE."""
    dataset = [
        {
            "STUDYID": "STUDY001",
            "DOMAIN": "DM",
            "USUBJID": "STUDY001-001",
            "SUBJID": "001",
            "RFSTDTC": "2024-01-15",
            "RFENDTC": "2024-06-15",
            "SITEID": "SITE01",
            "AGE": -5,
            "AGEU": "YEARS",
            "SEX": "M",
            "RACE": "WHITE",
            "ARMCD": "TRT",
            "ARM": "Treatment",
            "COUNTRY": "USA",
        },
    ]

    params = ValidateCDISCSDTMInput(dataset=dataset, domain="DM")
    result = await validate_cdisc_sdtm(params)

    age_errors = [
        i for i in result.validation_results
        if i.variable == "AGE" and i.severity == "ERROR"
    ]
    assert len(age_errors) > 0


# ── Biomarker Analysis ──────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_analyze_biomarkers_two_groups():
    """Test biomarker analysis with two treatment groups."""
    cohort = [
        {"patient_id": "001", "group": "treatment", "ALT": 25.0, "AST": 30.0},
        {"patient_id": "002", "group": "treatment", "ALT": 28.0, "AST": 35.0},
        {"patient_id": "003", "group": "treatment", "ALT": 22.0, "AST": 28.0},
        {"patient_id": "004", "group": "treatment", "ALT": 30.0, "AST": 32.0},
        {"patient_id": "005", "group": "treatment", "ALT": 26.0, "AST": 31.0},
        {"patient_id": "006", "group": "control", "ALT": 18.0, "AST": 22.0},
        {"patient_id": "007", "group": "control", "ALT": 20.0, "AST": 25.0},
        {"patient_id": "008", "group": "control", "ALT": 15.0, "AST": 20.0},
        {"patient_id": "009", "group": "control", "ALT": 19.0, "AST": 23.0},
        {"patient_id": "010", "group": "control", "ALT": 17.0, "AST": 21.0},
    ]

    params = AnalyzeBiomarkersInput(
        cohort_data=cohort,
        biomarker_panel=["ALT", "AST"],
    )
    result = await analyze_biomarkers(params)

    assert result.n_patients == 10
    assert len(result.distributions) == 2

    alt_dist = next(d for d in result.distributions if d.biomarker == "ALT")
    assert alt_dist.n_measured == 10
    assert alt_dist.mean > 0
    assert alt_dist.n_missing == 0

    # Should have t-test for 2-group comparison
    assert len(result.statistical_tests) == 2  # One per biomarker
    alt_test = next(t for t in result.statistical_tests if t.biomarker == "ALT")
    assert alt_test.test_name == "Welch's t-test"
    assert 0 <= alt_test.p_value <= 1

    # Should have stratification results
    assert len(result.stratification_results) == 4  # 2 biomarkers x 2 groups


@pytest.mark.asyncio
async def test_analyze_biomarkers_missing_data():
    """Test biomarker analysis handles missing values."""
    cohort = [
        {"patient_id": "001", "ALT": 25.0},
        {"patient_id": "002", "ALT": None},
        {"patient_id": "003", "ALT": ""},
        {"patient_id": "004", "ALT": 30.0},
        {"patient_id": "005", "ALT": "NA"},
    ]

    params = AnalyzeBiomarkersInput(
        cohort_data=cohort,
        biomarker_panel=["ALT"],
    )
    result = await analyze_biomarkers(params)

    alt_dist = result.distributions[0]
    assert alt_dist.n_measured == 2  # Only 25.0 and 30.0
    assert alt_dist.n_missing == 3
    assert alt_dist.mean == 27.5


# ── Variant-to-Clinical Mapping ─────────────────────────────────────────────


@pytest.mark.asyncio
@respx.mock
async def test_map_variants_clinvar():
    """Test ClinVar variant mapping with mocked NCBI API."""
    # Mock E-search
    respx.get("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi").mock(
        return_value=Response(200, json={
            "esearchresult": {
                "count": "1",
                "idlist": ["12345"],
            },
        })
    )
    # Mock E-summary
    respx.get("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi").mock(
        return_value=Response(200, json={
            "result": {
                "12345": {
                    "accession": "VCV000012345",
                    "clinical_significance": {
                        "description": "pathogenic",
                        "review_status": "criteria provided, multiple submitters, no conflicts",
                    },
                    "trait_set": [
                        {"trait_name": "Breast-ovarian cancer, familial 1"},
                    ],
                },
            },
        })
    )

    params = MapVariantsToClinicalInput(
        variants=[
            VariantInput(
                chromosome="chr17",
                position=43093449,
                reference="A",
                alternate="G",
                gene_symbol="BRCA1",
            ),
        ],
        clinical_database="ClinVar",
    )
    result = await map_variants_to_clinical(params)

    assert result.n_variants_queried == 1
    assert result.n_variants_annotated == 1
    assert result.clinical_annotations[0].clinical_significance == "pathogenic"
    assert "VCV" in result.clinical_annotations[0].accession


@pytest.mark.asyncio
@respx.mock
async def test_map_variants_clinvar_not_found():
    """Test ClinVar mapping when variant not in database."""
    respx.get("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi").mock(
        return_value=Response(200, json={
            "esearchresult": {
                "count": "0",
                "idlist": [],
            },
        })
    )

    params = MapVariantsToClinicalInput(
        variants=[
            VariantInput(
                chromosome="chrX",
                position=99999999,
                reference="T",
                alternate="C",
                gene_symbol="FAKE",
            ),
        ],
        clinical_database="ClinVar",
    )
    result = await map_variants_to_clinical(params)

    assert result.n_variants_queried == 1
    assert result.n_variants_annotated == 0
    assert result.clinical_annotations[0].clinical_significance == "not_found"


# ── Helper function tests ──────────────────────────────────────────────────


def test_median():
    """Test median computation."""
    assert _median([1, 2, 3]) == 2.0
    assert _median([1, 2, 3, 4]) == 2.5
    assert _median([]) == 0.0


def test_welch_t_test():
    """Test Welch's t-test returns reasonable statistics."""
    # Clearly different groups
    a = [10.0, 11.0, 12.0, 10.5, 11.5]
    b = [20.0, 21.0, 22.0, 20.5, 21.5]
    t_stat, p_val = _welch_t_test(a, b)

    assert t_stat < 0  # a < b so t should be negative
    assert p_val < 0.05  # Should be significant

    # Same group
    c = [10.0, 10.1, 9.9, 10.2, 9.8]
    d = [10.0, 10.1, 9.9, 10.2, 9.8]
    t_stat2, p_val2 = _welch_t_test(c, d)

    assert abs(t_stat2) < 0.5  # Should be near zero
    assert p_val2 > 0.05  # Should not be significant


def test_normal_sf():
    """Test normal survival function at known values."""
    # P(Z > 0) = 0.5
    assert abs(_normal_sf(0) - 0.5) < 0.01
    # P(Z > 2) ~ 0.0228
    assert abs(_normal_sf(2) - 0.0228) < 0.01
    # P(Z > -2) ~ 0.9772
    assert abs(_normal_sf(-2) - 0.9772) < 0.01


def test_iso8601_date_validation():
    """Test ISO 8601 date format validation."""
    assert _is_valid_iso8601_date("2024") is True
    assert _is_valid_iso8601_date("2024-01") is True
    assert _is_valid_iso8601_date("2024-01-15") is True
    assert _is_valid_iso8601_date("2024-01-15T10:30:00") is True
    assert _is_valid_iso8601_date("15/01/2024") is False
    assert _is_valid_iso8601_date("Jan 15, 2024") is False
    assert _is_valid_iso8601_date("") is False
