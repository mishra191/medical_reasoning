"""SEP-1 bundle clinical pathway for sepsis management."""

from __future__ import annotations

from knowledge_graph.graph_models import (
    ClinicalEvent,
    ClinicalEventType,
    ConditionalBranch,
    PathwayEdge,
    TemporalConstraint,
)
from knowledge_graph.pathway_graph import PathwayGraph
from knowledge_graph.temporal_edges import create_before_constraint
from pathways.base_pathway import BasePathway


def build_sepsis_pathway() -> PathwayGraph:
    """Build and return the SEP-1 bundle pathway graph."""
    pathway = SepsisPathway()
    return pathway.build()


class SepsisPathway(BasePathway):
    """SEP-1 early management bundle for sepsis and septic shock."""

    @property
    def pathway_id(self) -> str:
        return "SEP-1"

    @property
    def pathway_name(self) -> str:
        return "SEP-1 Early Management Bundle"

    @property
    def description(self) -> str:
        return (
            "CMS SEP-1 early management bundle for severe sepsis and septic shock. "
            "Includes timely blood cultures, broad-spectrum antibiotics, lactate "
            "measurement, IV fluid resuscitation, and vasopressor assessment."
        )

    def build(self) -> PathwayGraph:
        """Build the complete SEP-1 bundle pathway graph."""
        graph = PathwayGraph(pathway_id=self.pathway_id, pathway_name=self.pathway_name)

        # -- Nodes ----------------------------------------------------------
        sepsis_recognition = ClinicalEvent(
            event_id="sepsis_recognition",
            event_type=ClinicalEventType.ASSESSMENT,
            snomed_code="304006",
            description="Sepsis Recognition/Screening",
        )
        blood_culture_order = ClinicalEvent(
            event_id="blood_culture_order",
            event_type=ClinicalEventType.LAB_ORDER,
            snomed_code="301002",
            description="Blood Culture Collection Order",
        )
        blood_culture_collection = ClinicalEvent(
            event_id="blood_culture_collection",
            event_type=ClinicalEventType.PROCEDURE,
            snomed_code="301002",
            description="Blood Culture Collection",
        )
        broad_spectrum_abx = ClinicalEvent(
            event_id="broad_spectrum_abx",
            event_type=ClinicalEventType.MEDICATION_ADMINISTRATION,
            snomed_code="401002",
            description="Broad-Spectrum Antibiotic Administration",
        )
        serum_lactate = ClinicalEvent(
            event_id="serum_lactate",
            event_type=ClinicalEventType.LAB_ORDER,
            snomed_code="301003",
            description="Serum Lactate Measurement",
        )
        lactate_result = ClinicalEvent(
            event_id="lactate_result",
            event_type=ClinicalEventType.LAB_RESULT,
            snomed_code="502002",
            description="Serum Lactate Result",
        )
        iv_fluid_bolus = ClinicalEvent(
            event_id="iv_fluid_bolus",
            event_type=ClinicalEventType.PROCEDURE,
            snomed_code="303003",
            description="IV Fluid Bolus 30ml/kg",
        )
        vasopressor_assessment = ClinicalEvent(
            event_id="vasopressor_assessment",
            event_type=ClinicalEventType.ASSESSMENT,
            snomed_code="304008",
            description="Vasopressor Assessment",
        )
        repeat_lactate = ClinicalEvent(
            event_id="repeat_lactate",
            event_type=ClinicalEventType.LAB_ORDER,
            snomed_code="301003",
            description="Repeat Lactate within 6h",
        )

        for event in (
            sepsis_recognition,
            blood_culture_order,
            blood_culture_collection,
            broad_spectrum_abx,
            serum_lactate,
            lactate_result,
            iv_fluid_bolus,
            vasopressor_assessment,
            repeat_lactate,
        ):
            graph.add_event(event)

        # -- Edges ----------------------------------------------------------

        # 1. sepsis_recognition -> blood_culture_order (immediate, mandatory)
        graph.add_temporal_edge(
            source_id="sepsis_recognition",
            target_id="blood_culture_order",
            constraint=create_before_constraint(
                source_id="sepsis_recognition",
                target_id="blood_culture_order",
                max_minutes=0,
                mandatory=True,
            ),
            is_mandatory=True,
        )

        # 2. sepsis_recognition -> broad_spectrum_abx (within 60 min, mandatory)
        graph.add_temporal_edge(
            source_id="sepsis_recognition",
            target_id="broad_spectrum_abx",
            constraint=create_before_constraint(
                source_id="sepsis_recognition",
                target_id="broad_spectrum_abx",
                max_minutes=60,
                mandatory=True,
            ),
            is_mandatory=True,
        )

        # 3. blood_culture_order -> blood_culture_collection (within 15 min, mandatory)
        graph.add_temporal_edge(
            source_id="blood_culture_order",
            target_id="blood_culture_collection",
            constraint=create_before_constraint(
                source_id="blood_culture_order",
                target_id="blood_culture_collection",
                max_minutes=15,
                mandatory=True,
            ),
            is_mandatory=True,
        )

        # 4. blood_culture_collection -> broad_spectrum_abx (cultures before abx, mandatory)
        graph.add_temporal_edge(
            source_id="blood_culture_collection",
            target_id="broad_spectrum_abx",
            constraint=create_before_constraint(
                source_id="blood_culture_collection",
                target_id="broad_spectrum_abx",
                mandatory=True,
            ),
            is_mandatory=True,
        )

        # 5. sepsis_recognition -> serum_lactate (within 180 min, mandatory)
        graph.add_temporal_edge(
            source_id="sepsis_recognition",
            target_id="serum_lactate",
            constraint=create_before_constraint(
                source_id="sepsis_recognition",
                target_id="serum_lactate",
                max_minutes=180,
                mandatory=True,
            ),
            is_mandatory=True,
        )

        # 6. serum_lactate -> lactate_result (within 60 min, mandatory)
        graph.add_temporal_edge(
            source_id="serum_lactate",
            target_id="lactate_result",
            constraint=create_before_constraint(
                source_id="serum_lactate",
                target_id="lactate_result",
                max_minutes=60,
                mandatory=True,
            ),
            is_mandatory=True,
        )

        # 7. lactate_result -> iv_fluid_bolus (within 60 min, conditional: lactate >= 4.0)
        graph.add_temporal_edge(
            source_id="lactate_result",
            target_id="iv_fluid_bolus",
            constraint=create_before_constraint(
                source_id="lactate_result",
                target_id="iv_fluid_bolus",
                max_minutes=60,
                mandatory=False,
            ),
            condition=ConditionalBranch(
                condition_field="lactate_level",
                condition_operator=">=",
                condition_value=4.0,
                target_event_id="iv_fluid_bolus",
                description="Administer IV fluid bolus if lactate >= 4.0 mmol/L",
            ),
            is_mandatory=False,
        )

        # 8. iv_fluid_bolus -> vasopressor_assessment (within 60 min, optional)
        graph.add_temporal_edge(
            source_id="iv_fluid_bolus",
            target_id="vasopressor_assessment",
            constraint=create_before_constraint(
                source_id="iv_fluid_bolus",
                target_id="vasopressor_assessment",
                max_minutes=60,
                mandatory=False,
            ),
            is_mandatory=False,
        )

        # 9. lactate_result -> repeat_lactate (within 360 min, conditional: lactate >= 2.0)
        graph.add_temporal_edge(
            source_id="lactate_result",
            target_id="repeat_lactate",
            constraint=create_before_constraint(
                source_id="lactate_result",
                target_id="repeat_lactate",
                max_minutes=360,
                mandatory=False,
            ),
            condition=ConditionalBranch(
                condition_field="lactate_level",
                condition_operator=">=",
                condition_value=2.0,
                target_event_id="repeat_lactate",
                description="Repeat lactate within 6h if initial lactate >= 2.0 mmol/L",
            ),
            is_mandatory=False,
        )

        return graph
