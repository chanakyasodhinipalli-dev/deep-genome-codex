"""LangGraph graph definition for the Sequence Analysis Agent.

Performs BLAST homology search, HMMER domain scanning, Foldseek 3D structure
search, InterPro domain annotation, and multiple-sequence similarity analysis,
then summarizes the results using an LLM.  Supports checkpointing long-running
jobs to Redis for resume-on-restart.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any

import structlog
from anthropic import Anthropic
from langgraph.graph import END, StateGraph

from sequence_analysis.prompts import (
    ANALYSIS_PLANNER_PROMPT,
    FOLDSEEK_INTERPRETATION_PROMPT,
    SUMMARIZER_PROMPT,
)
from sequence_analysis.state import SequenceAnalysisState
from sequence_analysis.tools import (
    blast_search,
    checkpoint_long_job,
    foldseek_search,
    hmmer_search,
    interpro_scan,
    resume_from_checkpoint,
    similarity_search,
    validate_sequence,
)

logger = structlog.get_logger(__name__)

_client = Anthropic()
_MODEL = "claude-sonnet-4-20250514"

# Threshold in seconds after which we checkpoint the job state to Redis
_CHECKPOINT_THRESHOLD_SECONDS = 300  # 5 minutes


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _elapsed_seconds(state: SequenceAnalysisState) -> float:
    """Return seconds elapsed since ``job_start_time``, or 0 if not set."""
    start_str = state.get("job_start_time")
    if not start_str:
        return 0.0
    try:
        start = datetime.fromisoformat(start_str)
        return (datetime.now(timezone.utc) - start).total_seconds()
    except (ValueError, TypeError):
        return 0.0


def _should_checkpoint(state: SequenceAnalysisState) -> bool:
    """Return True if the job has been running longer than the threshold."""
    return _elapsed_seconds(state) > _CHECKPOINT_THRESHOLD_SECONDS


# ---------------------------------------------------------------------------
# Node functions
# ---------------------------------------------------------------------------


async def validate_input(state: SequenceAnalysisState) -> dict[str, Any]:
    """Validate the input sequence and detect its type if not specified."""
    sequence = state.get("sequence", "")
    seq_type = state.get("sequence_type", "")

    logger.info("sequence_analysis.validate_input", seq_type=seq_type)

    if not seq_type:
        # Auto-detect sequence type from content
        cleaned = re.sub(r"\s+", "", sequence).upper()
        protein_only = set("DEFHIKLMPQRSVWY")
        if set(cleaned) & protein_only:
            seq_type = "protein"
        elif "U" in cleaned and "T" not in cleaned:
            seq_type = "rna"
        else:
            seq_type = "dna"

    validation = await validate_sequence(sequence, seq_type)

    if not validation["valid"]:
        return {
            "sequence_type": seq_type,
            "status": "error",
            "error": validation.get("error", "Invalid sequence"),
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Validation failed: {validation.get('error')}"}],
        }

    return {
        "sequence_type": seq_type,
        "status": "analyzing",
        "job_start_time": datetime.now(timezone.utc).isoformat(),
        "messages": state.get("messages", [])
        + [
            {
                "role": "system",
                "content": (
                    f"Sequence validated: {validation['length']} residues, "
                    f"type={seq_type}"
                ),
            }
        ],
    }


def determine_analyses(state: SequenceAnalysisState) -> dict[str, Any]:
    """Use the LLM to decide which analyses to run based on input."""
    analysis_type = state.get("analysis_type", "full")
    seq_type = state.get("sequence_type", "protein")
    sequence = state.get("sequence", "")

    logger.info(
        "sequence_analysis.determine_analyses",
        analysis_type=analysis_type,
        seq_type=seq_type,
    )

    if analysis_type != "full":
        # User explicitly requested a specific analysis
        params = dict(state.get("parameters", {}))
        params["selected_analyses"] = [analysis_type]
        return {
            "parameters": params,
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Running requested analysis: {analysis_type}"}],
        }

    try:
        response = _client.messages.create(
            model=_MODEL,
            max_tokens=512,
            system=ANALYSIS_PLANNER_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Sequence type: {seq_type}\n"
                        f"Sequence length: {len(re.sub(r's+', '', sequence))}\n"
                        f"First 100 characters: {sequence[:100]}\n"
                        f"User request: {state.get('analysis_type', 'full analysis')}"
                    ),
                }
            ],
        )
        raw = response.content[0].text
        plan = json.loads(raw)

        params = dict(state.get("parameters", {}))
        params["selected_analyses"] = plan.get("analyses", ["blast"])
        if "blast_program" in plan:
            params["blast_program"] = plan["blast_program"]
        if "blast_database" in plan:
            params["blast_database"] = plan["blast_database"]
        if "evalue_threshold" in plan:
            params["evalue_threshold"] = plan["evalue_threshold"]
        if "hmmer_database" in plan:
            params["hmmer_database"] = plan["hmmer_database"]
        if "foldseek_database" in plan:
            params["foldseek_database"] = plan["foldseek_database"]
        if "foldseek_mode" in plan:
            params["foldseek_mode"] = plan["foldseek_mode"]
        if "interpro_applications" in plan:
            params["interpro_applications"] = plan["interpro_applications"]

        return {
            "parameters": params,
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Analyses planned: {plan.get('analyses', [])}"}],
        }

    except Exception as exc:
        logger.warning("sequence_analysis.determine_analyses.fallback", error=str(exc))
        # Fallback defaults
        params = dict(state.get("parameters", {}))
        if seq_type == "protein":
            params["selected_analyses"] = ["blast", "hmmer"]
            params["blast_program"] = "blastp"
        else:
            params["selected_analyses"] = ["blast"]
            params["blast_program"] = "blastn"
        params["blast_database"] = "nr"
        params["evalue_threshold"] = 1e-5

        return {
            "parameters": params,
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Planner fallback due to: {exc}"}],
        }


async def run_blast(state: SequenceAnalysisState) -> dict[str, Any]:
    """Execute BLAST search if selected."""
    params = state.get("parameters", {})
    selected = params.get("selected_analyses", [])

    if "blast" not in selected:
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "BLAST skipped (not selected)"}],
        }

    # If resuming and we already have results, skip
    if state.get("is_resuming") and state.get("blast_results") and not state["blast_results"].get("error"):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "BLAST skipped (restored from checkpoint)"}],
        }

    logger.info("sequence_analysis.run_blast")

    try:
        result = await blast_search(
            sequence=state["sequence"],
            program=params.get("blast_program", "blastp"),
            database=params.get("blast_database", "nr"),
            evalue=params.get("evalue_threshold", 1e-5),
            max_hits=params.get("max_hits", 50),
        )
        return {
            "blast_results": result,
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": f"BLAST complete: {len(result.get('hits', []))} hits",
                }
            ],
        }
    except Exception as exc:
        logger.error("sequence_analysis.run_blast.error", error=str(exc))
        return {
            "blast_results": {"error": str(exc), "hits": []},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"BLAST failed: {exc}"}],
        }


async def run_foldseek(state: SequenceAnalysisState) -> dict[str, Any]:
    """Execute Foldseek 3D structure-based homology search if selected."""
    params = state.get("parameters", {})
    selected = params.get("selected_analyses", [])

    if "foldseek" not in selected:
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Foldseek skipped (not selected)"}],
        }

    # If resuming and we already have results, skip
    if state.get("is_resuming") and state.get("foldseek_results") and not state["foldseek_results"].get("error"):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Foldseek skipped (restored from checkpoint)"}],
        }

    # Foldseek only supports protein sequences
    if state.get("sequence_type") != "protein":
        return {
            "foldseek_results": {
                "error": "Foldseek requires a protein sequence",
                "hits": [],
            },
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Foldseek skipped: not a protein sequence"}],
        }

    logger.info("sequence_analysis.run_foldseek")

    try:
        result = await foldseek_search(
            sequence=state["sequence"],
            database=params.get("foldseek_database", "afdb50"),
            mode=params.get("foldseek_mode", "3diaa"),
            evalue=params.get("evalue_threshold", 1e-3),
            max_hits=params.get("max_hits", 50),
        )
        return {
            "foldseek_results": result,
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": f"Foldseek complete: {len(result.get('hits', []))} structural hits",
                }
            ],
        }
    except Exception as exc:
        logger.error("sequence_analysis.run_foldseek.error", error=str(exc))
        return {
            "foldseek_results": {"error": str(exc), "hits": []},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Foldseek failed: {exc}"}],
        }


async def run_interpro(state: SequenceAnalysisState) -> dict[str, Any]:
    """Execute InterProScan domain annotation if selected."""
    params = state.get("parameters", {})
    selected = params.get("selected_analyses", [])

    if "interpro" not in selected:
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "InterPro skipped (not selected)"}],
        }

    # If resuming and we already have results, skip
    if state.get("is_resuming") and state.get("interpro_results") and not state["interpro_results"].get("error"):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "InterPro skipped (restored from checkpoint)"}],
        }

    # InterProScan is for protein sequences
    if state.get("sequence_type") != "protein":
        return {
            "interpro_results": {
                "error": "InterProScan requires a protein sequence",
                "matches": [],
            },
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "InterPro skipped: not a protein sequence"}],
        }

    logger.info("sequence_analysis.run_interpro")

    try:
        result = await interpro_scan(
            sequence=state["sequence"],
            applications=params.get("interpro_applications"),
            evalue=params.get("evalue_threshold", 1e-5),
        )
        return {
            "interpro_results": result,
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": f"InterPro complete: {len(result.get('matches', []))} matches",
                }
            ],
        }
    except Exception as exc:
        logger.error("sequence_analysis.run_interpro.error", error=str(exc))
        return {
            "interpro_results": {"error": str(exc), "matches": []},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"InterPro failed: {exc}"}],
        }


async def run_hmmer(state: SequenceAnalysisState) -> dict[str, Any]:
    """Execute HMMER domain search if selected."""
    params = state.get("parameters", {})
    selected = params.get("selected_analyses", [])

    if "hmmer" not in selected:
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "HMMER skipped (not selected)"}],
        }

    # If resuming and we already have results, skip
    if state.get("is_resuming") and state.get("hmmer_results") and not state["hmmer_results"].get("error"):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "HMMER skipped (restored from checkpoint)"}],
        }

    logger.info("sequence_analysis.run_hmmer")

    try:
        result = await hmmer_search(
            sequence=state["sequence"],
            database=params.get("hmmer_database", "Pfam-A"),
            evalue=params.get("evalue_threshold", 1e-5),
        )
        return {
            "hmmer_results": result,
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": f"HMMER complete: {len(result.get('domains', []))} domains",
                }
            ],
        }
    except Exception as exc:
        logger.error("sequence_analysis.run_hmmer.error", error=str(exc))
        return {
            "hmmer_results": {"error": str(exc), "domains": []},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"HMMER failed: {exc}"}],
        }


async def run_similarity(state: SequenceAnalysisState) -> dict[str, Any]:
    """Execute similarity/alignment analysis if selected."""
    params = state.get("parameters", {})
    selected = params.get("selected_analyses", [])

    if "similarity" not in selected:
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Similarity analysis skipped (not selected)"}],
        }

    # If resuming and we already have results, skip
    if state.get("is_resuming") and state.get("similarity_results") and not state["similarity_results"].get("error"):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Similarity skipped (restored from checkpoint)"}],
        }

    logger.info("sequence_analysis.run_similarity")

    # Similarity requires multiple sequences; split on FASTA headers if present
    raw = state["sequence"]
    sequences: list[str] = []
    if ">" in raw:
        current: list[str] = []
        for line in raw.strip().splitlines():
            if line.startswith(">"):
                if current:
                    sequences.append("\n".join(current))
                current = [line]
            else:
                current.append(line)
        if current:
            sequences.append("\n".join(current))
    else:
        sequences = [raw]

    if len(sequences) < 2:
        return {
            "similarity_results": {
                "error": "Similarity analysis requires at least 2 sequences",
                "alignment": None,
            },
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Similarity skipped: fewer than 2 sequences"}],
        }

    try:
        result = await similarity_search(
            sequences=sequences,
            method=params.get("alignment_method", "clustalo"),
        )
        return {
            "similarity_results": result,
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Similarity analysis complete"}],
        }
    except Exception as exc:
        logger.error("sequence_analysis.run_similarity.error", error=str(exc))
        return {
            "similarity_results": {"error": str(exc), "alignment": None},
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Similarity analysis failed: {exc}"}],
        }


async def maybe_checkpoint(state: SequenceAnalysisState) -> dict[str, Any]:
    """Check elapsed time and checkpoint the job to Redis if > 5 minutes.

    This node runs after the parallel analysis nodes complete.  If the job
    has been running longer than the threshold, the full state is persisted
    to Redis so it can be resumed after a restart.
    """
    if not _should_checkpoint(state):
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Checkpoint not needed (under 5 min)"}],
        }

    logger.info(
        "sequence_analysis.maybe_checkpoint",
        elapsed=_elapsed_seconds(state),
    )

    try:
        checkpoint_id = await checkpoint_long_job(dict(state))
        return {
            "checkpoint_id": checkpoint_id,
            "status": "checkpointed",
            "messages": state.get("messages", [])
            + [
                {
                    "role": "system",
                    "content": (
                        f"Job checkpointed to Redis (id={checkpoint_id}, "
                        f"elapsed={_elapsed_seconds(state):.0f}s)"
                    ),
                }
            ],
        }
    except Exception as exc:
        logger.error(
            "sequence_analysis.maybe_checkpoint.error", error=str(exc)
        )
        # Checkpointing failure is not fatal; continue the pipeline
        return {
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Checkpoint failed (non-fatal): {exc}"}],
        }


def annotate(state: SequenceAnalysisState) -> dict[str, Any]:
    """Derive functional annotations from search results."""
    annotations: dict[str, Any] = {}

    blast = state.get("blast_results")
    if blast and not blast.get("error"):
        top_hits = blast.get("hits", [])[:5]
        annotations["top_homologs"] = [
            {
                "accession": h.get("accession", h.get("id", "")),
                "description": h.get("description", h.get("title", "")),
                "identity": h.get("identity", h.get("pident", 0)),
                "evalue": h.get("evalue", 0),
                "organism": h.get("organism", ""),
            }
            for h in top_hits
        ]

    hmmer = state.get("hmmer_results")
    if hmmer and not hmmer.get("error"):
        domains = hmmer.get("domains", [])
        annotations["domains"] = [
            {
                "name": d.get("name", ""),
                "accession": d.get("accession", ""),
                "description": d.get("description", ""),
                "evalue": d.get("evalue", 0),
                "start": d.get("env_from", d.get("start", 0)),
                "end": d.get("env_to", d.get("end", 0)),
            }
            for d in domains
        ]

    foldseek = state.get("foldseek_results")
    if foldseek and not foldseek.get("error"):
        structural_hits = foldseek.get("hits", [])[:10]
        annotations["structural_homologs"] = [
            {
                "target_id": h.get("target_id", ""),
                "description": h.get("description", ""),
                "tm_score": h.get("tm_score", 0),
                "probability": h.get("prob", 0),
                "evalue": h.get("evalue", 0),
                "identity": h.get("identity", 0),
                "aligned_length": h.get("aligned_length", 0),
                "organism": h.get("organism", ""),
            }
            for h in structural_hits
        ]

    interpro = state.get("interpro_results")
    if interpro and not interpro.get("error"):
        matches = interpro.get("matches", [])
        annotations["interpro_domains"] = [
            {
                "signature_accession": m.get("signature_accession", ""),
                "signature_description": m.get("signature_description", ""),
                "signature_library": m.get("signature_library", ""),
                "interpro_accession": m.get("interpro_accession", ""),
                "interpro_description": m.get("interpro_description", ""),
                "evalue": m.get("evalue", 0),
                "start": m.get("start", 0),
                "end": m.get("end", 0),
                "go_terms": m.get("go_terms", []),
                "pathways": m.get("pathways", []),
            }
            for m in matches
        ]

    similarity = state.get("similarity_results")
    if similarity and not similarity.get("error"):
        annotations["alignment_summary"] = {
            "method": similarity.get("method", ""),
            "sequence_count": similarity.get("sequence_count", 0),
            "avg_identity": similarity.get("avg_identity", 0),
        }

    return {
        "annotations": annotations,
        "messages": state.get("messages", [])
        + [{"role": "system", "content": f"Annotations compiled: {list(annotations.keys())}"}],
    }


def summarize(state: SequenceAnalysisState) -> dict[str, Any]:
    """Use the LLM to summarize all analysis results."""
    logger.info("sequence_analysis.summarize")

    results_for_summary: dict[str, Any] = {}
    if state.get("blast_results"):
        results_for_summary["blast"] = state["blast_results"]
    if state.get("hmmer_results"):
        results_for_summary["hmmer"] = state["hmmer_results"]
    if state.get("foldseek_results"):
        results_for_summary["foldseek"] = state["foldseek_results"]
    if state.get("interpro_results"):
        results_for_summary["interpro"] = state["interpro_results"]
    if state.get("similarity_results"):
        results_for_summary["similarity"] = state["similarity_results"]
    if state.get("annotations"):
        results_for_summary["annotations"] = state["annotations"]

    # If Foldseek results are present and non-trivial, generate a detailed
    # structural interpretation and include it in the summary context
    foldseek_interpretation = ""
    foldseek_data = state.get("foldseek_results")
    if foldseek_data and not foldseek_data.get("error") and foldseek_data.get("hits"):
        try:
            interp_response = _client.messages.create(
                model=_MODEL,
                max_tokens=2048,
                system=FOLDSEEK_INTERPRETATION_PROMPT,
                messages=[
                    {
                        "role": "user",
                        "content": (
                            f"Foldseek results:\n"
                            f"{json.dumps(foldseek_data, indent=2, default=str)}"
                        ),
                    }
                ],
            )
            foldseek_interpretation = interp_response.content[0].text
        except Exception as exc:
            logger.warning(
                "sequence_analysis.summarize.foldseek_interp_error",
                error=str(exc),
            )
            foldseek_interpretation = f"(Foldseek interpretation unavailable: {exc})"

    try:
        user_content = (
            f"Sequence type: {state.get('sequence_type', 'unknown')}\n"
            f"Sequence length: {len(re.sub(r's+', '', state.get('sequence', '')))}\n\n"
            f"Analysis results:\n{json.dumps(results_for_summary, indent=2, default=str)}"
        )
        if foldseek_interpretation:
            user_content += (
                f"\n\nDetailed Foldseek structural interpretation:\n"
                f"{foldseek_interpretation}"
            )

        response = _client.messages.create(
            model=_MODEL,
            max_tokens=4096,
            system=SUMMARIZER_PROMPT,
            messages=[{"role": "user", "content": user_content}],
        )
        summary_text = response.content[0].text

        return {
            "summary": summary_text,
            "status": "complete",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": "Summary generated"}],
        }

    except Exception as exc:
        logger.error("sequence_analysis.summarize.error", error=str(exc))
        return {
            "summary": f"Summary generation failed: {exc}",
            "status": "error",
            "error": f"Summarization failed: {exc}",
            "messages": state.get("messages", [])
            + [{"role": "system", "content": f"Summary failed: {exc}"}],
        }


# ---------------------------------------------------------------------------
# Conditional-edge helpers
# ---------------------------------------------------------------------------


def _after_validation(state: SequenceAnalysisState) -> str:
    if state.get("status") == "error":
        return END
    return "determine_analyses"


def _after_checkpoint(state: SequenceAnalysisState) -> str:
    """After checkpointing, always continue to annotation and summary."""
    return "annotate"


# ---------------------------------------------------------------------------
# Graph construction
# ---------------------------------------------------------------------------


def build_sequence_analysis_graph() -> StateGraph:
    """Build and compile the Sequence Analysis LangGraph.

    The graph runs BLAST and Foldseek in parallel (both are independent
    homology searches), followed by HMMER, InterPro, and similarity in
    sequence, then annotates, optionally checkpoints, and summarizes.

    Returns:
        A compiled StateGraph ready to be invoked with a
        SequenceAnalysisState dict.
    """
    graph = StateGraph(SequenceAnalysisState)

    # Register all nodes
    graph.add_node("validate_input", validate_input)
    graph.add_node("determine_analyses", determine_analyses)
    graph.add_node("run_blast", run_blast)
    graph.add_node("run_foldseek", run_foldseek)
    graph.add_node("run_hmmer", run_hmmer)
    graph.add_node("run_interpro", run_interpro)
    graph.add_node("run_similarity", run_similarity)
    graph.add_node("maybe_checkpoint", maybe_checkpoint)
    graph.add_node("annotate", annotate)
    graph.add_node("summarize", summarize)

    # Entry point
    graph.set_entry_point("validate_input")

    # Validation -> determine analyses (or END on error)
    graph.add_conditional_edges("validate_input", _after_validation, {
        "determine_analyses": "determine_analyses",
        END: END,
    })

    # After planning, fan out to BLAST and Foldseek in parallel
    graph.add_edge("determine_analyses", "run_blast")
    graph.add_edge("determine_analyses", "run_foldseek")

    # BLAST and Foldseek converge into HMMER
    graph.add_edge("run_blast", "run_hmmer")
    graph.add_edge("run_foldseek", "run_hmmer")

    # Sequential: HMMER -> InterPro -> Similarity -> Checkpoint -> Annotate -> Summarize
    graph.add_edge("run_hmmer", "run_interpro")
    graph.add_edge("run_interpro", "run_similarity")
    graph.add_edge("run_similarity", "maybe_checkpoint")

    graph.add_conditional_edges("maybe_checkpoint", _after_checkpoint, {
        "annotate": "annotate",
    })

    graph.add_edge("annotate", "summarize")
    graph.add_edge("summarize", END)

    return graph.compile()
