"""Type 2 diabetes management clinical pathway definition."""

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


def build_diabetes_pathway() -> PathwayGraph:
    """Build and return the Type 2 diabetes management pathway graph."""
    pathway = DiabetesPathway()
    return pathway.build()


class DiabetesPathway(BasePathway):
    """Type 2 diabetes mellitus management pathway."""

    @property
    def pathway_id(self) -> str:
        return "T2DM-MGMT"

    @property
    def pathway_name(self) -> str:
        return "Type 2 Diabetes Management Pathway"

    @property
    def description(self) -> str:
        return (
            "Comprehensive Type 2 diabetes mellitus management pathway covering "
            "initial workup, diagnosis confirmation, first-line metformin therapy, "
            "lifestyle counseling, escalation to second agents or insulin when "
            "indicated, and routine screening referrals."
        )

    def build(self) -> PathwayGraph:
        """Build the complete Type 2 diabetes management pathway graph."""
        graph = PathwayGraph(pathway_id=self.pathway_id, pathway_name=self.pathway_name)

        # -- Nodes ----------------------------------------------------------
        initial_assessment = ClinicalEvent(
            event_id="initial_assessment",
            event_type=ClinicalEventType.ASSESSMENT,
            snomed_code="304001",
            description="Initial Assessment",
        )
        hba1c_measurement = ClinicalEvent(
            event_id="hba1c_measurement",
            event_type=ClinicalEventType.LAB_ORDER,
            snomed_code="301007",
            description="HbA1c Measurement",
        )
        fasting_glucose = ClinicalEvent(
            event_id="fasting_glucose",
            event_type=ClinicalEventType.LAB_ORDER,
            snomed_code="301008",
            description="Fasting Glucose",
        )
        renal_function = ClinicalEvent(
            event_id="renal_function",
            event_type=ClinicalEventType.LAB_ORDER,
            snomed_code="301009",
            description="Renal Function Panel",
        )
        diabetes_diagnosis = ClinicalEvent(
            event_id="diabetes_diagnosis",
            event_type=ClinicalEventType.DIAGNOSIS,
            snomed_code="203002",
            description="Diabetes Diagnosis Confirmation",
        )
        metformin_initiation = ClinicalEvent(
            event_id="metformin_initiation",
            event_type=ClinicalEventType.MEDICATION_ORDER,
            snomed_code="404002",
            description="Metformin Initiation",
        )
        lifestyle_counseling = ClinicalEvent(
            event_id="lifestyle_counseling",
            event_type=ClinicalEventType.COUNSELING,
            snomed_code="304001",
            description="Lifestyle Counseling",
        )
        second_agent = ClinicalEvent(
            event_id="second_agent",
            event_type=ClinicalEventType.MEDICATION_ORDER,
            snomed_code="404007",
            description="Add Second Agent (SGLT2i/GLP1-RA)",
        )
        insulin_switch = ClinicalEvent(
            event_id="insulin_switch",
            event_type=ClinicalEventType.MEDICATION_ORDER,
            snomed_code="404003",
            description="Contraindicated: Switch to Insulin",
        )
        followup_hba1c = ClinicalEvent(
            event_id="followup_hba1c",
            event_type=ClinicalEventType.LAB_ORDER,
            snomed_code="301007",
            description="Follow-up HbA1c at 3 months",
        )
        diabetic_foot_exam = ClinicalEvent(
            event_id="diabetic_foot_exam",
            event_type=ClinicalEventType.ASSESSMENT,
            snomed_code="304007",
            description="Diabetic Foot Exam",
        )
        ophthalmology_referral = ClinicalEvent(
            event_id="ophthalmology_referral",
            event_type=ClinicalEventType.REFERRAL,
            snomed_code="305003",
            description="Ophthalmology Referral",
        )

        for event in (
            initial_assessment,
            hba1c_measurement,
            fasting_glucose,
            renal_function,
            diabetes_diagnosis,
            metformin_initiation,
            lifestyle_counseling,
            second_agent,
            insulin_switch,
            followup_hba1c,
            diabetic_foot_exam,
            ophthalmology_referral,
        ):
            graph.add_event(event)

        # -- Edges ----------------------------------------------------------

        # 1. initial_assessment -> hba1c_measurement (within 24h / 1440 min, mandatory)
        graph.add_temporal_edge(
            source_id="initial_assessment",
            target_id="hba1c_measurement",
            constraint=create_before_constraint(
                source_id="initial_assessment",
                target_id="hba1c_measurement",
                max_minutes=1440,
                mandatory=True,
            ),
            is_mandatory=True,
        )

        # 2. initial_assessment -> fasting_glucose (within 24h, mandatory)
        graph.add_temporal_edge(
            source_id="initial_assessment",
            target_id="fasting_glucose",
            constraint=create_before_constraint(
                source_id="initial_assessment",
                target_id="fasting_glucose",
                max_minutes=1440,
                mandatory=True,
            ),
            is_mandatory=True,
        )

        # 3. initial_assessment -> renal_function (within 24h, mandatory)
        graph.add_temporal_edge(
            source_id="initial_assessment",
            target_id="renal_function",
            constraint=create_before_constraint(
                source_id="initial_assessment",
                target_id="renal_function",
                max_minutes=1440,
                mandatory=True,
            ),
            is_mandatory=True,
        )

        # 4. hba1c_measurement -> diabetes_diagnosis (within 48h / 2880 min, conditional: HbA1c >= 6.5)
        graph.add_temporal_edge(
            source_id="hba1c_measurement",
            target_id="diabetes_diagnosis",
            constraint=create_before_constraint(
                source_id="hba1c_measurement",
                target_id="diabetes_diagnosis",
                max_minutes=2880,
                mandatory=False,
            ),
            condition=ConditionalBranch(
                condition_field="hba1c_level",
                condition_operator=">=",
                condition_value=6.5,
                target_event_id="diabetes_diagnosis",
                description="Confirm diabetes diagnosis if HbA1c >= 6.5%",
            ),
            is_mandatory=False,
        )

        # 5. diabetes_diagnosis -> metformin_initiation (within 5 days / 7200 min, mandatory)
        graph.add_temporal_edge(
            source_id="diabetes_diagnosis",
            target_id="metformin_initiation",
            constraint=create_before_constraint(
                source_id="diabetes_diagnosis",
                target_id="metformin_initiation",
                max_minutes=7200,
                mandatory=True,
            ),
            is_mandatory=True,
        )

        # 6. diabetes_diagnosis -> lifestyle_counseling (within 5 days, mandatory)
        graph.add_temporal_edge(
            source_id="diabetes_diagnosis",
            target_id="lifestyle_counseling",
            constraint=create_before_constraint(
                source_id="diabetes_diagnosis",
                target_id="lifestyle_counseling",
                max_minutes=7200,
                mandatory=True,
            ),
            is_mandatory=True,
        )

        # 7. metformin_initiation -> second_agent (within 90 days / 129600 min, conditional: HbA1c >= 9.0)
        graph.add_temporal_edge(
            source_id="metformin_initiation",
            target_id="second_agent",
            constraint=create_before_constraint(
                source_id="metformin_initiation",
                target_id="second_agent",
                max_minutes=129600,
                mandatory=False,
            ),
            condition=ConditionalBranch(
                condition_field="hba1c_level",
                condition_operator=">=",
                condition_value=9.0,
                target_event_id="second_agent",
                description="Add second agent (SGLT2i or GLP1-RA) if HbA1c >= 9.0%",
            ),
            is_mandatory=False,
        )

        # 8. metformin_initiation -> insulin_switch (within 3 days / 4320 min, conditional: eGFR < 30)
        graph.add_temporal_edge(
            source_id="metformin_initiation",
            target_id="insulin_switch",
            constraint=create_before_constraint(
                source_id="metformin_initiation",
                target_id="insulin_switch",
                max_minutes=4320,
                mandatory=False,
            ),
            condition=ConditionalBranch(
                condition_field="egfr_value",
                condition_operator="<",
                condition_value=30,
                target_event_id="insulin_switch",
                description="Switch to insulin if eGFR < 30 (metformin contraindicated)",
            ),
            is_mandatory=False,
        )

        # 9. diabetes_diagnosis -> followup_hba1c (within 90 days / 129600 min, mandatory)
        graph.add_temporal_edge(
            source_id="diabetes_diagnosis",
            target_id="followup_hba1c",
            constraint=create_before_constraint(
                source_id="diabetes_diagnosis",
                target_id="followup_hba1c",
                max_minutes=129600,
                mandatory=True,
            ),
            is_mandatory=True,
        )

        # 10. diabetes_diagnosis -> diabetic_foot_exam (within 24h / 1440 min, mandatory)
        graph.add_temporal_edge(
            source_id="diabetes_diagnosis",
            target_id="diabetic_foot_exam",
            constraint=create_before_constraint(
                source_id="diabetes_diagnosis",
                target_id="diabetic_foot_exam",
                max_minutes=1440,
                mandatory=True,
            ),
            is_mandatory=True,
        )

        # 11. diabetes_diagnosis -> ophthalmology_referral (within 24h / 1440 min, mandatory)
        graph.add_temporal_edge(
            source_id="diabetes_diagnosis",
            target_id="ophthalmology_referral",
            constraint=create_before_constraint(
                source_id="diabetes_diagnosis",
                target_id="ophthalmology_referral",
                max_minutes=1440,
                mandatory=True,
            ),
            is_mandatory=True,
        )

        return graph
