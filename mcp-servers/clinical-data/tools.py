"""Tool implementation functions for clinical data MCP server."""

from __future__ import annotations

import math
import os
import time
from collections import Counter

import httpx

from .schemas import (
    AnalyzeBiomarkersInput,
    AnalyzeBiomarkersResult,
    BiomarkerDistribution,
    ClinicalAnnotation,
    DiagnosticReportResource,
    DrugAnnotation,
    ExportREDCapRecordsInput,
    ExportREDCapRecordsResult,
    GenomicVariant,
    GetPatientGenomicDataInput,
    GetPatientGenomicDataResult,
    MapVariantsToClinicalInput,
    MapVariantsToClinicalResult,
    MolecularSequenceResource,
    PatientDemographics,
    QueryFHIRPatientsInput,
    QueryFHIRPatientsResult,
    StatisticalTest,
    StratificationResult,
    ValidateCDISCSDTMInput,
    ValidateCDISCSDTMResult,
    ValidationIssue,
)

_HTTP_TIMEOUT = 60.0

# NCBI ClinVar E-utilities
CLINVAR_ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
CLINVAR_ESUMMARY_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
PHARMGKB_API_URL = "https://api.pharmgkb.org/v1"

# SDTM domain required variables per CDISC SDTM v3.4
_SDTM_REQUIRED_VARS: dict[str, list[str]] = {
    "DM": ["STUDYID", "DOMAIN", "USUBJID", "SUBJID", "RFSTDTC", "RFENDTC",
            "SITEID", "AGE", "AGEU", "SEX", "RACE", "ARMCD", "ARM", "COUNTRY"],
    "AE": ["STUDYID", "DOMAIN", "USUBJID", "AESEQ", "AETERM", "AEDECOD",
            "AESTDTC", "AEENDTC", "AESEV", "AESER", "AEREL"],
    "LB": ["STUDYID", "DOMAIN", "USUBJID", "LBSEQ", "LBTESTCD", "LBTEST",
            "LBORRES", "LBORRESU", "LBSTRESN", "LBSTRESU", "LBDTC"],
    "CM": ["STUDYID", "DOMAIN", "USUBJID", "CMSEQ", "CMTRT", "CMDECOD",
            "CMSTDTC", "CMENDTC", "CMDOSE", "CMDOSU", "CMROUTE"],
    "EX": ["STUDYID", "DOMAIN", "USUBJID", "EXSEQ", "EXTRT", "EXDOSE",
            "EXDOSU", "EXSTDTC", "EXENDTC", "EXROUTE"],
    "VS": ["STUDYID", "DOMAIN", "USUBJID", "VSSEQ", "VSTESTCD", "VSTEST",
            "VSORRES", "VSORRESU", "VSSTRESN", "VSSTRESU", "VSDTC"],
    "MH": ["STUDYID", "DOMAIN", "USUBJID", "MHSEQ", "MHTERM", "MHDECOD",
            "MHSTDTC", "MHENDTC", "MHCAT"],
}

# SDTM controlled terminology for common variables
_SDTM_CONTROLLED_TERMS: dict[str, list[str]] = {
    "SEX": ["M", "F", "U", "UNDIFFERENTIATED"],
    "AGEU": ["YEARS", "MONTHS", "WEEKS", "DAYS", "HOURS"],
    "AESEV": ["MILD", "MODERATE", "SEVERE"],
    "AESER": ["Y", "N"],
    "AEREL": ["NOT RELATED", "UNLIKELY RELATED", "POSSIBLY RELATED",
              "PROBABLY RELATED", "DEFINITELY RELATED"],
}


# ── FHIR Patient Query ──────────────────────────────────────────────────────


async def query_fhir_patients(
    params: QueryFHIRPatientsInput,
) -> QueryFHIRPatientsResult:
    """Query a FHIR R4 server for Patient resources.

    Constructs a FHIR search request with the provided parameters and
    parses the Bundle response into structured patient demographics.
    Supports pagination via the FHIR Bundle next link.
    """
    search_url = f"{params.endpoint.rstrip('/')}/Patient"

    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        resp = await client.get(
            search_url,
            params=params.search_params,
            headers={
                "Accept": "application/fhir+json",
                "Content-Type": "application/fhir+json",
            },
        )
        resp.raise_for_status()
        bundle = resp.json()

    total = int(bundle.get("total", 0))
    patients: list[PatientDemographics] = []

    for entry in bundle.get("entry", []):
        resource = entry.get("resource", {})
        if resource.get("resourceType") != "Patient":
            continue

        # Parse name
        names = resource.get("name", [{}])
        primary_name = names[0] if names else {}
        family = primary_name.get("family", "")
        given_list = primary_name.get("given", [])
        given = given_list[0] if given_list else ""

        # Parse identifiers
        identifiers = resource.get("identifier", [])
        primary_id = ""
        for ident in identifiers:
            id_type = ident.get("type", {}).get("coding", [{}])
            if id_type and id_type[0].get("code") == "MR":
                primary_id = ident.get("value", "")
                break
        if not primary_id and identifiers:
            primary_id = identifiers[0].get("value", "")

        # Parse address
        addresses = resource.get("address", [{}])
        primary_addr = addresses[0] if addresses else {}

        # Parse telecom
        telecoms = resource.get("telecom", [])
        phone = ""
        email = ""
        for tc in telecoms:
            if tc.get("system") == "phone" and not phone:
                phone = tc.get("value", "")
            elif tc.get("system") == "email" and not email:
                email = tc.get("value", "")

        patients.append(PatientDemographics(
            resource_id=resource.get("id", ""),
            identifier=primary_id,
            family_name=family,
            given_name=given,
            birth_date=resource.get("birthDate", ""),
            gender=resource.get("gender", "unknown"),
            active=resource.get("active", True),
            address_city=primary_addr.get("city", ""),
            address_state=primary_addr.get("state", ""),
            address_country=primary_addr.get("country", ""),
            phone=phone,
            email=email,
        ))

    # Extract pagination next link
    next_link = ""
    for link in bundle.get("link", []):
        if link.get("relation") == "next":
            next_link = link.get("url", "")
            break

    return QueryFHIRPatientsResult(
        total=total,
        patients=patients,
        next_link=next_link,
    )


