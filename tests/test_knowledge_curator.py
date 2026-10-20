import tempfile
import unittest
from pathlib import Path

import knowledge_curator as curator


class KnowledgeCuratorTests(unittest.TestCase):
    def test_ingest_creates_reciprocal_obsidian_links_and_searchable_cards(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            raw = root / "raw"
            wiki = root / "wiki"
            raw.mkdir()
            (raw / "gemini_api.md").write_text(
                "# Gemini API\n\n## Especificação técnica\nUsa Gemini para geração.\n",
                encoding="utf-8",
            )
            (raw / "gemini_client.py").write_text(
                "# Gemini API\nclient = create_gemini_client()\n", encoding="utf-8"
            )
            (raw / "architecture.md").write_text(
                "# Architecture\n\nOverview.\n\nA rarecomet retrieval invariant.\n",
                encoding="utf-8",
            )

            processed, skipped = curator.ingest(raw, wiki)

            self.assertEqual((processed, skipped), (3, 0))
            first = (wiki / "gemini-api.md").read_text(encoding="utf-8")
            second = (wiki / "gemini-client.md").read_text(encoding="utf-8")
            self.assertTrue(first.startswith("---\n"))
            self.assertIn("[[gemini-client]]", first)
            self.assertIn("[[gemini-api]]", second)
            self.assertIn("data_criacao:", first)
            self.assertIn("## Análise de especificação técnica", first)
            self.assertEqual(curator.validate(wiki), 0)
            self.assertEqual(curator.search(wiki, "Gemini"), 2)
            retrieved = curator.retrieve("Gemini", wiki_path=wiki, limit=1)
            self.assertEqual(len(retrieved), 1)
            self.assertIn("gemini-", retrieved[0])
            source_match = curator.retrieve("rarecomet", wiki_path=wiki, limit=1)
            self.assertEqual(len(source_match), 1)
            self.assertIn("rarecomet", source_match[0])

    def test_ingest_redacts_credentials_and_marks_card_for_review(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            raw = root / "raw"
            wiki = root / "wiki"
            raw.mkdir()
            (raw / "config.py").write_text(
                'api_key = "supersecretvalue123"\n', encoding="utf-8"
            )

            curator.ingest(raw, wiki)
            card = (wiki / "config.md").read_text(encoding="utf-8")

            self.assertNotIn("supersecretvalue123", card)
            self.assertIn("[REDACTED]", card)
            self.assertIn("status: revisar", card)
            self.assertIn("possible-credential", card)
            self.assertEqual(curator.validate(wiki), 0)

    def test_ingest_refuses_to_overwrite_unmanaged_note(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            raw = root / "raw"
            wiki = root / "wiki"
            raw.mkdir()
            wiki.mkdir()
            (raw / "note.txt").write_text("Knowledge note.", encoding="utf-8")
            (wiki / "note.md").write_text("# My manual note\n", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "nota não gerenciada"):
                curator.ingest(raw, wiki)
            self.assertEqual(
                (wiki / "note.md").read_text(encoding="utf-8"), "# My manual note\n"
            )

    def test_static_security_findings_are_recorded_without_source_secrets(self):
        safe, findings = curator._sanitize(
            'password = "do-not-copy-this-secret"\n'
            "eval(user_input)\n"
            "requests.get('http://example.test')\n"
        )

        self.assertNotIn("do-not-copy-this-secret", safe)
        self.assertEqual(
            {finding.rule for finding in findings},
            {"possible-credential", "dynamic-eval", "insecure-http"},
        )

    def test_private_key_block_is_removed_entirely(self):
        safe, findings = curator._sanitize(
            "before\n"
            "-----BEGIN PRIVATE KEY-----\n"
            "private-key-material-not-for-output\n"
            "-----END PRIVATE KEY-----\n"
            "after\n"
        )

        self.assertNotIn("private-key-material-not-for-output", safe)
        self.assertIn("[REDACTED: private key]", safe)
        self.assertEqual([finding.rule for finding in findings], ["possible-credential"])

    def test_validator_rejects_non_reciprocal_links(self):
        with tempfile.TemporaryDirectory() as temporary:
            wiki = Path(temporary)
            one = curator.SourceDocument("one.txt", "one", "One", "body", ["topic"], "IA")
            two = curator.SourceDocument("two.txt", "two", "Two", "body", ["other"], "IA")
            one.connections = ["two"]
            curator._write_card(wiki, one)
            curator._write_card(wiki, two)

            self.assertEqual(curator.validate(wiki), 1)


if __name__ == "__main__":
    unittest.main()
