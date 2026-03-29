"""OWL 2 ontology builder for clinical pathway concepts using owlready2."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import owlready2

from config import get_project_root


class ClinicalOntologyBuilder:
    """Builds and manages the clinical pathway OWL ontology."""

    BASE_IRI = "http://clinical-pathways.org/ontology#"

    def __init__(self, owl_path: Optional[str] = None):
        self.owl_path = owl_path or str(get_project_root() / "ontology" / "data" / "clinical_pathway.owl")
        self.onto = owlready2.get_ontology(self.BASE_IRI)
        self._classes = {}
        self._properties = {}

    def build(self) -> owlready2.Ontology:
        """Build the complete clinical ontology."""
        with self.onto:
            self._create_top_level_classes()
            self._create_condition_hierarchy()
            self._create_procedure_hierarchy()
            self._create_medication_hierarchy()
            self._create_lab_test_hierarchy()
            self._create_care_pathway_classes()
            self._create_object_properties()
            self._create_contraindication_rules()
            self._load_snomed_concepts()
        return self.onto

    def save(self, path: Optional[str] = None):
        """Save ontology to OWL file."""
        save_path = path or self.owl_path
        Path(save_path).parent.mkdir(parents=True, exist_ok=True)
        self.onto.save(file=save_path, format="rdfxml")

    def run_reasoner(self):
        """Run HermiT reasoner for classification and consistency checking."""
        with self.onto:
            owlready2.sync_reasoner_hermit(infer_property_values=True)

    def get_class(self, name: str):
        """Get an ontology class by name."""
        return self._classes.get(name) or self.onto[name]

    def is_subclass_of(self, child_name: str, parent_name: str) -> bool:
        """Check if child_name IS-A parent_name using ontological subsumption."""
        child = self.get_class(child_name)
        parent = self.get_class(parent_name)
        if child is None or parent is None:
            return False
        return parent in child.ancestors()

    def get_contraindications(self, medication_name: str) -> list[str]:
        """Get conditions that contraindicate a given medication."""
        med_class = self.get_class(medication_name)
        if med_class is None:
            return []
        results = []
        for prop in med_class.get_class_properties():
            if hasattr(prop, 'python_name') and prop.python_name == 'contraindicated_in':
                for restriction in med_class.is_a:
                    if hasattr(restriction, 'value'):
                        results.append(restriction.value.name)
        # Also check instances
        contraindicated_in = self._properties.get('contraindicated_in')
        if contraindicated_in and hasattr(med_class, 'contraindicated_in'):
            results.extend([c.name for c in med_class.contraindicated_in if hasattr(c, 'name')])
        return results

    def _create_top_level_classes(self):
        """Create top-level ontology classes."""
        with self.onto:
            class ClinicalConcept(owlready2.Thing): pass
            class Condition(ClinicalConcept): pass
            class Procedure(ClinicalConcept): pass
            class Medication(ClinicalConcept): pass
            class LabTest(ClinicalConcept): pass
            class CarePathway(ClinicalConcept): pass
            class ClinicalFinding(ClinicalConcept): pass
            class BodyStructure(ClinicalConcept): pass

            self._classes.update({
                'ClinicalConcept': ClinicalConcept,
                'Condition': Condition,
                'Procedure': Procedure,
                'Medication': Medication,
                'LabTest': LabTest,
                'CarePathway': CarePathway,
                'ClinicalFinding': ClinicalFinding,
                'BodyStructure': BodyStructure,
            })

    def _create_condition_hierarchy(self):
        """Create condition/disorder class hierarchy."""
        Condition = self._classes['Condition']
        with self.onto:
            # Sepsis hierarchy
            class InfectiousCondition(Condition): pass
            class Sepsis(InfectiousCondition): pass
            class SevereSepsis(Sepsis): pass
            class SepticShock(SevereSepsis): pass
            class SIRS(InfectiousCondition): pass
            class Bacteremia(InfectiousCondition): pass

            # Stroke hierarchy
            class NeurologicalCondition(Condition): pass
            class Stroke(NeurologicalCondition): pass
            class IschemicStroke(Stroke): pass
            class HemorrhagicStroke(Stroke): pass
            class TransientIschemicAttack(NeurologicalCondition): pass
            class SubarachnoidHemorrhage(HemorrhagicStroke): pass

            # Diabetes hierarchy
            class MetabolicCondition(Condition): pass
            class Diabetes(MetabolicCondition): pass
            class Type1Diabetes(Diabetes): pass
            class Type2Diabetes(Diabetes): pass
            class DiabeticKetoacidosis(MetabolicCondition): pass
            class Hyperglycemia(MetabolicCondition): pass
            class Hypoglycemia(MetabolicCondition): pass

            # Comorbidities
            class CardiovascularCondition(Condition): pass
            class Hypertension(CardiovascularCondition): pass
            class AtrialFibrillation(CardiovascularCondition): pass
            class HeartFailure(CardiovascularCondition): pass

            class RenalCondition(Condition): pass
            class ChronicKidneyDisease(RenalCondition): pass
            class AcuteKidneyFailure(RenalCondition): pass

            class RespiratoryCondition(Condition): pass
            class Pneumonia(RespiratoryCondition): pass
            class COPD(RespiratoryCondition): pass

            class UrinaryTractInfection(InfectiousCondition): pass

            for cls_name, cls in locals().items():
                if isinstance(cls, type) and issubclass(cls, Condition) and cls is not Condition:
                    self._classes[cls_name] = cls

    def _create_procedure_hierarchy(self):
        """Create procedure class hierarchy."""
        Procedure = self._classes['Procedure']
        with self.onto:
            # Lab collection procedures
            class LabCollection(Procedure): pass
            class BloodCultureCollection(LabCollection): pass
            class BloodDraw(LabCollection): pass

            # Imaging
            class ImagingProcedure(Procedure): pass
            class CTHead(ImagingProcedure): pass
            class CTAngiography(ImagingProcedure): pass
            class ChestXRay(ImagingProcedure): pass
            class MRIBrain(ImagingProcedure): pass

            # Therapeutic
            class TherapeuticProcedure(Procedure): pass
            class IVFluidAdministration(TherapeuticProcedure): pass
            class IVFluidBolus(IVFluidAdministration): pass
            class Intubation(TherapeuticProcedure): pass
            class MechanicalVentilation(TherapeuticProcedure): pass
            class CentralLinePlacement(TherapeuticProcedure): pass
            class ArterialLinePlacement(TherapeuticProcedure): pass

            # Assessment
            class Assessment(Procedure): pass
            class Triage(Assessment): pass
            class NeurologicalAssessment(Assessment): pass
            class NIHSSAssessment(NeurologicalAssessment): pass
            class GlasgowComaScale(NeurologicalAssessment): pass
            class SepsisScreening(Assessment): pass
            class DiabeticFootExam(Assessment): pass
            class BPMonitoring(Assessment): pass
            class VasopressorAssessment(Assessment): pass

            # Consult/Referral
            class Consult(Procedure): pass
            class NeurosurgeryConsult(Consult): pass
            class OphthalmologyReferral(Consult): pass
            class EndocrinologyReferral(Consult): pass
            class ICUAdmission(Procedure): pass

            # Lifestyle
            class LifestyleCounseling(Procedure): pass

            for cls_name, cls in locals().items():
                if isinstance(cls, type) and issubclass(cls, Procedure) and cls is not Procedure:
                    self._classes[cls_name] = cls

    def _create_medication_hierarchy(self):
        """Create medication class hierarchy."""
        Medication = self._classes['Medication']
        with self.onto:
            # Antibiotics
            class Antibiotic(Medication): pass
            class BroadSpectrumAntibiotic(Antibiotic): pass
            class NarrowSpectrumAntibiotic(Antibiotic): pass
            class Ceftriaxone(BroadSpectrumAntibiotic): pass
            class PiperacillinTazobactam(BroadSpectrumAntibiotic): pass
            class Meropenem(BroadSpectrumAntibiotic): pass
            class Vancomycin(BroadSpectrumAntibiotic): pass
            class Amoxicillin(NarrowSpectrumAntibiotic): pass
            class Azithromycin(NarrowSpectrumAntibiotic): pass

            # Vasopressors
            class Vasopressor(Medication): pass
            class Norepinephrine(Vasopressor): pass
            class VasopressinMed(Vasopressor): pass
            class Dopamine(Vasopressor): pass
            class Epinephrine(Vasopressor): pass
            class Phenylephrine(Vasopressor): pass

            # Stroke medications
            class Thrombolytic(Medication): pass
            class Alteplase(Thrombolytic): pass
            class Antiplatelet(Medication): pass
            class Aspirin(Antiplatelet): pass
            class Clopidogrel(Antiplatelet): pass
            class Anticoagulant(Medication): pass
            class Heparin(Anticoagulant): pass
            class Warfarin(Anticoagulant): pass
            class Apixaban(Anticoagulant): pass

            # Diabetes medications
            class AntidiabeticAgent(Medication): pass
            class Metformin(AntidiabeticAgent): pass
            class Insulin(AntidiabeticAgent): pass
            class InsulinGlargine(Insulin): pass
            class InsulinLispro(Insulin): pass
            class InsulinAspart(Insulin): pass
            class SGLT2Inhibitor(AntidiabeticAgent): pass
            class Empagliflozin(SGLT2Inhibitor): pass
            class Dapagliflozin(SGLT2Inhibitor): pass
            class GLP1ReceptorAgonist(AntidiabeticAgent): pass
            class Semaglutide(GLP1ReceptorAgonist): pass
            class Liraglutide(GLP1ReceptorAgonist): pass
            class Sulfonylurea(AntidiabeticAgent): pass
            class Glipizide(Sulfonylurea): pass
            class Glyburide(Sulfonylurea): pass
            class DPP4Inhibitor(AntidiabeticAgent): pass
            class Sitagliptin(DPP4Inhibitor): pass

            # Supportive
            class SupportiveMedication(Medication): pass
            class Acetaminophen(SupportiveMedication): pass
            class NormalSaline(SupportiveMedication): pass
            class LactatedRingers(SupportiveMedication): pass
            class PotassiumChloride(SupportiveMedication): pass
            class Dextrose(SupportiveMedication): pass

            for cls_name, cls in locals().items():
                if isinstance(cls, type) and issubclass(cls, Medication) and cls is not Medication:
                    self._classes[cls_name] = cls

    def _create_lab_test_hierarchy(self):
        """Create lab test class hierarchy."""
        LabTest = self._classes['LabTest']
        with self.onto:
            class BloodTest(LabTest): pass
            class SerumLactate(BloodTest): pass
            class BloodCulture(BloodTest): pass
            class CBC(BloodTest): pass
            class BMP(BloodTest): pass
            class CoagulationPanel(BloodTest): pass
            class HbA1c(BloodTest): pass
            class FastingGlucose(BloodTest): pass
            class RenalFunctionPanel(BloodTest): pass
            class BloodGasAnalysis(BloodTest): pass
            class Urinalysis(LabTest): pass
            class BloodGlucose(BloodTest): pass
            class Creatinine(BloodTest): pass
            class eGFR(BloodTest): pass
            class INR(BloodTest): pass
            class PlateletCount(BloodTest): pass
            class WBCCount(BloodTest): pass
            class PotassiumLevel(BloodTest): pass

            for cls_name, cls in locals().items():
                if isinstance(cls, type) and issubclass(cls, LabTest) and cls is not LabTest:
                    self._classes[cls_name] = cls

    def _create_care_pathway_classes(self):
        """Create care pathway classes."""
        CarePathway = self._classes['CarePathway']
        with self.onto:
            class SepsisPathway(CarePathway): pass
            class StrokePathway(CarePathway): pass
            class DiabetesPathway(CarePathway): pass

            self._classes['SepsisPathway'] = SepsisPathway
            self._classes['StrokePathway'] = StrokePathway
            self._classes['DiabetesPathway'] = DiabetesPathway

    def _create_object_properties(self):
        """Create OWL object properties."""
        with self.onto:
            class has_mandatory_step(owlready2.ObjectProperty):
                domain = [self._classes['CarePathway']]
                range = [self._classes['Procedure']]

            class treats(owlready2.ObjectProperty):
                domain = [self._classes['Medication']]
                range = [self._classes['Condition']]

            class contraindicates(owlready2.ObjectProperty):
                domain = [self._classes['Condition']]
                range = [self._classes['Medication']]

            class contraindicated_in(owlready2.ObjectProperty):
                domain = [self._classes['Medication']]
                range = [self._classes['Condition']]
                inverse_property = contraindicates

            class has_finding(owlready2.ObjectProperty):
                domain = [self._classes['Condition']]
                range = [self._classes['ClinicalFinding']]

            class indicated_for(owlready2.ObjectProperty):
                domain = [self._classes['Medication']]
                range = [self._classes['Condition']]

            class covers_spectrum(owlready2.ObjectProperty):
                domain = [self._classes['Medication']]
                range = [self._classes['ClinicalConcept']]

            class requires_lab(owlready2.ObjectProperty):
                domain = [self._classes['CarePathway']]
                range = [self._classes['LabTest']]

            self._properties.update({
                'has_mandatory_step': has_mandatory_step,
                'treats': treats,
                'contraindicates': contraindicates,
                'contraindicated_in': contraindicated_in,
                'has_finding': has_finding,
                'indicated_for': indicated_for,
                'covers_spectrum': covers_spectrum,
                'requires_lab': requires_lab,
            })

    def _create_contraindication_rules(self):
        """Create OWL restrictions for contraindication rules."""
        with self.onto:
            contraindicated_in = self._properties['contraindicated_in']

            # Metformin contraindicated in severe renal disease (eGFR < 30)
            Metformin = self._classes['Metformin']
            CKD = self._classes['ChronicKidneyDisease']
            AKF = self._classes['AcuteKidneyFailure']
            Metformin.is_a.append(contraindicated_in.some(CKD))
            Metformin.is_a.append(contraindicated_in.some(AKF))

            # tPA contraindicated in hemorrhagic stroke
            Alteplase = self._classes['Alteplase']
            HemStroke = self._classes['HemorrhagicStroke']
            Alteplase.is_a.append(contraindicated_in.some(HemStroke))

            # Glyburide contraindicated in renal disease
            Glyburide = self._classes['Glyburide']
            Glyburide.is_a.append(contraindicated_in.some(CKD))

    def _load_snomed_concepts(self):
        """Load synthetic SNOMED concepts and create OWL individuals."""
        snomed_path = get_project_root() / "ontology" / "data" / "snomed_subset.json"
        if not snomed_path.exists():
            return

        with open(snomed_path) as f:
            concepts = json.load(f)

        # Map SNOMED semantic tags to ontology classes
        tag_to_class = {
            'disorder': self._classes.get('Condition'),
            'procedure': self._classes.get('Procedure'),
            'substance': self._classes.get('Medication'),
            'observable': self._classes.get('ClinicalFinding'),
            'body structure': self._classes.get('BodyStructure'),
            'qualifier': self._classes.get('ClinicalConcept'),
            'finding': self._classes.get('ClinicalFinding'),
            'situation': self._classes.get('ClinicalConcept'),
        }

        with self.onto:
            # Create a data property for SNOMED codes
            class snomed_code(owlready2.DataProperty, owlready2.FunctionalProperty):
                domain = [self._classes['ClinicalConcept']]
                range = [str]

            self._properties['snomed_code'] = snomed_code

            for concept in concepts:
                parent_class = tag_to_class.get(concept.get('semantic_tag'), self._classes['ClinicalConcept'])
                if parent_class is None:
                    parent_class = self._classes['ClinicalConcept']

                # Create individual with SNOMED code
                safe_name = concept['display'].replace(' ', '_').replace('-', '_').replace('(', '').replace(')', '').replace(',', '').replace('/', '_')
                individual = parent_class(f"SNOMED_{concept['code']}")
                individual.snomed_code = [concept['code']]


def build_ontology(save: bool = True) -> ClinicalOntologyBuilder:
    """Convenience function to build and optionally save the ontology."""
    builder = ClinicalOntologyBuilder()
    builder.build()
    if save:
        builder.save()
    return builder
