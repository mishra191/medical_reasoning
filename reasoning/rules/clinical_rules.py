"""Clinical rules for sepsis, stroke, and diabetes pathways.

Contains 48 rules covering:
- SEP-1 bundle compliance (sepsis)
- Acute ischemic stroke protocol
- Type 2 diabetes management guidelines

Each rule is either an inference rule (deriving intermediate facts from raw
clinical events) or a deviation rule (flagging protocol violations).
"""

from __future__ import annotations

from reasoning.rules.rule_definitions import make_deviation_rule, make_inference_rule
from reasoning.rules.rule_engine import Rule


# ---------------------------------------------------------------------------
# Helper predicates used in condition patterns
# ---------------------------------------------------------------------------

_SEPSIS_SNOMED_CODES = {"A0001", "A0002", "76571007", "91302008", "428850001"}
_ANTIBIOTIC_MED_CODES = {
    "MC1001", "MC1002", "MC1003", "MC1004", "MC1005",
    "372687004", "372840006", "387170002", "373270004",
}
_BROAD_SPECTRUM_CODES = {"MC1001", "MC1002", "372687004", "372840006"}
_NARROW_SPECTRUM_CODES = {"MC1003", "MC1004", "MC1005"}
_STROKE_SNOMED_CODES = {"230690007", "422504002", "I63", "G46"}
_TPA_MED_CODES = {"MC2001", "387149008", "TPA001"}
_METFORMIN_CODES = {"MC3001", "MC3002", "372567009"}
_SGLT2I_CODES = {"MC3010", "MC3011", "MC3012"}
_GLYBURIDE_CODES = {"MC3020", "MC3021"}
_INSULIN_CODES = {"MC3030", "MC3031", "MC3032", "MC3033"}


def _is_sepsis_code(code: object) -> bool:
    return str(code) in _SEPSIS_SNOMED_CODES


def _is_antibiotic_code(code: object) -> bool:
    return str(code) in _ANTIBIOTIC_MED_CODES


def _is_broad_spectrum(code: object) -> bool:
    return str(code) in _BROAD_SPECTRUM_CODES


def _is_narrow_spectrum(code: object) -> bool:
    return str(code) in _NARROW_SPECTRUM_CODES


def _is_stroke_code(code: object) -> bool:
    return str(code) in _STROKE_SNOMED_CODES


def _is_tpa_code(code: object) -> bool:
    return str(code) in _TPA_MED_CODES


def _is_metformin_code(code: object) -> bool:
    return str(code) in _METFORMIN_CODES


def _is_sglt2i_code(code: object) -> bool:
    return str(code) in _SGLT2I_CODES


def _is_glyburide_code(code: object) -> bool:
    return str(code) in _GLYBURIDE_CODES


def _is_insulin_code(code: object) -> bool:
    return str(code) in _INSULIN_CODES


def _lactate_code(code: object) -> bool:
    return str(code) in {"502002", "301003"}


def _gte(threshold: float):  # noqa: ANN202
    """Return a predicate that checks value >= threshold."""
    def _check(val: object) -> bool:
        try:
            return float(val) >= threshold
        except (TypeError, ValueError):
            return False
    return _check


def _lt(threshold: float):  # noqa: ANN202
    """Return a predicate that checks value < threshold."""
    def _check(val: object) -> bool:
        try:
            return float(val) < threshold
        except (TypeError, ValueError):
            return False
    return _check


# ===================================================================
# SEPSIS RULES  (SEP-1 bundle)
# ===================================================================

