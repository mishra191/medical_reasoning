"""Temporal constraint edge utilities for knowledge graphs."""

from __future__ import annotations

from knowledge_graph.graph_models import TemporalConstraint, TemporalRelation


def create_before_constraint(
    source_id: str,
    target_id: str,
    max_minutes: int | None = None,
    min_minutes: int = 0,
    mandatory: bool = True,
) -> TemporalConstraint:
    """Create a BEFORE temporal constraint."""
    return TemporalConstraint(
        source_event_id=source_id,
        target_event_id=target_id,
        relation=TemporalRelation.BEFORE,
        min_duration_minutes=min_minutes,
        max_duration_minutes=max_minutes,
        is_mandatory=mandatory,
    )


def create_during_constraint(
    source_id: str,
    target_id: str,
    mandatory: bool = True,
) -> TemporalConstraint:
    """Create a DURING temporal constraint (source happens during target)."""
    return TemporalConstraint(
        source_event_id=source_id,
        target_event_id=target_id,
        relation=TemporalRelation.DURING,
        is_mandatory=mandatory,
    )


def create_meets_constraint(
    source_id: str,
    target_id: str,
    mandatory: bool = True,
) -> TemporalConstraint:
    """Create a MEETS constraint (source ends exactly when target starts)."""
    return TemporalConstraint(
        source_event_id=source_id,
        target_event_id=target_id,
        relation=TemporalRelation.MEETS,
        is_mandatory=mandatory,
    )


def create_within_constraint(
    source_id: str,
    target_id: str,
    max_minutes: int,
    mandatory: bool = True,
) -> TemporalConstraint:
    """Create a 'within N minutes' constraint (BEFORE with max duration)."""
    return create_before_constraint(
        source_id=source_id,
        target_id=target_id,
        max_minutes=max_minutes,
        mandatory=mandatory,
    )
