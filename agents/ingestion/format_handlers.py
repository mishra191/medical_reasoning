"""Input format detection and normalization for the ingestion pipeline."""

from __future__ import annotations

from typing import Any


def detect_format(input_data: Any) -> str:
    """Detect the format of clinical input data.

    Returns one of:
        - "fhir_bundle": FHIR R4 Bundle JSON
        - "fhir_document_reference": FHIR DocumentReference resource
        - "structured_dict": Pre-structured dict with 'events' key
        - "clinical_note": Free-text clinical note
    """
    if isinstance(input_data, str):
        return "clinical_note"

    if isinstance(input_data, dict):
        # FHIR Bundle
        if input_data.get("resourceType") == "Bundle":
            return "fhir_bundle"

        # FHIR DocumentReference
        if input_data.get("resourceType") == "DocumentReference":
            return "fhir_document_reference"

        # Pre-structured with events
        if "events" in input_data:
            return "structured_dict"

    return "clinical_note"


def normalize_input(input_data: Any, fmt: str) -> str | dict:
    """Normalize input data into the format expected by the ingestion pipeline.

    For unstructured formats, returns a string (clinical text).
    For structured formats, returns a dict compatible with EHRIngestionAgent._from_structured().

    Args:
        input_data: The raw input data.
        fmt: The detected format from detect_format().

    Returns:
        Normalized input: str for text, dict for structured data.
    """
    if fmt == "clinical_note":
        return str(input_data)

    if fmt == "structured_dict":
        return input_data

    if fmt == "fhir_bundle":
        # Let the FHIR converter handle this
        return input_data

    if fmt == "fhir_document_reference":
        return _extract_document_reference_text(input_data)

    return str(input_data)


def _extract_document_reference_text(doc_ref: dict) -> str:
    """Extract text content from a FHIR DocumentReference resource."""
    content_list = doc_ref.get("content", [])
    texts = []
    for content in content_list:
        attachment = content.get("attachment", {})
        # Base64-encoded data
        if "data" in attachment:
            import base64
            try:
                decoded = base64.b64decode(attachment["data"]).decode("utf-8")
                texts.append(decoded)
            except Exception:
                pass
        # URL reference (would need to be fetched)
        elif "url" in attachment:
            texts.append(f"[Document at: {attachment['url']}]")

    return "\n\n".join(texts) if texts else ""
