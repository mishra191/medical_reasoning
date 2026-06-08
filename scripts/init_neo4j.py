#!/usr/bin/env python3
"""Initialize Neo4j with ontology, SNOMED subset, and default pathways.

This script seeds Neo4j with everything needed for the system to run:
1. Creates indexes
2. Syncs OWL ontology classes + contraindications
3. Loads SNOMED CT subset (~150 concepts + IS-A hierarchy)
4. Stores all 3 default pathways (sepsis, stroke, diabetes)
5. Generates and stores sample patient journeys

Usage:
    python scripts/init_neo4j.py
    python scripts/init_neo4j.py --include-sample-journeys
    python scripts/init_neo4j.py --clear-first
"""

import argparse
import sys
from datetime import datetime, timedelta
from pathlib import Path

# Ensure project root is on path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def check_connection():
    """Verify Neo4j is reachable."""
    from knowledge_graph.neo4j_connection import Neo4jConnection

    print("Checking Neo4j connection...")
    conn = Neo4jConnection()
    health = conn.health_check()

    if health["status"] != "healthy":
        print(f"  FAILED: {health.get('reason', 'Unknown error')}")
        print("  Make sure Neo4j is running: docker-compose up neo4j")
        return False

    print(f"  Connected to {health['uri']}")
    return True


def create_indexes():
    """Create required Neo4j indexes."""
    from knowledge_graph.neo4j_connection import Neo4jConnection

    print("Creating indexes...")
    conn = Neo4jConnection()
    conn.ensure_indexes()
    print("  6 indexes created/verified")


def sync_ontology():
    """Sync OWL ontology into Neo4j."""
    from ontology.neo4j_ontology_store import Neo4jOntologyStore

    print("Syncing OWL ontology...")
    try:
        from ontology.clinical_ontology import ClinicalOntologyBuilder
        builder = ClinicalOntologyBuilder()
        builder.build()
        store = Neo4jOntologyStore()
        store.clear()
        store.sync_from_ontology(builder)
    except Exception as e:
        print(f"  OWL build failed ({e}), syncing contraindications directly...")
        # Fallback: just sync contraindications without full OWL build
        store = Neo4jOntologyStore()
        store.clear()
        from ontology.contraindications import CONTRAINDICATION_RULES
        from knowledge_graph.neo4j_connection import Neo4jConnection
        conn = Neo4jConnection()
        with conn.get_session() as session:
            # Create basic ontology class nodes for key concepts
            for cls_name in [
                "ClinicalConcept", "Condition", "Procedure", "Medication", "LabTest",
                "Sepsis", "SevereSepsis", "SepticShock", "Stroke", "IschemicStroke",
                "HemorrhagicStroke", "Diabetes", "Type1Diabetes", "Type2Diabetes",
                "Antibiotic", "BroadSpectrumAntibiotic", "Vasopressor", "Alteplase",
                "Metformin", "Insulin", "SGLT2Inhibitor", "Glyburide",
                "ChronicKidneyDisease", "AcuteKidneyFailure", "ActiveBleeding",
                "HeparinInducedThrombocytopenia", "DiabeticKetoacidosis",
                "HepaticImpairment", "Norepinephrine", "Aspirin", "Heparin",
                "Aminoglycoside", "Anticoagulant",
            ]:
                session.run(
                    "MERGE (c:OntologyClass {name: $name})",
                    name=cls_name,
                )
            # IS-A hierarchy
            hierarchy = [
                ("Sepsis", "Condition"), ("SevereSepsis", "Sepsis"), ("SepticShock", "SevereSepsis"),
                ("Stroke", "Condition"), ("IschemicStroke", "Stroke"), ("HemorrhagicStroke", "Stroke"),
                ("Diabetes", "Condition"), ("Type1Diabetes", "Diabetes"), ("Type2Diabetes", "Diabetes"),
                ("Antibiotic", "Medication"), ("BroadSpectrumAntibiotic", "Antibiotic"),
                ("Vasopressor", "Medication"), ("Norepinephrine", "Vasopressor"),
                ("Alteplase", "Medication"), ("Metformin", "Medication"), ("Insulin", "Medication"),
                ("SGLT2Inhibitor", "Medication"), ("Glyburide", "Medication"),
                ("Aspirin", "Medication"), ("Heparin", "Medication"), ("Aminoglycoside", "Antibiotic"),
                ("Condition", "ClinicalConcept"), ("Procedure", "ClinicalConcept"),
                ("Medication", "ClinicalConcept"), ("LabTest", "ClinicalConcept"),
            ]
            for child, parent in hierarchy:
                session.run(
                    "MATCH (c:OntologyClass {name: $child}) "
                    "MATCH (p:OntologyClass {name: $parent}) "
                    "MERGE (c)-[:IS_A]->(p)",
                    child=child, parent=parent,
                )
            # Contraindications
            for rule in CONTRAINDICATION_RULES:
                session.run(
                    "MERGE (m:OntologyClass {name: $med}) "
                    "MERGE (c:OntologyClass {name: $cond}) "
                    "MERGE (m)-[r:CONTRAINDICATED_IN]->(c) "
                    "SET r.severity = $sev, r.reason = $reason",
                    med=rule.medication, cond=rule.condition,
                    sev=rule.severity, reason=rule.reason,
                )

    # Count what was stored
    from knowledge_graph.neo4j_connection import Neo4jConnection
    conn = Neo4jConnection()
    with conn.get_session() as session:
        result = session.run("MATCH (n:OntologyClass) RETURN count(n) AS cnt")
        class_count = result.single()["cnt"]
        result = session.run("MATCH ()-[r:IS_A]->() RETURN count(r) AS cnt")
        isa_count = result.single()["cnt"]
        result = session.run("MATCH ()-[r:CONTRAINDICATED_IN]->() RETURN count(r) AS cnt")
        contra_count = result.single()["cnt"]

    print(f"  {class_count} ontology classes")
    print(f"  {isa_count} IS-A relationships")
    print(f"  {contra_count} contraindication rules")


