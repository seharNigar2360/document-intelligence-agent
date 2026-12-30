import os
import json

from azure.ai.projects import AIProjectClient
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv

from app.services.search_service import search_documents


load_dotenv()


FOUNDRY_PROJECT_ENDPOINT = os.getenv("FOUNDRY_PROJECT_ENDPOINT")
FOUNDRY_AGENT_NAME = os.getenv(
    "FOUNDRY_AGENT_NAME",
    "DocumentIntelligenceAgent"
)
FOUNDRY_AGENT_VERSION = os.getenv("FOUNDRY_AGENT_VERSION", "2")


def get_foundry_openai_client():
    if not FOUNDRY_PROJECT_ENDPOINT:
        raise RuntimeError("FOUNDRY_PROJECT_ENDPOINT is not configured.")

    project_client = AIProjectClient(
        endpoint=FOUNDRY_PROJECT_ENDPOINT,
        credential=DefaultAzureCredential(),
        allow_preview=True
    )

    return project_client.get_openai_client(
        agent_name=FOUNDRY_AGENT_NAME
    )


def build_retrieval_context(documents: list[dict]):
    context_parts = []
    sources = []

    for source_number, document in enumerate(documents, start=1):
        try:
            metadata = json.loads(document["metadata"])
        except (KeyError, TypeError, json.JSONDecodeError):
            metadata = {}

        sources.append({
            "source": source_number,
            "documentName": document["documentName"],
            "pageNumber": document["pageNumber"],
            "chunkIndex": metadata.get("chunk_index"),
            "score": document["score"]
        })
        context_parts.append(
            f"[Source {source_number}]\n"
            f"Document: {document['documentName']}\n"
            f"Page: {document['pageNumber']}\n"
            f"Chunk: {metadata.get('chunk_index')}\n"
            f"Content:\n{document['content']}"
        )

    return "\n\n".join(context_parts), sources


def ask_foundry_agent(
    question: str,
    conversation_id: str | None = None,
    document_name: str | None = None,
    include_retrieval_context: bool = False
):
    client = get_foundry_openai_client()

    documents = search_documents(
        question,
        document_name=document_name
    )
    retrieval_context, sources = build_retrieval_context(documents)

    if conversation_id:
        conversation = client.conversations.retrieve(conversation_id)
    else:
        conversation = client.conversations.create()

    response = client.responses.create(
        conversation=conversation.id,
        input=[{
            "role": "user",
            "content": (
                f"Selected document: {document_name or 'None'}\n"
                "Use only the retrieved document context below to answer. "
                "Do not use any other document knowledge or retrieval tool. "
                "If the answer is not in the context, say it is not "
                "available. Cite supporting statements using [Source X].\n\n"
                f"Retrieved document context:\n{retrieval_context or 'None'}"
                f"\n\nQuestion: {question}"
            )
        }]
    )

    result = {
        "answer": response.output_text,
        "sources": sources,
        "conversation_id": conversation.id
    }

    if include_retrieval_context:
        result["retrieval_context"] = retrieval_context

    return result