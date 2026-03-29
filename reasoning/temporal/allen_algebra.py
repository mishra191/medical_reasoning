"""Allen's Interval Algebra - 13 temporal relations
with composition table and constraint propagation.

Implements Allen 1983's interval algebra for temporal reasoning in clinical pathways.
This is the core temporal reasoning engine - deterministic, not LLM-based.
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from knowledge_graph.graph_models import TemporalRelation


# Short aliases for the composition table
B = TemporalRelation.BEFORE
M = TemporalRelation.MEETS
O = TemporalRelation.OVERLAPS
D = TemporalRelation.DURING
S = TemporalRelation.STARTS
F = TemporalRelation.FINISHES
EQ = TemporalRelation.EQUALS
A = TemporalRelation.AFTER
MI = TemporalRelation.MET_BY
OI = TemporalRelation.OVERLAPPED_BY
C = TemporalRelation.CONTAINS
SI = TemporalRelation.STARTED_BY
FI = TemporalRelation.FINISHED_BY

ALL_RELATIONS = frozenset({B, M, O, D, S, F, EQ, A, MI, OI, C, SI, FI})

# Inverse mapping: if R(X,Y) then INVERSE[R](Y,X)
INVERSE: dict[TemporalRelation, TemporalRelation] = {
    B: A, A: B,
    M: MI, MI: M,
    O: OI, OI: O,
    D: C, C: D,
    S: SI, SI: S,
    F: FI, FI: F,
    EQ: EQ,
}

# Allen's 13x13 composition table (from Allen 1983)
# COMPOSITION[r1][r2] = set of possible relations when r1(X,Y) and r2(Y,Z)
# i.e., what can we conclude about X and Z?
COMPOSITION: dict[TemporalRelation, dict[TemporalRelation, frozenset[TemporalRelation]]] = {
    B: {
        B: frozenset({B}),
        M: frozenset({B}),
        O: frozenset({B}),
        D: frozenset({B, M, O, D, S}),
        S: frozenset({B}),
        F: frozenset({B, M, O, D, S}),
        EQ: frozenset({B}),
        A: frozenset(ALL_RELATIONS),
        MI: frozenset({B, M, O, D, S}),
        OI: frozenset({B, M, O, D, S}),
        C: frozenset({B}),
        SI: frozenset({B}),
        FI: frozenset({B}),
    },
    M: {
        B: frozenset({B}),
        M: frozenset({B}),
        O: frozenset({B}),
        D: frozenset({B, M, O, D, S}),
        S: frozenset({M}),
        F: frozenset({B, M, O, D, S}),
        EQ: frozenset({M}),
        A: frozenset({B, M, O, D, S, A, MI, OI, C, SI, FI, F, EQ}),
        MI: frozenset({F, FI, EQ}),
        OI: frozenset({O, D, S}),
        C: frozenset({B}),
        SI: frozenset({M}),
        FI: frozenset({B}),
    },
    O: {
        B: frozenset({B}),
        M: frozenset({B}),
        O: frozenset({B, M, O}),
        D: frozenset({B, M, O, D, S}),
        S: frozenset({O}),
        F: frozenset({B, M, O, D, S}),
        EQ: frozenset({O}),
        A: frozenset({B, M, O, D, S, A, MI, OI, C, SI, FI, F, EQ}),
        MI: frozenset({O, D, S, OI, F}),
        OI: frozenset({O, OI, D, S, F, EQ, C, SI, FI}),
        C: frozenset({B, M, O}),
        SI: frozenset({O}),
        FI: frozenset({B, M, O}),
    },
    D: {
        B: frozenset({B}),
        M: frozenset({B}),
        O: frozenset({B, M, O, D, S}),
        D: frozenset({D}),
        S: frozenset({D}),
        F: frozenset({B, M, O, D, S}),
        EQ: frozenset({D}),
        A: frozenset({A}),
        MI: frozenset({A}),
        OI: frozenset({A, MI, OI, D, F}),
        C: frozenset({B, M, O, D, S, A, MI, OI, C, SI, FI, F, EQ}),
        SI: frozenset({D}),
        FI: frozenset({A, MI, OI, D, F}),
    },
    S: {
        B: frozenset({B}),
        M: frozenset({B}),
        O: frozenset({B, M, O}),
        D: frozenset({D}),
        S: frozenset({S}),
        F: frozenset({B, M, O, D, S}),
        EQ: frozenset({S}),
        A: frozenset({A}),
        MI: frozenset({A}),
        OI: frozenset({A, MI, OI, D, F}),
        C: frozenset({B, M, O, D, S}),
        SI: frozenset({S, SI, EQ}),
        FI: frozenset({B, M, O}),
    },
    F: {
        B: frozenset({B}),
        M: frozenset({M}),
        O: frozenset({O, D, S}),
        D: frozenset({D}),
        S: frozenset({D}),
        F: frozenset({F}),
        EQ: frozenset({F}),
        A: frozenset({A}),
        MI: frozenset({A}),
        OI: frozenset({A, MI, OI}),
        C: frozenset({B, M, O, D, S}),
        SI: frozenset({D}),
        FI: frozenset({F, FI, EQ}),
    },
    EQ: {
        B: frozenset({B}),
        M: frozenset({M}),
        O: frozenset({O}),
        D: frozenset({D}),
        S: frozenset({S}),
        F: frozenset({F}),
        EQ: frozenset({EQ}),
        A: frozenset({A}),
        MI: frozenset({MI}),
        OI: frozenset({OI}),
        C: frozenset({C}),
        SI: frozenset({SI}),
        FI: frozenset({FI}),
    },
    A: {
        B: frozenset(ALL_RELATIONS),
        M: frozenset({A, MI, OI, C, FI}),
        O: frozenset({A, MI, OI, C, FI}),
        D: frozenset({A, MI, OI, D, F}),
        S: frozenset({A, MI, OI, D, F}),
        F: frozenset({A}),
        EQ: frozenset({A}),
        A: frozenset({A}),
        MI: frozenset({A}),
        OI: frozenset({A, MI, OI, C, FI}),
        C: frozenset({A, MI, OI, C, FI}),
        SI: frozenset({A, MI, OI, C, FI}),
        FI: frozenset({A}),
    },
    MI: {
        B: frozenset({B, M, O, C, FI}),
        M: frozenset({S, SI, EQ}),
        O: frozenset({O, C, FI}),
        D: frozenset({A, MI, OI, D, F}),
        S: frozenset({OI, D, F}),
        F: frozenset({A}),
        EQ: frozenset({MI}),
        A: frozenset({A}),
        MI: frozenset({A}),
        OI: frozenset({A, MI, OI}),
        C: frozenset({B, M, O, C, FI}),
        SI: frozenset({MI}),
        FI: frozenset({A}),
    },
    OI: {
        B: frozenset({B, M, O, C, FI}),
        M: frozenset({O, C, FI}),
        O: frozenset({O, OI, D, S, F, C, SI, FI, EQ}),
        D: frozenset({A, MI, OI, D, F}),
        S: frozenset({OI, D, F}),
        F: frozenset({A, MI, OI}),
        EQ: frozenset({OI}),
        A: frozenset({A}),
        MI: frozenset({A}),
        OI: frozenset({A, MI, OI}),
        C: frozenset({B, M, O, C, FI, A, MI, OI, D, S, F, SI, EQ}),
        SI: frozenset({OI}),
        FI: frozenset({A, MI, OI}),
    },
    C: {
        B: frozenset({B}),
        M: frozenset({B}),
        O: frozenset({B, M, O}),
        D: frozenset({O, D, S, OI, F, C, SI, FI, EQ}),
        S: frozenset({O, C, FI}),
        F: frozenset({O, D, S, OI, F, C, SI, FI, EQ}),
        EQ: frozenset({C}),
        A: frozenset({A}),
        MI: frozenset({A}),
        OI: frozenset({A, MI, OI}),
        C: frozenset({C}),
        SI: frozenset({C}),
        FI: frozenset({C}),
    },
    SI: {
        B: frozenset({B}),
        M: frozenset({B}),
        O: frozenset({B, M, O}),
        D: frozenset({O, D, S}),
        S: frozenset({S, SI, EQ}),
        F: frozenset({O, D, S}),
        EQ: frozenset({SI}),
        A: frozenset({A}),
        MI: frozenset({MI}),
        OI: frozenset({A, MI, OI}),
        C: frozenset({C}),
        SI: frozenset({SI}),
        FI: frozenset({C}),
    },
    FI: {
        B: frozenset({B}),
        M: frozenset({M}),
        O: frozenset({O}),
        D: frozenset({O, D, S}),
        S: frozenset({O}),
        F: frozenset({F, FI, EQ}),
        EQ: frozenset({FI}),
        A: frozenset({A}),
        MI: frozenset({A}),
        OI: frozenset({A, MI, OI}),
        C: frozenset({C}),
        SI: frozenset({FI}),
        FI: frozenset({FI}),
    },
}


def inverse(relation: TemporalRelation) -> TemporalRelation:
    """Get the inverse of a temporal relation."""
    return INVERSE[relation]


def compose(r1: TemporalRelation, r2: TemporalRelation) -> frozenset[TemporalRelation]:
    """Compose two temporal relations using Allen's composition table.

    If r1(X,Y) and r2(Y,Z), returns the set of possible relations for X and Z.
    """
    return COMPOSITION[r1][r2]


def compose_sets(
    s1: frozenset[TemporalRelation], s2: frozenset[TemporalRelation]
) -> frozenset[TemporalRelation]:
    """Compose two sets of temporal relations."""
    result: set[TemporalRelation] = set()
    for r1 in s1:
        for r2 in s2:
            result.update(compose(r1, r2))
    return frozenset(result)


class Interval:
    """A temporal interval with start and end times (in minutes from epoch)."""

    def __init__(self, start: float, end: float):
        if end < start:
            raise ValueError(f"Interval end ({end}) must be >= start ({start})")
        self.start = start
        self.end = end

    @property
    def duration(self) -> float:
        return self.end - self.start

    def __repr__(self):
        return f"Interval({self.start}, {self.end})"


def compute_relation(a: Interval, b: Interval) -> TemporalRelation:
    """Compute the Allen temporal relation between two intervals.

    Returns the relation R such that R(a, b) holds.
    """
    if a.end < b.start:
        return TemporalRelation.BEFORE
    elif a.end == b.start:
        return TemporalRelation.MEETS
    elif a.start < b.start and a.end > b.start and a.end < b.end:
        return TemporalRelation.OVERLAPS
    elif a.start > b.start and a.end < b.end:
        return TemporalRelation.DURING
    elif a.start == b.start and a.end < b.end:
        return TemporalRelation.STARTS
    elif a.start > b.start and a.end == b.end:
        return TemporalRelation.FINISHES
    elif a.start == b.start and a.end == b.end:
        return TemporalRelation.EQUALS
    elif a.start > b.end:
        return TemporalRelation.AFTER
    elif a.start == b.end:
        return TemporalRelation.MET_BY
    elif a.start > b.start and a.start < b.end and a.end > b.end:
        return TemporalRelation.OVERLAPPED_BY
    elif a.start < b.start and a.end > b.end:
        return TemporalRelation.CONTAINS
    elif a.start == b.start and a.end > b.end:
        return TemporalRelation.STARTED_BY
    elif a.start < b.start and a.end == b.end:
        return TemporalRelation.FINISHED_BY
    else:
        raise ValueError(f"Cannot determine relation between {a} and {b}")


class TemporalConstraintNetwork:
    """A network of temporal constraints with path consistency (AC-3 variant).

    Maintains a constraint network where each pair of intervals (i, j) has
    an associated set of possible Allen relations.
    """

    def __init__(self):
        # constraints[(i, j)] = set of possible relations for interval i relative to j
        self._constraints: dict[tuple[str, str], set[TemporalRelation]] = {}
        self._nodes: set[str] = set()

    def add_node(self, node_id: str) -> None:
        """Add a node to the constraint network."""
        self._nodes.add(node_id)

    def add_constraint(self, i: str, j: str, relations: set[TemporalRelation]) -> None:
        """Add a constraint: interval i has one of the given relations to interval j."""
        self._nodes.add(i)
        self._nodes.add(j)
        existing = self._constraints.get((i, j), set(ALL_RELATIONS))
        self._constraints[(i, j)] = existing & relations
        # Also set inverse constraint
        inv_relations = {INVERSE[r] for r in relations}
        existing_inv = self._constraints.get((j, i), set(ALL_RELATIONS))
        self._constraints[(j, i)] = existing_inv & inv_relations

    def get_constraint(self, i: str, j: str) -> set[TemporalRelation]:
        """Get the current constraint between two intervals."""
        return self._constraints.get((i, j), set(ALL_RELATIONS))

    def propagate(self, max_iterations: int = 100) -> bool:
        """Run path consistency algorithm (AC-3 variant).

        Returns True if the network is consistent, False if a contradiction is found.
        """
        # Check for existing empty constraints (direct contradictions)
        for constraint_set in self._constraints.values():
            if not constraint_set:
                return False

        nodes = sorted(self._nodes)
        changed = True
        iteration = 0

        while changed and iteration < max_iterations:
            changed = False
            iteration += 1

            for k in nodes:
                for i in nodes:
                    if i == k:
                        continue
                    for j in nodes:
                        if j == k or j == i:
                            continue

                        # Get current constraints
                        c_ik = self._constraints.get((i, k), set(ALL_RELATIONS))
                        c_kj = self._constraints.get((k, j), set(ALL_RELATIONS))
                        c_ij = self._constraints.get((i, j), set(ALL_RELATIONS))

                        # Compose c_ik and c_kj
                        composed = set()
                        for r1 in c_ik:
                            for r2 in c_kj:
                                composed.update(COMPOSITION[r1][r2])

                        # Intersect with existing constraint
                        new_c_ij = c_ij & composed

                        if not new_c_ij:
                            # Contradiction: no possible relation
                            return False

                        if new_c_ij != c_ij:
                            self._constraints[(i, j)] = new_c_ij
                            # Update inverse
                            self._constraints[(j, i)] = {INVERSE[r] for r in new_c_ij}
                            changed = True

        return True

    def is_consistent(self) -> bool:
        """Check if the constraint network is consistent."""
        return self.propagate()

    def check_relation(self, i: str, j: str, expected: TemporalRelation) -> bool:
        """Check if a specific relation is possible between two intervals."""
        constraints = self.get_constraint(i, j)
        return expected in constraints