def sync_snomed():
    """Load SNOMED subset into Neo4j."""
    from ontology.neo4j_snomed_store import Neo4jSNOMEDStore

    print("Loading SNOMED subset...")
    store = Neo4jSNOMEDStore()
    store.clear()
    count = store.sync_from_json()

    # Count relationships
    from knowledge_graph.neo4j_connection import Neo4jConnection
    conn = Neo4jConnection()
    with conn.get_session() as session:
        result = session.run("MATCH ()-[r:SNOMED_IS_A]->() RETURN count(r) AS cnt")
        rel_count = result.single()["cnt"]

    print(f"  {count} SNOMED concepts loaded")
    print(f"  {rel_count} IS-A relationships")


def store_default_pathways():
    """Store the 3 default clinical pathways in Neo4j."""
    from knowledge_graph.neo4j_pathway_graph import Neo4jPathwayGraph
    from pathways.sepsis_pathway import build_sepsis_pathway
    from pathways.stroke_pathway import build_stroke_pathway
    from pathways.diabetes_pathway import build_diabetes_pathway

    pathways = [
        ("sepsis", "SEP-1 Sepsis Bundle", build_sepsis_pathway),
        ("stroke", "Acute Ischemic Stroke", build_stroke_pathway),
        ("diabetes", "Type 2 Diabetes Management", build_diabetes_pathway),
    ]

    print("Storing default pathways...")
    for pathway_id, name, builder in pathways:
        pg = builder()
        neo4j_graph = Neo4jPathwayGraph(
            pathway_id=pathway_id,
            pathway_name=name,
        )
        neo4j_graph.clear()
        neo4j_graph.save_from_memory(pg)
        print(f"  {pathway_id}: {pg.node_count()} events, {pg.edge_count()} edges")