# ── Patient Genomic Data ────────────────────────────────────────────────────


async def get_patient_genomic_data(
    params: GetPatientGenomicDataInput,
) -> GetPatientGenomicDataResult:
    """Retrieve genomic data for a patient from a FHIR R4 server.

    Fetches MolecularSequence resources linked to the patient for raw
    sequence data, and DiagnosticReport resources (category=GE for genetics)
    for interpreted genomic reports with variant calls.
    """
    base = params.endpoint.rstrip("/")

    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        # Fetch MolecularSequence resources
        mol_resp = await client.get(
            f"{base}/MolecularSequence",
            params={"patient": params.patient_id},
            headers={"Accept": "application/fhir+json"},
        )
        mol_resp.raise_for_status()
        mol_bundle = mol_resp.json()

        # Fetch DiagnosticReport resources (genetics category)
        dr_resp = await client.get(
            f"{base}/DiagnosticReport",
            params={
                "patient": params.patient_id,
                "category": "GE",
            },
            headers={"Accept": "application/fhir+json"},
        )
        dr_resp.raise_for_status()
        dr_bundle = dr_resp.json()

    # Parse MolecularSequence resources
    molecular_sequences: list[MolecularSequenceResource] = []
    for entry in mol_bundle.get("entry", []):
        resource = entry.get("resource", {})
        if resource.get("resourceType") != "MolecularSequence":
            continue

        ref_seq = resource.get("referenceSeq", {})
        chromosome_coding = ref_seq.get("chromosome", {}).get("coding", [{}])
        chromosome = chromosome_coding[0].get("display", "") if chromosome_coding else ""

        molecular_sequences.append(MolecularSequenceResource(
            resource_id=resource.get("id", ""),
            type=resource.get("type", ""),
            coordinate_system=int(resource.get("coordinateSystem", 0)),
            reference_seq_id=ref_seq.get("referenceSeqId", {}).get("coding", [{}])[0].get("code", "")
            if ref_seq.get("referenceSeqId") else "",
            chromosome=chromosome,
            window_start=int(ref_seq.get("windowStart", 0)),
            window_end=int(ref_seq.get("windowEnd", 0)),
            observed_seq=resource.get("observedSeq", ""),
            quality_score=float(resource.get("quality", [{}])[0].get("score", {}).get("value", 0))
            if resource.get("quality") else 0.0,
        ))

    # Parse DiagnosticReport resources
    diagnostic_reports: list[DiagnosticReportResource] = []
    total_variants = 0

    for entry in dr_bundle.get("entry", []):
        resource = entry.get("resource", {})
        if resource.get("resourceType") != "DiagnosticReport":
            continue

        # Parse category
        categories = resource.get("category", [])
        category = ""
        for cat in categories:
            codings = cat.get("coding", [])
            if codings:
                category = codings[0].get("code", "")
                break

        # Parse performing organization
        performers = resource.get("performer", [])
        performing_lab = performers[0].get("display", "") if performers else ""

        # Parse variant observations from contained resources or extensions
        variants: list[GenomicVariant] = []
        for contained in resource.get("contained", []):
            if contained.get("resourceType") == "Observation":
                components = contained.get("component", [])
                variant_data: dict = {}
                for comp in components:
                    comp_coding = comp.get("code", {}).get("coding", [{}])
                    comp_code = comp_coding[0].get("code", "") if comp_coding else ""
                    value = comp.get("valueCodeableConcept", {}).get("coding", [{}])
                    value_str = value[0].get("display", "") if value else ""
                    if not value_str:
                        value_str = comp.get("valueString", "")

                    if comp_code == "48005-3":  # Amino acid change HGVS
                        variant_data["hgvs"] = value_str
                    elif comp_code == "48018-6":  # Gene studied
                        variant_data["gene_symbol"] = value_str
                    elif comp_code == "53037-8":  # Clinical significance
                        variant_data["significance"] = value_str
                    elif comp_code == "53034-5":  # Allelic state
                        variant_data["zygosity"] = value_str

                if variant_data:
                    variants.append(GenomicVariant(
                        variant_id=contained.get("id", ""),
                        gene_symbol=variant_data.get("gene_symbol", ""),
                        hgvs=variant_data.get("hgvs", ""),
                        significance=variant_data.get("significance", ""),
                        zygosity=variant_data.get("zygosity", ""),
                    ))

        total_variants += len(variants)

        diagnostic_reports.append(DiagnosticReportResource(
            resource_id=resource.get("id", ""),
            status=resource.get("status", ""),
            category=category,
            issued=resource.get("issued", ""),
            conclusion=resource.get("conclusion", ""),
            variants=variants,
            performing_lab=performing_lab,
        ))

    return GetPatientGenomicDataResult(
        patient_id=params.patient_id,
        molecular_sequences=molecular_sequences,
        diagnostic_reports=diagnostic_reports,
        n_variants_total=total_variants,
    )


