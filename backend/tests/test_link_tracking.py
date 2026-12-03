import unittest

from backend.lib.link_tracking import add_utm_parameters, add_utm_parameters_to_markdown


class TestLinkTracking(unittest.TestCase):
    def test_adds_channel_attribution_and_preserves_query_and_fragment(self):
        self.assertEqual(
            "https://www.retrospeedlab.com/?game=lab24&utm_source=knotbase&utm_medium=widget&utm_campaign=assistant_referral#contact",
            add_utm_parameters("https://www.retrospeedlab.com/?game=lab24#contact", "widget"),
        )

    def test_keeps_existing_utm_values_and_updates_markdown_targets_only(self):
        text = "[Visit RetroSpeedLab](https://www.retrospeedlab.com/?utm_source=directory)"
        self.assertEqual(
            "[Visit RetroSpeedLab](https://www.retrospeedlab.com/?utm_source=directory&utm_medium=whatsapp&utm_campaign=assistant_referral)",
            add_utm_parameters_to_markdown(text, "whatsapp"),
        )

    def test_does_not_modify_non_http_or_opaque_tracking_links(self):
        self.assertEqual("mailto:help@example.com", add_utm_parameters("mailto:help@example.com", "widget"))
        tracking = "https://knotbase.retrospeedlab.com/api/public/cta/abc123"
        self.assertEqual(tracking, add_utm_parameters(tracking, "whatsapp"))


if __name__ == "__main__":
    unittest.main()
