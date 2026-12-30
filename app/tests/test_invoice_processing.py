import json
import unittest

from app.services.chunking_service import create_invoice_chunks
from app.services.content_understanding_service import (
    build_invoice_data,
    normalize_currency,
    validate_invoice
)


def validate(**fields):
    return validate_invoice(build_invoice_data({
        name: {"value": value, "confidence": 0.9}
        for name, value in fields.items()
    }))


class ValidationTests(unittest.TestCase):
    def test_empty_extraction_is_not_valid(self):
        result = validate()

        self.assertFalse(result["is_valid"])
        self.assertIsNone(result["total_matches_calculation"])
        self.assertIn("Total is missing.", result["warnings"])

    def test_wrong_total_is_caught_when_discount_is_missing(self):
        result = validate(subtotal=100, tax_amount=20, total_amount=999)

        self.assertFalse(result["is_valid"])
        self.assertIs(result["total_matches_calculation"], False)

    def test_correct_invoice_is_valid(self):
        result = validate(
            subtotal=100,
            tax_amount=20,
            discount_amount=5,
            total_amount=115,
            line_items=[{"amount": 60}, {"amount": 40}]
        )

        self.assertTrue(result["is_valid"])
        self.assertEqual(result["warnings"], [])

    def test_line_items_that_do_not_match_subtotal(self):
        result = validate(
            subtotal=100, total_amount=100, line_items=[{"amount": 60}]
        )

        self.assertFalse(result["is_valid"])
        self.assertIs(result["subtotal_matches_items"], False)

    def test_incomplete_line_items_do_not_crash(self):
        result = validate(
            subtotal=100,
            total_amount=100,
            line_items=[None, {"description": "Item", "amount": None}]
        )

        self.assertTrue(result["is_valid"])
        self.assertIsNone(result["subtotal_matches_items"])
        self.assertEqual(len(result["warnings"]), 1)


class CurrencyTests(unittest.TestCase):
    def test_normalizes_common_currency_text(self):
        for text, expected in {
            "\u00a3": "GBP", "Pounds": "GBP", "US$": "USD",
            " eur ": "EUR", "": None, " ": None, None: None
        }.items():
            self.assertEqual(normalize_currency(text), expected)


class ChunkingTests(unittest.TestCase):
    def test_keeps_every_line_item_whole(self):
        items = [
            {"description": f"Item {number}", "amount": number}
            for number in range(200)
        ]
        chunks = [
            json.loads(chunk)
            for chunk in create_invoice_chunks({
                "invoice": {"invoice_number": "INV-1", "line_items": items},
                "validation": {"warnings": ["Check total"]}
            })
        ]

        self.assertEqual(chunks[0]["invoice"]["line_item_count"], 200)
        self.assertEqual(
            chunks[0]["validation"]["warnings"], ["Check total"]
        )
        self.assertGreater(len(chunks), 2)
        self.assertEqual(
            [item for chunk in chunks[1:] for item in chunk["line_items"]],
            items
        )
        self.assertTrue(
            chunks[-1]["line_item_numbers"].endswith("-200 of 200")
        )


if __name__ == "__main__":
    unittest.main()