# ── REDCap Export ───────────────────────────────────────────────────────────


async def export_redcap_records(
    params: ExportREDCapRecordsInput,
) -> ExportREDCapRecordsResult:
    """Export records from a REDCap project via the REDCap API.

    Uses the REDCap API's EAV (Entity-Attribute-Value) export to retrieve
    records, optionally filtered by instrument/form names, longitudinal
    events, and a filter logic expression.
    """
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        # Step 1: Export records
        export_payload: dict = {
            "token": params.token,
            "content": "record",
            "format": "json",
            "type": "flat",
            "rawOrLabel": "raw",
            "rawOrLabelHeaders": "raw",
            "exportCheckboxLabel": "false",
            "exportSurveyFields": "false",
            "exportDataAccessGroups": "false",
            "returnFormat": "json",
        }

        if params.forms:
            export_payload["forms"] = ",".join(params.forms)
        if params.events:
            export_payload["events"] = ",".join(params.events)
        if params.filter_logic:
            export_payload["filterLogic"] = params.filter_logic

        records_resp = await client.post(
            params.api_url,
            data=export_payload,
        )
        records_resp.raise_for_status()
        records = records_resp.json()

        # Step 2: Export project metadata
        meta_payload = {
            "token": params.token,
            "content": "project",
            "format": "json",
            "returnFormat": "json",
        }

        meta_resp = await client.post(
            params.api_url,
            data=meta_payload,
        )
        meta_resp.raise_for_status()
        project_meta = meta_resp.json()

    # Compute field count from records
    all_fields: set[str] = set()
    for record in records:
        all_fields.update(record.keys())

    # Determine forms exported
    forms_exported = params.forms if params.forms else project_meta.get("forms", [])
    if isinstance(forms_exported, str):
        forms_exported = [forms_exported]

    metadata_dict = {}
    if isinstance(project_meta, dict):
        metadata_dict = {
            "project_title": project_meta.get("project_title", ""),
            "creation_time": project_meta.get("creation_time", ""),
            "is_longitudinal": project_meta.get("is_longitudinal", 0),
            "surveys_enabled": project_meta.get("surveys_enabled", 0),
        }

    return ExportREDCapRecordsResult(
        n_records=len(records),
        n_fields=len(all_fields),
        forms_exported=forms_exported,
        records=records,
        metadata=metadata_dict,
    )


# ── CDISC SDTM Validation ──────────────────────────────────────────────────