def store_sample_journeys():
    """Generate and store sample patient journeys in Neo4j."""
    from knowledge_graph.graph_models import ClinicalEvent, ClinicalEventType
    from knowledge_graph.neo4j_patient_journey_graph import Neo4jPatientJourneyGraph

    print("Generating sample patient journeys...")

    base_time = datetime(2025, 1, 15, 8, 0, 0)

    # --- Compliant sepsis journey ---
    j1 = Neo4jPatientJourneyGraph("sepsis_patient_001", pathway_id="sepsis")
    j1.clear()
    sepsis_events = [
        ("e1", ClinicalEventType.ASSESSMENT, "304001", "Sepsis screening", 0),
        ("e2", ClinicalEventType.LAB_ORDER, "301001", "Blood culture collection", 5),
        ("e3", ClinicalEventType.LAB_ORDER, "301002", "Serum lactate draw", 8),
        ("e4", ClinicalEventType.MEDICATION_ADMINISTRATION, "401003", "Broad-spectrum antibiotics IV", 20),
        ("e5", ClinicalEventType.PROCEDURE, "303001", "IV crystalloid fluid bolus 30mL/kg", 25),
        ("e6", ClinicalEventType.LAB_RESULT, "501001", "Lactate result: 4.2 mmol/L", 35),
        ("e7", ClinicalEventType.VITAL_SIGN, "501004", "MAP 62 mmHg", 40),
        ("e8", ClinicalEventType.MEDICATION_ADMINISTRATION, "402001", "Norepinephrine started", 45),
        ("e9", ClinicalEventType.LAB_ORDER, "301002", "Repeat lactate", 120),
    ]
    for eid, etype, snomed, desc, offset in sepsis_events:
        j1.add_event(ClinicalEvent(
            event_id=eid, event_type=etype, snomed_code=snomed,
            description=desc, timestamp=base_time + timedelta(minutes=offset),
            metadata={"pathway": "sepsis"},
        ))
    j1.build_temporal_edges()
    print(f"  sepsis_patient_001: {j1.node_count()} events")

    # --- Delayed sepsis journey ---
    j2 = Neo4jPatientJourneyGraph("sepsis_patient_002", pathway_id="sepsis")
    j2.clear()
    delayed_events = [
        ("e1", ClinicalEventType.ASSESSMENT, "304001", "Sepsis screening", 0),
        ("e2", ClinicalEventType.LAB_ORDER, "301001", "Blood culture collection", 10),
        ("e3", ClinicalEventType.LAB_ORDER, "301002", "Serum lactate draw", 15),
        ("e4", ClinicalEventType.MEDICATION_ADMINISTRATION, "401003", "Antibiotics IV (DELAYED)", 90),
        ("e5", ClinicalEventType.PROCEDURE, "303001", "IV fluid bolus", 95),
    ]
    for eid, etype, snomed, desc, offset in delayed_events:
        j2.add_event(ClinicalEvent(
            event_id=eid, event_type=etype, snomed_code=snomed,
            description=desc, timestamp=base_time + timedelta(minutes=offset),
            metadata={"pathway": "sepsis", "deviation": "delayed_antibiotics"},
        ))
    j2.build_temporal_edges()
    print(f"  sepsis_patient_002: {j2.node_count()} events (delayed antibiotics)")

    # --- Compliant stroke journey ---
    j3 = Neo4jPatientJourneyGraph("stroke_patient_001", pathway_id="stroke")
    j3.clear()
    stroke_events = [
        ("e1", ClinicalEventType.TRIAGE, "304005", "ED triage — stroke alert", 0),
        ("e2", ClinicalEventType.ASSESSMENT, "305004", "NIHSS assessment: score 14", 5),
        ("e3", ClinicalEventType.IMAGING, "302001", "CT head without contrast", 15),
        ("e4", ClinicalEventType.IMAGING, "302002", "CT angiography", 25),
        ("e5", ClinicalEventType.LAB_ORDER, "301003", "CBC, BMP, coags, glucose", 10),
        ("e6", ClinicalEventType.MEDICATION_ADMINISTRATION, "403001", "Alteplase (tPA) IV bolus", 40),
        ("e7", ClinicalEventType.ASSESSMENT, "305004", "Post-tPA NIHSS: score 8", 100),
        ("e8", ClinicalEventType.CONSULT, "305001", "Neurology consult", 60),
    ]
    for eid, etype, snomed, desc, offset in stroke_events:
        j3.add_event(ClinicalEvent(
            event_id=eid, event_type=etype, snomed_code=snomed,
            description=desc, timestamp=base_time + timedelta(minutes=offset),
            metadata={"pathway": "stroke"},
        ))
    j3.build_temporal_edges()
    print(f"  stroke_patient_001: {j3.node_count()} events")

    # --- Compliant diabetes journey ---
    j4 = Neo4jPatientJourneyGraph("diabetes_patient_001", pathway_id="diabetes")
    j4.clear()
    diabetes_events = [
        ("e1", ClinicalEventType.ASSESSMENT, "304008", "Annual diabetes assessment", 0),
        ("e2", ClinicalEventType.LAB_ORDER, "301005", "HbA1c test ordered", 5),
        ("e3", ClinicalEventType.LAB_RESULT, "501005", "HbA1c result: 8.2%", 1440),
        ("e4", ClinicalEventType.MEDICATION_ADMINISTRATION, "404001", "Metformin 1000mg BID", 1445),
        ("e5", ClinicalEventType.COUNSELING, "305003", "Dietary counseling", 1450),
        ("e6", ClinicalEventType.REFERRAL, "305002", "Ophthalmology referral", 1455),
        ("e7", ClinicalEventType.ASSESSMENT, "304009", "Diabetic foot exam", 1460),
        ("e8", ClinicalEventType.LAB_ORDER, "301006", "Lipid panel ordered", 1465),
    ]
    for eid, etype, snomed, desc, offset in diabetes_events:
        j4.add_event(ClinicalEvent(
            event_id=eid, event_type=etype, snomed_code=snomed,
            description=desc, timestamp=base_time + timedelta(minutes=offset),
            metadata={"pathway": "diabetes"},
        ))
    j4.build_temporal_edges()
    print(f"  diabetes_patient_001: {j4.node_count()} events")

    # --- Extra patients for volume ---
    import random
    random.seed(42)
    extra_count = 0

    for i in range(5, 21):  # 16 more patients
        pathway = random.choice(["sepsis", "stroke", "diabetes"])
        pid = f"{pathway}_patient_{i:03d}"
        j = Neo4jPatientJourneyGraph(pid, pathway_id=pathway)
        j.clear()

        num_events = random.randint(5, 12)
        for k in range(num_events):
            etype = random.choice([
                ClinicalEventType.ASSESSMENT, ClinicalEventType.LAB_ORDER,
                ClinicalEventType.LAB_RESULT, ClinicalEventType.MEDICATION_ADMINISTRATION,
                ClinicalEventType.PROCEDURE, ClinicalEventType.VITAL_SIGN,
                ClinicalEventType.IMAGING, ClinicalEventType.CONSULT,
            ])
            offset = k * random.randint(5, 60)
            j.add_event(ClinicalEvent(
                event_id=f"e{k+1}",
                event_type=etype,
                description=f"{etype.value} step {k+1}",
                timestamp=base_time + timedelta(minutes=offset),
                metadata={"pathway": pathway, "synthetic": True},
            ))
        j.build_temporal_edges()
        extra_count += 1

    print(f"  +{extra_count} synthetic patient journeys")


