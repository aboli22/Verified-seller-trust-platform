from django.test import SimpleTestCase

from apps.activity.identifiers import ALPHABET, generate_identifier, parse_identifier


class IdentifierTests(SimpleTestCase):
    def test_generate_and_parse(self):
        ident = generate_identifier()
        self.assertRegex(ident, r"^ACT-[0-9A-HJKMNP-TV-Z]{10}-[0-9A-HJKMNP-TV-Z]$")
        self.assertEqual(parse_identifier(ident), ident)
        self.assertEqual(parse_identifier("  " + ident.lower() + " "), ident)

    def test_single_char_typo_is_detected(self):
        ident = generate_identifier()
        body = ident[4:14]
        for i in range(10):
            other = ALPHABET[(ALPHABET.index(body[i]) + 1) % 32]
            mutated = f"ACT-{body[:i]}{other}{body[i + 1:]}-{ident[-1]}"
            self.assertIsNone(parse_identifier(mutated), mutated)

    def test_garbage_rejected(self):
        for bad in [None, "", "ACT-", "ACT-0000000000-1", "XYZ-ABCDEFGHJK-0", "ACT-ABCDEFGHIJ-0", "ACT-12345-6", "'; DROP TABLE--"]:
            self.assertIsNone(parse_identifier(bad), bad)

    def test_unique_and_random(self):
        seen = {generate_identifier() for _ in range(2000)}
        self.assertEqual(len(seen), 2000)
