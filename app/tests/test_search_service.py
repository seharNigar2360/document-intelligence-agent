import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.services.search_service import (
    build_document_filter,
    create_document_id,
    index_document,
    search_documents
)


class FakeSearchClient:
    def __init__(self):
        self.documents = {}

    def search(self, search_text, filter, select):
        return [
            document
            for document in self.documents.values()
            if build_document_filter(document["documentName"]) == filter
        ]

    def upload_documents(self, documents):
        self.documents.update({
            document["id"]: document for document in documents
        })
        return [SimpleNamespace(succeeded=True) for _ in documents]

    def delete_documents(self, documents):
        for document in documents:
            del self.documents[document["id"]]


@patch(
    "app.services.search_service.generate_embedding", return_value=[0.1]
)
class IndexDocumentTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeSearchClient()
        patcher = patch(
            "app.services.search_service.search_client", self.client
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def upload(self, file_bytes, chunks):
        return index_document(
            create_document_id("invoice.pdf", file_bytes),
            "invoice.pdf",
            chunks,
            "invoice"
        )

    def contents(self, document_name):
        return sorted(
            document["content"]
            for document in self.client.documents.values()
            if document["documentName"] == document_name
        )

    def test_uploading_the_same_file_again_replaces_it(self, _):
        self.upload(b"one", ["a", "b", "c"])
        name = self.upload(b"one", ["a2", "b2"])

        self.assertEqual(name, "invoice.pdf")
        self.assertEqual(self.contents(name), ["a2", "b2"])
        self.assertEqual(len(self.client.documents), 2)

    def test_different_files_with_the_same_name_stay_separate(self, _):
        first = self.upload(b"one", ["first"])
        second = self.upload(b"two", ["second"])

        self.assertNotEqual(first, second)
        self.assertTrue(second.endswith(".pdf"))
        self.assertEqual(self.contents(first), ["first"])
        self.assertEqual(self.contents(second), ["second"])
        self.assertEqual(self.upload(b"two", ["second"]), second)
        self.assertEqual(len(self.client.documents), 2)

    def test_does_not_replace_documents_indexed_before_file_ids(self, _):
        self.client.documents["old"] = {
            "id": "old",
            "documentName": "invoice.pdf",
            "content": "old",
            "metadata": json.dumps({"document_id": "random-id"})
        }

        name = self.upload(b"one", ["new"])

        self.assertNotEqual(name, "invoice.pdf")
        self.assertEqual(self.contents("invoice.pdf"), ["old"])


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

        self.assertEqual(search.call_args.kwargs["top"], 50)
        self.assertEqual(
            search.call_args.kwargs["vector_queries"][0].k_nearest_neighbors,
            50
        )


if __name__ == "__main__":
    unittest.main()
