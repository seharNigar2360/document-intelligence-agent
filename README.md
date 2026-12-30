# Document Intelligence Agent

Upload an invoice, check the extracted details, and ask questions about it in plain English. Every answer comes from the selected invoice and shows its source.

Built with Python, FastAPI, Azure AI and Microsoft Foundry.

![The app showing a list of uploaded invoices, the extracted details of one invoice, and a chat answering questions about it](docs/images/workspace.png)

*All invoices shown are made-up samples.*

## What it does

- **Reads invoices.** Extracts the vendor, customer, dates, totals and line items from PDFs and images.
- **Checks the numbers.** Compares line items with the subtotal, and subtotal, tax and discount with the total. Warns when the extraction is uncertain.
- **Answers questions.** Supports follow-up questions, cites its source, and says when the invoice does not contain the answer.
- **Keeps invoices organised.** Lists what has been uploaded, warns when a filename is already there, and can delete an invoice.

![A notice saying that the chosen file is already uploaded](docs/images/already-uploaded.png)

## How it works

```mermaid
flowchart TD
    A[Invoice PDF or image] --> B[Azure Content Understanding<br/>extracts the fields]
    B --> C[FastAPI<br/>checks the numbers and splits into chunks]
    C --> D[Azure OpenAI<br/>creates embeddings]
    D --> E[(Azure AI Search)]
    Q[Question] --> F[FastAPI<br/>searches the selected invoice only]
    E --> F
    F --> G[Microsoft Foundry agent<br/>writes the answer]
    G --> H[Answer with its source]
```

This is retrieval-augmented generation (RAG): the app finds the relevant invoice content first, and the model answers from that content.

## Problems solved along the way

**Answers could come from the wrong invoice.** The Foundry agent's built-in search tool was told to use only the selected invoice, but it treated that instruction as ordinary search text and returned another invoice's data. Retrieval now happens in the application with a real database filter, so isolation does not depend on the prompt.

**A conversation could carry over to another invoice.** Switching invoices while an answer was loading could attach the old conversation to the new invoice. Each conversation is now tagged with its invoice, and the server rejects a mismatch.

**Incorrect totals passed validation.** The total check was skipped whenever the discount was missing. Each check now reports passed, failed or not checked, and an invoice is valid only if its total was checked.

**Repeat uploads created duplicates.** Document IDs are now based on the filename and contents. The same file replaces itself, and different files that share a name stay separate.

**Long invoices lost information.** Fixed-size chunks cut line items in half. Chunks now follow the structure of the invoice, so every line item stays whole.

## Testing

- **25 offline tests** cover validation, chunking, indexing, conversation isolation and the API, without calling Azure.
- **An 11-question live regression** checks the answers from the real Azure services, and that every source belongs to the selected invoice. All 11 pass. It covers three invoices, so it catches regressions rather than measuring general accuracy.

See the [development notes](docs/development.md) for the evaluation workflow.

## Run it yourself

You need Python 3.12, the Azure CLI, and your own Azure resources:

| Resource | What the app expects |
|---|---|
| Azure Content Understanding | An analyzer named `invoice_intelligence_analyzer_v2` that returns the fields used in [content_understanding_service.py](app/services/content_understanding_service.py) |
| Azure AI Document Intelligence | Used by the extra `/api/documents/analyze`, `layout` and `general` endpoints |
| Azure OpenAI | An embedding model deployment |
| Azure AI Search | An index with the fields `id` (key), `documentName` (filterable), `content`, `documentType`, `pageNumber`, `metadata` and `contentVector` |
| Microsoft Foundry | A prompt agent with **no** search tool attached |

1. Install the packages:

   ```powershell
   git clone https://github.com/seharNigar2360/document-intelligence-agent.git
   cd document-intelligence-agent
   py -3.12 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

2. Create a `.env` file. Git ignores it, so your keys stay on your computer.

   ```text
   AZURE_OPENAI_ENDPOINT=
   AZURE_OPENAI_API_KEY=
   AZURE_OPENAI_EMBEDDING_DEPLOYMENT=
   AZURE_SEARCH_ENDPOINT=
   AZURE_SEARCH_API_KEY=
   AZURE_SEARCH_INDEX=documents-index
   FOUNDRY_PROJECT_ENDPOINT=
   FOUNDRY_AGENT_NAME=DocumentIntelligenceAgent
   AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT=
   AZURE_DOCUMENT_INTELLIGENCE_KEY=
   CONTENTUNDERSTANDING_ENDPOINT=
   CONTENTUNDERSTANDING_KEY=
   ```

3. Sign in to Azure and start the app:

   ```powershell
   az login
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
   ```

4. Open `http://127.0.0.1:8000`.

## Current limits

- There is no login, so anyone who can open the app can see and delete every invoice. Run it locally, or add authentication before deploying it.
- Bank details are not extracted.
- The agent has no calculator tool, so answers that need new calculations should be checked.
- An invoice's details panel is filled in only right after it is uploaded.
