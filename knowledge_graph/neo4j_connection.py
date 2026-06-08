"""Singleton Neo4j connection manager for the clinical reasoning system."""

from __future__ import annotations

import json
import os
from contextlib import contextmanager
from typing import Any, Generator, Optional

try:
    from neo4j import GraphDatabase, Driver, Session
    from neo4j.exceptions import ServiceUnavailable, AuthError

    NEO4J_AVAILABLE = True
except ImportError:
    NEO4J_AVAILABLE = False
    Driver = Any
    Session = Any

import yaml


class Neo4jConnection:
    """Singleton connection manager for Neo4j.

    Reads connection parameters from config/settings.yaml under the 'neo4j' key.
    Falls back to environment variables if config is missing.
    """

    _instance: Optional[Neo4jConnection] = None
    _driver: Optional[Driver] = None

    def __new__(cls) -> Neo4jConnection:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self) -> None:
        if self._driver is not None:
            return
        self._config = self._load_config()

    @staticmethod
    def _load_config() -> dict:
        """Load Neo4j config from settings.yaml, with env var fallbacks."""
        config_path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)), "config", "settings.yaml"
        )
        neo4j_config = {}
        try:
            with open(config_path) as f:
                settings = yaml.safe_load(f)
                neo4j_config = settings.get("neo4j", {})
        except (FileNotFoundError, yaml.YAMLError):
            pass

        uri = neo4j_config.get("uri") or os.getenv("NEO4J_URI", "bolt://localhost:7687")
        username = neo4j_config.get("username") or os.getenv("NEO4J_USERNAME", "neo4j")
        database = neo4j_config.get("database") or os.getenv("NEO4J_DATABASE", "neo4j")

        # Resolve env var references like ${NEO4J_PASSWORD}
        password = neo4j_config.get("password", "")
        if isinstance(password, str) and password.startswith("${") and password.endswith("}"):
            env_var = password[2:-1]
            password = os.getenv(env_var, "")
        password = password or os.getenv("NEO4J_PASSWORD", "neo4j")

        return {
            "uri": uri,
            "username": username,
            "password": password,
            "database": database,
        }

    def get_driver(self) -> Driver:
        """Get or create the Neo4j driver with connection pooling."""
        if not NEO4J_AVAILABLE:
            raise ImportError(
                "neo4j package is not installed. Install with: pip install neo4j>=5.0"
            )
        if self._driver is None:
            self._driver = GraphDatabase.driver(
                self._config["uri"],
                auth=(self._config["username"], self._config["password"]),
                max_connection_pool_size=50,
                connection_acquisition_timeout=30,
            )
        return self._driver

    @contextmanager
    def get_session(self) -> Generator[Session, None, None]:
        """Context manager for Neo4j sessions."""
        driver = self.get_driver()
        session = driver.session(database=self._config["database"])
        try:
            yield session
        finally:
            session.close()

    def health_check(self) -> dict:
        """Check Neo4j connectivity. Returns status dict."""
        if not NEO4J_AVAILABLE:
            return {"status": "unavailable", "reason": "neo4j package not installed"}
        try:
            driver = self.get_driver()
            driver.verify_connectivity()
            return {"status": "healthy", "uri": self._config["uri"]}
        except ServiceUnavailable:
            return {"status": "unhealthy", "reason": "Neo4j service unavailable"}
        except AuthError:
            return {"status": "unhealthy", "reason": "Authentication failed"}
        except Exception as e:
            return {"status": "unhealthy", "reason": str(e)}

    def ensure_indexes(self) -> None:
        """Create required indexes in Neo4j if they don't exist."""
        index_queries = [
            "CREATE INDEX IF NOT EXISTS FOR (n:ClinicalEvent) ON (n.graph_id, n.event_id)",
            "CREATE INDEX IF NOT EXISTS FOR (n:ClinicalEvent) ON (n.graph_id, n.event_type)",
            "CREATE INDEX IF NOT EXISTS FOR (n:PathwayMeta) ON (n.graph_id)",
            "CREATE INDEX IF NOT EXISTS FOR (n:PatientJourneyMeta) ON (n.graph_id)",
            "CREATE INDEX IF NOT EXISTS FOR (n:OntologyClass) ON (n.name)",
            "CREATE INDEX IF NOT EXISTS FOR (n:SNOMEDConcept) ON (n.code)",
        ]
        with self.get_session() as session:
            for query in index_queries:
                session.run(query)

    def close(self) -> None:
        """Close the driver connection."""
        if self._driver is not None:
            self._driver.close()
            self._driver = None

    @classmethod
    def reset(cls) -> None:
        """Reset the singleton (for testing)."""
        if cls._instance is not None:
            cls._instance.close()
        cls._instance = None
