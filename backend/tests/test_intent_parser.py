import unittest

from app.services.cypher_generator import generate_cypher
from app.services.intent_parser import extract_intent


class IntentParserTests(unittest.TestCase):
    def test_category_words_are_not_repeated_as_keywords(self):
        cases = [
            ("Find headphones under $30", "headphones"),
            ("Find earbuds under $30", "headphones"),
            ("Find laptops above $300", "computers"),
        ]

        for question, expected_category in cases:
            with self.subTest(question=question):
                intent = extract_intent(question)
                self.assertEqual(intent["category"], expected_category)
                self.assertEqual(intent["keywords"], [])
                _, params = generate_cypher(intent)
                self.assertNotIn("keyword", params)

    def test_descriptive_keywords_are_preserved(self):
        cases = [
            ("Show wireless headphones under $50", "wireless"),
            ("Find mechanical keyboards under $100", "mechanical"),
        ]

        for question, expected_keyword in cases:
            with self.subTest(question=question):
                intent = extract_intent(question)
                self.assertEqual(intent["keywords"], [expected_keyword])
                _, params = generate_cypher(intent)
                self.assertEqual(params["keyword"], expected_keyword)

    def test_feature_filter_is_preserved(self):
        intent = extract_intent("Find noise cancelling headphones under $100")
        self.assertEqual(intent["category"], "headphones")
        self.assertEqual(intent["keywords"], [])
        self.assertTrue(intent["required_text_terms"])


if __name__ == "__main__":
    unittest.main()
