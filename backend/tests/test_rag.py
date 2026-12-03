import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import backend.rag as rag
from backend.knowledge import create_document
from backend.rag import (
    build_grounded_prompt, clear_index_cache, retrieve_documents,
)

FAR_APART_MARKER = "Our VAT registration number is EE102122229."


class RetrievalTestCase(unittest.TestCase):
    """Builds a real Markdown corpus on disk, the way retrieval sees it."""

    def setUp(self):
        clear_index_cache()
        self._temporary_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._temporary_dir.cleanup)
        self.addCleanup(clear_index_cache)
        patcher = patch("backend.knowledge.KNOWLEDGE_DIR", Path(self._temporary_dir.name))
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, name, content, source_id="source_test"):
        return create_document("bot_test", source_id, name, content)

    def path_for(self, name, source_id="source_test"):
        return Path(self._temporary_dir.name) / "bot_test" / source_id / name


class TestFileLevelRetrieval(RetrievalTestCase):
    def test_the_whole_matching_file_is_sent_and_other_files_are_not(self):
        self.write("services.md", (
            "We handle emergency drain cleaning and blocked sewer callouts.\n\n"
            "Every technician carries a jetting rig.\n\n"
            f"{FAR_APART_MARKER}\n"
        ))
        self.write("process.md", "Our projects start with a clear strategy and a measured outcome.\n")

        results = retrieve_documents("bot_test", "Who do I call about a blocked drain?")

        self.assertEqual("services", results[0]["title"])
        # The whole file arrives, including a sentence nowhere near the match.
        self.assertIn(FAR_APART_MARKER, results[0]["text"])
        self.assertFalse(results[0]["truncated"])
        self.assertNotIn("measured outcome", " ".join(result["text"] for result in results))

    def test_the_asked_about_location_outranks_near_duplicate_pages(self):
        body = (
            "Blocked drain and sewer cleaning in {place}. We service all of {place} "
            "with high pressure jetting, CCTV inspections and same day callouts. "
            "Our {place} team is on standby for emergencies.\n"
        )
        for place in ["Clovelly", "Muizenberg", "Bellville", "Edgemead", "Brackenfell"]:
            self.write(f"drain-cleaning-{place.lower()}.md", body.format(place=place))

        results = retrieve_documents("bot_test", "Do you clean drains in Muizenberg?")

        self.assertEqual("drain-cleaning-muizenberg", results[0]["title"])

    def test_an_edit_on_disk_changes_the_next_retrieval(self):
        self.write("contact.md", "Book here: [Open my calendar](https://calendly.com/example)")

        before = retrieve_documents("bot_test", "How can I book?")
        self.path_for("contact.md").write_text(
            "Updated booking: https://calendly.com/updated", encoding="utf-8",
        )
        after = retrieve_documents("bot_test", "How can I book?")

        self.assertIn("https://calendly.com/example", before[0]["text"])
        self.assertIn("https://calendly.com/updated", after[0]["text"])
        self.assertNotIn("https://calendly.com/example", after[0]["text"])

    def test_an_unchanged_corpus_is_only_indexed_once(self):
        self.write("services.md", "We offer plumbing repairs and emergency callouts.\n")

        with patch.object(rag, "list_documents", wraps=rag.list_documents) as load:
            retrieve_documents("bot_test", "Do you do plumbing repairs?")
            retrieve_documents("bot_test", "Do you handle emergencies?")

        self.assertEqual(1, load.call_count)

    def test_a_file_larger_than_the_budget_is_reduced_to_its_matching_sections(self):
        filler = "We also maintain grease traps on a scheduled basis. " * 400
        self.write("septic.md", (
            "Septic tank pumping is booked by phone.\n\n"
            f"{filler}\n\n"
            f"{FAR_APART_MARKER}\n"
        ))

        results = retrieve_documents("bot_test", "How do I book septic tank pumping?", char_budget=1200)

        self.assertTrue(results[0]["truncated"])
        self.assertLessEqual(len(results[0]["text"]), 1200)
        self.assertIn("Septic tank pumping", results[0]["text"])
        self.assertNotIn(FAR_APART_MARKER, results[0]["text"])

    def test_an_excerpt_keeps_lines_without_sentence_punctuation(self):
        # A directory page names each business in a heading with no full stop.
        # The excerpt must keep that heading, or the model sees a matching
        # service description without knowing which business offers it.
        listing = "".join(
            f"### [Business {number}](https://example.com/b/{number})\n"
            f"We repair garden fences and gates. Reliable work, done properly.\n"
            f"WhatsApp[View profile ](https://example.com/b/{number})\n"
            for number in range(200)
        )
        self.write("browse.md", (
            f"{listing}"
            "### [Premium Transport](https://example.com/b/premium-transport)\n"
            "I do transport for anybody that need 24/7 Daytrips Airport transfers Functions\n"
            "WhatsApp[View profile ](https://example.com/b/premium-transport)\n"
        ))

        results = retrieve_documents("bot_test", "I need to get to the airport.", char_budget=4000)

        self.assertTrue(results[0]["truncated"])
        self.assertIn("### [Premium Transport]", results[0]["text"])
        self.assertIn("Airport transfers", results[0]["text"])

    def test_the_budget_is_shared_across_the_selected_files(self):
        for index in range(4):
            self.write(f"page-{index}.md", "Drain cleaning and sewer jetting details. " * 40)

        results = retrieve_documents("bot_test", "drain cleaning", char_budget=2000)

        self.assertLessEqual(sum(len(result["text"]) for result in results), 2000)
        self.assertGreaterEqual(len(results), 1)

    def test_how_many_files_are_sent_follows_relevance(self):
        # Eight pages, but only three speak to the question.
        for place in ["harbour", "airport", "station"]:
            self.write(f"{place}.md", (
                f"Our {place} depot handles grease trap cleaning for restaurants. "
                f"Grease trap cleaning at the {place} is booked online.\n"
            ))
        for index in range(5):
            self.write(f"policy-{index}.md", "Payment terms are thirty days from invoice.\n")

        results = retrieve_documents("bot_test", "Where can I book grease trap cleaning?")

        titles = [result["title"] for result in results]
        self.assertCountEqual(["harbour", "airport", "station"], titles)

    def _depot_pages(self, filler=250):
        """Three pages whose combined size exceeds PROMPT_CHAR_BUDGET."""
        for place in ["harbour", "airport", "station"]:
            self.write(f"{place}.md", (
                f"Our {place} depot handles grease trap cleaning for restaurants. "
                f"Grease trap cleaning at the {place} is booked online. "
                + f"The {place} depot team arranges scheduled visits. " * filler
            ))

    def test_a_question_with_words_the_corpus_lacks_keeps_its_fan_out(self):
        self._depot_pages()

        # "pizza" and "sell" are absent. That is no reason to send fewer pages:
        # the words the corpus does contain still name three matching depots.
        results = retrieve_documents("bot_test", "Do you sell pizza with grease trap cleaning?")

        self.assertEqual(3, len(results))

    def test_a_question_the_corpus_covers_keeps_its_fan_out(self):
        self._depot_pages()

        results = retrieve_documents("bot_test", "Where can I book grease trap cleaning?")

        self.assertEqual(3, len(results))

    def test_a_budget_smaller_than_one_portion_still_returns_the_best_file(self):
        self.write("services.md", "We handle emergency drain cleaning and blocked sewers.\n")

        results = retrieve_documents("bot_test", "blocked drain", char_budget=120)

        self.assertEqual(1, len(results))
        self.assertLessEqual(len(results[0]["text"]), 120)

    def test_chat_filler_words_do_not_decide_the_ranking(self):
        # bm25s' own stopword list keeps "any" and "other"; a legal page that
        # repeats them used to outrank the plumber the question is about.
        self.write("terms.md", "Any other use of any other listing, or any other content, is prohibited. " * 5)
        self.write("b/plumbworks.md", "PlumbWorks: qualified plumbers for burst pipes and geysers.\n")

        results = retrieve_documents("bot_test", "Any other plumbers?")

        self.assertEqual("b/plumbworks", results[0]["title"])

    def test_a_term_the_corpus_lacks_falls_back_to_a_word_it_starts_with(self):
        self.write("b/skoonlief.md", "Makeup artist and event hair stylist.\n")
        self.write("b/movers.md", "House moves and furniture transport.\n")

        results = retrieve_documents("bot_test", "how about hairdressers?")

        self.assertEqual("b/skoonlief", results[0]["title"])

    def test_a_new_topic_outranks_the_conversation_before_it(self):
        self.write("b/plumber.md", "Burst pipe repairs and leak fixing.\n")
        self.write("b/shuttle.md", "Airport transfers and shuttle service.\n")

        results = retrieve_documents(
            "bot_test", "I need a lift to the airport",
            context="My pipe burst!\nThe plumber repairs burst pipes and leaks.",
        )

        self.assertEqual("b/shuttle", results[0]["title"])

    def test_a_follow_up_without_topic_words_reaches_the_pages_its_context_names(self):
        self.write("terms.md", "General information about using this directory. " * 30)
        self.write("b/shuttle.md", "Airport transfers and shuttle service. WhatsApp: +27829247301\n")

        results = retrieve_documents(
            "bot_test", "No, there is information",
            context="I need to get to the airport.\nI couldn't find an airport transfer.",
        )

        self.assertIn("b/shuttle", [result["title"] for result in results])

    def test_a_single_clearly_relevant_file_is_sent_alone(self):
        self.write("vat.md", "Our VAT registration number is EE102122229.\n")
        for index in range(4):
            self.write(f"service-{index}.md", "We clean drains and repair pipes.\n")

        results = retrieve_documents("bot_test", "What is your VAT registration number?")

        self.assertEqual(["vat"], [result["title"] for result in results])

    def test_two_large_files_each_contribute_a_portion(self):
        padding = "Routine maintenance visits are scheduled quarterly. " * 120
        self.write("septic.md", (
            f"Septic tank pumping is booked by phone.\n\n{padding}"
        ))
        self.write("grease.md", (
            f"Grease trap cleaning is booked online.\n\n{padding}"
        ))

        results = retrieve_documents(
            "bot_test", "How do I book septic tank pumping or grease trap cleaning?",
            char_budget=4000,
        )

        titles = [result["title"] for result in results]
        self.assertCountEqual(["septic", "grease"], titles)
        # Neither whole file fits, so each is represented by its matching part.
        self.assertTrue(all(result["truncated"] for result in results))
        self.assertLessEqual(sum(len(result["text"]) for result in results), 4000)
        joined = " ".join(result["text"] for result in results)
        self.assertIn("Septic tank pumping is booked by phone.", joined)
        self.assertIn("Grease trap cleaning is booked online.", joined)

    def test_the_crawler_source_comment_becomes_the_url_and_leaves_the_body(self):
        self.write("about.md", (
            "<!-- source: https://www.retrospeedlab.com/about -->\n\n"
            "RetroSpeedLab is a lab where an AI builds 8-bit games and speedruns them live.\n"
        ))

        results = retrieve_documents("bot_test", "What does the lab build?")

        self.assertEqual("https://www.retrospeedlab.com/about", results[0]["url"])
        self.assertNotIn("<!-- source:", results[0]["text"])
        self.assertTrue(results[0]["text"].startswith("RetroSpeedLab is a lab"))

    def test_slash_terminated_crawl_files_are_retrievable(self):
        # An older crawler wrote "<page>/.md" for a slash-terminated URL.
        directory = self.path_for("contact")
        directory.mkdir(parents=True, exist_ok=True)
        (directory / ".md").write_text("Call us on 021 555 0000 for a quote.\n", encoding="utf-8")

        results = retrieve_documents("bot_test", "What number do I call for a quote?")

        self.assertEqual(1, len(results))
        self.assertIn("021 555 0000", results[0]["text"])

    def test_an_empty_corpus_retrieves_nothing(self):
        self.assertEqual([], retrieve_documents("bot_test", "anything"))

    def test_an_invalid_chatbot_id_is_rejected(self):
        with self.assertRaises(ValueError):
            retrieve_documents("../etc/passwd", "anything")


class TestGroundedPrompt(unittest.TestCase):
    def test_each_file_is_named_in_its_header(self):
        prompt = build_grounded_prompt([
            {"text": "Body one.", "title": "services", "url": "https://example.test/services"},
            {"text": "Body two.", "title": "contact", "url": None, "truncated": True},
        ])

        self.assertIn("[Source 1: services - https://example.test/services]", prompt)
        self.assertIn("[Source 2: contact (excerpt)]", prompt)
        self.assertIn("Body one.", prompt)
        self.assertIn("Body two.", prompt)


if __name__ == "__main__":
    unittest.main()
