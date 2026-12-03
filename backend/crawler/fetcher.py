from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, DefaultMarkdownGenerator
from crawl4ai.cache_context import CacheMode
from crawl4ai.content_filter_strategy import PruningContentFilter
from crawl4ai.content_scraping_strategy import LXMLWebScrapingStrategy
from crawl4ai.deep_crawling import BFSDeepCrawlStrategy
from crawl4ai.deep_crawling.filters import ContentTypeFilter, DomainFilter, FilterChain, URLFilter
from urllib.parse import urlparse

try:
    from config import MAX_URL_PATH_SEGMENTS
    from ssrf import is_url_safe_to_fetch
except ImportError:
    from backend.crawler.config import MAX_URL_PATH_SEGMENTS
    from backend.crawler.ssrf import is_url_safe_to_fetch

LAYOUT_PROBE = """
return (() => {
  document.querySelectorAll('span').forEach((span) => {
    span.after(document.createTextNode(' '));
  });
  const parseOpaqueColor = (value) => {
    const match = String(value || '').match(/^rgba?\\(\\s*(\\d+)\\s*,\\s*(\\d+)\\s*,\\s*(\\d+)(?:\\s*,\\s*([\\d.]+))?\\s*\\)$/i);
    if (!match || (match[4] !== undefined && Number(match[4]) < 1)) return null;
    return { value, rgb: match.slice(1, 4).map(Number) };
  };
  const opaqueColor = (value) => {
    const parsed = parseOpaqueColor(value);
    return parsed ? parsed.value : '';
  };
  const luminance = ({ rgb }) => rgb.reduce((sum, channel, index) => {
    const normalized = channel / 255;
    const linear = normalized <= 0.03928 ? normalized / 12.92 : ((normalized + 0.055) / 1.055) ** 2.4;
    return sum + linear * [0.2126, 0.7152, 0.0722][index];
  }, 0);
  const contrast = (first, second) => {
    if (!first || !second) return 1;
    const brightest = Math.max(luminance(first), luminance(second));
    const darkest = Math.min(luminance(first), luminance(second));
    return (brightest + 0.05) / (darkest + 0.05);
  };
  const body = getComputedStyle(document.body);
  const root = getComputedStyle(document.documentElement);
  const backgroundColor = opaqueColor(body.backgroundColor) || opaqueColor(root.backgroundColor);
  const pageBackground = parseOpaqueColor(backgroundColor);
  const controls = Array.from(document.querySelectorAll('button, a, [role=\"button\"], input[type=\"submit\"]'))
    .filter((element) => {
      const rect = element.getBoundingClientRect();
      return rect.width > 0 && rect.height > 0;
    });
  const candidates = controls.map((element) => {
    const style = getComputedStyle(element);
    return {
      element,
      background: parseOpaqueColor(style.backgroundColor),
      color: parseOpaqueColor(style.color),
    };
  });
  const backgroundCandidate = candidates.find(({ background }) => background && contrast(background, pageBackground) >= 1.5);
  const colorCandidate = candidates.find(({ color }) => color && contrast(color, pageBackground) >= 1.5);
  const accentCandidate = backgroundCandidate || colorCandidate;
  const control = accentCandidate ? getComputedStyle(accentCandidate.element) : null;
  return {
    backgroundColor,
    textColor: opaqueColor(body.color) || opaqueColor(root.color),
    accentColor: accentCandidate ? accentCandidate.background?.value || accentCandidate.color?.value : '',
    fontFamily: body.fontFamily || root.fontFamily,
    borderRadius: control ? control.borderRadius : ''
  };
})()
"""


async def on_page_context_created(page, context=None, **kwargs):
    async def handle_route(route):
        if not is_url_safe_to_fetch(route.request.url):
            await route.abort()
        else:
            await route.continue_()

    await context.route("**", handle_route)


def attach_ssrf_guard(crawler: AsyncWebCrawler) -> None:
    crawler.crawler_strategy.set_hook("on_page_context_created", on_page_context_created)


class PathDepthFilter(URLFilter):
    """Rejects URLs whose path goes below the allowed level.

    The BFS depth limit counts link hops, not URL levels, so a mega-menu linking
    every leaf page from the home page puts deep pages one hop away. This filter
    constrains the URL level itself: level-1 pages stay reachable through other
    level-1 pages, while anything below level 1 is never queued or fetched.
    """

    def __init__(self, max_segments: int = MAX_URL_PATH_SEGMENTS):
        super().__init__()
        self.max_segments = max(0, max_segments)

    def apply(self, url: str) -> bool:
        segments = [segment for segment in urlparse(url).path.split("/") if segment]
        return len(segments) <= self.max_segments


def get_crawler_config(
        domain: str,
        max_pages: int,
        max_depth: int,
        max_path_segments: int = MAX_URL_PATH_SEGMENTS,
) -> CrawlerRunConfig:
    return CrawlerRunConfig(
        markdown_generator=DefaultMarkdownGenerator(
            content_filter=PruningContentFilter(
                # High-recall configuration for knowledge extraction.
                # Preserve short but potentially important business facts.
                threshold=0.20,
                threshold_type="fixed",
                min_word_threshold=1,
                preserve_tags=[
                    # Structure
                    "h1",
                    "h2",
                    "h3",
                    "h4",
                    "h5",
                    "h6",

                    # Text
                    "p",
                    "blockquote",
                    "pre",
                    "code",

                    # Lists
                    "ul",
                    "ol",
                    "li",
                    "dl",
                    "dt",
                    "dd",

                    # Links
                    "a",

                    # Tables
                    "table",
                    "thead",
                    "tbody",
                    "tfoot",
                    "tr",
                    "th",
                    "td",

                    # Semantic business information
                    "address",
                    "time",

                    # Useful inline semantics
                    "strong",
                    "b",
                    "em",
                    "i",
                    "small",
                ],
            ),
            options={
                "ignore_links": False,
                "citations": False,
            },
        ),

        deep_crawl_strategy=BFSDeepCrawlStrategy(
            max_depth=max_depth,
            max_pages=max_pages,
            include_external=False,
            filter_chain=FilterChain([
                DomainFilter(
                    allowed_domains=[domain],
                ),
                ContentTypeFilter(
                    allowed_types=["text/html"],
                ),
                PathDepthFilter(
                    max_segments=max_path_segments,
                ),
            ]),
        ),

        scraping_strategy=LXMLWebScrapingStrategy(),

        cache_mode=CacheMode.BYPASS,
        check_robots_txt=True,

        wait_until="domcontentloaded",
        delay_before_return_html=1.0,
        page_timeout=30000,

        mean_delay=1.0,
        max_range=1.0,
        semaphore_count=1,

        remove_forms=True,
        remove_overlay_elements=True,
        remove_consent_popups=True,
        exclude_external_images=True,

        js_code=LAYOUT_PROBE,
    )


def get_browser_config() -> BrowserConfig:
    return BrowserConfig(
        headless=True,
        extra_args=["--no-sandbox", "--disable-setuid-sandbox"],
    )
