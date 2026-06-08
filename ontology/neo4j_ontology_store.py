"""Stores OWL ontology concepts in Neo4j for persistent queryability.

This does NOT replace owlready2 for reasoning — it provides a parallel
persistent store that enables graph queries on the ontology hierarchy.
"""

from __future__ import annotations

from typing import Optional

from knowledge_graph.neo4j_connection import Neo4jConnection
from ontology.contraindications import CONTRAINDICATION_RULES


class Neo4jOntologyStore:
    """Manages OWL ontology class hierarchy in Neo4j."""

    def __init__(self) -> None:
        self._conn = Neo4jConnection()

    def sync_from_ontology(self, builder) -> None:
        """Sync the owlready2 ontology into Neo4j.

        Reads classes, IS-A relationships, and object properties from the
        ClinicalOntologyBuilder and writes them to Neo4j.

        Args:
            builder: A ClinicalOntologyBuilder instance (already built).
        """
        onto = builder.onto

        with self._conn.get_session() as session:
            # Write all OWL classes as nodes
            for cls in onto.classes():
                session.run(
                    """
                    MERGE (c:OntologyClass {name: $name})
                    SET c.iri = $iri
                    """,
                    name=cls.name,
                    iri=str(cls.iri),
                )

            # Write IS-A (subclass) relationships
            for cls in onto.classes():
                for parent in cls.is_a:
                    if hasattr(parent, "name") and parent.name:
                        session.run(
                            """
                            MATCH (child:OntologyClass {name: $child_name})
                            MATCH (parent:OntologyClass {name: $parent_name})
                            MERGE (child)-[:IS_A]->(parent)
                            """,
                            child_name=cls.name,
                            parent_name=parent.name,
                        )

            # Write contraindication relationships
            for rule in CONTRAINDICATION_RULES:
                session.run(
                    """
                    MERGE (m:OntologyClass {name: $med})
                    MERGE (c:OntologyClass {name: $cond})
                    MERGE (m)-[r:CONTRAINDICATED_IN]->(c)
                    SET r.severity = $severity, r.reason = $reason,
                        r.alternative = $alt
                    """,
                    med=rule.medication,
                    cond=rule.condition,
                    severity=rule.severity,
                    reason=rule.reason,
                    alt=rule.alternative,
                )

            # Write object properties (treats, indicated_for)
            for prop in onto.object_properties():
                for domain_cls in prop.domain:
                    for range_cls in prop.range:
                        if hasattr(domain_cls, "name") and hasattr(range_cls, "name"):
                            rel_type = prop.name.upper()
                            session.run(
                                f"""
                                MERGE (d:OntologyClass {{name: $domain}})
                                MERGE (r:OntologyClass {{name: $range}})
                                MERGE (d)-[:{rel_type}]->(r)
                                """,
                                domain=domain_cls.name,
                                range=range_cls.name,
                            )

    def get_ancestors(self, class_name: str) -> list[str]:
        """Get all ancestor class names via transitive IS-A."""
        with self._conn.get_session() as session:
            result = session.run(
                """
                MATCH (c:OntologyClass {name: $name})-[:IS_A*1..]->(ancestor:OntologyClass)
                RETURN DISTINCT ancestor.name AS name
                """,
                name=class_name,
            )
            return [rec["name"] for rec in result]

    def get_descendants(self, class_name: str) -> list[str]:
        """Get all descendant class names via transitive IS-A."""
        with self._conn.get_session() as session:
            result = session.run(
                """
                MATCH (desc:OntologyClass)-[:IS_A*1..]->(c:OntologyClass {name: $name})
                RETURN DISTINCT desc.name AS name
                """,
                name=class_name,
            )
            return [rec["name"] for rec in result]

    def get_contraindications(self, medication_name: str) -> list[dict]:
        """Get all conditions contraindicated for a medication."""
        with self._conn.get_session() as session:
            result = session.run(
                """
                MATCH (m:OntologyClass {name: $med})-[r:CONTRAINDICATED_IN]->(c:OntologyClass)
                RETURN c.name AS condition, r.severity AS severity,
                       r.reason AS reason, r.alternative AS alternative
                """,
                med=medication_name,
            )
            return [dict(rec) for rec in result]

    def is_subclass_of(self, child: str, parent: str) -> bool:
        """Check if child IS-A parent (transitive)."""
        if child == parent:
            return True
        with self._conn.get_session() as session:
            result = session.run(
                """
                MATCH (c:OntologyClass {name: $child})-[:IS_A*1..]->(p:OntologyClass {name: $parent})
                RETURN count(*) AS cnt
                """,
                child=child,
                parent=parent,
            )
            return result.single()["cnt"] > 0

    def get_hierarchy(self, class_name: str) -> dict:
        """Get the full hierarchy subtree rooted at class_name."""
        with self._conn.get_session() as session:
            result = session.run(
                """
                MATCH path = (desc:OntologyClass)-[:IS_A*0..]->(root:OntologyClass {name: $name})
                RETURN desc.name AS descendant, length(path) AS depth
                ORDER BY depth
                """,
                name=class_name,
            )
            return {rec["descendant"]: rec["depth"] for rec in result}

    def clear(self) -> None:
        """Remove all ontology data from Neo4j."""
        with self._conn.get_session() as session:
            session.run("MATCH (n:OntologyClass) DETACH DELETE n")
