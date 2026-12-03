import unittest
from unittest.mock import Mock, patch

from backend.lib.website_title import derive_website_title, extract_page_title


class TestWebsiteTitle(unittest.TestCase):
    def test_extracts_and_normalizes_html_title(self):
        self.assertEqual(
            extract_page_title("<html><title>  Example   Plumbing | Home </title></html>"),
            "Example Plumbing | Home",
        )

    @patch("backend.lib.website_title.safe_requests")
    def test_derives_title_from_public_page(self, safe_requests):
        response = Mock(status_code=200, text="<title>Example Plumbing</title>")
        safe_requests.return_value = response

        self.assertEqual(derive_website_title("https://example.com"), "Example Plumbing")

    @patch("backend.lib.website_title.safe_requests", side_effect=RuntimeError("network error"))
    def test_falls_back_to_hostname(self, _safe_requests):
        self.assertEqual(derive_website_title("https://www.example.com"), "example.com")


if __name__ == "__main__":
    unittest.main()
