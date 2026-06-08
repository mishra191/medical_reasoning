"""Abstract base agent interface for the clinical pathway pipeline."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional


class AgentRole(str, Enum):
    PATHWAY_PARSER = "pathway_parser"
    EHR_INGESTION = "ehr_ingestion"
    DEVIATION_DETECTION = "deviation_detection"
    EXPLANATION = "explanation"
    # Phase 2: Ingestion pipeline agents
    SECTION_PARSER = "section_parser"
    CLINICAL_NER = "clinical_ner"
    NEGATION_DETECTION = "negation_detection"
    TEMPORAL_EXTRACTION = "temporal_extraction"
    CODE_MAPPING = "code_mapping"
    EVENT_ASSEMBLY = "event_assembly"
    # Phase 3: Guideline pipeline agents
    GUIDELINE_COLLECTION = "guideline_collection"
    GUIDELINE_CLEANING = "guideline_cleaning"
    PATHWAY_CREATION = "pathway_creation"
    PATHWAY_VALIDATION = "pathway_validation"


@dataclass
class AgentResult:
    """Result returned by an agent after execution."""

    agent_role: AgentRole
    success: bool
    data: Any = None
    error: Optional[str] = None
    execution_time_seconds: float = 0.0
    metadata: dict = field(default_factory=dict)

    @property
    def failed(self) -> bool:
        return not self.success


class BaseAgent(ABC):
    """Abstract base class for all pipeline agents."""

    def __init__(self, role: AgentRole, name: Optional[str] = None):
        self.role = role
        self.name = name or role.value
        self._start_time: Optional[datetime] = None

    @abstractmethod
    def execute(self, input_data: Any, **kwargs) -> AgentResult:
        """Execute the agent's task.

        Args:
            input_data: Input data for this agent (varies by role).
            **kwargs: Additional parameters.

        Returns:
            AgentResult with the outcome.
        """
        ...

    def _make_result(
        self, success: bool, data: Any = None, error: Optional[str] = None, **meta
    ) -> AgentResult:
        elapsed = 0.0
        if self._start_time:
            elapsed = (datetime.now() - self._start_time).total_seconds()
        return AgentResult(
            agent_role=self.role,
            success=success,
            data=data,
            error=error,
            execution_time_seconds=elapsed,
            metadata=meta,
        )

    def _start_timer(self) -> None:
        self._start_time = datetime.now()
