import unittest
from unittest.mock import patch

from app.services.foundry_agent_service import (
    ConversationMismatchError,
    ask_foundry_agent,
    get_document_key
)


class FakeConversations:
    def __init__(self):
        self.created = False
        self.retrieved_id = None
        self.metadata = None

    def create(self, metadata):
        self.created = True
        self.metadata = metadata
        return type("Conversation", (), {"id": "conversation-1"})()

    def retrieve(self, conversation_id):
        self.retrieved_id = conversation_id
        return type(
            "Conversation",
            (),
            {"id": conversation_id, "metadata": self.metadata}
        )()


class FakeResponses:
    def __init__(self):
        self.input = None

    def create(self, conversation, input):
        self.input = input
        return type(
            "Response",
            (),
            {"output_text": "GBP 2,100 [Source 1]"}
        )()


class FakeFoundryClient:
    def __init__(self):
        self.conversations = FakeConversations()
        self.responses = FakeResponses()


class FoundryAgentServiceTests(unittest.TestCase):
    @patch("app.services.foundry_agent_service.search_documents")
    @patch("app.services.foundry_agent_service.get_foundry_openai_client")
    def test_uses_filtered_documents_as_the_only_agent_context(
        self,
        get_foundry_openai_client,
        search_documents
    ):
        foundry_client = FakeFoundryClient()
        get_foundry_openai_client.return_value = foundry_client
        search_documents.return_value = [{
            "documentName": "selected-invoice.pdf",
            "pageNumber": 1,
            "metadata": '{"chunk_index": 2}',
            "score": 0.9,
            "content": "Outstanding balance: GBP 2,100"
        }]

        result = ask_foundry_agent(
            "What is the outstanding balance?",
            document_name="selected-invoice.pdf"
        )

        search_documents.assert_called_once_with(
            "What is the outstanding balance?",
            document_name="selected-invoice.pdf"
        )
        agent_input = foundry_client.responses.input[0]["content"]
        self.assertIn("selected-invoice.pdf", agent_input)
        self.assertIn("Outstanding balance: GBP 2,100", agent_input)
        self.assertEqual(result["sources"], [{
            "source": 1,
            "documentName": "selected-invoice.pdf",
            "pageNumber": 1,
            "chunkIndex": 2,
            "score": 0.9
        }])

    @patch("app.services.foundry_agent_service.search_documents")
    @patch("app.services.foundry_agent_service.get_foundry_openai_client")
    def test_continues_the_supplied_foundry_conversation(
        self,
        get_foundry_openai_client,
        search_documents
    ):
        foundry_client = FakeFoundryClient()
        get_foundry_openai_client.return_value = foundry_client
        search_documents.return_value = []
        foundry_client.conversations.metadata = {
            "document_key": get_document_key("selected-invoice.pdf")
        }

        result = ask_foundry_agent(
            "What was the total?",
            conversation_id="conversation-existing",
            document_name="selected-invoice.pdf"
        )

        self.assertFalse(foundry_client.conversations.created)
        self.assertEqual(
            foundry_client.conversations.retrieved_id,
            "conversation-existing"
        )
        self.assertEqual(result["conversation_id"], "conversation-existing")

    @patch("app.services.foundry_agent_service.search_documents")
    @patch("app.services.foundry_agent_service.get_foundry_openai_client")
    def test_rejects_a_conversation_from_another_document(
        self,
        get_foundry_openai_client,
        search_documents
    ):
        foundry_client = FakeFoundryClient()
        get_foundry_openai_client.return_value = foundry_client

        for metadata in (
            None,
            {"document_key": get_document_key("other-invoice.pdf")}
        ):
            foundry_client.conversations.metadata = metadata

            with self.assertRaises(ConversationMismatchError):
                ask_foundry_agent(
                    "What was the total?",
                    conversation_id="conversation-existing",
                    document_name="selected-invoice.pdf"
                )

        self.assertIsNone(foundry_client.responses.input)


if __name__ == "__main__":
    unittest.main()
