"""Guideline collection agent — fetches clinical guideline documents from curated sources.

Supports:
- Single page HTML fetch
- Multi-page crawling (follows sub-page links within the same domain)
- PDF download and text extraction
- Content aggregation from all collected pages
"""

from __future__ import annotations

import hashlib
import io
import logging
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urljoin, urlparse

from agents.base_agent import AgentResult, AgentRole, BaseAgent
from agents.guideline.source_registry import FetchedDocument, GuidelineSource

logger = logging.getLogger(__name__)

# Max pages to crawl per source (safety limit)
MAX_PAGES_PER_SOURCE = 15
# Max PDF size to download (10MB)
MAX_PDF_SIZE = 10 * 1024 * 1024
# Delay between requests to same domain
CRAWL_DELAY_SECONDS = 1.0


class GuidelineCollectionAgent(BaseAgent):
    """Fetches clinical guideline documents with multi-page crawling and PDF support.

    For each source URL:
    1. Fetch the landing page
    2. Extract all links to sub-pages on the same domain
    3. Filter for guideline-relevant links (keywords: guideline, recommendation, chapter, section)
    4. Fetch sub-pages (up to MAX_PAGES_PER_SOURCE)
    5. Download and extract text from any PDFs found
    6. Aggregate all content into a single FetchedDocument
    """

    def __init__(
        self,
        staging_dir: Optional[str] = None,
        max_pages: int = MAX_PAGES_PER_SOURCE,
        crawl_subpages: bool = True,
        download_pdfs: bool = True,
    ):
        super().__init__(role=AgentRole.GUIDELINE_COLLECTION)
        self.staging_dir = staging_dir
        self.max_pages = max_pages
        self.crawl_subpages = crawl_subpages
        self.download_pdfs = download_pdfs

    def execute(self, input_data: Any, **kwargs) -> AgentResult:
        self._start_timer()

        if not isinstance(input_data, list):
            return self._make_result(
                success=False,
                error=f"Expected list[GuidelineSource], got {type(input_data).__name__}",
            )

        try:
            import requests as requests_lib
        except ImportError:
            return self._make_result(success=False, error="'requests' package not installed")

        documents: list[FetchedDocument] = []
        errors: list[str] = []

        for source in input_data:
            try:
                doc = self._fetch_source_deep(source, requests_lib)
                if doc:
                    documents.append(doc)
                    self._save_to_staging(doc)
            except Exception as e:
                error_msg = f"Failed to fetch {source.source_id}: {e}"
                logger.warning(error_msg)
                errors.append(error_msg)

        error_msg = None
        if errors and not documents:
            error_msg = f"All {len(errors)} sources failed: {'; '.join(errors)}"
        elif errors:
            error_msg = f"{len(errors)} source(s) failed: {'; '.join(errors)}"

        return self._make_result(
            success=len(documents) > 0 or len(input_data) == 0,
            data=documents,
            error=error_msg,
            fetched_count=len(documents),
            error_count=len(errors),
            errors=errors,
        )

    def _fetch_source_deep(self, source: GuidelineSource, requests_lib) -> Optional[FetchedDocument]:
        """Fetch a source with multi-page crawling and PDF extraction."""
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }

        # Step 1: Fetch landing page
        logger.info(f"Fetching landing page: {source.url}")
        response = requests_lib.get(source.url, headers=headers, timeout=30, allow_redirects=True)
        response.raise_for_status()

        content_type = response.headers.get("content-type", "")
        all_content_parts: list[str] = []
        pdf_texts: list[str] = []
        pages_fetched = 1

        # Handle direct PDF link
        if "pdf" in content_type:
            pdf_text = self._extract_pdf_text(response.content)
            if pdf_text:
                all_content_parts.append(f"=== PDF: {source.url} ===\n{pdf_text}")
        else:
            landing_html = response.text
            landing_text = self._strip_html(landing_html)
            all_content_parts.append(f"=== Main Page: {source.url} ===\n{landing_text}")

            if self.crawl_subpages or self.download_pdfs:
                # Step 2: Extract links
                sub_links, pdf_links = self._extract_links(
                    landing_html, source.url, source.clinical_domain
                )
                logger.info(f"  Found {len(sub_links)} sub-pages, {len(pdf_links)} PDFs")

                # Step 3: Fetch sub-pages
                if self.crawl_subpages:
                    for link in sub_links[:self.max_pages - 1]:
                        try:
                            time.sleep(CRAWL_DELAY_SECONDS)
                            sub_resp = requests_lib.get(
                                link, headers=headers, timeout=20, allow_redirects=True
                            )
                            if sub_resp.status_code == 200:
                                sub_text = self._strip_html(sub_resp.text)
                                if len(sub_text) > 200:  # Skip near-empty pages
                                    all_content_parts.append(f"=== Sub-page: {link} ===\n{sub_text}")
                                    pages_fetched += 1
                                    logger.info(f"  Fetched sub-page ({pages_fetched}): {link[:80]}")
                        except Exception as e:
                            logger.debug(f"  Sub-page failed: {link}: {e}")

                # Step 4: Download PDFs
                if self.download_pdfs:
                    for pdf_url in pdf_links[:5]:  # Max 5 PDFs per source
                        try:
                            time.sleep(CRAWL_DELAY_SECONDS)
                            pdf_text = self._download_and_extract_pdf(pdf_url, headers, requests_lib)
                            if pdf_text:
                                pdf_texts.append(f"=== PDF: {pdf_url} ===\n{pdf_text}")
                                pages_fetched += 1
                                logger.info(f"  Extracted PDF ({len(pdf_text)} chars): {pdf_url[:80]}")
                        except Exception as e:
                            logger.debug(f"  PDF failed: {pdf_url}: {e}")

        # Combine all content
        all_content_parts.extend(pdf_texts)
        combined = "\n\n".join(all_content_parts)

        content_hash = hashlib.sha256(combined.encode()).hexdigest()[:16]
        source.content_hash = content_hash
        source.last_fetched = datetime.now()

        logger.info(
            f"  Total: {pages_fetched} pages, {len(pdf_texts)} PDFs, "
            f"{len(combined)} chars for {source.source_id}"
        )

        return FetchedDocument(
            source=source,
            raw_content=combined,
            content_type="aggregated",
        )

    def _extract_links(self, html: str, base_url: str, domain: str) -> tuple[list[str], list[str]]:
        """Extract relevant sub-page links and PDF links from HTML."""
        base_domain = urlparse(base_url).netloc
        base_path = urlparse(base_url).path.rstrip("/")

        # Find all href links
        href_pattern = re.compile(r'href=["\']([^"\']+)["\']', re.IGNORECASE)
        all_hrefs = href_pattern.findall(html)

        # Guideline-relevant keywords for filtering sub-pages
        relevant_keywords = [
            "guideline", "recommendation", "chapter", "section", "evidence",
            "management", "treatment", "diagnosis", "screening", "assessment",
            "protocol", "bundle", "pathway", "standard", "practice",
            domain,  # The clinical domain itself (e.g., "sepsis", "stroke", "diabetes")
        ]

        sub_links: list[str] = []
        pdf_links: list[str] = []
        seen: set[str] = set()

        for href in all_hrefs:
            # Resolve relative URLs
            full_url = urljoin(base_url, href)
            parsed = urlparse(full_url)

            # Skip fragments, mailto, javascript
            if parsed.scheme not in ("http", "https"):
                continue
            # Remove fragment
            clean_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
            if clean_url in seen or clean_url == base_url:
                continue
            seen.add(clean_url)

            # PDF links
            if parsed.path.lower().endswith(".pdf"):
                if parsed.netloc == base_domain:
                    pdf_links.append(clean_url)
                continue

            # Sub-page links (same domain only)
            if parsed.netloc != base_domain:
                continue

            # Filter for relevance
            href_lower = href.lower()
            path_lower = parsed.path.lower()
            if any(kw in href_lower or kw in path_lower for kw in relevant_keywords):
                sub_links.append(clean_url)

        return sub_links, pdf_links

    def _download_and_extract_pdf(self, url: str, headers: dict, requests_lib) -> Optional[str]:
        """Download a PDF and extract text from it."""
        response = requests_lib.get(url, headers=headers, timeout=30, allow_redirects=True, stream=True)
        response.raise_for_status()

        # Check size
        content_length = response.headers.get("content-length")
        if content_length and int(content_length) > MAX_PDF_SIZE:
            logger.warning(f"PDF too large ({content_length} bytes): {url}")
            return None

        pdf_bytes = response.content
        if len(pdf_bytes) > MAX_PDF_SIZE:
            return None

        return self._extract_pdf_text(pdf_bytes)

    @staticmethod
    def _extract_pdf_text(pdf_bytes: bytes) -> Optional[str]:
        """Extract text from PDF bytes using pdfplumber."""
        try:
            import pdfplumber

            with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
                pages_text = []
                for i, page in enumerate(pdf.pages):
                    text = page.extract_text()
                    if text:
                        pages_text.append(f"--- Page {i + 1} ---\n{text}")
                    # Safety: cap at 50 pages
                    if i >= 49:
                        pages_text.append("[TRUNCATED — exceeded 50 page limit]")
                        break

                if pages_text:
                    return "\n\n".join(pages_text)
        except ImportError:
            logger.warning("pdfplumber not installed — skipping PDF extraction")
        except Exception as e:
            logger.warning(f"PDF extraction failed: {e}")

        return None

    @staticmethod
    def _strip_html(html: str) -> str:
        """Strip HTML tags and clean up text."""
        # Remove script and style blocks
        text = re.sub(r"<script[^>]*>.*?</script>", "", html, flags=re.DOTALL | re.IGNORECASE)
        text = re.sub(r"<style[^>]*>.*?</style>", "", text, flags=re.DOTALL | re.IGNORECASE)
        text = re.sub(r"<nav[^>]*>.*?</nav>", "", text, flags=re.DOTALL | re.IGNORECASE)
        text = re.sub(r"<footer[^>]*>.*?</footer>", "", text, flags=re.DOTALL | re.IGNORECASE)
        text = re.sub(r"<header[^>]*>.*?</header>", "", text, flags=re.DOTALL | re.IGNORECASE)
        # Remove tags
        text = re.sub(r"<[^>]+>", " ", text)
        # Decode entities
        text = text.replace("&nbsp;", " ").replace("&amp;", "&")
        text = text.replace("&lt;", "<").replace("&gt;", ">").replace("&#39;", "'")
        text = text.replace("&quot;", '"')
        # Collapse whitespace
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r"\n\s*\n", "\n\n", text)
        return text.strip()

    def _save_to_staging(self, doc: FetchedDocument) -> None:
        """Save aggregated document to staging directory for audit trail."""
        if not self.staging_dir:
            return

        staging = Path(self.staging_dir)
        staging.mkdir(parents=True, exist_ok=True)

        filename = f"{doc.source.source_id}_{doc.fetch_timestamp.strftime('%Y%m%d_%H%M%S')}.txt"
        (staging / filename).write_text(doc.raw_content[:500000])  # Cap at 500KB


class GuidelineUpdateChecker:
    """Checks if guideline sources have been updated since last fetch."""

    @staticmethod
    def check_for_updates(sources: list[GuidelineSource]) -> list[GuidelineSource]:
        try:
            import requests
        except ImportError:
            return sources

        updated = []
        for source in sources:
            if source.last_fetched is None:
                updated.append(source)
                continue

            try:
                response = requests.head(source.url, timeout=10, allow_redirects=True)
                last_modified = response.headers.get("Last-Modified")
                etag = response.headers.get("ETag")

                if last_modified is None and etag is None:
                    updated.append(source)
                    continue

                if etag and etag != source.content_hash:
                    updated.append(source)
            except Exception:
                updated.append(source)

        return updated