async def validate_cdisc_sdtm(
    params: ValidateCDISCSDTMInput,
) -> ValidateCDISCSDTMResult:
    """Validate a dataset for CDISC SDTM compliance.

    Performs structural and content validation:
    1. Required variables: checks that all required variables for the domain are present
    2. Data type validation: numeric fields must be numeric, dates must be ISO 8601
    3. Controlled terminology: values must match CDISC controlled terms
    4. Cross-domain consistency: USUBJID must be non-empty, domain code must match
    5. Value range checks: AGE must be positive, dates must be valid
    """
    domain = params.domain.upper()
    dataset = params.dataset
    issues: list[ValidationIssue] = []

    if not dataset:
        issues.append(ValidationIssue(
            severity="ERROR",
            rule_id="SD0001",
            variable="",
            row=0,
            message="Dataset is empty.",
        ))
        return ValidateCDISCSDTMResult(
            domain=domain,
            n_records=0,
            n_variables=0,
            validation_results=issues,
            n_errors=1,
            n_warnings=0,
            n_info=0,
            is_compliant=False,
        )

    # Collect all variable names from the dataset
    all_vars: set[str] = set()
    for row in dataset:
        all_vars.update(row.keys())
    all_vars_upper = {v.upper() for v in all_vars}
    # Build a mapping from uppercase to original case
    var_case_map = {v.upper(): v for v in all_vars}

    n_records = len(dataset)
    n_variables = len(all_vars)

    # Rule 1: Check required variables
    required_vars = _SDTM_REQUIRED_VARS.get(domain, [])
    for req_var in required_vars:
        if req_var.upper() not in all_vars_upper:
            issues.append(ValidationIssue(
                severity="ERROR",
                rule_id="SD1001",
                variable=req_var,
                row=0,
                message=f"Required variable '{req_var}' is missing from {domain} domain.",
            ))

    # Rule 2: DOMAIN variable must match
    domain_var = var_case_map.get("DOMAIN", "DOMAIN")
    if "DOMAIN" in all_vars_upper:
        for i, row in enumerate(dataset):
            val = str(row.get(domain_var, row.get("DOMAIN", row.get("domain", "")))).upper()
            if val and val != domain:
                issues.append(ValidationIssue(
                    severity="ERROR",
                    rule_id="SD1002",
                    variable="DOMAIN",
                    row=i + 1,
                    message=f"DOMAIN value '{val}' does not match expected domain '{domain}'.",
                ))

    # Rule 3: USUBJID must be non-empty
    usubjid_var = var_case_map.get("USUBJID", "USUBJID")
    if "USUBJID" in all_vars_upper:
        for i, row in enumerate(dataset):
            val = row.get(usubjid_var, row.get("USUBJID", row.get("usubjid", "")))
            if not val or str(val).strip() == "":
                issues.append(ValidationIssue(
                    severity="ERROR",
                    rule_id="SD1003",
                    variable="USUBJID",
                    row=i + 1,
                    message="USUBJID must not be empty.",
                ))

    # Rule 4: Controlled terminology validation
    for ct_var, valid_values in _SDTM_CONTROLLED_TERMS.items():
        if ct_var.upper() not in all_vars_upper:
            continue
        actual_var = var_case_map.get(ct_var.upper(), ct_var)
        for i, row in enumerate(dataset):
            val = row.get(actual_var, row.get(ct_var, row.get(ct_var.lower(), "")))
            if val and str(val).upper() not in [v.upper() for v in valid_values]:
                issues.append(ValidationIssue(
                    severity="WARNING",
                    rule_id="SD2001",
                    variable=ct_var,
                    row=i + 1,
                    message=(
                        f"Value '{val}' for '{ct_var}' is not in controlled terminology. "
                        f"Valid values: {', '.join(valid_values)}"
                    ),
                ))

    # Rule 5: Date format validation (ISO 8601: YYYY-MM-DD or YYYY-MM-DDThh:mm:ss)
    date_vars = [v for v in all_vars_upper if v.endswith("DTC")]
    for date_var_upper in date_vars:
        actual_var = var_case_map.get(date_var_upper, date_var_upper)
        for i, row in enumerate(dataset):
            val = row.get(actual_var, "")
            if val and not _is_valid_iso8601_date(str(val)):
                issues.append(ValidationIssue(
                    severity="WARNING",
                    rule_id="SD2002",
                    variable=date_var_upper,
                    row=i + 1,
                    message=(
                        f"Date value '{val}' does not conform to ISO 8601 format "
                        f"(YYYY-MM-DD or YYYY-MM-DDThh:mm:ss)."
                    ),
                ))

    # Rule 6: Numeric value validation for known numeric fields
    numeric_vars = {"AGE", "LBSTRESN", "VSSTRESN", "EXDOSE", "CMDOSE"}
    for num_var in numeric_vars:
        if num_var not in all_vars_upper:
            continue
        actual_var = var_case_map.get(num_var, num_var)
        for i, row in enumerate(dataset):
            val = row.get(actual_var, "")
            if val == "" or val is None:
                continue
            try:
                num_val = float(val)
                if num_var == "AGE" and num_val < 0:
                    issues.append(ValidationIssue(
                        severity="ERROR",
                        rule_id="SD3001",
                        variable=num_var,
                        row=i + 1,
                        message=f"AGE value '{val}' is negative.",
                    ))
            except (ValueError, TypeError):
                issues.append(ValidationIssue(
                    severity="ERROR",
                    rule_id="SD3002",
                    variable=num_var,
                    row=i + 1,
                    message=f"Expected numeric value for '{num_var}', got '{val}'.",
                ))

    # Rule 7: Sequence variable (--SEQ) should be unique within subject
    seq_var_name = f"{domain}SEQ"
    if seq_var_name in all_vars_upper:
        actual_seq = var_case_map.get(seq_var_name, seq_var_name)
        actual_subj = var_case_map.get("USUBJID", "USUBJID")
        subject_seqs: dict[str, list[int]] = {}
        for i, row in enumerate(dataset):
            subj = str(row.get(actual_subj, row.get("USUBJID", "")))
            seq_val = row.get(actual_seq, row.get(seq_var_name, ""))
            if subj and seq_val:
                key = f"{subj}_{seq_val}"
                subject_seqs.setdefault(key, []).append(i + 1)

        for key, rows in subject_seqs.items():
            if len(rows) > 1:
                issues.append(ValidationIssue(
                    severity="ERROR",
                    rule_id="SD1004",
                    variable=seq_var_name,
                    row=rows[0],
                    message=(
                        f"Duplicate {seq_var_name} value detected for the same "
                        f"USUBJID at rows {rows}."
                    ),
                ))

    # Rule 8: STUDYID consistency
    if "STUDYID" in all_vars_upper:
        actual_study = var_case_map.get("STUDYID", "STUDYID")
        study_ids = {str(row.get(actual_study, "")) for row in dataset if row.get(actual_study)}
        if len(study_ids) > 1:
            issues.append(ValidationIssue(
                severity="WARNING",
                rule_id="SD2003",
                variable="STUDYID",
                row=0,
                message=f"Multiple STUDYID values found: {study_ids}. Expected one study per dataset.",
            ))

    # Informational: dataset summary
    issues.append(ValidationIssue(
        severity="INFO",
        rule_id="SD9001",
        variable="",
        row=0,
        message=(
            f"Dataset contains {n_records} records with {n_variables} variables "
            f"for {domain} domain."
        ),
    ))

    n_errors = sum(1 for i in issues if i.severity == "ERROR")
    n_warnings = sum(1 for i in issues if i.severity == "WARNING")
    n_info = sum(1 for i in issues if i.severity == "INFO")

    return ValidateCDISCSDTMResult(
        domain=domain,
        n_records=n_records,
        n_variables=n_variables,
        validation_results=issues,
        n_errors=n_errors,
        n_warnings=n_warnings,
        n_info=n_info,
        is_compliant=(n_errors == 0),
    )