def print_summary():
    """Print Neo4j database summary."""
    from knowledge_graph.neo4j_connection import Neo4jConnection

    conn = Neo4jConnection()
    with conn.get_session() as session:
        counts = {}
        for label in ["ClinicalEvent", "OntologyClass", "SNOMEDConcept",
                       "PathwayMeta", "PatientJourneyMeta"]:
            result = session.run(f"MATCH (n:{label}) RETURN count(n) AS cnt")
            counts[label] = result.single()["cnt"]

        result = session.run("MATCH ()-[r]->() RETURN count(r) AS cnt")
        total_rels = result.single()["cnt"]

    print("\n=== Neo4j Database Summary ===")
    for label, count in counts.items():
        print(f"  {label}: {count} nodes")
    print(f"  Total relationships: {total_rels}")
    print("==============================")


def clear_all():
    """Clear all data from Neo4j."""
    from knowledge_graph.neo4j_connection import Neo4jConnection

    print("Clearing all Neo4j data...")
    conn = Neo4jConnection()
    with conn.get_session() as session:
        session.run("MATCH (n) DETACH DELETE n")
    print("  Done — database is empty")


def main():
    parser = argparse.ArgumentParser(description="Initialize Neo4j with clinical pathway data")
    parser.add_argument("--clear-first", action="store_true", help="Clear all Neo4j data before seeding")
    parser.add_argument("--include-sample-journeys", action="store_true", help="Generate and store sample patient journeys")
    parser.add_argument("--skip-ontology", action="store_true", help="Skip ontology sync")
    parser.add_argument("--skip-snomed", action="store_true", help="Skip SNOMED loading")
    parser.add_argument("--skip-pathways", action="store_true", help="Skip default pathways")
    args = parser.parse_args()

    print("=== Neo4j Initialization Script ===\n")

    if not check_connection():
        sys.exit(1)

    if args.clear_first:
        clear_all()

    create_indexes()

    if not args.skip_ontology:
        sync_ontology()

    if not args.skip_snomed:
        sync_snomed()

    if not args.skip_pathways:
        store_default_pathways()

    if args.include_sample_journeys:
        store_sample_journeys()

    print_summary()
    print("\nNeo4j initialization complete!")


if __name__ == "__main__":
    main()
