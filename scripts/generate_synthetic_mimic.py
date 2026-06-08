#!/usr/bin/env python3
"""Generate synthetic MIMIC-IV format CSV files for testing.

Creates realistic discharge summaries, patients, admissions, and diagnoses
in the same CSV format as real MIMIC-IV data.

Usage:
    python scripts/generate_synthetic_mimic.py
    python scripts/generate_synthetic_mimic.py --output-dir /custom/path
"""

import argparse
import csv
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

random.seed(42)

# --- Discharge note templates ---

SEPSIS_NOTES = [
    """History of Present Illness:
{age}-year-old {gender} presenting to the ED with fever, chills, and malaise for the past {duration} hours. Patient reports dysuria and flank pain. Past medical history significant for {pmh}.

Vital Signs:
BP {sbp}/{dbp}, HR {hr}, RR {rr}, Temp {temp}C, SpO2 {spo2}% on room air

Labs:
WBC {wbc}, Lactate {lactate} mmol/L, Creatinine {cr}, Blood cultures drawn x2, Procalcitonin {procal}. Urinalysis positive for leukocyte esterase and nitrites.

Medications:
{abx1} IV started at {abx_time1}
{abx2} IV started at {abx_time2}
Normal saline {fluid_vol} mL/kg IV bolus initiated at {fluid_time}

Assessment:
Sepsis secondary to urinary tract infection. {severity}. Meeting SEP-1 criteria.

Plan:
Continue broad-spectrum antibiotics. Repeat lactate in 6 hours. Monitor urine output hourly. {plan_extra}""",

    """History of Present Illness:
{age}-year-old {gender} transferred from nursing facility with altered mental status, productive cough, and fever x {duration} days. Known history of {pmh}.

Vital Signs:
BP {sbp}/{dbp}, HR {hr}, RR {rr}, Temp {temp}C, SpO2 {spo2}% on {o2_device}

Labs:
WBC {wbc}, Lactate {lactate} mmol/L, Blood cultures x2, Sputum culture sent. BMP: Cr {cr}, BUN 45. Chest X-ray shows right lower lobe infiltrate.

Medications:
{abx1} IV initiated at {abx_time1}
Azithromycin 500mg IV at {abx_time2}
Crystalloid resuscitation {fluid_vol} mL/kg at {fluid_time}

Assessment:
Sepsis secondary to community-acquired pneumonia. {severity}.

Plan:
Continue antibiotics per CAP guidelines. Repeat lactate at 6 hours. Blood cultures pending. {plan_extra}""",
]

STROKE_NOTES = [
    """History of Present Illness:
{age}-year-old {gender} brought by EMS with acute onset right-sided weakness and aphasia. Symptom onset at {onset_time}. Last known well at {lkw_time}. Past medical history: {pmh}.

Vital Signs:
BP {sbp}/{dbp}, HR {hr}, RR {rr}, Temp {temp}C, SpO2 {spo2}%

NIHSS Assessment:
Initial NIHSS score: {nihss}. Notable for right facial droop, right arm and leg weakness, aphasia.

Imaging:
CT Head without contrast at {ct_time}: No hemorrhage identified. {ct_findings}
CT Angiography at {cta_time}: {cta_findings}

Labs:
CBC, BMP, coagulation studies, glucose {glucose} mg/dL. INR {inr}.

Medications:
{tpa_status}

Assessment:
Acute ischemic stroke, {territory}. Door-to-CT time: {door_ct} minutes. {tpa_assessment}

Plan:
{plan}""",
]

DIABETES_NOTES = [
    """History of Present Illness:
{age}-year-old {gender} presenting for follow-up of Type 2 Diabetes Mellitus. Patient reports {symptoms}. Currently on {current_meds}. {compliance_note}. Past medical history includes {pmh}.

Vital Signs:
BP {sbp}/{dbp}, HR {hr}, Weight {weight} kg, BMI {bmi}

Labs:
HbA1c: {hba1c}%. Fasting glucose: {fgl} mg/dL. Creatinine: {cr}. eGFR: {egfr}. Lipid panel: Total cholesterol {tc}, LDL {ldl}, HDL {hdl}, Triglycerides {tg}.
Urine albumin-to-creatinine ratio: {uacr} mg/g.

Assessment:
Type 2 Diabetes Mellitus, {control}. {complications}

Physical Exam:
Diabetic foot exam: {foot_exam}. Monofilament testing: {monofilament}. Pedal pulses {pulses}.

Plan:
{plan}

Referrals:
{referrals}

Counseling:
Dietary counseling provided regarding carbohydrate counting and Mediterranean diet. Exercise prescription: {exercise}. Smoking cessation {smoking}.""",
]


