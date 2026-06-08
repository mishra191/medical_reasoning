"""Check temporal constraints against actual patient journey events."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from knowledge_graph.graph_models import (
    ClinicalEvent,
    TemporalConstraint,
    TemporalRelation,
)
from knowledge_graph.pathway_graph import PathwayGraph
from knowledge_graph.patient_journey_graph import PatientJourneyGraph
from reasoning.temporal.allen_algebra import Interval, compute_relation
from reasoning.temporal.temporal_constraint import TemporalCheckResult, TemporalViolation


class TemporalConstraintChecker:
    """Checks temporal constraints from a pathway against actual patient journey events.

    Uses Allen's Interval Algebra for relation computation and validates
    timing constraints (max_duration_minutes).
    """

    def __init__(self, tolerance_minutes: float = 5.0):
        self.tolerance_minutes = tolerance_minutes

    def check_constraints(
        self,
        pathway: PathwayGraph,
        journey: PatientJourneyGraph,
        event_mapping: dict[str, str],
    ) -> TemporalCheckResult:
        """Check all temporal constraints from the pathway against the journey.

        Args:
            pathway: The expected care pathway graph.
            journey: The actual patient journey graph.
            event_mapping: Maps pathway event IDs to journey event IDs.

        Returns:
            TemporalCheckResult with violations and statistics.
        """

        # add all temporal constraints
        result = TemporalCheckResult()
        constraints = pathway.get_temporal_constraints()
        result.total_constraints = len(constraints)

        # for every constraints in pathway - check the constraints in journey
        # then specify if the source constrainsts and destination constrainsts are following
        # the same constraints which is specified in the pathway

        # map with source journey id with target journey id
        for constraint in constraints:

            source_journey_id = event_mapping.get(constraint.source_event_id)
            target_journey_id = event_mapping.get(constraint.target_event_id)

            if source_journey_id is None or target_journey_id is None:
                result.unchecked_constraints += 1
                continue

            source_event = journey.get_event(source_journey_id)
            target_event = journey.get_event(target_journey_id)

            if source_event is None or target_event is None:
                result.unchecked_constraints += 1
                continue

            violation = self._check_single_constraint(constraint, source_event, target_event)

            if violation is None:
                result.satisfied_constraints += 1
            else:
                result.violations.append(violation)

        return result

    def check_single_pair(
        self,
        constraint: TemporalConstraint,
        source_event: ClinicalEvent,
        target_event: ClinicalEvent,
    ) -> Optional[TemporalViolation]:
        """Check a single temporal constraint between two events."""
        return self._check_single_constraint(constraint, source_event, target_event)

    def _check_single_constraint(
        self,
        constraint: TemporalConstraint,
        source_event: ClinicalEvent,
        target_event: ClinicalEvent,
    ) -> Optional[TemporalViolation]:
        """Check a single temporal constraint. Returns None if satisfied, else a violation."""
        if source_event.timestamp is None or target_event.timestamp is None:
            return None  # Can't check without timestamps

        # Compute time difference in minutes
        delta = (target_event.timestamp - source_event.timestamp).total_seconds() / 60.0

        # Create intervals for Allen's algebra

        # convert this into source time in Allen's format
        # convert this into destination time in Allen's format..

        source_interval = self._event_to_interval(source_event)
        target_interval = self._event_to_interval(target_event)

        # what exactly is the relationship between source and destination event from temporal point
        actual_relation = compute_relation(source_interval, target_interval)

        # Check relation compatibility
        # check if the present relationship is OK or it violates the relationship
        relation_ok = self._check_relation_compatible(
            constraint.relation, actual_relation
        )

        # Check timing constraints
        timing_ok = True
        violation_magnitude = 0.0

        if constraint.relation == TemporalRelation.BEFORE:

            if delta < 0:
                # Target happened before source - wrong order!
                relation_ok = False
                violation_magnitude = abs(delta)

            elif constraint.max_duration_minutes is not None:
                max_with_tolerance = constraint.max_duration_minutes + self.tolerance_minutes
                if delta > max_with_tolerance:
                    timing_ok = False
                    violation_magnitude = delta - constraint.max_duration_minutes

            if constraint.min_duration_minutes is not None:
                min_with_tolerance = max(0, constraint.min_duration_minutes - self.tolerance_minutes)
                if delta < min_with_tolerance:
                    timing_ok = False
                    violation_magnitude = constraint.min_duration_minutes - delta

        if relation_ok and timing_ok:
            return None

        # Build violation description
        desc_parts = []
        if not relation_ok:
            desc_parts.append(
                f"Expected {constraint.relation.value} but got {actual_relation.value}"
            )
        if not timing_ok:
            if constraint.max_duration_minutes is not None and delta > constraint.max_duration_minutes:
                desc_parts.append(
                    f"Took {delta:.0f} min but max allowed is {constraint.max_duration_minutes} min "
                    f"(exceeded by {violation_magnitude:.0f} min)"
                )
            elif constraint.min_duration_minutes is not None and delta < constraint.min_duration_minutes:
                desc_parts.append(
                    f"Took {delta:.0f} min but min required is {constraint.min_duration_minutes} min"
                )

        return TemporalViolation(
            source_event_id=constraint.source_event_id,
            target_event_id=constraint.target_event_id,
            expected_relation=constraint.relation,
            actual_relation=actual_relation,
            expected_max_minutes=constraint.max_duration_minutes,
            actual_minutes=delta,
            violation_magnitude_minutes=abs(violation_magnitude),
            description="; ".join(desc_parts),
            is_mandatory=constraint.is_mandatory,
        )

    def _event_to_interval(self, event: ClinicalEvent) -> Interval:
        """Convert a clinical event to a temporal interval."""
        if event.timestamp is None:
            raise ValueError(f"Event {event.event_id} has no timestamp")

        start = event.timestamp.timestamp() / 60.0  # Convert to minutes
        duration = event.duration_minutes or 1.0  # Default 1 minute duration
        end = start + duration
        return Interval(start, end)

    def _check_relation_compatible(
        self,
        expected: TemporalRelation,
        actual: TemporalRelation,
    ) -> bool:
        """Check if the actual relation is compatible with the expected relation."""
        if expected == actual:
            return True

        # BEFORE is compatible with MEETS (immediately before)
        if expected == TemporalRelation.BEFORE and actual == TemporalRelation.MEETS:
            return True

        # DURING is compatible with STARTS, FINISHES (contained within)
        if expected == TemporalRelation.DURING and actual in (
            TemporalRelation.STARTS, TemporalRelation.FINISHES, TemporalRelation.EQUALS
        ):
            return True

        return False
