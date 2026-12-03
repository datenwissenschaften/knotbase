"""Unit tests for the crawler's SSRF guard (is_url_safe_to_fetch).

Run with: python3 -m unittest backend.crawler.test_ssrf -v
(from the repository root — only needs `requests`, not the crawler's full dependency list,
since ssrf.py is a standalone module; see backend/crawler/ssrf.py.)
"""
import unittest

from backend.crawler.ssrf import is_url_safe_to_fetch


class TestSsrfGuard(unittest.TestCase):
    def test_blocks_loopback(self):
        self.assertFalse(is_url_safe_to_fetch("http://127.0.0.1/"))
        self.assertFalse(is_url_safe_to_fetch("http://127.0.0.1:8080/admin"))
        self.assertFalse(is_url_safe_to_fetch("http://localhost/"))
        self.assertFalse(is_url_safe_to_fetch("http://[::1]/"))

    def test_blocks_private_ranges(self):
        self.assertFalse(is_url_safe_to_fetch("http://10.0.0.5/"))
        self.assertFalse(is_url_safe_to_fetch("http://172.16.0.1/"))
        self.assertFalse(is_url_safe_to_fetch("http://192.168.1.1/"))

    def test_blocks_link_local_and_cloud_metadata(self):
        self.assertFalse(is_url_safe_to_fetch("http://169.254.169.254/latest/meta-data/"))
        self.assertFalse(is_url_safe_to_fetch("http://metadata.google.internal/"))

    def test_blocks_internal_and_local_hostnames(self):
        self.assertFalse(is_url_safe_to_fetch("http://payroll.internal/"))
        self.assertFalse(is_url_safe_to_fetch("http://printer.local/"))

    def test_blocks_non_http_schemes(self):
        self.assertFalse(is_url_safe_to_fetch("ftp://example.com/"))
        self.assertFalse(is_url_safe_to_fetch("file:///etc/passwd"))

    def test_allows_public_addresses(self):
        self.assertTrue(is_url_safe_to_fetch("https://example.com/"))
        self.assertTrue(is_url_safe_to_fetch("https://1.1.1.1/"))
        self.assertTrue(is_url_safe_to_fetch("http://example.com/page?x=1"))

    def test_blocks_obfuscated_loopback(self):
        # Decimal/octal-looking loopback forms that a naive string check would miss.
        self.assertFalse(is_url_safe_to_fetch("http://0177.0.0.1/"))


if __name__ == "__main__":
    unittest.main()
