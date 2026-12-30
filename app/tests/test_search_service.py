import unittest
from unittest.mock import patch

from app.services.search_service import search_documents


class SearchServiceTests(unittest.TestCase):
    @patch("app.services.search_service.search_client.search")
    @patch("app.services.search_service.generate_embedding")
    def test_escapes_apostrophes_in_document_filter(
        self,
        generate_embedding,
        search
    ):
        generate_embedding.return_value = [0.1, 0.2]
        search.return_value = []

        search_documents(
            "What is the total?",
            document_name="O'Brien invoice.pdf"
        )

        self.assertEqual(
            search.call_args.kwargs["filter"],
            "documentName eq 'O''Brien invoice.pdf'"
        )


if __name__ == "__main__":
    unittest.main()