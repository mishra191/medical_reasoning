"""Constants for MIMIC-IV ingestion: ICD codes, batch sizes, file names."""

# ICD-10 code prefixes for the three supported clinical pathways
SEPSIS_ICD10_PREFIXES = ("A41", "R652", "R6520", "R6521", "A40", "A39")
STROKE_ICD10_PREFIXES = ("I63", "I61", "I60", "G45")
DIABETES_ICD10_PREFIXES = ("E11", "E10", "E13")

# ICD-9 equivalents (MIMIC-IV has mixed versions)
SEPSIS_ICD9_PREFIXES = ("99591", "99592", "78552", "0389")
STROKE_ICD9_PREFIXES = ("434", "433", "436", "431", "430")
DIABETES_ICD9_PREFIXES = ("250",)

ICD10_PREFIX_TO_PATHWAY: dict[str, tuple[str, ...]] = {
    "sepsis": SEPSIS_ICD10_PREFIXES,
    "stroke": STROKE_ICD10_PREFIXES,
    "diabetes": DIABETES_ICD10_PREFIXES,
}

ICD9_PREFIX_TO_PATHWAY: dict[str, tuple[str, ...]] = {
    "sepsis": SEPSIS_ICD9_PREFIXES,
    "stroke": STROKE_ICD9_PREFIXES,
    "diabetes": DIABETES_ICD9_PREFIXES,
}

# Pathway priority for patients with multiple matching diagnoses
# (sepsis is most time-critical)
PATHWAY_PRIORITY = ["sepsis", "stroke", "diabetes"]

# Processing defaults
DEFAULT_BATCH_SIZE = 50
DEFAULT_CONCURRENCY = 3
DEFAULT_RATE_LIMIT_RPM = 30

# Expected MIMIC-IV file names
MIMIC_FILES = {
    "discharge": "discharge.csv",
    "radiology": "radiology.csv",
    "patients": "patients.csv",
    "admissions": "admissions.csv",
    "diagnoses_icd": "diagnoses_icd.csv",
}

# Also check for compressed versions
MIMIC_FILES_GZ = {k: v + ".gz" for k, v in MIMIC_FILES.items()}
