"""Acute ischemic stroke clinical pathway definition."""

from __future__ import annotations

from knowledge_graph.graph_models import (
    ClinicalEvent,
    ClinicalEventType,
    ConditionalBranch,
    PathwayEdge,
    TemporalConstraint,
)
from knowledge_graph.pathway_graph import PathwayGraph
from knowledge_graph.temporal_edges import create_before_constraint, create_during_constraint
from pathways.base_pathway import BasePathway


def build_stroke_pathway() -> PathwayGraph:
    """Build and return the acute ischemic stroke pathway graph."""
    pathway = StrokePathway()
    return pathway.build()


class StrokePathway(BasePathway):
    """Acute ischemic stroke care pathway with door-to-needle time targets."""

    @property
    def pathway_id(self) -> str:
        return "STROKE-AIS"

    @property
    def pathway_name(self) -> str:
        return "Acute Ischemic Stroke Pathway"

    @property
    def description(self) -> str:
        return (
            "Acute ischemic stroke pathway covering rapid triage, neurological "
            "assessment (NIHSS), emergent CT imaging, tPA eligibility and "
            "administration within the 60-minute door-to-needle target, and "
            "post-tPA monitoring."
        )

    def build(self) -> PathwayGraph:
        """Build the complete acute ischemic stroke pathway graph."""
        graph = PathwayGraph(pathway_id=self.pathway_id, pathway_name=self.pathway_name)

        # -- Nodes ----------------------------------------------------------
        ed_arrival = ClinicalEvent(
            event_id="ed_arrival",
            event_type=ClinicalEventType.TRIAGE,
            snomed_code="304002",
            description="ED Arrival/Triage",
        )
        neuro_assessment = ClinicalEvent(
            event_id="neuro_assessment",
            event_type=ClinicalEventType.ASSESSMENT,
            snomed_code="304004",
            description="Neurological Assessment (NIHSS)",
        )
        ct_head = ClinicalEvent(
            event_id="ct_head",
            event_type=ClinicalEventType.IMAGING,
            snomed_code="302002",
            description="CT Head (non-contrast)",
        )
        ct_interpretation = ClinicalEvent(
            event_id="ct_interpretation",
            event_type=ClinicalEventType.ASSESSMENT,
            snomed_code="302002",
            description="CT Interpretation",
        )
        tpa_eligibility = ClinicalEvent(
            event_id="tpa_eligibility",
            event_type=ClinicalEventType.ASSESSMENT,
            snomed_code="304003",
            description="tPA Eligibility Assessment",
        )
        tpa_administration = ClinicalEvent(
            event_id="tpa_administration",
            event_type=ClinicalEventType.MEDICATION_ADMINISTRATION,
            snomed_code="403002",
            description="tPA (Alteplase) Administration",
        )
        post_tpa_neuro = ClinicalEvent(
            event_id="post_tpa_neuro",
            event_type=ClinicalEventType.ASSESSMENT,
            snomed_code="304003",
            description="Post-tPA Neuro Check",
        )
        neurosurgery_consult = ClinicalEvent(
            event_id="neurosurgery_consult",
            event_type=ClinicalEventType.CONSULT,
            snomed_code="305002",
            description="Neurosurgery Consult",
        )
        lab_panel = ClinicalEvent(
            event_id="lab_panel",
            event_type=ClinicalEventType.LAB_ORDER,
            snomed_code="301004",
            description="Lab Panel (CBC, BMP, Coags)",
        )
        bp_monitoring = ClinicalEvent(
            event_id="bp_monitoring",
            event_type=ClinicalEventType.VITAL_SIGN,
            snomed_code="304008",
            description="BP Monitoring q15min",
        )

        for event in (
            ed_arrival,
            neuro_assessment,
            ct_head,
            ct_interpretation,
            tpa_eligibility,
            tpa_administration,
            post_tpa_neuro,
            neurosurgery_consult,
            lab_panel,
            bp_monitoring,
        ):
            graph.add_event(event)

        # -- Edges ----------------------------------------------------------

        # 1. ed_arrival -> neuro_assessment (within 10 min, mandatory)
        graph.add_temporal_edge(
            source_id="ed_arrival",
            target_id="neuro_assessment",
            constraint=create_before_constraint(
                source_id="ed_arrival",
                target_id="neuro_assessment",
                max_minutes=10,
                mandatory=True,
            ),
            is_mandatory=True,
        )

        # 2. ed_arrival -> ct_head (within 25 min, mandatory)
        graph.add_temporal_edge(
            source_id="ed_arrival",
            target_id="ct_head",
            constraint=create_before_constraint(
                source_id="ed_arrival",
                target_id="ct_head",
                max_minutes=25,
                mandatory=True,
            ),
            is_mandatory=True,
        )

        # 3. ct_head -> ct_interpretation (within 10 min, mandatory)
        graph.add_temporal_edge(
            source_id="ct_head",
            target_id="ct_interpretation",
            constraint=create_before_constraint(
                source_id="ct_head",
                target_id="ct_interpretation",
                max_minutes=10,
                mandatory=True,
            ),
            is_mandatory=True,
        )

        # 4. ct_interpretation -> tpa_eligibility (within 10 min, conditional: no hemorrhage)
        graph.add_temporal_edge(
            source_id="ct_interpretation",
            target_id="tpa_eligibility",
            constraint=create_before_constraint(
                source_id="ct_interpretation",
                target_id="tpa_eligibility",
                max_minutes=10,
                mandatory=False,
            ),
            condition=ConditionalBranch(
                condition_field="hemorrhage_present",
                condition_operator="==",
                condition_value=False,
                target_event_id="tpa_eligibility",
                description="Assess tPA eligibility only if CT shows no hemorrhage",
            ),
            is_mandatory=False,
        )

        # 5. tpa_eligibility -> tpa_administration (within 15 min, conditional: tPA eligible)
        graph.add_temporal_edge(
            source_id="tpa_eligibility",
            target_id="tpa_administration",
            constraint=create_before_constraint(
                source_id="tpa_eligibility",
                target_id="tpa_administration",
                max_minutes=15,
                mandatory=False,
            ),
            condition=ConditionalBranch(
                condition_field="tpa_eligible",
                condition_operator="==",
                condition_value=True,
                target_event_id="tpa_administration",
                description="Administer tPA only if patient meets eligibility criteria",
            ),
            is_mandatory=False,
        )

        # 6. ed_arrival -> tpa_administration (within 60 min, door-to-needle target)
        graph.add_temporal_edge(
            source_id="ed_arrival",
            target_id="tpa_administration",
            constraint=create_before_constraint(
                source_id="ed_arrival",
                target_id="tpa_administration",
                max_minutes=60,
                mandatory=False,
            ),
            is_mandatory=False,
        )

        # 7. tpa_administration -> post_tpa_neuro (within 15 min, optional)
        graph.add_temporal_edge(
            source_id="tpa_administration",
            target_id="post_tpa_neuro",
            constraint=create_before_constraint(
                source_id="tpa_administration",
                target_id="post_tpa_neuro",
                max_minutes=15,
                mandatory=False,
            ),
            is_mandatory=False,
        )

        # 8. ct_interpretation -> neurosurgery_consult (within 30 min, conditional: hemorrhage)
        graph.add_temporal_edge(
            source_id="ct_interpretation",
            target_id="neurosurgery_consult",
            constraint=create_before_constraint(
                source_id="ct_interpretation",
                target_id="neurosurgery_consult",
                max_minutes=30,
                mandatory=False,
            ),
            condition=ConditionalBranch(
                condition_field="hemorrhage_present",
                condition_operator="==",
                condition_value=True,
                target_event_id="neurosurgery_consult",
                description="Consult neurosurgery if CT reveals hemorrhage",
            ),
            is_mandatory=False,
        )

        # 9. ed_arrival -> lab_panel (within 45 min, mandatory)
        graph.add_temporal_edge(
            source_id="ed_arrival",
            target_id="lab_panel",
            constraint=create_before_constraint(
                source_id="ed_arrival",
                target_id="lab_panel",
                max_minutes=45,
                mandatory=True,
            ),
            is_mandatory=True,
        )

        # 10. tpa_administration -> bp_monitoring (DURING, optional)
        graph.add_temporal_edge(
            source_id="tpa_administration",
            target_id="bp_monitoring",
            constraint=create_during_constraint(
                source_id="tpa_administration",
                target_id="bp_monitoring",
                mandatory=False,
            ),
            is_mandatory=False,
        )

        return graph