def get_sepsis_rules() -> list[Rule]:
    """Return ~16 rules encoding the CMS SEP-1 early management bundle."""

    rules: list[Rule] = []

    # ---- Inference rules ----

    # 1. Recognise sepsis from screening / diagnosis events
    rules.append(make_inference_rule(
        name="sepsis_recognized",
        condition_patterns=[
            {"fact_type": "event_present", "snomed_code": _is_sepsis_code},
        ],
        produced_fact_type="sepsis_recognized",
        produced_attributes={"source": "screening_or_diagnosis"},
        priority=20,
        pathway="sepsis",
        description="Infer that sepsis has been recognised from a screening or diagnosis event.",
    ))

    # 2. Blood cultures collected
    rules.append(make_inference_rule(
        name="cultures_collected",
        condition_patterns=[
            {"fact_type": "event_present", "snomed_code": "301002"},
        ],
        produced_fact_type="cultures_collected",
        produced_attributes={"specimen": "blood_culture"},
        priority=20,
        pathway="sepsis",
        description="Infer that blood cultures have been collected.",
    ))

    # 3. Antibiotics administered
    rules.append(make_inference_rule(
        name="antibiotics_given",
        condition_patterns=[
            {"fact_type": "event_present", "event_type": "medication_administration",
             "med_code": _is_antibiotic_code},
        ],
        produced_fact_type="antibiotics_given",
        produced_attributes={"category": "antibiotic"},
        priority=20,
        pathway="sepsis",
        description="Infer that antibiotics have been administered.",
    ))

    # 4. Lactate measured
    rules.append(make_inference_rule(
        name="lactate_measured",
        condition_patterns=[
            {"fact_type": "event_present", "snomed_code": _lactate_code},
        ],
        produced_fact_type="lactate_measured",
        produced_attributes={"test": "serum_lactate"},
        priority=20,
        pathway="sepsis",
        description="Infer that a serum lactate level has been measured.",
    ))

    # 5. High lactate (>= 4.0 mmol/L) -- indicates severe sepsis / septic shock
    rules.append(make_inference_rule(
        name="high_lactate",
        condition_patterns=[
            {"fact_type": "lab_value", "test": "lactate", "value": _gte(4.0)},
        ],
        produced_fact_type="high_lactate",
        attribute_mapper=lambda facts: {"value": facts[0].get("value")},
        priority=18,
        pathway="sepsis",
        description="Infer critically elevated lactate (>= 4.0 mmol/L).",
    ))

    # 6. Elevated lactate (>= 2.0 mmol/L)
    rules.append(make_inference_rule(
        name="elevated_lactate",
        condition_patterns=[
            {"fact_type": "lab_value", "test": "lactate", "value": _gte(2.0)},
        ],
        produced_fact_type="elevated_lactate",
        attribute_mapper=lambda facts: {"value": facts[0].get("value")},
        priority=18,
        pathway="sepsis",
        description="Infer elevated lactate (>= 2.0 mmol/L).",
    ))

    # ---- Deviation rules ----

    # 7. Missing blood cultures
    rules.append(make_deviation_rule(
        name="sepsis_missing_cultures",
        condition_patterns=[
            {"fact_type": "sepsis_recognized"},
            {"fact_type": "cultures_missing"},
        ],
        deviation_type="missing_step",
        severity=0.9,
        explanation_template=(
            "Blood cultures were not collected after sepsis was recognised. "
            "The SEP-1 bundle requires blood cultures to be obtained to guide "
            "targeted antibiotic therapy."
        ),
        priority=5,
        pathway="sepsis",
        description="Blood cultures missing after sepsis recognition.",
    ))

    # 8. Antibiotics given before cultures
    rules.append(make_deviation_rule(
        name="sepsis_abx_before_cultures",
        condition_patterns=[
            {"fact_type": "event_order", "source": "antibiotics",
             "target": "cultures", "order": "wrong"},
        ],
        deviation_type="wrong_order",
        severity=0.8,
        explanation_template=(
            "Blood cultures were not collected before antibiotics were "
            "administered. SEP-1 requires cultures prior to antibiotic "
            "therapy to ensure accurate pathogen identification."
        ),
        priority=5,
        pathway="sepsis",
        description="Antibiotics administered before blood cultures obtained.",
    ))

    # 9. Delayed antibiotics (> 60 min)
    rules.append(make_deviation_rule(
        name="sepsis_delayed_abx",
        condition_patterns=[
            {"fact_type": "timing_violation", "constraint": "abx_within_60min"},
        ],
        deviation_type="delayed_step",
        severity=0.7,
        explanation_template=(
            "Broad-spectrum antibiotics were delayed beyond the 60-minute "
            "window from sepsis recognition. Each hour of delay is associated "
            "with increased mortality risk."
        ),
        priority=5,
        pathway="sepsis",
        description="Antibiotic administration delayed beyond 60 minutes.",
    ))

    # 10. Missing initial lactate
    rules.append(make_deviation_rule(
        name="sepsis_missing_lactate",
        condition_patterns=[
            {"fact_type": "sepsis_recognized"},
            {"fact_type": "lactate_missing"},
        ],
        deviation_type="missing_step",
        severity=0.8,
        explanation_template=(
            "An initial serum lactate was not measured after sepsis recognition. "
            "SEP-1 requires lactate measurement within 3 hours to assess "
            "perfusion status and guide resuscitation."
        ),
        priority=5,
        pathway="sepsis",
        description="Initial serum lactate not measured after sepsis recognition.",
    ))

    # 11. Delayed lactate (> 180 min)
    rules.append(make_deviation_rule(
        name="sepsis_delayed_lactate",
        condition_patterns=[
            {"fact_type": "timing_violation", "constraint": "lactate_within_180min"},
        ],
        deviation_type="delayed_step",
        severity=0.5,
        explanation_template=(
            "Serum lactate measurement was delayed beyond the 3-hour window. "
            "Timely lactate helps stratify severity and drives the need for "
            "aggressive fluid resuscitation."
        ),
        priority=4,
        pathway="sepsis",
        description="Lactate measurement delayed beyond 3 hours.",
    ))

    # 12. Missing fluid bolus when lactate >= 4.0
    rules.append(make_deviation_rule(
        name="sepsis_missing_fluid_bolus",
        condition_patterns=[
            {"fact_type": "high_lactate"},
            {"fact_type": "fluid_bolus_missing"},
        ],
        deviation_type="missing_step",
        severity=0.85,
        explanation_template=(
            "A 30 mL/kg crystalloid fluid bolus was not administered despite "
            "critically elevated lactate (>= 4.0 mmol/L). SEP-1 mandates "
            "aggressive fluid resuscitation for sepsis-induced hypoperfusion."
        ),
        priority=5,
        pathway="sepsis",
        description="Fluid bolus missing with critically elevated lactate.",
    ))

    # 13. Missing repeat lactate when initial >= 2.0
    rules.append(make_deviation_rule(
        name="sepsis_missing_repeat_lactate",
        condition_patterns=[
            {"fact_type": "elevated_lactate"},
            {"fact_type": "repeat_lactate_missing"},
        ],
        deviation_type="missing_step",
        severity=0.6,
        explanation_template=(
            "A repeat lactate was not obtained within 6 hours despite the "
            "initial lactate being >= 2.0 mmol/L. Repeat lactate is required "
            "by SEP-1 to monitor clearance and treatment response."
        ),
        priority=4,
        pathway="sepsis",
        description="Repeat lactate missing after initial elevation.",
    ))

    # 14. Narrow-spectrum antibiotics given for sepsis
    rules.append(make_deviation_rule(
        name="sepsis_narrow_spectrum_abx",
        condition_patterns=[
            {"fact_type": "sepsis_recognized"},
            {"fact_type": "narrow_spectrum_given"},
        ],
        deviation_type="wrong_medication",
        severity=0.7,
        explanation_template=(
            "Narrow-spectrum antibiotics were administered for suspected "
            "sepsis. Guidelines recommend empiric broad-spectrum coverage "
            "until culture results and sensitivities are available."
        ),
        priority=4,
        pathway="sepsis",
        description="Narrow-spectrum antibiotics given instead of broad-spectrum.",
    ))

    # 15. Missing vasopressor assessment after fluid bolus
    rules.append(make_deviation_rule(
        name="sepsis_no_vasopressor_assessment",
        condition_patterns=[
            {"fact_type": "fluid_bolus_given"},
            {"fact_type": "vasopressor_assessment_missing"},
        ],
        deviation_type="missing_step",
        severity=0.6,
        explanation_template=(
            "No vasopressor assessment was documented after the initial "
            "fluid bolus. Patients with persistent hypotension after fluid "
            "resuscitation require vasopressor evaluation per SEP-1."
        ),
        priority=3,
        pathway="sepsis",
        description="Vasopressor assessment missing after fluid resuscitation.",
    ))

    # 16. Missing reassessment documentation
    rules.append(make_deviation_rule(
        name="sepsis_missing_reassessment",
        condition_patterns=[
            {"fact_type": "sepsis_recognized"},
            {"fact_type": "reassessment_missing"},
        ],
        deviation_type="missing_step",
        severity=0.55,
        explanation_template=(
            "A focused clinical reassessment (volume status, tissue perfusion) "
            "was not documented within 6 hours of sepsis recognition as "
            "required by the SEP-1 measure."
        ),
        priority=3,
        pathway="sepsis",
        description="Focused reassessment not documented within 6 hours.",
    ))

    return rules


