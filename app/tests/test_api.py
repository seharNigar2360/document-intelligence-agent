import threading
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.services.foundry_agent_service import ConversationMismatchError


EXTRACTED = {
    "invoice": {"invoice_number": "INV-1", "total": 10},
    "confidence": {},
    "validation": {
        "is_valid": False,
        "subtotal_matches_items": None,
        "total_matches_calculation": None
    }
}


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    @patch("app.main.index_document", return_value="invoice (abc).pdf")
    @patch(
        "app.main.analyze_invoice_with_content_understanding",
        return_value=EXTRACTED
    )
    def test_upload_returns_the_indexed_document_name(
        self, analyze, index_document
    ):
        response = self.client.post(
            "/api/documents/analyze-foundry",
            files={"file": ("invoice.pdf", b"%PDF-content")}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["document_name"], "invoice (abc).pdf"
        )
        analyze.assert_called_once_with(b"%PDF-content")
        index_document.assert_called_once()

    @patch("app.main.MAX_UPLOAD_BYTES", 20)
    @patch("app.main.analyze_invoice_with_content_understanding")
    def test_rejects_large_and_unsupported_files(self, analyze):
        for content, expected_status in (
            (b"%PDF-" + b"x" * 16, 413),
            (b"<html></html>", 415),
            (b"", 415)
        ):
            response = self.client.post(
                "/api/documents/analyze-foundry",
                files={"file": ("invoice.pdf", content)}
            )
            self.assertEqual(response.status_code, expected_status)

        analyze.assert_not_called()

    def test_errors_do_not_reveal_internal_details(self):
        client = TestClient(app, raise_server_exceptions=False)

        with patch(
            "app.main.ask_foundry_agent",
            side_effect=RuntimeError("https://internal.example secret")
        ):
            response = client.post("/api/ask", json={"question": "Total?"})

        self.assertEqual(response.status_code, 500)
        self.assertNotIn("internal", response.text)

    def test_rejects_empty_and_very_long_questions(self):
        with patch("app.main.ask_foundry_agent") as ask:
            for question in ("", "x" * 2001):
                response = self.client.post(
                    "/api/ask", json={"question": question}
                )
                self.assertEqual(response.status_code, 422)

        ask.assert_not_called()

    @patch(
        "app.main.ask_foundry_agent",
        side_effect=ConversationMismatchError("different document")
    )
    def test_conversation_mismatch_is_a_conflict(self, _):
        response = self.client.post("/api/ask", json={"question": "Total?"})

        self.assertEqual(response.status_code, 409)

    @patch(
        "app.main.list_indexed_invoices",
        return_value=[{"document_name": "a.pdf", "vendor": "Shop"}]
    )
    def test_lists_uploaded_invoices(self, _):
        self.assertEqual(self.client.get("/api/documents").json(), {
            "documents": ["a.pdf"],
            "invoices": [{"document_name": "a.pdf", "vendor": "Shop"}]
        })

    @patch("app.main.delete_document", side_effect=[2, 0])
    def test_deletes_a_document_by_exact_name(self, delete_document):
        name = "a/b & c's #1.pdf"

        for expected_status in (200, 404):
            response = self.client.delete(
                "/api/documents", params={"document_name": name}
            )
            self.assertEqual(response.status_code, expected_status)
            delete_document.assert_called_with(name)

    def test_delete_requires_a_document_name(self):
        with patch("app.main.delete_document") as delete_document:
            for url in ("/api/documents", "/api/documents?document_name="):
                self.assertEqual(self.client.delete(url).status_code, 422)

        delete_document.assert_not_called()

    def test_questions_are_answered_at_the_same_time(self):
        # Each answer waits for the other, so this fails if requests queue.
        barrier = threading.Barrier(2, timeout=5)

        def answer(*_):
            barrier.wait()
            return {"answer": "ok", "sources": [], "conversation_id": "c"}

        statuses = []

        def ask():
            statuses.append(self.client.post(
                "/api/ask", json={"question": "Total?"}
            ).status_code)

        with patch("app.main.ask_foundry_agent", side_effect=answer), \
                self.client:
            threads = [threading.Thread(target=ask) for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()

        self.assertEqual(statuses, [200, 200])


if __name__ == "__main__":
    unittest.main()