def _rand_time(base: datetime, offset_hours: tuple) -> str:
    delta = timedelta(hours=random.uniform(*offset_hours))
    return (base + delta).strftime("%H:%M")


def generate_sepsis_note(subject_id: int, base_time: datetime) -> dict:
    template = random.choice(SEPSIS_NOTES)
    gender = random.choice(["male", "female"])
    age = random.randint(45, 85)
    lactate = round(random.uniform(2.0, 8.0), 1)
    severity = "Severe sepsis with organ dysfunction" if lactate > 4 else "Sepsis without organ dysfunction"

    text = template.format(
        age=age, gender=gender, duration=random.randint(6, 48),
        pmh=random.choice(["diabetes, hypertension", "COPD, CHF", "CKD stage 3, atrial fibrillation", "none significant"]),
        sbp=random.randint(70, 110), dbp=random.randint(35, 60),
        hr=random.randint(90, 130), rr=random.randint(18, 32),
        temp=round(random.uniform(38.5, 40.5), 1), spo2=random.randint(88, 97),
        wbc=round(random.uniform(12.0, 25.0), 1), lactate=lactate,
        cr=round(random.uniform(1.0, 3.5), 1), procal=round(random.uniform(2.0, 50.0), 1),
        abx1=random.choice(["Vancomycin 1g", "Vancomycin 1.5g"]),
        abx2=random.choice(["Piperacillin-tazobactam 4.5g", "Cefepime 2g", "Meropenem 1g"]),
        abx_time1=_rand_time(base_time, (0.3, 1.0)),
        abx_time2=_rand_time(base_time, (0.3, 1.2)),
        fluid_vol=30, fluid_time=_rand_time(base_time, (0.1, 0.5)),
        severity=severity,
        plan_extra=random.choice(["ICU admission for vasopressor support.", "Floor admission with close monitoring.", "Repeat imaging if clinical worsening."]),
        o2_device=random.choice(["room air", "2L nasal cannula", "4L nasal cannula"]),
    )
    return {"subject_id": subject_id, "gender": gender, "age": age, "text": text, "pathway": "sepsis"}


def generate_stroke_note(subject_id: int, base_time: datetime) -> dict:
    gender = random.choice(["male", "female"])
    age = random.randint(55, 90)
    nihss = random.randint(4, 22)
    tpa_eligible = nihss >= 4 and random.random() > 0.3
    onset = base_time - timedelta(hours=random.uniform(0.5, 3.0))

    text = random.choice(STROKE_NOTES).format(
        age=age, gender=gender,
        pmh=random.choice(["hypertension, atrial fibrillation", "diabetes, hyperlipidemia", "prior stroke, hypertension"]),
        onset_time=onset.strftime("%H:%M"), lkw_time=(onset - timedelta(minutes=random.randint(10, 60))).strftime("%H:%M"),
        sbp=random.randint(140, 200), dbp=random.randint(80, 110),
        hr=random.randint(60, 100), rr=random.randint(14, 22),
        temp=round(random.uniform(36.5, 37.8), 1), spo2=random.randint(94, 99),
        nihss=nihss, glucose=random.randint(90, 250), inr=round(random.uniform(0.9, 1.3), 1),
        ct_time=_rand_time(base_time, (0.1, 0.3)),
        ct_findings=random.choice(["Early ischemic changes in left MCA territory.", "No acute findings.", "Hyperdense left MCA sign."]),
        cta_time=_rand_time(base_time, (0.2, 0.5)),
        cta_findings=random.choice(["Left M1 occlusion.", "Right M2 occlusion.", "No large vessel occlusion."]),
        tpa_status=f"Alteplase (tPA) 0.9 mg/kg IV bolus + infusion started at {_rand_time(base_time, (0.4, 0.8))}" if tpa_eligible else "tPA not administered — outside window / contraindicated",
        territory=random.choice(["left MCA territory", "right MCA territory", "posterior circulation"]),
        door_ct=random.randint(10, 35),
        tpa_assessment=f"Door-to-needle time: {random.randint(25, 55)} minutes." if tpa_eligible else "tPA contraindicated.",
        plan=random.choice([
            "Admit to neuro ICU. Permissive hypertension. Repeat NIHSS q4h. Neurology following.",
            "Admit to stroke unit. Start aspirin 325mg. Statin. Swallow evaluation.",
        ]),
    )
    return {"subject_id": subject_id, "gender": gender, "age": age, "text": text, "pathway": "stroke"}


