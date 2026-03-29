# Temporal Reasoning

## Allen's Interval Algebra

The system uses Allen's Interval Algebra (Allen 1983) for temporal reasoning about clinical events.

### 13 Relations

Given two intervals A and B:

| Relation | Notation | Meaning |
|---|---|---|
| BEFORE | A < B | A ends before B starts |
| MEETS | A m B | A ends exactly when B starts |
| OVERLAPS | A o B | A starts before B, overlaps |
| DURING | A d B | A is entirely within B |
| STARTS | A s B | A starts with B, ends earlier |
| FINISHES | A f B | A starts later, ends with B |
| EQUALS | A = B | A and B are identical |
| AFTER | A > B | A starts after B ends |
| MET_BY | A mi B | A starts exactly when B ends |
| OVERLAPPED_BY | A oi B | B starts before A, overlaps |
| CONTAINS | A di B | B is entirely within A |
| STARTED_BY | A si B | B starts with A, ends earlier |
| FINISHED_BY | A fi B | B starts later, ends with A |

### Composition Table

The 13×13 composition table defines: if R1(A,B) and R2(B,C), what are the possible relations between A and C?

Example: `BEFORE ∘ BEFORE = {BEFORE}` — if A is before B and B is before C, then A is before C.

### Constraint Propagation

The system uses path consistency (AC-3 variant) to propagate temporal constraints through a network. This detects inconsistencies (e.g., A before B and B before A) and infers implicit constraints.

### Clinical Application

- **Sepsis**: Antibiotics must be given BEFORE 60 minutes after recognition
- **Stroke**: Door-to-needle time must be BEFORE 60 minutes
- **Diabetes**: HbA1c follow-up must be BEFORE 3 months after diagnosis

## Temporal Constraint Checker

The `TemporalConstraintChecker` converts actual event timestamps to intervals, computes Allen relations, and validates against pathway constraints. It supports:

- **Tolerance**: Configurable tolerance in minutes for borderline cases
- **Missing timestamps**: Gracefully handles events without timestamps
- **Ordering violations**: Detects when events happen in wrong temporal order
- **Duration violations**: Detects when time between events exceeds allowed maximum