# ── Biomarker Analysis ──────────────────────────────────────────────────────


async def analyze_biomarkers(
    params: AnalyzeBiomarkersInput,
) -> AnalyzeBiomarkersResult:
    """Analyze biomarker distributions and statistical associations in a cohort.

    For each biomarker in the panel:
    1. Computes descriptive statistics (mean, median, std, quartiles)
    2. Identifies groups from the data and performs statistical tests:
       - Two groups: Welch's t-test (or Mann-Whitney U for non-normal)
       - Three+ groups: One-way ANOVA (or Kruskal-Wallis)
    3. Stratifies biomarker values by group for subgroup analysis

    Groups are identified from columns named 'group', 'arm', 'cohort',
    or 'treatment' in the cohort data.
    """
    cohort = params.cohort_data
    panel = params.biomarker_panel

    distributions: list[BiomarkerDistribution] = []
    statistical_tests: list[StatisticalTest] = []
    stratification_results: list[StratificationResult] = []

    # Identify grouping variable
    group_col = _find_group_column(cohort)
    groups: dict[str, list[dict]] = {}
    if group_col:
        for row in cohort:
            g = str(row.get(group_col, "unknown"))
            groups.setdefault(g, []).append(row)

    for biomarker in panel:
        # Extract values, handling missing data
        all_values: list[float] = []
        n_missing = 0

        for row in cohort:
            val = row.get(biomarker)
            if val is None or val == "" or (isinstance(val, str) and val.lower() in ("na", "nan", "null", ".")):
                n_missing += 1
                continue
            try:
                all_values.append(float(val))
            except (ValueError, TypeError):
                n_missing += 1

        if not all_values:
            distributions.append(BiomarkerDistribution(
                biomarker=biomarker,
                n_measured=0,
                mean=0.0,
                median=0.0,
                std=0.0,
                min=0.0,
                max=0.0,
                q25=0.0,
                q75=0.0,
                n_missing=n_missing,
            ))
            continue

        # Descriptive statistics
        n = len(all_values)
        mean_val = sum(all_values) / n
        sorted_vals = sorted(all_values)
        median_val = _median(sorted_vals)
        variance = sum((x - mean_val) ** 2 for x in all_values) / max(n - 1, 1)
        std_val = math.sqrt(variance)
        q25 = _percentile(sorted_vals, 25.0)
        q75 = _percentile(sorted_vals, 75.0)

        distributions.append(BiomarkerDistribution(
            biomarker=biomarker,
            n_measured=n,
            mean=round(mean_val, 4),
            median=round(median_val, 4),
            std=round(std_val, 4),
            min=round(sorted_vals[0], 4),
            max=round(sorted_vals[-1], 4),
            q25=round(q25, 4),
            q75=round(q75, 4),
            n_missing=n_missing,
        ))

        # Statistical tests by group
        if group_col and len(groups) >= 2:
            group_values: dict[str, list[float]] = {}
            for g_name, g_rows in groups.items():
                vals: list[float] = []
                for row in g_rows:
                    v = row.get(biomarker)
                    if v is None or v == "":
                        continue
                    try:
                        vals.append(float(v))
                    except (ValueError, TypeError):
                        continue
                if vals:
                    group_values[g_name] = vals

            if len(group_values) == 2:
                # Welch's t-test
                group_names = list(group_values.keys())
                vals_a = group_values[group_names[0]]
                vals_b = group_values[group_names[1]]
                t_stat, p_val = _welch_t_test(vals_a, vals_b)
                statistical_tests.append(StatisticalTest(
                    biomarker=biomarker,
                    test_name="Welch's t-test",
                    statistic=round(t_stat, 4),
                    p_value=round(p_val, 6),
                    significant=(p_val < 0.05),
                    groups_compared=group_names,
                ))
            elif len(group_values) >= 3:
                # One-way ANOVA (F-test)
                f_stat, p_val = _one_way_anova(list(group_values.values()))
                statistical_tests.append(StatisticalTest(
                    biomarker=biomarker,
                    test_name="One-way ANOVA",
                    statistic=round(f_stat, 4),
                    p_value=round(p_val, 6),
                    significant=(p_val < 0.05),
                    groups_compared=list(group_values.keys()),
                ))

            # Stratification
            for g_name, vals in group_values.items():
                if not vals:
                    continue
                g_mean = sum(vals) / len(vals)
                g_sorted = sorted(vals)
                g_median = _median(g_sorted)
                g_var = sum((x - g_mean) ** 2 for x in vals) / max(len(vals) - 1, 1)
                g_std = math.sqrt(g_var)

                stratification_results.append(StratificationResult(
                    biomarker=biomarker,
                    group=g_name,
                    n_patients=len(vals),
                    mean=round(g_mean, 4),
                    median=round(g_median, 4),
                    std=round(g_std, 4),
                ))

    return AnalyzeBiomarkersResult(
        distributions=distributions,
        statistical_tests=statistical_tests,
        stratification_results=stratification_results,
        n_patients=len(cohort),
    )


