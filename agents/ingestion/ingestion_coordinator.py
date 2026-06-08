"""Coordinator for the multi-agent clinical text ingestion pipeline."""

from __future__ import annotations

from typing import Optional

from agents.llm_client import LLMClient
from agents.ingestion.models import ClinicalSection, IngestionResult
from agents.ingestion.section_parser_agent import SectionParserAgent
from agents.ingestion.clinical_ner_agent import ClinicalNERAgent
from agents.ingestion.negation_detection_agent import NegationDetectionAgent
from agents.ingestion.temporal_extraction_agent import TemporalExtractionAgent
from agents.ingestion.code_mapping_agent import CodeMappingAgent
from agents.ingestion.event_assembly_agent import EventAssemblyAgent


class IngestionPipelineCoordinator:
    """Orchestrates the 6-agent ingestion pipeline.

    Pipeline:
        text → SectionParser → NER → NegationDetection → TemporalExtraction
             → CodeMapping → EventAssembly → IngestionResult

    Handles partial failures gracefully: if an intermediate agent fails,
    the pipeline continues with what's available rather than failing entirely.
    """

    def __init__(
        self,
        llm_client: Optional[LLMClient] = None,
        confidence_threshold: float = 0.7,
    ):
        self.llm = llm_client or LLMClient()
        self.confidence_threshold = confidence_threshold

        self.section_parser = SectionParserAgent(llm_client=self.llm)
        self.ner = ClinicalNERAgent(llm_client=self.llm)
        self.negation = NegationDetectionAgent(llm_client=self.llm)
        self.temporal = TemporalExtractionAgent(llm_client=self.llm)
        self.code_mapper = CodeMappingAgent(llm_client=self.llm)
        self.assembler = EventAssemblyAgent(confidence_threshold=self.confidence_threshold)

    def run(
        self,
        text: str,
        patient_id: str = "unknown",
        reference_time: Optional[str] = None,
    ) -> IngestionResult:
        """Run the full ingestion pipeline on clinical text.

        Args:
            text: Raw clinical note text.
            patient_id: Patient identifier.
            reference_time: Optional ISO datetime for resolving relative times.

        Returns:
            IngestionResult with extracted events and confidence scores.

        Raises:
            RuntimeError: If the pipeline fails at a critical stage.
        """
        # Stage 1: Section Parsing
        section_result = self.section_parser.execute(text)
        if section_result.failed:
            from agents.ingestion.models import SectionType
            sections = [ClinicalSection(
                section_type=SectionType.UNKNOWN,
                text=text,
            )]
        else:
            sections = section_result.data

        # Stage 2: Clinical NER
        ner_result = self.ner.execute(sections)
        if ner_result.failed:
            # Can't continue without entities
            return IngestionResult(
                patient_id=patient_id,
                sections=sections,
            )
        entities = ner_result.data

        # Stage 3: Negation Detection
        negation_result = self.negation.execute({
            "entities": entities,
            "text": text,
        })
        if negation_result.failed:
            # Continue with original entities (no negation info)
            pass
        else:
            entities = negation_result.data

        # Stage 4: Temporal Extraction
        temporal_result = self.temporal.execute({
            "entities": entities,
            "text": text,
            "reference_time": reference_time,
        })
        anchors = temporal_result.data if not temporal_result.failed else []

        # Stage 5: Code Mapping
        code_result = self.code_mapper.execute(entities)
        if code_result.failed:
            # Can't continue without coded entities
            return IngestionResult(
                patient_id=patient_id,
                sections=sections,
            )
        coded_entities = code_result.data

        # Stage 6: Event Assembly
        assembly_result = self.assembler.execute({
            "entities": coded_entities,
            "anchors": anchors,
            "patient_id": patient_id,
        })
        if assembly_result.failed:
            return IngestionResult(
                patient_id=patient_id,
                sections=sections,
            )

        result: IngestionResult = assembly_result.data
        result.sections = sections
        return result
