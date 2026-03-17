"""Report Generation Agent — synthesize multi-agent results into publication-ready reports."""

from report_generation.agent import build_report_generation_graph
from report_generation.state import ReportGenerationState

__all__ = ["ReportGenerationState", "build_report_generation_graph"]