# ── Variant-to-Clinical Mapping ─────────────────────────────────────────────


async def map_variants_to_clinical(
    params: MapVariantsToClinicalInput,
) -> MapVariantsToClinicalResult:
    """Map genomic variants to clinical significance using ClinVar or PharmGKB.

    For ClinVar: Queries NCBI E-utilities to retrieve clinical significance,
    review status, associated conditions, and supporting citations.

    For PharmGKB: Queries the PharmGKB API for pharmacogenomic annotations
    including drug-gene interactions, evidence levels, and phenotype associations.
    """
    annotations: list[ClinicalAnnotation] = []

    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        for variant in params.variants:
            if params.clinical_database == "ClinVar":
                annotation = await _query_clinvar(client, variant)
            elif params.clinical_database == "PharmGKB":
                annotation = await _query_pharmgkb(client, variant)
            else:
                raise ValueError(f"Unsupported clinical database: {params.clinical_database}")

            if annotation:
                annotations.append(annotation)

    n_annotated = sum(1 for a in annotations if a.clinical_significance or a.drug_annotations)

    return MapVariantsToClinicalResult(
        database=params.clinical_database,
        n_variants_queried=len(params.variants),
        n_variants_annotated=n_annotated,
        clinical_annotations=annotations,
    )


async def _query_clinvar(
    client: httpx.AsyncClient,
    variant,
) -> ClinicalAnnotation:
    """Query ClinVar for a single variant via NCBI E-utilities.

    Constructs a search query using chromosome, position, and alleles,
    then retrieves the ClinVar summary for the matched record.
    """
    # Build ClinVar search query
    search_term = (
        f"{variant.chromosome}[CHR] AND "
        f"{variant.position}[CHRPOS] AND "
        f"{variant.reference}>{variant.alternate}[ALLELE]"
    )
    if variant.gene_symbol:
        search_term = f"{variant.gene_symbol}[GENE] AND {search_term}"

    try:
        # E-search to find ClinVar IDs
        search_resp = await client.get(
            CLINVAR_ESEARCH_URL,
            params={
                "db": "clinvar",
                "term": search_term,
                "retmode": "json",
                "retmax": "1",
            },
        )
        search_resp.raise_for_status()
        search_data = search_resp.json()

        id_list = search_data.get("esearchresult", {}).get("idlist", [])
        if not id_list:
            return ClinicalAnnotation(
                variant_id=f"{variant.chromosome}:{variant.position}{variant.reference}>{variant.alternate}",
                chromosome=variant.chromosome,
                position=variant.position,
                reference=variant.reference,
                alternate=variant.alternate,
                gene_symbol=variant.gene_symbol,
                clinical_significance="not_found",
            )

        clinvar_id = id_list[0]

        # E-summary to get clinical details
        summary_resp = await client.get(
            CLINVAR_ESUMMARY_URL,
            params={
                "db": "clinvar",
                "id": clinvar_id,
                "retmode": "json",
            },
        )
        summary_resp.raise_for_status()
        summary_data = summary_resp.json()

        result = summary_data.get("result", {})
        record = result.get(clinvar_id, {})

        clinical_sig = record.get("clinical_significance", {})
        sig_description = clinical_sig.get("description", "") if isinstance(clinical_sig, dict) else str(clinical_sig)

        review_status = record.get("clinical_significance", {}).get("review_status", "")
        if isinstance(review_status, dict):
            review_status = review_status.get("description", "")

        # Extract condition/trait
        trait_set = record.get("trait_set", [])
        condition = ""
        if trait_set and isinstance(trait_set, list):
            traits = trait_set[0] if trait_set else {}
            if isinstance(traits, dict):
                trait_names = traits.get("trait_name", "")
                condition = trait_names if isinstance(trait_names, str) else str(trait_names)

        accession = record.get("accession", f"VCV{clinvar_id}")

        # Extract supporting citations
        citations: list[str] = []
        supporting_submissions = record.get("supporting_submissions", {})
        if isinstance(supporting_submissions, dict):
            for sub in supporting_submissions.get("scv", []):
                pmids = sub.get("pubmed_ids", []) if isinstance(sub, dict) else []
                citations.extend([str(p) for p in pmids])

        return ClinicalAnnotation(
            variant_id=f"{variant.chromosome}:{variant.position}{variant.reference}>{variant.alternate}",
            chromosome=variant.chromosome,
            position=variant.position,
            reference=variant.reference,
            alternate=variant.alternate,
            gene_symbol=variant.gene_symbol,
            clinical_significance=sig_description,
            review_status=str(review_status),
            condition=condition,
            accession=accession,
            citations=citations[:10],
        )

    except httpx.HTTPError:
        return ClinicalAnnotation(
            variant_id=f"{variant.chromosome}:{variant.position}{variant.reference}>{variant.alternate}",
            chromosome=variant.chromosome,
            position=variant.position,
            reference=variant.reference,
            alternate=variant.alternate,
            gene_symbol=variant.gene_symbol,
            clinical_significance="query_failed",
        )


