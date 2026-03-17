"""Tests for the UniProt MCP server tools — uses mocked HTTP responses."""

from __future__ import annotations

from typing import Any

import httpx
import pytest
import respx

from ..schemas import (
    GoCategory,
    ProteinDetailInput,
    ProteinFeaturesInput,
    ProteinFunctionInput,
    ProteinSearchInput,
    SequenceSearchInput,
)
from ..tools import (
    _compute_simple_identity,
    _extract_features,
    _extract_gene_names,
    _extract_go_terms,
    _extract_protein_name,
    get_protein,
    get_protein_features,
    get_protein_function,
    search_by_sequence,
    search_proteins,
)

# ── Fixtures: mock UniProt JSON payloads ─────────────────────────────────────

MOCK_SEARCH_RESPONSE: dict[str, Any] = {
    "results": [
        {
            "primaryAccession": "P69905",
            "uniProtkbId": "HBA_HUMAN",
            "entryType": "UniProtKB reviewed (Swiss-Prot)",
            "proteinDescription": {
                "recommendedName": {"fullName": {"value": "Hemoglobin subunit alpha"}},
            },
            "genes": [
                {"geneName": {"value": "HBA1"}, "synonyms": [{"value": "HBA2"}]},
            ],
            "organism": {"scientificName": "Homo sapiens"},
            "sequence": {"length": 142},
        },
        {
            "primaryAccession": "P68871",
            "uniProtkbId": "HBB_HUMAN",
            "entryType": "UniProtKB reviewed (Swiss-Prot)",
            "proteinDescription": {
                "recommendedName": {"fullName": {"value": "Hemoglobin subunit beta"}},
            },
            "genes": [{"geneName": {"value": "HBB"}}],
            "organism": {"scientificName": "Homo sapiens"},
            "sequence": {"length": 147},
        },
    ]
}

MOCK_PROTEIN_ENTRY: dict[str, Any] = {
    "primaryAccession": "P69905",
    "uniProtkbId": "HBA_HUMAN",
    "entryType": "UniProtKB reviewed (Swiss-Prot)",
    "proteinDescription": {
        "recommendedName": {"fullName": {"value": "Hemoglobin subunit alpha"}},
    },
    "genes": [{"geneName": {"value": "HBA1"}, "synonyms": [{"value": "HBA2"}]}],
    "organism": {"scientificName": "Homo sapiens"},
    "sequence": {
        "value": "MVLSPADKTNVKAAWGKVGAHAGEYGAEALERMFLSFPTTKTYFPHFDLSH",
        "length": 50,
        "molWeight": 5600,
    },
    "comments": [
        {
            "commentType": "FUNCTION",
            "texts": [{"value": "Involved in oxygen transport from the lung to the various peripheral tissues."}],
        },
        {
            "commentType": "SUBCELLULAR LOCATION",
            "subcellularLocations": [
                {"location": {"value": "Cytoplasm"}},
                {"location": {"value": "Secreted"}},
            ],
        },
        {
            "commentType": "SUBUNIT",
            "texts": [{"value": "Heterotetramer of two alpha chains and two beta chains."}],
        },
        {
            "commentType": "CATALYTIC ACTIVITY",
            "reaction": {"name": "oxygen binding", "ecNumber": "1.1.1.1"},
        },
        {
            "commentType": "PATHWAY",
            "texts": [{"value": "Hemoglobin biosynthesis"}],
        },
        {
            "commentType": "DISEASE",
            "disease": {
                "diseaseId": "Alpha-thalassemia",
                "description": "A hemoglobin disorder caused by reduced synthesis of alpha chains.",
            },
        },
        {
            "commentType": "TISSUE SPECIFICITY",
            "texts": [{"value": "Expressed in erythrocytes."}],
        },
    ],
    "uniProtKBCrossReferences": [
        {
            "database": "GO",
            "id": "GO:0005833",
            "properties": [{"key": "GoTerm", "value": "C:hemoglobin complex"}],
        },
        {
            "database": "GO",
            "id": "GO:0019825",
            "properties": [{"key": "GoTerm", "value": "F:oxygen binding"}],
        },
        {
            "database": "GO",
            "id": "GO:0015671",
            "properties": [{"key": "GoTerm", "value": "P:oxygen transport"}],
        },
        {"database": "PDB", "id": "1A3N"},
        {"database": "PDB", "id": "2DN1"},
    ],
    "features": [
        {
            "type": "Chain",
            "description": "Hemoglobin subunit alpha",
            "location": {"start": {"value": 1}, "end": {"value": 142}},
            "evidences": [{"evidenceCode": "ECO:0000269", "source": "PubMed", "id": "12345678"}],
        },
        {
            "type": "Domain",
            "description": "Globin",
            "location": {"start": {"value": 7}, "end": {"value": 106}},
            "evidences": [],
        },
        {
            "type": "Binding site",
            "description": "Heme (iron-protoporphyrin IX)",
            "location": {"start": {"value": 58}, "end": {"value": 58}},
            "evidences": [{"evidenceCode": "ECO:0000255"}],
        },
        {
            "type": "Active site",
            "description": "Proximal histidine",
            "location": {"start": {"value": 87}, "end": {"value": 87}},
            "evidences": [],
        },
    ],
    "keywords": [
        {"value": "Oxygen transport"},
        {"value": "Heme"},
        {"value": "Iron"},
        {"value": "3D-structure"},
    ],
    "entryAudit": {
        "firstPublicDate": "1986-07-21",
        "lastAnnotationUpdateDate": "2024-01-24",
    },
}