def generate_diabetes_note(subject_id: int, base_time: datetime) -> dict:
    gender = random.choice(["male", "female"])
    age = random.randint(35, 75)
    hba1c = round(random.uniform(6.5, 12.0), 1)
    control = "poorly controlled" if hba1c > 9 else "suboptimally controlled" if hba1c > 7.5 else "adequately controlled"

    text = random.choice(DIABETES_NOTES).format(
        age=age, gender=gender,
        symptoms=random.choice(["polyuria and polydipsia", "fatigue and blurred vision", "numbness in feet", "no new complaints"]),
        current_meds=random.choice(["metformin 1000mg BID", "metformin 500mg BID and glipizide 5mg daily", "insulin glargine 20 units nightly"]),
        compliance_note=random.choice(["Reports good medication compliance", "Admits to missing doses frequently", "Reports difficulty affording medications"]),
        pmh=random.choice(["hypertension, obesity", "CKD stage 2, hyperlipidemia", "peripheral neuropathy, retinopathy"]),
        sbp=random.randint(120, 160), dbp=random.randint(70, 95),
        hr=random.randint(65, 90), weight=random.randint(70, 130), bmi=round(random.uniform(25, 42), 1),
        hba1c=hba1c, fgl=random.randint(100, 300),
        cr=round(random.uniform(0.8, 2.0), 1), egfr=random.randint(30, 90),
        tc=random.randint(160, 260), ldl=random.randint(80, 180), hdl=random.randint(30, 60), tg=random.randint(100, 400),
        uacr=random.randint(10, 300),
        control=control,
        complications=random.choice(["No evidence of retinopathy or nephropathy.", "Mild nonproliferative diabetic retinopathy.", "Microalbuminuria present."]),
        foot_exam=random.choice(["intact sensation bilaterally", "decreased sensation in toes bilaterally", "callus formation on right great toe"]),
        monofilament=random.choice(["normal", "decreased at 3 sites", "absent at metatarsal heads"]),
        pulses=random.choice(["2+ bilaterally", "1+ bilaterally", "diminished on right"]),
        plan=random.choice([
            f"Increase metformin to 1000mg BID. Add SGLT2 inhibitor. Recheck HbA1c in 3 months.",
            f"Start insulin glargine 10 units nightly. Continue metformin. Diabetes education referral.",
            f"Continue current regimen. HbA1c at goal. Annual labs and eye exam.",
        ]),
        referrals=random.choice(["Ophthalmology for dilated eye exam", "Podiatry referral", "Endocrinology consult for insulin management"]),
        exercise="150 minutes moderate aerobic activity per week",
        smoking=random.choice(["counseling provided", "not applicable — non-smoker", "discussed — patient not ready to quit"]),
    )
    return {"subject_id": subject_id, "gender": gender, "age": age, "text": text, "pathway": "diabetes"}


