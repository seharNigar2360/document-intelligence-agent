# Development Notes

Back to the [README](../README.md).

## Retrieval

The application owns document retrieval. For each question it queries the existing Azure AI Search `documents-index` with the selected filename using the real Azure AI Search filter:

```text
documentName eq '<selected filename>'
```

Document names in the index are unique. Uploading the same file again replaces
its chunks. A different file with a filename already in use is stored as
`name (<id>).ext`, and the upload response returns that `document_name`.

Only those filtered chunks are supplied to the Foundry agent as answer context. Foundry provides answer generation and conversation memory. The Foundry Azure AI Search tool must remain removed from `DocumentIntelligenceAgent`; it does not enforce the selected-document filter.

## Validation

Run the offline tests, which do not call Azure:

```powershell
.\.venv\Scripts\python.exe -m unittest app.tests.test_foundry_agent_service app.tests.test_search_service app.tests.test_invoice_processing app.tests.test_api
```

Run the live regression against Azure AI Search and Foundry:

```powershell
.\.venv\Scripts\python.exe -m app.tests.test_foundry_regression
```

The live regression verifies expected invoice facts and requires every returned source to belong to the selected document.

## Application Evaluation

Run the application-level evaluation after changes to prompts, models, retrieval, or citations:

```powershell
.\.venv\Scripts\python.exe -m app.tests.run_foundry_evaluation
```

The command writes two timestamped artifacts under `evals/results/`:

- `invoice-regression-v1-*.json`: per-case answers, citations, pass/fail data, and total duration.
- `foundry-invoice-evaluation-v1-*.jsonl`: Foundry-compatible evaluation data with `query`, `response`, filtered `context`, and `ground_truth`.

## Foundry Quality Evaluation

In the Microsoft Foundry **Evaluations** page, create a **Dataset** evaluation using the generated `foundry-invoice-evaluation-v1-*.jsonl` file.

1. Select **Individual turns**.
2. Select `gpt-5` as the judge model.
3. Select **Groundedness**, **Relevance**, **Similarity**, and **Response completeness**.
4. Submit the evaluation and compare its scores with the established baseline.

Do not create an agent-target evaluation that calls `DocumentIntelligenceAgent` directly. The agent has no Search tool by design; Foundry quality evaluation must assess the application-captured response and filtered context. The application regression is the authoritative selected-document-isolation check.

## Deleting Invoices

The delete button removes the selected invoice's chunks from Azure AI Search
after a confirmation. This cannot be undone. It does not delete Foundry
conversations about that invoice.

## Conversation Lifecycle

The browser stores only the active Foundry `conversation_id`. Sending another
question for the same selected invoice continues that conversation.

- **New conversation** discards the local conversation ID. The next question
  creates a new Foundry conversation.
- **Selecting a different document** discards the local conversation ID before
  sending any question for that document. This prevents prior conversation
  context from crossing document boundaries.
- **Uploading and selecting a new invoice** also starts a new conversation.

Each Foundry conversation is tagged with its document. The API returns `409` if
a conversation is continued with a different document.

The application does not persist conversation IDs or message history locally.
Foundry retention and deletion are governed by the configured Foundry project
policy; discarded conversation IDs are no longer reachable through this UI.

## Current Scope

The legacy direct Responses API path contained a calculator tool. The current
Foundry prompt-agent path does not expose that tool because Foundry prompt-agent
invocations reject application-supplied function tools. Calculation questions
are deferred until a hosted Foundry agent with an application-controlled
calculator tool is introduced.

Before production use, confirm the Foundry project's conversation retention and
deletion policy with the resource owner. Record the approved duration and
deletion process here; this application does not delete Foundry conversations.