# ── Unit tests for helper functions ──────────────────────────────────────────


class TestHelpers:
    def test_extract_protein_name_recommended(self):
        desc = {"recommendedName": {"fullName": {"value": "Hemoglobin subunit alpha"}}}
        assert _extract_protein_name(desc) == "Hemoglobin subunit alpha"

    def test_extract_protein_name_submission(self):
        desc = {"submissionNames": [{"fullName": {"value": "Uncharacterized protein"}}]}
        assert _extract_protein_name(desc) == "Uncharacterized protein"

    def test_extract_protein_name_empty(self):
        assert _extract_protein_name({}) == ""

    def test_extract_gene_names(self):
        genes = [{"geneName": {"value": "HBA1"}, "synonyms": [{"value": "HBA2"}]}]
        names = _extract_gene_names(genes)
        assert "HBA1" in names
        assert "HBA2" in names

    def test_extract_gene_names_empty(self):
        assert _extract_gene_names([]) == []

    def test_extract_go_terms(self):
        go_terms = _extract_go_terms(MOCK_PROTEIN_ENTRY)
        assert len(go_terms) == 3
        categories = {gt.category for gt in go_terms}
        assert GoCategory.cellular_component in categories
        assert GoCategory.molecular_function in categories
        assert GoCategory.biological_process in categories

    def test_extract_features(self):
        features = _extract_features(MOCK_PROTEIN_ENTRY)
        assert len(features) == 4
        types = [f.type for f in features]
        assert "Chain" in types
        assert "Domain" in types
        assert "Binding site" in types
        assert "Active site" in types

    def test_extract_features_positions(self):
        features = _extract_features(MOCK_PROTEIN_ENTRY)
        domain = next(f for f in features if f.type == "Domain")
        assert domain.start == 7
        assert domain.end == 106
        assert domain.description == "Globin"

    def test_extract_features_evidence(self):
        features = _extract_features(MOCK_PROTEIN_ENTRY)
        chain = next(f for f in features if f.type == "Chain")
        assert "ECO:0000269" in chain.evidence
        assert "PubMed:12345678" in chain.evidence

    def test_compute_simple_identity_identical(self):
        pct, length = _compute_simple_identity("MVLSPA", "MVLSPA")
        assert pct == 100.0
        assert length == 6

    def test_compute_simple_identity_partial(self):
        pct, length = _compute_simple_identity("MVLSPA", "MVLXXA")
        assert pct == pytest.approx(66.67, abs=0.01)
        assert length == 6

    def test_compute_simple_identity_empty(self):
        pct, length = _compute_simple_identity("", "MVLSPA")
        assert pct == 0.0
        assert length == 0

    def test_compute_simple_identity_different_lengths(self):
        pct, length = _compute_simple_identity("MVL", "MVLSPA")
        assert pct == 100.0
        assert length == 3