ICD_CODES = {
    "sepsis": [("A4101", 10), ("R6521", 10)],
    "stroke": [("I639", 10), ("I6350", 10)],
    "diabetes": [("E1165", 10), ("E1122", 10)],
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", default="tests/data/mimic_synthetic")
    parser.add_argument("--count", type=int, default=20, help="Notes per pathway")
    args = parser.parse_args()

    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)

    patients_rows = []
    admissions_rows = []
    diagnoses_rows = []
    discharge_rows = []

    note_id = 1
    subject_id = 50001
    hadm_id = 60001

    generators = {
        "sepsis": generate_sepsis_note,
        "stroke": generate_stroke_note,
        "diabetes": generate_diabetes_note,
    }

    for pathway, gen in generators.items():
        for i in range(args.count):
            base_time = datetime(2025, 1, 15, 8, 0) + timedelta(days=i)
            note = gen(subject_id, base_time)

            patients_rows.append({
                "subject_id": subject_id,
                "gender": "M" if note["gender"] == "male" else "F",
                "anchor_age": note["age"],
                "anchor_year": 2020,
                "anchor_year_group": "2017 - 2019",
                "dod": "",
            })

            admit_time = base_time - timedelta(hours=random.uniform(0.5, 2.0))
            disch_time = base_time + timedelta(days=random.randint(2, 14))
            admissions_rows.append({
                "subject_id": subject_id,
                "hadm_id": hadm_id,
                "admittime": admit_time.strftime("%Y-%m-%d %H:%M:%S"),
                "dischtime": disch_time.strftime("%Y-%m-%d %H:%M:%S"),
                "deathtime": "",
                "admission_type": random.choice(["EMERGENCY", "URGENT", "ELECTIVE"]),
                "admit_provider_id": "",
                "admission_location": "EMERGENCY ROOM",
                "discharge_location": random.choice(["HOME", "REHAB", "SNF"]),
                "insurance": random.choice(["Medicare", "Medicaid", "Other"]),
                "language": "ENGLISH",
                "marital_status": random.choice(["MARRIED", "SINGLE", "WIDOWED"]),
                "race": random.choice(["WHITE", "BLACK", "ASIAN", "HISPANIC"]),
                "edregtime": admit_time.strftime("%Y-%m-%d %H:%M:%S"),
                "edouttime": (admit_time + timedelta(hours=4)).strftime("%Y-%m-%d %H:%M:%S"),
                "hospital_expire_flag": 0,
            })

            for icd_code, icd_version in ICD_CODES[pathway]:
                diagnoses_rows.append({
                    "subject_id": subject_id,
                    "hadm_id": hadm_id,
                    "seq_num": 1,
                    "icd_code": icd_code,
                    "icd_version": icd_version,
                })

            discharge_rows.append({
                "note_id": note_id,
                "subject_id": subject_id,
                "hadm_id": hadm_id,
                "note_type": "DS",
                "note_seq": 0,
                "charttime": base_time.strftime("%Y-%m-%d %H:%M:%S"),
                "storetime": base_time.strftime("%Y-%m-%d %H:%M:%S"),
                "text": note["text"],
            })

            note_id += 1
            subject_id += 1
            hadm_id += 1

    # Write CSVs
    def write_csv(filename, rows, fieldnames):
        with open(output / filename, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)

    write_csv("patients.csv", patients_rows,
              ["subject_id", "gender", "anchor_age", "anchor_year", "anchor_year_group", "dod"])
    write_csv("admissions.csv", admissions_rows,
              ["subject_id", "hadm_id", "admittime", "dischtime", "deathtime", "admission_type",
               "admit_provider_id", "admission_location", "discharge_location", "insurance",
               "language", "marital_status", "race", "edregtime", "edouttime", "hospital_expire_flag"])
    write_csv("diagnoses_icd.csv", diagnoses_rows,
              ["subject_id", "hadm_id", "seq_num", "icd_code", "icd_version"])
    write_csv("discharge.csv", discharge_rows,
              ["note_id", "subject_id", "hadm_id", "note_type", "note_seq", "charttime", "storetime", "text"])

    print(f"Generated synthetic MIMIC data in {output}/")
    print(f"  patients.csv: {len(patients_rows)} patients")
    print(f"  admissions.csv: {len(admissions_rows)} admissions")
    print(f"  diagnoses_icd.csv: {len(diagnoses_rows)} diagnosis codes")
    print(f"  discharge.csv: {len(discharge_rows)} discharge notes")


if __name__ == "__main__":
    main()