# ===================================================================
# STROKE RULES  (Acute Ischemic Stroke)
# ===================================================================

def get_stroke_rules() -> list[Rule]:
    """Return ~16 rules for the acute ischemic stroke pathway."""

    rules: list[Rule] = []

    # ---- Inference rules ----

    # 17. Stroke recognised
    rules.append(make_inference_rule(
        name="stroke_recognized",
        condition_patterns=[
            {"fact_type": "event_present", "snomed_code": _is_stroke_code},
        ],
        produced_fact_type="stroke_recognized",
        produced_attributes={"source": "clinical_assessment"},
        priority=20,
        pathway="stroke",
        description="Infer that an acute ischemic stroke has been recognised.",
    ))

    # 18. CT completed
    rules.append(make_inference_rule(
        name="ct_completed",
        condition_patterns=[
            {"fact_type": "event_present", "event_type": "imaging",
             "modality": "ct_head"},
        ],
        produced_fact_type="ct_completed",
        produced_attributes={"modality": "ct_head"},
        priority=20,
        pathway="stroke",
        description="Infer that a non-contrast head CT has been completed.",
    ))

    # 19. CT interpreted
    rules.append(make_inference_rule(
        name="ct_interpreted",
        condition_patterns=[
            {"fact_type": "event_present", "event_type": "radiology_read",
             "modality": "ct_head"},
        ],
        produced_fact_type="ct_interpreted",
        produced_attributes={"modality": "ct_head"},
        priority=18,
        pathway="stroke",
        description="Infer that the head CT has been formally interpreted.",
    ))

    # 20. tPA given
    rules.append(make_inference_rule(
        name="tpa_given",
        condition_patterns=[
            {"fact_type": "event_present", "event_type": "medication_administration",
             "med_code": _is_tpa_code},
        ],
        produced_fact_type="tpa_given",
        produced_attributes={"medication": "alteplase"},
        priority=18,
        pathway="stroke",
        description="Infer that tPA (alteplase) has been administered.",
    ))

    # 21. Hemorrhage detected on imaging
    rules.append(make_inference_rule(
        name="hemorrhage_detected",
        condition_patterns=[
            {"fact_type": "imaging_finding", "finding": "hemorrhage"},
        ],
        produced_fact_type="hemorrhage_detected",
        produced_attributes={"finding": "intracranial_hemorrhage"},
        priority=20,
        pathway="stroke",
        description="Infer that intracranial hemorrhage has been detected on imaging.",
    ))

    # ---- Deviation rules ----

    # 22. Delayed neurological assessment (> 10 min from arrival)
    rules.append(make_deviation_rule(
        name="stroke_delayed_neuro_assessment",
        condition_patterns=[
            {"fact_type": "timing_violation", "constraint": "neuro_assessment_within_10min"},
        ],
        deviation_type="delayed_step",
        severity=0.7,
        explanation_template=(
            "The initial neurological assessment (NIHSS) was delayed beyond "
            "10 minutes from patient arrival. Early assessment is critical "
            "for determining tPA eligibility and time-window calculations."
        ),
        priority=5,
        pathway="stroke",
        description="Neurological assessment delayed beyond 10 minutes.",
    ))

    # 23. Delayed CT scan (> 25 min from arrival)
    rules.append(make_deviation_rule(
        name="stroke_delayed_ct",
        condition_patterns=[
            {"fact_type": "timing_violation", "constraint": "ct_within_25min"},
        ],
        deviation_type="delayed_step",
        severity=0.8,
        explanation_template=(
            "The non-contrast head CT was delayed beyond 25 minutes from "
            "patient arrival. AHA/ASA guidelines recommend imaging within "
            "25 minutes to expedite treatment decisions."
        ),
        priority=5,
        pathway="stroke",
        description="Head CT delayed beyond 25 minutes from arrival.",
    ))

    # 24. Delayed CT interpretation (> 10 min after CT)
    rules.append(make_deviation_rule(
        name="stroke_delayed_ct_interpretation",
        condition_patterns=[
            {"fact_type": "timing_violation",
             "constraint": "ct_interpretation_within_10min"},
        ],
        deviation_type="delayed_step",
        severity=0.7,
        explanation_template=(
            "The head CT interpretation was delayed beyond 10 minutes after "
            "image acquisition. Rapid radiological read is essential to "
            "rule out hemorrhage before thrombolytic therapy."
        ),
        priority=5,
        pathway="stroke",
        description="CT interpretation delayed beyond 10 minutes after scan.",
    ))

    # 25. Missed tPA window (door-to-needle > 60 min)
    rules.append(make_deviation_rule(
        name="stroke_missed_tpa_window",
        condition_patterns=[
            {"fact_type": "timing_violation",
             "constraint": "door_to_needle_within_60min"},
        ],
        deviation_type="temporal_violation",
        severity=0.9,
        explanation_template=(
            "The door-to-needle time exceeded 60 minutes. AHA/ASA "
            "target is 60 minutes or less; every 15-minute reduction "
            "in onset-to-treatment is associated with improved outcomes."
        ),
        priority=6,
        pathway="stroke",
        description="Door-to-needle time exceeded 60 minutes.",
    ))

    # 26. tPA given despite hemorrhage -- contraindicated
    rules.append(make_deviation_rule(
        name="stroke_tpa_with_hemorrhage",
        condition_patterns=[
            {"fact_type": "tpa_given"},
            {"fact_type": "hemorrhage_detected"},
        ],
        deviation_type="contraindicated_action",
        severity=1.0,
        explanation_template=(
            "Thrombolytic therapy (tPA) was administered despite the presence "
            "of intracranial hemorrhage on imaging. Hemorrhage is an absolute "
            "contraindication to tPA and poses life-threatening risk."
        ),
        priority=10,
        pathway="stroke",
        description="tPA given with detected intracranial hemorrhage.",
    ))

    # 27. Missing CT after stroke recognition
    rules.append(make_deviation_rule(
        name="stroke_missing_ct",
        condition_patterns=[
            {"fact_type": "stroke_recognized"},
            {"fact_type": "ct_missing"},
        ],
        deviation_type="missing_step",
        severity=0.9,
        explanation_template=(
            "No head CT was performed after stroke recognition. A non-contrast "
            "CT is required to differentiate ischemic from hemorrhagic stroke "
            "and to determine thrombolytic eligibility."
        ),
        priority=6,
        pathway="stroke",
        description="Head CT not performed after stroke recognition.",
    ))

    # 28. Missing neurological assessment
    rules.append(make_deviation_rule(
        name="stroke_missing_neuro",
        condition_patterns=[
            {"fact_type": "stroke_recognized"},
            {"fact_type": "neuro_assessment_missing"},
        ],
        deviation_type="missing_step",
        severity=0.8,
        explanation_template=(
            "A formal neurological assessment (NIHSS score) was not performed "
            "after stroke recognition. The NIHSS score is essential for "
            "treatment decisions and prognostication."
        ),
        priority=5,
        pathway="stroke",
        description="NIHSS neurological assessment not performed.",
    ))

    # 29. Missing stroke lab panel (within 45 min)
    rules.append(make_deviation_rule(
        name="stroke_missing_lab_panel",
        condition_patterns=[
            {"fact_type": "stroke_recognized"},
            {"fact_type": "stroke_labs_missing"},
        ],
        deviation_type="missing_step",
        severity=0.6,
        explanation_template=(
            "The stroke laboratory panel (CBC, BMP, coagulation studies, "
            "troponin) was not completed within 45 minutes of arrival. "
            "These results are needed to evaluate contraindications to tPA."
        ),
        priority=4,
        pathway="stroke",
        description="Stroke laboratory panel not obtained within 45 minutes.",
    ))

    # 30. Delayed neurosurgery consult for hemorrhage (> 30 min)
    rules.append(make_deviation_rule(
        name="stroke_delayed_neurosurgery",
        condition_patterns=[
            {"fact_type": "hemorrhage_detected"},
            {"fact_type": "timing_violation",
             "constraint": "neurosurgery_consult_within_30min"},
        ],
        deviation_type="delayed_step",
        severity=0.85,
        explanation_template=(
            "Neurosurgery consultation was delayed beyond 30 minutes after "
            "intracranial hemorrhage was identified. Rapid neurosurgical "
            "evaluation is critical for potential surgical intervention."
        ),
        priority=6,
        pathway="stroke",
        description="Neurosurgery consult delayed after hemorrhage detection.",
    ))

    # 31. Missing post-tPA neurological check (within 15 min)
    rules.append(make_deviation_rule(
        name="stroke_missing_post_tpa_check",
        condition_patterns=[
            {"fact_type": "tpa_given"},
            {"fact_type": "post_tpa_neuro_check_missing"},
        ],
        deviation_type="missing_step",
        severity=0.7,
        explanation_template=(
            "A neurological reassessment was not performed within 15 minutes "
            "after tPA administration. Post-thrombolytic monitoring is required "
            "to detect early signs of hemorrhagic conversion or clinical change."
        ),
        priority=5,
        pathway="stroke",
        description="Post-tPA neurological reassessment not performed.",
    ))

    # 32. Missing dysphagia screening before oral intake
    rules.append(make_deviation_rule(
        name="stroke_missing_dysphagia_screen",
        condition_patterns=[
            {"fact_type": "stroke_recognized"},
            {"fact_type": "dysphagia_screen_missing"},
        ],
        deviation_type="missing_step",
        severity=0.55,
        explanation_template=(
            "A dysphagia screening was not performed before oral intake. "
            "Stroke patients are at high risk for aspiration; screening "
            "must precede any oral medications or food."
        ),
        priority=3,
        pathway="stroke",
        description="Dysphagia screening not performed before oral intake.",
    ))

    return rules


