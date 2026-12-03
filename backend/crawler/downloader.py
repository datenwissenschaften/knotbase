import json
import logging
from pathlib import Path
import time
from urllib.parse import urlparse

from crawl4ai import AsyncWebCrawler

try:
    from config import MAX_CRAWL_DEPTH, MAX_CRAWL_PAGES
    from contacts import append_whatsapp_contacts
    from fetcher import attach_ssrf_guard, get_browser_config, get_crawler_config
    from layout import extract_layout, normalize_layout
    from ssrf import is_url_safe_to_fetch
except ImportError:
    from backend.crawler.config import MAX_CRAWL_DEPTH, MAX_CRAWL_PAGES
    from backend.crawler.contacts import append_whatsapp_contacts
    from backend.crawler.fetcher import attach_ssrf_guard, get_browser_config, get_crawler_config
    from backend.crawler.layout import extract_layout, normalize_layout
    from backend.crawler.ssrf import is_url_safe_to_fetch


logger = logging.getLogger(__name__)


class Downloader:
    def __init__(self, start_url: str, output_dir: str, max_pages: int = MAX_CRAWL_PAGES,
                 max_depth: int = MAX_CRAWL_DEPTH):
        self.start_url = self._canonical_url(start_url)
        self.output_dir = Path(output_dir)
        self.max_pages = max(1, min(max_pages, MAX_CRAWL_PAGES))
        self.max_depth = max(0, min(max_depth, MAX_CRAWL_DEPTH))
        self.domain = urlparse(self.start_url).hostname or ""
        self.manifest = {"domain": self.domain, "saved": {}, "layout": {}, "saved_at": ""}

    @staticmethod
    def _canonical_url(url: str) -> str:
        parsed = urlparse(url)
        return parsed._replace(path=parsed.path or "/", fragment="").geturl()

    def _url_to_path(self, url: str) -> Path:
        parsed = urlparse(url)
        path = parsed.path or "/index"
        if path.endswith("/"):
            path += "index"
        if not path.lower().endswith(".md"):
            path += ".md"
        safe_path = "".join(character if character.isalnum() or character in "/-._" else "_" for character in path)
        return self.output_dir / safe_path.lstrip("/")

    @staticmethod
    def _markdown_for_result(result) -> str:
        markdown = getattr(result, "markdown", None)
        fit = getattr(markdown, "fit_markdown", None)
        raw = getattr(markdown, "raw_markdown", None)
        return (fit or raw or str(markdown or "")).strip()

    async def run(self) -> int:
        if not is_url_safe_to_fetch(self.start_url):
            raise ValueError("The start URL is not a public HTTP or HTTPS address")

        logger.info(
            "Starting Crawl4AI deep crawl: host=%s max_pages=%d max_depth=%d output_dir=%s",
            self.domain, self.max_pages, self.max_depth, self.output_dir,
        )
        self.output_dir.mkdir(parents=True, exist_ok=True)
        run_config = get_crawler_config(self.domain, self.max_pages, self.max_depth)
        async with AsyncWebCrawler(config=get_browser_config()) as crawler:
            attach_ssrf_guard(crawler)
            crawl_results = await crawler.arun(url=self.start_url, config=run_config)

        results = crawl_results if isinstance(crawl_results, list) else [crawl_results]
        for result in results:
            if not result.success:
                logger.warning(
                    "Crawler page failed: host=%s url=%s error=%s",
                    self.domain,
                    getattr(result, "url", "unknown URL"),
                    getattr(result, "error_message", "unknown error"),
                )
                continue
            url = self._canonical_url(result.url)
            if not is_url_safe_to_fetch(url) or (urlparse(url).hostname or "").lower() != self.domain.lower():
                logger.warning("Ignoring crawl result outside the validated domain: %s", url)
                continue
            page_html = getattr(result, "html", "") or getattr(result, "cleaned_html", "")
            markdown = append_whatsapp_contacts(self._markdown_for_result(result), page_html)
            if not markdown:
                continue

            local_path = self._url_to_path(url)
            local_path.parent.mkdir(parents=True, exist_ok=True)
            local_path.write_text(f"<!-- source: {url} -->\n\n{markdown}\n", encoding="utf-8")
            self.manifest["saved"][url] = local_path.relative_to(self.output_dir).as_posix()

            page_layout = extract_layout(page_html)
            execution = getattr(result, "js_execution_result", None) or {}
            execution_results = execution.get("results", []) if isinstance(execution, dict) else []
            if execution_results and isinstance(execution_results[-1], dict):
                page_layout.update(normalize_layout(execution_results[-1]))
            if page_layout and (not self.manifest["layout"] or url.rstrip("/") == self.start_url.rstrip("/")):
                self.manifest["layout"] = page_layout

        self.manifest["saved_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        if self.manifest["layout"]:
            (self.output_dir / "_layout.json").write_text(
                json.dumps(self.manifest["layout"], indent=2, ensure_ascii=False), encoding="utf-8"
            )
        (self.output_dir / "_manifest.json").write_text(
            json.dumps(self.manifest, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        saved_count = len(self.manifest["saved"])
        logger.info("Crawl4AI deep crawl completed: host=%s saved=%d", self.domain, saved_count)
        return saved_count
