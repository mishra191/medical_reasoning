# Ontology Design

## Overview

The clinical ontology is built programmatically using owlready2 (OWL 2 DL). It encodes clinical knowledge that supports formal reasoning about care pathways.

## Class Hierarchy

```
ClinicalConcept
├── Condition
│   ├── Sepsis → SevereSepsis → SepticShock
│   ├── Stroke → IschemicStroke, HemorrhagicStroke
│   ├── Diabetes → Type1Diabetes, Type2Diabetes
│   └── Comorbidity → CKD, AcuteKidneyFailure, ...
├── Procedure
│   ├── LabProcedure → BloodCultureCollection, SerumLactateMeasurement, ...
│   ├── ImagingProcedure → CTHead, CTAngiography, ...
│   ├── TherapeuticProcedure → IVFluidBolus, Intubation, ...
│   ├── AssessmentProcedure → SepsisScreening, NIHSSAssessment, ...
│   └── ConsultProcedure → NeurosurgeryConsult, EndocrinologyConsult, ...
├── Medication
│   ├── Antibiotic → BroadSpectrum (Ceftriaxone, PipTazo) / NarrowSpectrum
│   ├── Vasopressor → Norepinephrine, Vasopressin
│   ├── Thrombolytic → Alteplase
│   └── Antidiabetic → Metformin, Insulin, SGLT2Inhibitor, GLP1ReceptorAgonist
├── LabTest → SerumLactate, BloodCulture, HbA1c, ...
└── CarePathway → SepsisPathway, StrokePathway, DiabetesPathway
```

## Object Properties

| Property | Domain | Range | Description |
|---|---|---|---|
| has_mandatory_step | CarePathway | Procedure | Required step |
| treats | Medication | Condition | Treatment relation |
| contraindicates | Condition | Medication | Contraindication |
| contraindicated_in | Medication | Condition | Inverse of contraindicates |
| covers_spectrum | Antibiotic | Organism | Spectrum coverage |
| requires_lab | Medication | LabTest | Required monitoring |

## Contraindication Rules (OWL)

- Metformin `contraindicated_in` CKD (eGFR < 30)
- Metformin `contraindicated_in` AcuteKidneyFailure
- Alteplase `contraindicated_in` HemorrhagicStroke
- Glyburide `contraindicated_in` CKD

## Synthetic SNOMED CT Subset

~150 synthetic concepts with IS-A hierarchy, avoiding licensing issues with real SNOMED CT. Code ranges:
- 100xxx: Root concepts
- 201xxx-204xxx: Conditions (sepsis, stroke, diabetes, comorbidities)
- 301xxx-305xxx: Procedures (lab, imaging, therapeutic, assessment, consult)
- 401xxx-405xxx: Medications (antibiotics, vasopressors, stroke meds, diabetes meds)
- 501xxx-503xxx: Observations (vital signs, lab values, findings)
