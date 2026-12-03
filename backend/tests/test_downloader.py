import unittest
from types import SimpleNamespace

from crawl4ai import AsyncWebCrawler

from backend.crawler.config import MAX_CRAWL_DEPTH, MAX_CRAWL_PAGES, MAX_URL_PATH_SEGMENTS
from backend.crawler.contacts import append_whatsapp_contacts, extract_whatsapp_contacts
from backend.crawler.downloader import Downloader
from backend.crawler.fetcher import PathDepthFilter, get_browser_config, get_crawler_config


class TestDownloaderLimits(unittest.TestCase):
    def test_page_and_depth_limits_are_hard_capped(self):
        downloader = Downloader("https://example.test/", "mirror", max_pages=100, max_depth=100)

        self.assertEqual(MAX_CRAWL_PAGES, downloader.max_pages)
        self.assertEqual(MAX_CRAWL_DEPTH, downloader.max_depth)

    def test_uses_crawl4ai_deep_crawling_with_project_limits(self):
        config = get_crawler_config("example.test", MAX_CRAWL_PAGES, MAX_CRAWL_DEPTH)

        self.assertEqual(MAX_CRAWL_DEPTH, config.deep_crawl_strategy.max_depth)
        self.assertEqual(MAX_CRAWL_PAGES, config.deep_crawl_strategy.max_pages)
        self.assertTrue(config.check_robots_txt)
        self.assertIn("a", config.markdown_generator.content_filter.preserve_tags)

    def test_crawl_is_limited_to_the_configured_url_level(self):
        config = get_crawler_config("example.test", MAX_CRAWL_PAGES, MAX_CRAWL_DEPTH)
        path_filters = [
            url_filter for url_filter in config.deep_crawl_strategy.filter_chain.filters
            if isinstance(url_filter, PathDepthFilter)
        ]

        self.assertEqual(1, len(path_filters))
        self.assertEqual(MAX_URL_PATH_SEGMENTS, path_filters[0].max_segments)

    def test_path_depth_filter_keeps_level_one_pages_only(self):
        url_filter = PathDepthFilter(max_segments=1)

        self.assertTrue(url_filter.apply("https://example.test/"))
        self.assertTrue(url_filter.apply("https://example.test/liquid-waste-removal/"))
        self.assertTrue(url_filter.apply("https://example.test/contact"))
        self.assertFalse(
            url_filter.apply("https://example.test/liquid-waste-removal/fat-trap-cleaning/")
        )

    def test_prefers_filtered_markdown_and_keeps_exact_links(self):
        result = SimpleNamespace(markdown=SimpleNamespace(
            fit_markdown="Book here: https://calendly.com/example",
            raw_markdown="Noisy page",
        ))

        self.assertEqual(
            "Book here: https://calendly.com/example",
            Downloader._markdown_for_result(result),
        )


class TestWhatsAppContacts(unittest.TestCase):
    def test_extracts_number_from_icon_only_whatsapp_link(self):
        html = (
            '<a aria-label="WhatsApp" href="https://wa.me/27712345678?text=Hello">'
            '<svg aria-hidden="true"></svg></a>'
        )

        self.assertEqual(
            [("27712345678", "https://wa.me/27712345678")],
            extract_whatsapp_contacts(html),
        )

    def test_extracts_phone_query_and_adds_it_to_markdown(self):
        html = (
            '<a href="https://api.whatsapp.com/send?phone=%2B27712345678&amp;text=Hello">'
            '<img src="whatsapp.svg"></a>'
        )

        self.assertEqual(
            "Welcome\n\nWhatsApp: [+27712345678]"
            "(https://wa.me/27712345678)",
            append_whatsapp_contacts("Welcome", html),
        )

    def test_adds_number_when_markdown_contains_only_the_icon_link(self):
        link = "https://wa.me/27712345678"

        self.assertEqual(
            f"[ ]({link})\n\nWhatsApp: [+27712345678]({link})",
            append_whatsapp_contacts(f"[ ]({link})", f'<a href="{link}"></a>'),
        )

    def test_extracts_number_from_client_rendered_button_data(self):
        html = (
            '<button class="btn btn-primary">WhatsApp AllPro Construction</button>'
            '<script>self.__next_f.push([1,"{\\"waNumber\\":\\"27645576394\\"}"])</script>'
        )

        self.assertEqual(
            [("27645576394", "https://wa.me/27645576394")],
            extract_whatsapp_contacts(html),
        )

    def test_ignores_non_whatsapp_and_non_phone_links(self):
        html = (
            '<a href="https://example.com/?phone=27712345678"></a>'
            '<a href="https://wa.me/message/ABCDEF"></a>'
        )

        self.assertEqual([], extract_whatsapp_contacts(html))


class TestCrawlerMarkdown(unittest.IsolatedAsyncioTestCase):
    async def _crawl_raw_html(self, html):
        config = get_crawler_config("example.test", max_pages=1, max_depth=0)
        config.deep_crawl_strategy = None
        config.check_robots_txt = False

        async with AsyncWebCrawler(config=get_browser_config()) as crawler:
            return await crawler.arun(url=f"raw:{html}", config=config)

    async def test_adds_whitespace_after_spans_before_markdown_conversion(self):
        result = await self._crawl_raw_html(
            "<html><body><p><span>Hello</span><span>World</span></p></body></html>"
        )

        self.assertEqual("Hello World", result.markdown.raw_markdown.strip())

if __name__ == "__main__":
    unittest.main()