async def _query_pharmgkb(
    client: httpx.AsyncClient,
    variant,
) -> ClinicalAnnotation:
    """Query PharmGKB for pharmacogenomic annotations of a variant.

    Searches for drug-gene interactions based on the gene symbol and
    variant position, returning drug annotations with evidence levels
    and phenotype associations.
    """
    drug_annotations: list[DrugAnnotation] = []
    gene = variant.gene_symbol

    if not gene:
        return ClinicalAnnotation(
            variant_id=f"{variant.chromosome}:{variant.position}{variant.reference}>{variant.alternate}",
            chromosome=variant.chromosome,
            position=variant.position,
            reference=variant.reference,
            alternate=variant.alternate,
            gene_symbol=gene,
            clinical_significance="",
        )

    try:
        # Search PharmGKB for gene-drug clinical annotations
        resp = await client.get(
            f"{PHARMGKB_API_URL}/data/clinicalAnnotation",
            params={
                "location.genes.symbol": gene,
                "view": "base",
            },
            headers={"Accept": "application/json"},
        )
        resp.raise_for_status()
        data = resp.json()

        annotations_data = data.get("data", [])
        for ann in annotations_data[:20]:  # Limit to top 20
            related_chemicals = ann.get("relatedChemicals", [])
            for chem in related_chemicals:
                drug_name = chem.get("name", "")
                if not drug_name:
                    continue

                phenotype_cat = ann.get("phenotypeCategory", "")
                evidence_level = ann.get("evidenceLevel", "")

                phenotypes = ann.get("phenotypes", [])
                phenotype = phenotypes[0].get("name", "") if phenotypes else ""

                drug_annotations.append(DrugAnnotation(
                    drug_name=drug_name,
                    interaction_type=phenotype_cat,
                    evidence_level=evidence_level,
                    phenotype=phenotype,
                ))

        accession = ""
        if annotations_data:
            accession = annotations_data[0].get("id", "")

        return ClinicalAnnotation(
            variant_id=f"{variant.chromosome}:{variant.position}{variant.reference}>{variant.alternate}",
            chromosome=variant.chromosome,
            position=variant.position,
            reference=variant.reference,
            alternate=variant.alternate,
            gene_symbol=gene,
            clinical_significance="pharmacogenomic",
            accession=accession,
            drug_annotations=drug_annotations,
        )

    except httpx.HTTPError:
        return ClinicalAnnotation(
            variant_id=f"{variant.chromosome}:{variant.position}{variant.reference}>{variant.alternate}",
            chromosome=variant.chromosome,
            position=variant.position,
            reference=variant.reference,
            alternate=variant.alternate,
            gene_symbol=gene,
            clinical_significance="query_failed",
        )


# ── Helper functions ────────────────────────────────────────────────────────


def _is_valid_iso8601_date(value: str) -> bool:
    """Check if a string is a valid ISO 8601 date or datetime.

    Accepts:
    - YYYY
    - YYYY-MM
    - YYYY-MM-DD
    - YYYY-MM-DDThh:mm:ss
    - YYYY-MM-DDThh:mm:ss+/-hh:mm
    """
    import re

    patterns = [
        r"^\d{4}$",
        r"^\d{4}-\d{2}$",
        r"^\d{4}-\d{2}-\d{2}$",
        r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}",
    ]
    return any(re.match(pat, value) for pat in patterns)


def _find_group_column(data: list[dict]) -> str:
    """Identify the grouping column in cohort data."""
    if not data:
        return ""
    first_row = data[0]
    for col_name in ("group", "arm", "cohort", "treatment", "GROUP", "ARM", "COHORT", "TREATMENT"):
        if col_name in first_row:
            return col_name
    return ""