# ── Integration tests with mocked HTTP ───────────────────────────────────────


@pytest.mark.asyncio
class TestSearchProteins:
    @respx.mock
    async def test_search_proteins_basic(self):
        respx.get("https://rest.uniprot.org/uniprotkb/search").mock(
            return_value=httpx.Response(
                200,
                json=MOCK_SEARCH_RESPONSE,
                headers={"x-total-results": "2"},
            )
        )

        params = ProteinSearchInput(query="hemoglobin", organism="Homo sapiens", reviewed_only=True, limit=10)
        result = await search_proteins(params)

        assert result.query == "hemoglobin"
        assert result.total_results == 2
        assert len(result.entries) == 2
        assert result.entries[0].accession == "P69905"
        assert result.entries[0].protein_name == "Hemoglobin subunit alpha"
        assert result.entries[0].reviewed is True
        assert result.entries[1].accession == "P68871"

    @respx.mock
    async def test_search_proteins_empty(self):
        respx.get("https://rest.uniprot.org/uniprotkb/search").mock(
            return_value=httpx.Response(200, json={"results": []}, headers={"x-total-results": "0"})
        )

        params = ProteinSearchInput(query="nonexistentproteinxyz", reviewed_only=False, limit=5)
        result = await search_proteins(params)

        assert result.total_results == 0
        assert len(result.entries) == 0

    @respx.mock
    async def test_search_proteins_http_error(self):
        respx.get("https://rest.uniprot.org/uniprotkb/search").mock(
            return_value=httpx.Response(500, text="Internal Server Error")
        )

        params = ProteinSearchInput(query="hemoglobin")
        with pytest.raises(httpx.HTTPStatusError):
            await search_proteins(params)


@pytest.mark.asyncio
class TestGetProtein:
    @respx.mock
    async def test_get_protein_full(self):
        respx.get("https://rest.uniprot.org/uniprotkb/P69905").mock(
            return_value=httpx.Response(200, json=MOCK_PROTEIN_ENTRY)
        )

        params = ProteinDetailInput(accession="P69905")
        detail = await get_protein(params)

        assert detail.accession == "P69905"
        assert detail.entry_name == "HBA_HUMAN"
        assert detail.protein_name == "Hemoglobin subunit alpha"
        assert "HBA1" in detail.gene_names
        assert detail.organism == "Homo sapiens"
        assert detail.length == 50
        assert detail.molecular_weight == 5600
        assert "oxygen transport" in detail.function_description.lower()
        assert "Cytoplasm" in detail.subcellular_location
        assert len(detail.go_terms) == 3
        assert "PDB" in detail.cross_references
        assert len(detail.cross_references["PDB"]) == 2
        assert len(detail.features) == 4
        assert "Oxygen transport" in detail.keywords
        assert detail.created_date == "1986-07-21"
        assert detail.modified_date == "2024-01-24"

    @respx.mock
    async def test_get_protein_not_found(self):
        respx.get("https://rest.uniprot.org/uniprotkb/XXXXX").mock(
            return_value=httpx.Response(404, text="Not Found")
        )

        params = ProteinDetailInput(accession="XXXXX")
        with pytest.raises(httpx.HTTPStatusError):
            await get_protein(params)


