"""OWL TIME integration for temporal concepts in the clinical ontology."""

from __future__ import annotations

from typing import Optional

import owlready2


def add_temporal_concepts(onto: owlready2.Ontology) -> dict:
    """Add OWL TIME-inspired temporal concepts to the ontology.

    Returns a dictionary of created classes and properties.
    """
    created = {}

    with onto:
        # Temporal entity classes
        class TemporalEntity(owlready2.Thing):
            """Base class for temporal entities."""

        class Instant(TemporalEntity):
            """A point in time."""

        class Interval(TemporalEntity):
            """A time interval with start and end."""

        class Duration(TemporalEntity):
            """A duration of time."""

        # Temporal properties
        class has_beginning(owlready2.ObjectProperty):
            domain = [Interval]
            range = [Instant]

        class has_end(owlready2.ObjectProperty):
            domain = [Interval]
            range = [Instant]

        class has_duration(owlready2.ObjectProperty):
            domain = [Interval]
            range = [Duration]

        # Allen's relations as OWL properties
        class before(owlready2.ObjectProperty):
            domain = [Interval]
            range = [Interval]

        class after(owlready2.ObjectProperty):
            domain = [Interval]
            range = [Interval]
            inverse_property = before

        class meets(owlready2.ObjectProperty):
            domain = [Interval]
            range = [Interval]

        class met_by(owlready2.ObjectProperty):
            domain = [Interval]
            range = [Interval]
            inverse_property = meets

        class overlaps_with(owlready2.ObjectProperty):
            domain = [Interval]
            range = [Interval]

        class during(owlready2.ObjectProperty):
            domain = [Interval]
            range = [Interval]

        class contains_interval(owlready2.ObjectProperty):
            domain = [Interval]
            range = [Interval]
            inverse_property = during

        # Data properties for numeric values
        class duration_minutes(owlready2.DataProperty, owlready2.FunctionalProperty):
            domain = [Duration]
            range = [float]

        class time_value(owlready2.DataProperty, owlready2.FunctionalProperty):
            domain = [Instant]
            range = [str]

        created.update({
            "TemporalEntity": TemporalEntity,
            "Instant": Instant,
            "Interval": Interval,
            "Duration": Duration,
            "has_beginning": has_beginning,
            "has_end": has_end,
            "has_duration": has_duration,
            "before": before,
            "after": after,
            "meets": meets,
            "met_by": met_by,
            "overlaps_with": overlaps_with,
            "during": during,
            "contains_interval": contains_interval,
            "duration_minutes": duration_minutes,
            "time_value": time_value,
        })

    return created
