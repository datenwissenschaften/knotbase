import unittest

from backend.crawler.fetcher import LAYOUT_PROBE
from backend.crawler.layout import extract_layout, normalize_layout


class TestSiteLayout(unittest.TestCase):
    def test_extracts_brand_layout_from_rendered_html(self):
        html = """
        <html>
          <head>
            <style>
              :root { --brand-primary: #123456; }
              body { background: #f4f5f7; color: #202124; font-family: 'Inter', sans-serif; }
              button { background-color: #123456; border-radius: 8px; }
            </style>
          </head>
          <body><button>Contact</button></body>
        </html>
        """

        self.assertEqual(extract_layout(html), {
            "backgroundColor": "#f4f5f7",
            "textColor": "#202124",
            "accentColor": "#123456",
            "fontFamily": "'Inter', sans-serif",
            "borderRadius": "8px",
        })

    def test_normalizes_computed_styles_from_the_browser_probe(self):
        self.assertEqual(normalize_layout({
            "backgroundColor": "rgb(245, 245, 245)",
            "textColor": "rgb(32, 33, 36)",
            "accentColor": "rgba(18, 52, 86, 1)",
            "fontFamily": "Inter, sans-serif",
            "borderRadius": "10px",
            "unsafe": "color: red; } body { display: none",
        }), {
            "backgroundColor": "#f5f5f5",
            "textColor": "#202124",
            "accentColor": "#123456",
            "fontFamily": "Inter, sans-serif",
            "borderRadius": "10px",
        })

    def test_ignores_translucent_white_and_chooses_a_contrasting_accent(self):
        html = """
        <style>
          :root {
            --brand-primary: rgba(255, 255, 255, 0.7);
            --accent-color: #4f46e5;
          }
          body { background: #f7f8fc; color: #0f172a; }
          .ghost { background: rgba(255, 255, 255, 0.7); }
          button.cta { background: #4f46e5; border-radius: 8px; }
        </style>
        <a class="ghost">Log in</a>
        <button class="cta">Get started</button>
        """

        self.assertEqual(extract_layout(html), {
            "backgroundColor": "#f7f8fc",
            "textColor": "#0f172a",
            "accentColor": "#4f46e5",
            "borderRadius": "8px",
        })

    def test_rejects_translucent_colors_as_opaque_layout_values(self):
        self.assertEqual(normalize_layout({
            "backgroundColor": "rgba(255, 255, 255, 0.7)",
            "accentColor": "rgb(79 70 229 / 70%)",
            "textColor": "rgba(15, 23, 42, 1)",
        }), {
            "textColor": "#0f172a",
        })

    def test_browser_probe_returns_a_layout_object(self):
        self.assertTrue(LAYOUT_PROBE.strip().startswith("return (() =>"))
        self.assertIn("parseOpaqueColor", LAYOUT_PROBE)
        self.assertIn("contrast(background, pageBackground)", LAYOUT_PROBE)


if __name__ == "__main__":
    unittest.main()
