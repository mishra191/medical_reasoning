"""OWL DL reasoning via owlready2 + HermiT for clinical concept classification."""

from __future__ import annotations

from typing import Optional

from ontology.clinical_ontology import ClinicalOntologyBuilder


class OWLReasoner:
    """Wrapper around owlready2 ontology for classification and reasoning."""

    def __init__(self, ontology_builder: Optional[ClinicalOntologyBuilder] = None):
        self._builder = ontology_builder
        self._built = False

    def ensure_built(self) -> ClinicalOntologyBuilder:
        """Ensure the ontology is built."""
        if self._builder is None:
            self._builder = ClinicalOntologyBuilder()
        if not self._built:
            self._builder.build()
            self._built = True
        return self._builder

    def is_subclass(self, child: str, parent: str) -> bool:
        """Check if child IS-A parent using ontological subsumption."""
        builder = self.ensure_built()
        return builder.is_subclass_of(child, parent)

    def classify_medication(self, medication_name: str) -> list[str]:
        """Get the class hierarchy for a medication."""
        builder = self.ensure_built()
        cls = builder.get_class(medication_name)
        if cls is None:
            return []
        return [a.name for a in cls.ancestors() if hasattr(a, "name")]

    def is_antibiotic(self, medication_name: str) -> bool:
        """Check if a medication is an antibiotic."""
        return self.is_subclass(medication_name, "Antibiotic")

    def is_broad_spectrum(self, medication_name: str) -> bool:
        """Check if a medication is a broad-spectrum antibiotic."""
        return self.is_subclass(medication_name, "BroadSpectrumAntibiotic")

    def is_vasopressor(self, medication_name: str) -> bool:
        """Check if a medication is a vasopressor."""
        return self.is_subclass(medication_name, "Vasopressor")

    def is_antidiabetic(self, medication_name: str) -> bool:
        """Check if a medication is an antidiabetic agent."""
        return self.is_subclass(medication_name, "AntidiabeticAgent")

    def get_contraindications(self, medication_name: str) -> list[str]:
        """Get conditions that contraindicate a medication."""
        builder = self.ensure_built()
        return builder.get_contraindications(medication_name)