# ===================================================================
# DIABETES RULES  (Type 2 Diabetes Management)
# ===================================================================

def get_diabetes_rules() -> list[Rule]:
    """Return ~16 rules for type 2 diabetes management."""

    rules: list[Rule] = []

    # ---- Inference rules ----

    # 33. Diabetes diagnosed
    rules.append(make_inference_rule(
        name="diabetes_diagnosed",
        condition_patterns=[
            {"fact_type": "event_present", "event_type": "diagnosis",
             "condition": "type_2_diabetes"},
        ],
        produced_fact_type="diabetes_diagnosed",
        produced_attributes={"condition": "type_2_diabetes"},
        priority=20,
        pathway="diabetes",
        description="Infer that type 2 diabetes has been diagnosed.",
    ))

    # 34. HbA1c measured
    rules.append(make_inference_rule(
        name="hba1c_measured",
        condition_patterns=[
            {"fact_type": "lab_value", "test": "hba1c"},
        ],
        produced_fact_type="hba1c_measured",
        attribute_mapper=lambda facts: {"value": facts[0].get("value")},
        priority=18,
        pathway="diabetes",
        description="Infer that an HbA1c has been measured.",
    ))

    # 35. High HbA1c (>= 9.0%)
    rules.append(make_inference_rule(
        name="high_hba1c",
        condition_patterns=[
            {"fact_type": "lab_value", "test": "hba1c", "value": _gte(9.0)},
        ],
        produced_fact_type="high_hba1c",
        attribute_mapper=lambda facts: {"value": facts[0].get("value")},
        priority=18,
        pathway="diabetes",
        description="Infer critically elevated HbA1c (>= 9.0%).",
    ))

    # 36. Low eGFR (< 30 mL/min)
    rules.append(make_inference_rule(
        name="low_egfr",
        condition_patterns=[
            {"fact_type": "lab_value", "test": "egfr", "value": _lt(30)},
        ],
        produced_fact_type="low_egfr",
        attribute_mapper=lambda facts: {"value": facts[0].get("value")},
        priority=18,
        pathway="diabetes",
        description="Infer severely reduced eGFR (< 30 mL/min/1.73m2).",
    ))

    # 37. Metformin started
    rules.append(make_inference_rule(
        name="metformin_started",
        condition_patterns=[
            {"fact_type": "event_present", "event_type": "medication_administration",
             "med_code": _is_metformin_code},
        ],
        produced_fact_type="metformin_started",
        produced_attributes={"medication": "metformin"},
        priority=18,
        pathway="diabetes",
        description="Infer that metformin therapy has been initiated.",
    ))

    # ---- Deviation rules ----

    # 38. Missing HbA1c
    rules.append(make_deviation_rule(
        name="diabetes_missing_hba1c",
        condition_patterns=[
            {"fact_type": "diabetes_diagnosed"},
            {"fact_type": "hba1c_missing"},
        ],
        deviation_type="missing_step",
        severity=0.8,
        explanation_template=(
            "HbA1c was not measured after diabetes diagnosis. HbA1c is the "
            "primary metric for glycaemic control and must be obtained to "
            "guide treatment selection and intensity."
        ),
        priority=5,
        pathway="diabetes",
        description="HbA1c not measured after diabetes diagnosis.",
    ))

    # 39. Missing fasting glucose
    rules.append(make_deviation_rule(
        name="diabetes_missing_fasting_glucose",
        condition_patterns=[
            {"fact_type": "diabetes_diagnosed"},
            {"fact_type": "fasting_glucose_missing"},
        ],
        deviation_type="missing_step",
        severity=0.7,
        explanation_template=(
            "Fasting plasma glucose was not obtained. Fasting glucose "
            "complements HbA1c for initial assessment and monitoring "
            "of glycaemic status in newly diagnosed diabetes."
        ),
        priority=4,
        pathway="diabetes",
        description="Fasting plasma glucose not obtained.",
    ))

    # 40. Missing renal function assessment
    rules.append(make_deviation_rule(
        name="diabetes_missing_renal_function",
        condition_patterns=[
            {"fact_type": "diabetes_diagnosed"},
            {"fact_type": "renal_function_missing"},
        ],
        deviation_type="missing_step",
        severity=0.8,
        explanation_template=(
            "Renal function (eGFR, serum creatinine) was not assessed. "
            "Kidney function must be evaluated before initiating therapy "
            "as several oral agents are contraindicated in renal impairment."
        ),
        priority=5,
        pathway="diabetes",
        description="Renal function not assessed after diabetes diagnosis.",
    ))

    # 41. Delayed metformin initiation (> 5 days)
    rules.append(make_deviation_rule(
        name="diabetes_delayed_metformin",
        condition_patterns=[
            {"fact_type": "timing_violation",
             "constraint": "metformin_within_5days"},
        ],
        deviation_type="delayed_step",
        severity=0.6,
        explanation_template=(
            "Metformin initiation was delayed beyond 5 days from diabetes "
            "diagnosis. ADA guidelines recommend prompt pharmacotherapy "
            "alongside lifestyle modifications for most patients."
        ),
        priority=4,
        pathway="diabetes",
        description="Metformin initiation delayed beyond 5 days.",
    ))

    # 42. Missing lifestyle counselling
    rules.append(make_deviation_rule(
        name="diabetes_missing_lifestyle_counseling",
        condition_patterns=[
            {"fact_type": "diabetes_diagnosed"},
            {"fact_type": "lifestyle_counseling_missing"},
        ],
        deviation_type="missing_step",
        severity=0.5,
        explanation_template=(
            "Lifestyle counselling (diet, exercise, weight management) was "
            "not documented. ADA Standards of Care require structured "
            "lifestyle intervention as a cornerstone of diabetes management."
        ),
        priority=3,
        pathway="diabetes",
        description="Lifestyle counselling not documented.",
    ))

    # 43. Metformin with severely reduced eGFR -- contraindicated
    rules.append(make_deviation_rule(
        name="diabetes_metformin_with_low_egfr",
        condition_patterns=[
            {"fact_type": "metformin_started"},
            {"fact_type": "low_egfr"},
        ],
        deviation_type="contraindicated_action",
        severity=0.95,
        explanation_template=(
            "Metformin was initiated or continued despite eGFR < 30 "
            "mL/min/1.73m2. Metformin is contraindicated at this level "
            "of renal impairment due to the risk of lactic acidosis."
        ),
        priority=8,
        pathway="diabetes",
        description="Metformin use with eGFR < 30 (contraindicated).",
    ))

    # 44. Missing second agent with HbA1c >= 9.0%
    rules.append(make_deviation_rule(
        name="diabetes_missing_second_agent",
        condition_patterns=[
            {"fact_type": "high_hba1c"},
            {"fact_type": "second_agent_missing"},
        ],
        deviation_type="missing_step",
        severity=0.7,
        explanation_template=(
            "No second glucose-lowering agent was initiated despite HbA1c "
            ">= 9.0%. ADA guidelines recommend dual therapy (or insulin) "
            "when HbA1c is significantly above target at diagnosis."
        ),
        priority=5,
        pathway="diabetes",
        description="Second glucose-lowering agent not started with HbA1c >= 9%.",
    ))

    # 45. Missing foot examination
    rules.append(make_deviation_rule(
        name="diabetes_missing_foot_exam",
        condition_patterns=[
            {"fact_type": "diabetes_diagnosed"},
            {"fact_type": "foot_exam_missing"},
        ],
        deviation_type="missing_step",
        severity=0.6,
        explanation_template=(
            "A comprehensive foot examination was not performed. Diabetic "
            "patients require annual foot assessment including monofilament "
            "testing to detect peripheral neuropathy and prevent ulceration."
        ),
        priority=3,
        pathway="diabetes",
        description="Comprehensive foot examination not performed.",
    ))

    # 46. Missing ophthalmology referral
    rules.append(make_deviation_rule(
        name="diabetes_missing_ophthalmology",
        condition_patterns=[
            {"fact_type": "diabetes_diagnosed"},
            {"fact_type": "ophthalmology_referral_missing"},
        ],
        deviation_type="missing_step",
        severity=0.6,
        explanation_template=(
            "An ophthalmology referral for dilated eye examination was not "
            "made. Diabetic retinopathy screening is recommended at diagnosis "
            "and annually thereafter to prevent vision loss."
        ),
        priority=3,
        pathway="diabetes",
        description="Ophthalmology referral for retinopathy screening missing.",
    ))

    # 47. Missing follow-up HbA1c
    rules.append(make_deviation_rule(
        name="diabetes_missing_followup_hba1c",
        condition_patterns=[
            {"fact_type": "diabetes_diagnosed"},
            {"fact_type": "followup_hba1c_missing"},
        ],
        deviation_type="missing_step",
        severity=0.5,
        explanation_template=(
            "A follow-up HbA1c was not obtained within 3 months of therapy "
            "initiation. Repeat HbA1c is necessary to evaluate treatment "
            "response and adjust therapy accordingly."
        ),
        priority=3,
        pathway="diabetes",
        description="Follow-up HbA1c not obtained within 3 months.",
    ))

    # 48. Glyburide with CKD -- contraindicated
    rules.append(make_deviation_rule(
        name="diabetes_glyburide_with_ckd",
        condition_patterns=[
            {"fact_type": "event_present", "event_type": "medication_administration",
             "med_code": _is_glyburide_code},
            {"fact_type": "low_egfr"},
        ],
        deviation_type="contraindicated_action",
        severity=0.8,
        explanation_template=(
            "Glyburide was prescribed in a patient with CKD (eGFR < 30). "
            "Glyburide has active metabolites cleared by the kidney and "
            "poses significant hypoglycaemia risk in renal impairment."
        ),
        priority=8,
        pathway="diabetes",
        description="Glyburide use with severe CKD (contraindicated).",
    ))

    # 49. SGLT2 inhibitor with DKA history -- contraindicated
    rules.append(make_deviation_rule(
        name="diabetes_sglt2i_with_dka",
        condition_patterns=[
            {"fact_type": "event_present", "event_type": "medication_administration",
             "med_code": _is_sglt2i_code},
            {"fact_type": "event_present", "event_type": "diagnosis",
             "condition": "diabetic_ketoacidosis"},
        ],
        deviation_type="contraindicated_action",
        severity=0.9,
        explanation_template=(
            "An SGLT2 inhibitor was prescribed in a patient with a history "
            "of diabetic ketoacidosis. SGLT2 inhibitors increase the risk "
            "of euglycaemic DKA and are contraindicated in this setting."
        ),
        priority=8,
        pathway="diabetes",
        description="SGLT2 inhibitor use with DKA history (contraindicated).",
    ))

    # 50. No insulin switch when eGFR < 30 and still on metformin
    rules.append(make_deviation_rule(
        name="diabetes_no_insulin_switch_low_egfr",
        condition_patterns=[
            {"fact_type": "low_egfr"},
            {"fact_type": "metformin_started"},
            {"fact_type": "insulin_not_started"},
        ],
        deviation_type="missing_step",
        severity=0.85,
        explanation_template=(
            "Patient has eGFR < 30 and remains on metformin without insulin "
            "initiation. In advanced CKD, metformin should be discontinued "
            "and insulin-based therapy should be considered as the primary "
            "glucose-lowering strategy."
        ),
        priority=7,
        pathway="diabetes",
        description="Insulin not initiated despite advanced CKD with metformin use.",
    ))

    return rules


# ===================================================================
# AGGREGATE
# ===================================================================

def get_all_rules() -> list[Rule]:
    """Return all clinical rules across sepsis, stroke, and diabetes pathways."""
    return get_sepsis_rules() + get_stroke_rules() + get_diabetes_rules()
