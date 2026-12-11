import hashlib

from datetime import datetime, timezone
from bs4 import BeautifulSoup

import json
import logging
import re
import time

import requests

from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from urllib.parse import urljoin, urlsplit

import yaml

logger = logging.getLogger(__name__)


class DocumentationClient:
    """Retrieve published Apache Airflow documentation."""

    BASE_URL = "https://airflow.apache.org/docs"
    CORE_PACKAGE = "apache-airflow"

    REQUEST_TIMEOUT = 30
    MAX_RETRIES = 5
    REQUEST_DELAY = 0.5

    def get_openapi(self, reference):
        """Retrieve and validate an OpenAPI specification."""

        url = reference["url"]
        content = self._get(url)

        specification = yaml.safe_load(content)

        if not isinstance(specification, dict):
            raise ValueError(
                f"Invalid OpenAPI specification: {url}"
            )

        openapi_version = specification.get("openapi")
        info = specification.get("info")
        paths = specification.get("paths")

        if (
            not isinstance(openapi_version, str)
            or not openapi_version.startswith("3.")
            or not isinstance(info, dict)
            or not isinstance(paths, dict)
            or not paths
        ):
            raise ValueError(
                f"Unsupported or incomplete OpenAPI specification: {url}"
            )

        content_hash = hashlib.sha256(
            content.encode("utf-8")
        ).hexdigest()

        logger.info(
            "OpenAPI specification acquired: "
            "version=%s paths=%s characters=%s url=%s",
            openapi_version,
            len(paths),
            len(content),
            url,
        )

        return {
            **reference,
            "openapi_version": openapi_version,
            "title": info.get("title"),
            "api_version": info.get("version"),
            "path_count": len(paths),
            "content_yaml": content,
            "content_hash": content_hash,
            "retrieved_at": datetime.now(timezone.utc),
        }

    def discover_openapi(self, soup, page_url):
        """Discover an external OpenAPI specification."""

        patterns = {
            "swagger": r"""options\.url\s*=\s*['"]([^'"]+)['"]""",
            "redoc": r"""var\s+spec\s*=\s*['"]([^'"]+)['"]""",
        }

        references = []

        for script in soup.find_all("script"):
            script_text = script.get_text()

            for renderer, pattern in patterns.items():
                for match in re.finditer(pattern, script_text):
                    spec_url = urljoin(page_url, match.group(1))

                    references.append((renderer, spec_url))

        references = list(dict.fromkeys(references))

        if not references:
            return None

        if len(references) != 1:
            raise ValueError(
                f"Multiple OpenAPI references found: {page_url}"
            )

        renderer, spec_url = references[0]

        parsed = urlsplit(spec_url)

        if (
            parsed.scheme != "https"
            or parsed.netloc != "airflow.apache.org"
        ):
            raise ValueError(
                f"Unexpected OpenAPI specification URL: {spec_url}"
            )

        logger.info(
            "OpenAPI specification discovered: renderer=%s url=%s",
            renderer,
            spec_url,
        )

        return {
            "renderer": renderer,
            "url": spec_url,
        }

    def iter_documents(self, version, package=CORE_PACKAGE):
        """Stream extracted documents for an explicit version."""

        manifest = self.get_manifest(version, package=package)
        total = len(manifest)

        for position, entry in enumerate(manifest, start=1):
            logger.info(
                "Acquiring documentation: package=%s "
                "version=%s document=%s/%s path=%s",
                package,
                version,
                position,
                total,
                entry["document_path"],
            )

            try:
                yield self.get_document(entry)

            except Exception:
                logger.exception(
                    "Documentation acquisition failed: %s",
                    entry["url"],
                )
                raise

        logger.info(
            "Documentation acquisition complete: "
            "package=%s version=%s documents=%s",
            package,
            version,
            total,
        )

    def get_document(self, document):
        """Retrieve documentation and associated OpenAPI content."""

        page_url = document["url"]
        html = self._get(page_url)
        soup = BeautifulSoup(html, "html.parser")

        # Discover specifications before removing scripts.
        reference = self.discover_openapi(soup, page_url)

        containers = soup.select('div.body[role="main"]')
        redoc_elements = soup.find_all("redoc")

        # Detect known renderers even if discovery failed.
        script_text = "\n".join(
            script.get_text()
            for script in soup.find_all("script")
        )

        has_api_renderer = (
            bool(redoc_elements)
            or "SwaggerUIBundle(" in script_text
            or "Redoc.init(" in script_text
        )

        if has_api_renderer and reference is None:
            raise ValueError(
                f"API renderer found without specification: {page_url}"
            )

        # Ensure the specification belongs to this documentation version.
        if reference is not None:
            version_prefix = (
                f"{self.BASE_URL}/{document['package']}/"
                f"{document['version']}/"
            )

            if not reference["url"].startswith(version_prefix):
                raise ValueError(
                    "OpenAPI specification is outside the "
                    f"documentation version: {reference['url']}"
                )

        # Select the appropriate content container.
        if len(containers) == 1:
            content = containers[0]

        elif (
            len(containers) == 0
            and len(redoc_elements) == 1
            and reference is not None
            and reference["renderer"] == "redoc"
            and soup.body is not None
        ):
            content = soup.body

        else:
            raise ValueError(
                "Unrecognized documentation content structure: "
                f"containers={len(containers)} "
                f"redoc_elements={len(redoc_elements)} "
                f"url={page_url}"
            )

        # Remove navigation and interactive elements.
        for element in content.select("div#search-modal"):
            element.decompose()

        for element in content.select(
            "script, style, button, a.headerlink"
        ):
            element.decompose()

        content_html = str(content)

        content_text = content.get_text(
            separator=" ",
            strip=True,
        )

        # Standalone Redoc pages may contain no visible static text.
        if (
            not content_text
            and reference is not None
            and reference["renderer"] == "redoc"
            and soup.title is not None
        ):
            content_text = soup.title.get_text(strip=True)

        if not content_text:
            raise ValueError(
                f"Extracted documentation is empty: {page_url}"
            )

        content_hash = hashlib.sha256(
            content_html.encode("utf-8")
        ).hexdigest()

        retrieved_at = datetime.now(timezone.utc)

        # Acquire associated specifications independently of HTML.
        openapi = (
            self.get_openapi(reference)
            if reference is not None
            else None
        )

        logger.info(
            "Documentation extracted: package=%s version=%s "
            "path=%s characters=%s includes_openapi=%s",
            document["package"],
            document["version"],
            document["document_path"],
            len(content_text),
            openapi is not None,
        )

        return {
            **document,
            "content_html": content_html,
            "content_text": content_text,
            "content_hash": content_hash,
            "retrieved_at": retrieved_at,
            "openapi": openapi,
        }

    def __init__(self):
        self.session = requests.Session()

        self.session.headers.update({
            "User-Agent": "repository-intelligence-pipeline"
        })

        retry = Retry(
            total=self.MAX_RETRIES,
            backoff_factor=2,
            backoff_max=60,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=frozenset(["GET"]),
            respect_retry_after_header=True,
        )

        self.session.mount(
            "https://",
            HTTPAdapter(max_retries=retry),
        )

    def close(self):
        """Release HTTP session resources."""
        self.session.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    def _get(self, url):
        """Retrieve a published documentation resource."""

        time.sleep(self.REQUEST_DELAY)

        with self.session.get(
            url,
            timeout=self.REQUEST_TIMEOUT,
            allow_redirects=False,
        ) as response:

            logger.info(
                "Documentation request: status=%s url=%s",
                response.status_code,
                url,
            )

            if 300 <= response.status_code < 400:
                raise ValueError(
                    "Unexpected documentation redirect: "
                    f"url={url} "
                    f"location={response.headers.get('Location')}"
                )

            response.raise_for_status()

            return response.content.decode("utf-8")


    def get_stable_version(self, package=CORE_PACKAGE):
        """Resolve the stable alias to an explicit version."""

        url = (
            f"{self.BASE_URL}/{package}/stable/"
            "_static/documentation_options.js"
        )

        content = self._get(url)

        match = re.search(
            r"""VERSION:\s*['"]([^'"]+)['"]""",
            content,
        )

        if not match:
            raise ValueError(
                f"Unable to determine stable version: {package}"
            )

        version = match.group(1)

        logger.info(
            "Stable documentation: package=%s version=%s",
            package,
            version,
        )

        return version

    def get_manifest(self, version, package=CORE_PACKAGE):
        """Discover documents from a versioned Sphinx index."""

        if version in ("stable", "latest", "main"):
            raise ValueError(
                "An explicit documentation version is required"
            )

        base_url = f"{self.BASE_URL}/{package}/{version}"
        content = self._get(f"{base_url}/searchindex.js")

        match = re.fullmatch(
            r"Search\.setIndex\((.*)\);?\s*",
            content.strip(),
            flags=re.DOTALL,
        )

        if not match:
            raise ValueError(
                "Unrecognized Sphinx search index format"
            )

        index = json.loads(match.group(1))

        docnames = index["docnames"]
        filenames = index["filenames"]
        titles = index["titles"]

        if not docnames:
            raise ValueError("Documentation index is empty")

        if not (
            len(docnames) == len(filenames) == len(titles)
        ):
            raise ValueError(
                "Inconsistent documentation index lengths"
            )

        if len(set(docnames)) != len(docnames):
            raise ValueError(
                "Duplicate document paths in search index"
            )

        manifest = []

        for docname, filename, title in zip(
            docnames,
            filenames,
            titles,
        ):
            manifest.append({
                "package": package,
                "version": version,
                "document_path": docname,
                "source_filename": filename,
                "title": title,
                "url": f"{base_url}/{docname}.html",
                "is_generated_api": docname.startswith("_api/"),
            })

        logger.info(
            "Documentation manifest: package=%s "
            "version=%s documents=%s",
            package,
            version,
            len(manifest),
        )

        return manifest