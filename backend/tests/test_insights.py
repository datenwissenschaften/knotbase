import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend import auth as auth_module
from backend.analytics import (
    cache_intent, funnel_conversion_rates, funnel_counts, get_cached_intent, latency_deciles, record_event_duration,
    top_event_items, top_message_intents,
)
from backend.db import AnalyticsEvent, Base, Chatbot, IntentCacheEntry, User
from backend.routers import public, whatsapp
from backend.routers.chatbots import get_insights


class TestInsights(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(bind=cls.engine)
        cls.Session = sessionmaker(bind=cls.engine)

    def setUp(self):
        self.db = self.Session()
        self.db.add_all([
            User(id="owner_a", email="a@example.com", password=None),
            User(id="owner_b", email="b@example.com", password=None),
            Chatbot(id="bot_a", user_id="owner_a", name="A bot"),
        ])
        self.db.commit()

    def tearDown(self):
        self.db.close()
        cleanup = self.Session()
        cleanup.query(AnalyticsEvent).delete()
        cleanup.query(IntentCacheEntry).delete()
        cleanup.query(Chatbot).delete()
        cleanup.query(User).delete()
        cleanup.commit()
        cleanup.close()

    def test_intent_cache_uses_an_assistant_scoped_normalized_hash(self):
        message = "Could Sarah arrange an unusual blue widget for Thursday?"
        cache_intent(self.db, "bot_a", message, "Special product sourcing")

        self.assertEqual(
            "Special product sourcing",
            get_cached_intent(self.db, "bot_a", "  COULD Sarah arrange an unusual blue widget for Thursday!!! "),
        )
        self.assertIsNone(get_cached_intent(self.db, "another_bot", message))
        entry = self.db.query(IntentCacheEntry).one()
        self.assertEqual(64, len(entry.message_hash))
        self.assertNotIn("Sarah", entry.message_hash)

    def _event(
        self, event_id: str, channel: str, event_type: str, visitor: str, when: datetime,
        target="", label="", duration_ms=None,
    ):
        self.db.add(AnalyticsEvent(
            id=event_id,
            chatbot_id="bot_a",
            channel=channel,
            event_type=event_type,
            visitor_id=visitor,
            label=label,
            target_url=target,
            duration_ms=duration_ms,
            created_at=when,
        ))

    def test_funnel_counts_reach_is_unique_but_volume_stages_are_raw_totals(self):
        """Reach (uniqueUsers) counts distinct people, but messages/CTA displays/CTA clicks
        count every occurrence — a person sending three messages contributes three, not one —
        so the later ratios answer "how many messages carried a CTA" and "how many displayed
        CTAs got clicked" directly, rather than through a per-visitor funnel narrowing."""
        start = datetime(2026, 1, 1)
        for event_id, event_type, visitor in [
            ("1", "visitor", "u1"), ("2", "message", "u1"), ("2b", "message", "u1"),
            ("3", "cta_displayed", "u1"), ("4", "cta_clicked", "u1"),
            ("5", "visitor", "u2"), ("6", "message", "u2"), ("7", "cta_displayed", "u2"),
            ("8", "visitor", "u3"),
            # A message without a visitor event in this period must not inflate reach.
            ("9", "message", "u4"), ("10", "cta_clicked", "u4"),
        ]:
            self._event(event_id, "widget", event_type, visitor, start + timedelta(hours=1))
        self._event("11", "whatsapp", "visitor", "w1", start + timedelta(hours=1))
        self.db.commit()

        self.assertEqual({
            "uniqueUsers": 3,
            "messages": 4,
            "ctaDisplayed": 2,
            "ctaClicked": 2,
        }, funnel_counts(self.db, "bot_a", "widget", start, start + timedelta(days=1)))
        self.assertEqual({
            "uniqueUsers": 1,
            "messages": 0,
            "ctaDisplayed": 0,
            "ctaClicked": 0,
        }, funnel_counts(self.db, "bot_a", "whatsapp", start, start + timedelta(days=1)))

        self.assertEqual({
            "messages": 100.0,  # 4/3 messages per user is 133.3%, capped since a rate can't exceed 100%
            "ctaDisplayed": 50.0,
            "ctaClicked": 100.0,
            "overall": 50.0,  # the chained product of the three capped rates above, not clicks/users
        }, funnel_conversion_rates({
            "uniqueUsers": 3,
            "messages": 4,
            "ctaDisplayed": 2,
            "ctaClicked": 2,
        }))

    def test_overall_conversion_is_the_chained_stage_rates_not_clicks_over_users(self):
        """A capped stage rate (messages routinely runs past 100% of users) must not make
        clicks/users alone look bigger than the visible funnel arrows justify. With a 100%,
        57.1%, and 50% chain, the headline conversion is their product (~28.6%), not clicks (8)
        divided by users (7), which would be 114.3% and get capped to a misleading 100%."""
        rates = funnel_conversion_rates({
            "uniqueUsers": 7,
            "messages": 28,
            "ctaDisplayed": 16,
            "ctaClicked": 8,
        })
        self.assertEqual({
            "messages": 100.0,
            "ctaDisplayed": 57.1,
            "ctaClicked": 50.0,
            "overall": 28.6,
        }, rates)

    def test_repeat_clicks_on_the_same_cta_by_the_same_visitor_count_once(self):
        """A double tap or reopening the same link is one conversion, not several, and this
        also keeps the click-through rate from climbing over 100% when a display is followed
        by several clicks."""
        start = datetime(2026, 1, 1)
        for event_id, when_offset in [("1", 0), ("2", 1), ("3", 2)]:
            self._event(
                event_id, "widget", "cta_clicked", "u1", start + timedelta(minutes=when_offset),
                target="https://example.com/book", label="Book now",
            )
        # A different visitor clicking the same CTA is a separate conversion.
        self._event(
            "4", "widget", "cta_clicked", "u2", start + timedelta(minutes=1),
            target="https://example.com/book", label="Book now",
        )
        self._event("5", "widget", "cta_displayed", "u1", start, target="https://example.com/book", label="Book now")
        self.db.commit()

        counts = funnel_counts(self.db, "bot_a", "widget", start, start + timedelta(days=1))
        self.assertEqual(1, counts["ctaDisplayed"])
        self.assertEqual(2, counts["ctaClicked"])
        self.assertEqual(100.0, funnel_conversion_rates(counts)["ctaClicked"])

    def test_insights_endpoint_is_ownership_scoped(self):
        with patch.object(auth_module, "DISABLE_AUTH", False):
            response = get_insights(
                "bot_a",
                channel="widget",
                from_="2026-01-01T00:00:00Z",
                to="2026-01-02T00:00:00Z",
                user={"userId": "owner_a"},
                db=self.db,
            )
            self.assertEqual(0, response["counts"]["uniqueUsers"])
            self.assertEqual(0.0, response["conversionRates"]["overall"])
            self.assertEqual([], response["topItems"]["messages"])

            with self.assertRaises(HTTPException) as caught:
                get_insights(
                    "bot_a",
                    channel="widget",
                    from_="2026-01-01T00:00:00Z",
                    to="2026-01-02T00:00:00Z",
                    user={"userId": "owner_b"},
                    db=self.db,
                )
        self.assertEqual(404, caught.exception.status_code)

    def test_public_widget_events_are_validated_and_persisted(self):
        response = public.track_widget_event(
            "bot_a",
            public.AnalyticsEventBody(
                event="cta_displayed",
                visitorId="visitor_1",
                label="Book a demo",
                targetUrl="https://example.com/demo",
            ),
            db=self.db,
        )
        self.assertEqual(204, response.status_code)
        event = self.db.query(AnalyticsEvent).one()
        self.assertEqual(("widget", "cta_displayed", "visitor_1"), (event.channel, event.event_type, event.visitor_id))
        self.assertEqual(("Book a demo", "https://example.com/demo"), (event.label, event.target_url))

        with self.assertRaises(HTTPException) as caught:
            public.track_widget_event(
                "bot_a",
                public.AnalyticsEventBody(event="made_up", visitorId="visitor_1"),
                db=self.db,
            )
        self.assertEqual(400, caught.exception.status_code)

    def test_top_intents_group_similar_phrasings_and_rank_by_count(self):
        start = datetime(2026, 1, 1)
        for event_id, label in [
            ("m1", "Pricing information"),
            ("m2", "pricing information"),
            ("m3", "Opening hours"),
            ("m4", "What are your opening hours?"),
        ]:
            self._event(event_id, "widget", "message", event_id, start + timedelta(hours=1), label=label)
        self.db.commit()

        items = top_message_intents(self.db, "bot_a", "widget", start, start + timedelta(days=1))

        self.assertEqual(2, items[0]["count"])
        self.assertEqual(2, items[1]["count"])
        labels = {item["label"].lower() for item in items}
        self.assertIn("pricing and quotes", labels)
        self.assertTrue(any("opening hours" in label for label in labels))

    def test_legacy_raw_messages_are_reported_as_generic_topics(self):
        start = datetime(2026, 1, 1)
        for event_id, message in [
            ("raw1", "My pipe burst!"),
            ("raw2", "I want to plant a mature tree. Who can help me with that?"),
            ("raw3", "My cat ran away!"),
        ]:
            self._event(event_id, "widget", "message", event_id, start + timedelta(hours=1), label=message)
        self.db.commit()

        items = top_message_intents(self.db, "bot_a", "widget", start, start + timedelta(days=1))
        labels = {item["label"] for item in items}

        self.assertEqual({"Emergency plumbing", "Tree and landscaping services", "Lost pet assistance"}, labels)
        self.assertFalse(any("My " in label or "Who can" in label for label in labels))

    def test_whatsapp_cta_uses_an_opaque_tracking_link_and_redirects_to_saved_target(self):
        reply = "Ready to continue? [Book now](https://example.com/book?slot=1)"
        with patch.object(whatsapp, "SessionLocal", self.Session), patch.object(whatsapp, "FRONTEND_URL", "https://knotbase.test"):
            tracked = whatsapp._tracked_cta_reply("bot_a", "15551234567", reply)

        impression = self.db.query(AnalyticsEvent).one()
        self.assertNotIn("https://example.com/book", tracked)
        self.assertIn(f"https://knotbase.test/api/public/cta/{impression.id}", tracked)
        self.assertEqual(
            "https://example.com/book?slot=1&utm_source=knotbase&utm_medium=whatsapp&utm_campaign=assistant_referral",
            impression.target_url,
        )
        self.assertEqual("Book now", impression.label)
        self.assertEqual("whatsapp:15551234567", impression.visitor_id)

        redirect = public.follow_tracked_cta(impression.id, db=self.db)
        self.assertEqual(302, redirect.status_code)
        self.assertEqual(impression.target_url, redirect.headers["location"])
        click = self.db.query(AnalyticsEvent).filter(AnalyticsEvent.event_type == "cta_clicked").one()
        self.assertEqual(impression.visitor_id, click.visitor_id)
        self.assertEqual((impression.label, impression.target_url), (click.label, click.target_url))

        with self.assertRaises(HTTPException) as caught:
            public.follow_tracked_cta("https://attacker.example", db=self.db)
        self.assertEqual(404, caught.exception.status_code)

    def test_whatsapp_cta_tracks_every_link_when_a_reply_has_more_than_one(self):
        """A reply recommending two businesses links both of them. Only the first can become
        WhatsApp's native button, but both must still resolve through a tracked redirect so
        Insights counts clicks on the second option too, and so it stays a real tappable link
        instead of dead text stranded inside the button message's body."""
        reply = (
            "Contact Jancu's: [Jancu's Pet Sitting](https://wa.me/1?text=hi)\n\n"
            "Or contact Doggie Dates: [Doggie Dates](https://wa.me/2?text=hi)"
        )
        with patch.object(whatsapp, "SessionLocal", self.Session), patch.object(whatsapp, "FRONTEND_URL", "https://knotbase.test"):
            tracked = whatsapp._tracked_cta_reply("bot_a", "15551234567", reply)

        impressions = self.db.query(AnalyticsEvent).filter(AnalyticsEvent.event_type == "cta_displayed").all()
        self.assertEqual(2, len(impressions))
        self.assertNotIn("https://wa.me/1", tracked)
        self.assertNotIn("https://wa.me/2", tracked)
        by_label = {impression.label: impression for impression in impressions}
        jancus_id = by_label["Jancu's Pet Sitting"].id
        doggie_id = by_label["Doggie Dates"].id
        self.assertIn(f"https://knotbase.test/api/public/cta/{jancus_id}", tracked)
        self.assertIn(f"https://knotbase.test/api/public/cta/{doggie_id}", tracked)

    def test_top_cta_items_merge_the_same_label_across_differing_target_urls(self):
        """The same CTA button can resolve to slightly different URLs across replies (a
        prefilled WhatsApp text param, a differently formatted phone number from another
        crawled page) — the owner reading this list recognizes it by label, not by URL."""
        start = datetime(2026, 1, 1)
        self._event(
            "d1", "whatsapp", "cta_displayed", "whatsapp:1", start,
            target="https://wa.me/27821111111", label="Contact Handy Hero",
        )
        self._event(
            "d2", "whatsapp", "cta_displayed", "whatsapp:1", start + timedelta(minutes=1),
            target="https://wa.me/27821111111?text=Hi", label="Contact Handy Hero",
        )
        self.db.commit()

        items = top_event_items(self.db, "bot_a", "whatsapp", "cta_displayed", start, start + timedelta(days=1))

        self.assertEqual([{"label": "Contact Handy Hero", "targetUrl": "https://wa.me/27821111111", "count": 2}], items)

    def test_top_clicked_items_count_visitors_once_even_with_repeat_taps(self):
        start = datetime(2026, 1, 1)
        for event_id, offset in [("c1", 0), ("c2", 1)]:
            self._event(
                event_id, "whatsapp", "cta_clicked", "whatsapp:1", start + timedelta(minutes=offset),
                target="https://wa.me/27821111111", label="Contact Handy Hero",
            )
        self._event(
            "c3", "whatsapp", "cta_clicked", "whatsapp:2", start + timedelta(minutes=2),
            target="https://wa.me/27821111111", label="Contact Handy Hero",
        )
        self.db.commit()

        items = top_event_items(self.db, "bot_a", "whatsapp", "cta_clicked", start, start + timedelta(days=1))

        self.assertEqual([{"label": "Contact Handy Hero", "targetUrl": "https://wa.me/27821111111", "count": 2}], items)

    def test_record_event_duration_sets_it_once_the_reply_is_known(self):
        start = datetime(2026, 1, 1)
        self._event("m1", "widget", "message", "v1", start)
        self.db.commit()

        record_event_duration(self.db, "m1", 842)

        event = self.db.query(AnalyticsEvent).filter(AnalyticsEvent.id == "m1").one()
        self.assertEqual(842, event.duration_ms)

    def test_latency_deciles_are_the_nearest_rank_boundaries_of_recorded_durations(self):
        """Ten messages with durations 100..1000ms split evenly into deciles 100, 200, ..., 1000."""
        start = datetime(2026, 1, 1)
        for index, duration in enumerate(range(100, 1001, 100)):
            self._event(f"m{index}", "widget", "message", "v1", start, duration_ms=duration)
        # A message that never got a full reply (a takeover, a rate limit) has no duration and
        # must not appear in the distribution.
        self._event("m_no_reply", "widget", "message", "v1", start, duration_ms=None)
        self.db.commit()

        self.assertEqual(
            [100, 200, 300, 400, 500, 600, 700, 800, 900, 1000],
            latency_deciles(self.db, "bot_a", "widget", start, start + timedelta(days=1)),
        )

    def test_latency_deciles_is_empty_without_any_recorded_duration(self):
        start = datetime(2026, 1, 1)
        self._event("m1", "widget", "message", "v1", start)
        self.db.commit()

        self.assertEqual([], latency_deciles(self.db, "bot_a", "widget", start, start + timedelta(days=1)))


if __name__ == "__main__":
    unittest.main()