@pytest.mark.asyncio
class TestGetProteinFeatures:
    @respx.mock
    async def test_get_features(self):
        respx.get("https://rest.uniprot.org/uniprotkb/P69905").mock(
            return_value=httpx.Response(200, json=MOCK_PROTEIN_ENTRY)
        )

        params = ProteinFeaturesInput(accession="P69905")
        result = await get_protein_features(params)

        assert result.accession == "P69905"
        assert result.total_features == 4
        domain = next(f for f in result.features if f.type == "Domain")
        assert domain.description == "Globin"
        assert domain.start == 7
        assert domain.end == 106

        binding = next(f for f in result.features if f.type == "Binding site")
        assert binding.start == 58
        assert "Heme" in binding.description


@pytest.mark.asyncio
class TestGetProteinFunction:
    @respx.mock
    async def test_get_function(self):
        respx.get("https://rest.uniprot.org/uniprotkb/P69905").mock(
            return_value=httpx.Response(200, json=MOCK_PROTEIN_ENTRY)
        )

        params = ProteinFunctionInput(accession="P69905")
        result = await get_protein_function(params)

        assert result.accession == "P69905"
        assert "oxygen transport" in result.function_description.lower()
        assert len(result.catalytic_activities) == 1
        assert result.catalytic_activities[0].reaction == "oxygen binding"
        assert result.catalytic_activities[0].ec_number == "1.1.1.1"
        assert len(result.pathway) == 1
        assert "Hemoglobin biosynthesis" in result.pathway[0]
        assert "Heterotetramer" in result.subunit_structure
        assert "erythrocytes" in result.tissue_specificity.lower()
        assert len(result.involvement_in_disease) == 1
        assert "Alpha-thalassemia" in result.involvement_in_disease[0]


@pytest.mark.asyncio
class TestSearchBySequence:
    @respx.mock
    async def test_search_by_sequence(self):
        # Mock the ID mapping call (will be attempted but we don't rely on it)
        respx.post("https://rest.uniprot.org/idmapping/run").mock(
            return_value=httpx.Response(200, json={"jobId": "test123"})
        )
        # Mock the actual search call
        respx.get("https://rest.uniprot.org/uniprotkb/search").mock(
            return_value=httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "primaryAccession": "P69905",
                            "uniProtkbId": "HBA_HUMAN",
                            "proteinDescription": {
                                "recommendedName": {"fullName": {"value": "Hemoglobin subunit alpha"}},
                            },
                            "organism": {"scientificName": "Homo sapiens"},
                            "sequence": {
                                "value": "MVLSPADKTNVKAAWGKVGAHAGEYGAEALERMFLSFPTTKTYFPHFDLSH",
                                "length": 50,
                            },
                        }
                    ]
                },
            )
        )

        params = SequenceSearchInput(
            sequence="MVLSPADKTNVKAAWGKVGAHAGEYGAEALERMFLSFPTTKTYFPHFDLSH",
            database="swissprot",
            threshold=0.5,
        )
        result = await search_by_sequence(params)

        assert result.query_length == 50
        assert result.database == "swissprot"
        assert len(result.hits) >= 1
        assert result.hits[0].accession == "P69905"
        assert result.hits[0].identity == 100.0


# ── Schema validation tests ──────────────────────────────────────────────────


class TestSchemaValidation:
    def test_protein_search_input_defaults(self):
        p = ProteinSearchInput(query="insulin")
        assert p.reviewed_only is True
        assert p.limit == 25
        assert p.organism is None

    def test_protein_search_input_limit_bounds(self):
        with pytest.raises(Exception):
            ProteinSearchInput(query="test", limit=0)
        with pytest.raises(Exception):
            ProteinSearchInput(query="test", limit=501)

    def test_protein_detail_input_min_length(self):
        with pytest.raises(Exception):
            ProteinDetailInput(accession="AB")

    def test_sequence_search_input_database_pattern(self):
        valid = SequenceSearchInput(sequence="MVLSPA", database="swissprot", threshold=0.5)
        assert valid.database == "swissprot"

        with pytest.raises(Exception):
            SequenceSearchInput(sequence="MVLSPA", database="invalid_db", threshold=0.5)
