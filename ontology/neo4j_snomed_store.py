"""Stores SNOMED CT subset in Neo4j for persistent hierarchy queries."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from config import get_project_root
from knowledge_graph.neo4j_connection import Neo4jConnection


class Neo4jSNOMEDStore:
    """Manages SNOMED CT concepts and IS-A hierarchy in Neo4j."""

    def __init__(self) -> None:
        self._conn = Neo4jConnection()

    def sync_from_json(self, path: Optional[str] = None) -> int:
        """Load SNOMED subset from JSON file into Neo4j.

        Args:
            path: Path to snomed_subset.json. Defaults to the project's data file.

        Returns:
            Number of concepts loaded.
        """
        data_path = path or str(
            get_project_root() / "ontology" / "data" / "snomed_subset.json"
        )
        with open(data_path) as f:
            concepts = json.load(f)

        with self._conn.get_session() as session:
            # Batch create concept nodes
            for concept in concepts:
                session.run(
                    """
                    MERGE (n:SNOMEDConcept {code: $code})
                    SET n.display = $display, n.semantic_tag = $tag
                    """,
                    code=concept["code"],
                    display=concept["display"],
                    tag=concept.get("semantic_tag", ""),
                )

            # Batch create IS-A relationships
            for concept in concepts:
                for parent_code in concept.get("parent_codes", []):
                    session.run(
                        """
                        MATCH (child:SNOMEDConcept {code: $child})
                        MATCH (parent:SNOMEDConcept {code: $parent})
                        MERGE (child)-[:SNOMED_IS_A]->(parent)
                        """,
                        child=concept["code"],
                        parent=parent_code,
                    )

        return len(concepts)

    def is_a(self, child_code: str, parent_code: str) -> bool:
        """Check if child IS-A parent (transitive) via Cypher."""
        if child_code == parent_code:
            return True
        with self._conn.get_session() as session:
            result = session.run(
                """
                MATCH (c:SNOMEDConcept {code: $child})-[:SNOMED_IS_A*1..]->(p:SNOMEDConcept {code: $parent})
                RETURN count(*) > 0 AS is_ancestor
                """,
                child=child_code,
                parent=parent_code,
            )
            record = result.single()
            return record["is_ancestor"] if record else False

    def get_concept(self, code: str) -> Optional[dict]:
        """Get a SNOMED concept by code."""
        with self._conn.get_session() as session:
            result = session.run(
                "MATCH (n:SNOMEDConcept {code: $code}) RETURN n",
                code=code,
            )
            record = result.single()
            if record is None:
                return None
            props = dict(record["n"])
            return {
                "code": props["code"],
                "display": props["display"],
                "semantic_tag": props.get("semantic_tag", ""),
            }

    def get_ancestors(self, code: str) -> set[str]:
        """Get all ancestor codes (transitive IS-A)."""
        with self._conn.get_session() as session:
            result = session.run(
                """
                MATCH (c:SNOMEDConcept {code: $code})-[:SNOMED_IS_A*1..]->(a:SNOMEDConcept)
                RETURN DISTINCT a.code AS code
                """,
                code=code,
            )
            return {rec["code"] for rec in result}

    def get_descendants(self, code: str) -> set[str]:
        """Get all descendant codes (transitive IS-A)."""
        with self._conn.get_session() as session:
            result = session.run(
                """
                MATCH (d:SNOMEDConcept)-[:SNOMED_IS_A*1..]->(c:SNOMEDConcept {code: $code})
                RETURN DISTINCT d.code AS code
                """,
                code=code,
            )
            return {rec["code"] for rec in result}

    def search(self, query: str) -> list[dict]:
        """Search concepts by display name (case-insensitive substring)."""
        with self._conn.get_session() as session:
            result = session.run(
                """
                MATCH (n:SNOMEDConcept)
                WHERE toLower(n.display) CONTAINS toLower($query)
                RETURN n.code AS code, n.display AS display, n.semantic_tag AS semantic_tag
                """,
                query=query,
            )
            return [dict(rec) for rec in result]

    def get_concepts_by_tag(self, semantic_tag: str) -> list[dict]:
        """Get all concepts with a given semantic tag."""
        with self._conn.get_session() as session:
            result = session.run(
                """
                MATCH (n:SNOMEDConcept {semantic_tag: $tag})
                RETURN n.code AS code, n.display AS display, n.semantic_tag AS semantic_tag
                """,
                tag=semantic_tag,
            )
            return [dict(rec) for rec in result]

    def clear(self) -> None:
        """Remove all SNOMED data from Neo4j."""
        with self._conn.get_session() as session:
            session.run("MATCH (n:SNOMEDConcept) DETACH DELETE n")