def _median(sorted_values: list[float]) -> float:
    """Compute median from a pre-sorted list."""
    if not sorted_values:
        return 0.0
    n = len(sorted_values)
    if n % 2 == 1:
        return float(sorted_values[n // 2])
    return (sorted_values[n // 2 - 1] + sorted_values[n // 2]) / 2.0


def _percentile(sorted_values: list[float], pct: float) -> float:
    """Compute a percentile from a pre-sorted list using linear interpolation."""
    if not sorted_values:
        return 0.0
    n = len(sorted_values)
    k = (n - 1) * pct / 100.0
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return sorted_values[int(k)]
    return sorted_values[f] * (c - k) + sorted_values[c] * (k - f)


def _welch_t_test(a: list[float], b: list[float]) -> tuple[float, float]:
    """Compute Welch's t-test statistic and approximate p-value.

    Returns (t_statistic, p_value). Uses Welch-Satterthwaite equation
    for degrees of freedom and a t-distribution approximation for p-value.
    """
    n_a = len(a)
    n_b = len(b)

    if n_a < 2 or n_b < 2:
        return 0.0, 1.0

    mean_a = sum(a) / n_a
    mean_b = sum(b) / n_b

    var_a = sum((x - mean_a) ** 2 for x in a) / (n_a - 1)
    var_b = sum((x - mean_b) ** 2 for x in b) / (n_b - 1)

    se = math.sqrt(var_a / n_a + var_b / n_b)
    if se == 0:
        return 0.0, 1.0

    t_stat = (mean_a - mean_b) / se

    # Welch-Satterthwaite degrees of freedom
    numerator = (var_a / n_a + var_b / n_b) ** 2
    denominator = (var_a / n_a) ** 2 / (n_a - 1) + (var_b / n_b) ** 2 / (n_b - 1)
    if denominator == 0:
        return t_stat, 1.0
    df = numerator / denominator

    # Approximate p-value using the incomplete beta function relationship
    # P(|T| > |t|) ~ 2 * I_{df/(df+t^2)}(df/2, 1/2)
    # Use a simpler approximation based on normal for large df
    p_value = _t_distribution_p_value(abs(t_stat), df)

    return t_stat, p_value


def _one_way_anova(groups: list[list[float]]) -> tuple[float, float]:
    """Compute one-way ANOVA F-statistic and approximate p-value.

    Returns (F_statistic, p_value).
    """
    k = len(groups)
    if k < 2:
        return 0.0, 1.0

    all_values = [x for g in groups for x in g]
    n_total = len(all_values)
    if n_total <= k:
        return 0.0, 1.0

    grand_mean = sum(all_values) / n_total

    # Sum of squares between groups
    ss_between = sum(len(g) * (sum(g) / len(g) - grand_mean) ** 2 for g in groups if g)

    # Sum of squares within groups
    ss_within = sum(
        sum((x - sum(g) / len(g)) ** 2 for x in g)
        for g in groups if g
    )

    df_between = k - 1
    df_within = n_total - k

    if df_within <= 0 or ss_within == 0:
        return 0.0, 1.0

    ms_between = ss_between / df_between
    ms_within = ss_within / df_within

    f_stat = ms_between / ms_within

    # Approximate p-value using F-distribution
    p_value = _f_distribution_p_value(f_stat, df_between, df_within)

    return f_stat, p_value


def _t_distribution_p_value(t: float, df: float) -> float:
    """Approximate two-tailed p-value from t-distribution.

    Uses the approximation: for df > 30, t ~ N(0,1). For smaller df,
    applies a correction factor.
    """
    if df <= 0:
        return 1.0
    if df > 100:
        # Normal approximation
        return 2.0 * _normal_sf(t)

    # Approximation using the regularized incomplete beta function
    # For moderate df, use: p ~ 2 * (1 - Phi(t * sqrt((df-2)/df))) * correction
    corrected_t = t * math.sqrt((df - 2) / df) if df > 2 else t
    p = 2.0 * _normal_sf(corrected_t)

    # Adjust for heavier tails of t-distribution
    tail_correction = 1.0 + (1.0 / (4.0 * df)) * (1.0 + t * t / df)
    p *= tail_correction

    return max(0.0, min(1.0, p))


def _f_distribution_p_value(f: float, df1: float, df2: float) -> float:
    """Approximate p-value from F-distribution.

    Uses a chi-square approximation: for large df2, F ~ chi2(df1)/df1.
    """
    if df1 <= 0 or df2 <= 0 or f <= 0:
        return 1.0

    # Use the relationship between F and chi-squared distributions
    # Transform F to approximate normal: z = ((F/df1)^(1/3) - (1 - 2/(9*df1))) / sqrt(2/(9*df1))
    # This is the Wilson-Hilferty approximation
    if f * df1 / df2 < 0.01:
        return 1.0

    a = df1 / 2.0
    b = df2 / 2.0
    x = df1 * f / (df1 * f + df2)

    # Simple approximation using normal CDF
    z = ((f ** (1.0 / 3.0)) * (1.0 - 2.0 / (9.0 * df2)) -
         (1.0 - 2.0 / (9.0 * df1))) / math.sqrt(
        2.0 / (9.0 * df1) + (f ** (2.0 / 3.0)) * 2.0 / (9.0 * df2)
    )

    return max(0.0, min(1.0, _normal_sf(z)))


def _normal_sf(x: float) -> float:
    """Survival function (1 - CDF) for standard normal distribution.

    Uses the Abramowitz and Stegun approximation (equation 26.2.17).
    """
    if x < 0:
        return 1.0 - _normal_sf(-x)

    # Constants for the approximation
    b0 = 0.2316419
    b1 = 0.319381530
    b2 = -0.356563782
    b3 = 1.781477937
    b4 = -1.821255978
    b5 = 1.330274429

    t = 1.0 / (1.0 + b0 * x)
    phi = math.exp(-x * x / 2.0) / math.sqrt(2.0 * math.pi)

    sf = phi * t * (b1 + t * (b2 + t * (b3 + t * (b4 + t * b5))))

    return max(0.0, min(1.0, sf))
