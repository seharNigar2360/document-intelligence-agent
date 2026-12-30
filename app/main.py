from pathlib import Path

from fastapi import FastAPI, UploadFile, File, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.services.chunking_service import create_invoice_chunks
from app.services.document_service import (
    analyze_document_layout,
    analyze_general_document,
    analyze_invoice
)

from app.services.content_understanding_service import (
    analyze_invoice_with_content_understanding
)

from app.models.invoice import IndexedInvoice, ProcessedInvoice

app = FastAPI(
    title="Document Intelligence Agent",
    description="AI-powered document analysis API",
    version="1.0.0"
)

from app.services.search_service import (
    create_document_id,
    delete_document,
    index_document,
    list_indexed_invoices
)
from app.services.foundry_agent_service import (
    ConversationMismatchError,
    ask_foundry_agent
)

# The Azure clients block while they wait, so endpoints that use them are plain
# "def" functions. FastAPI runs those in a thread pool.
web_directory = Path(__file__).resolve().parent / "web"
app.mount("/static", StaticFiles(directory=web_directory), name="static")


@app.get("/")
def root():
    return FileResponse(web_directory / "index.html")


@app.post("/api/documents/analyze")
def analyze_document(file: UploadFile = File(...)):
    try:
        file_bytes = file.file.read()
        return analyze_invoice(file_bytes)
    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error))


@app.get("/api/documents")
def get_indexed_documents():
    try:
        invoices = list_indexed_invoices()
        return {
            "documents": [invoice["document_name"] for invoice in invoices],
            "invoices": invoices
        }
    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error))


# The name is a query parameter because filenames can contain any character.
@app.delete("/api/documents")
def delete_indexed_document(document_name: str = Query(min_length=1)):
    try:
        deleted_chunks = delete_document(document_name)
    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error))

    if not deleted_chunks:
        raise HTTPException(status_code=404, detail="Invoice not found.")

    return {"document_name": document_name, "deleted_chunks": deleted_chunks}


@app.post("/api/documents/layout")
def analyze_layout(file: UploadFile = File(...)):
    try:
        file_bytes = file.file.read()
        return analyze_document_layout(file_bytes)
    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error))


@app.post("/api/documents/general")
def analyze_general_document_endpoint(file: UploadFile = File(...)):
    try:
        file_bytes = file.file.read()
        return analyze_general_document(file_bytes)
    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error))

@app.post(
    "/api/documents/analyze-foundry",
    response_model=IndexedInvoice
)
def analyze_invoice_foundry(file: UploadFile = File(...)):

    try:
        file_bytes = file.file.read()

        # 1. Analyze the actual invoice
        result = analyze_invoice_with_content_understanding(
            file_bytes
        )

        # 2. Validate the structured invoice result
        processed_invoice = ProcessedInvoice.model_validate(result)

        # 3. Index the structured result as searchable text
        filename = file.filename or "invoice"
        document_id = create_document_id(filename, file_bytes)
        document_name = index_document(
            document_id=document_id,
            filename=filename,
            chunks=create_invoice_chunks(processed_invoice.model_dump()),
            document_type="invoice"
        )

        # 4. Return the extracted invoice and the name to ask about it with
        return IndexedInvoice(
            **processed_invoice.model_dump(),
            document_id=document_id,
            document_name=document_name
        )

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )

class QuestionRequest(BaseModel):
    question: str
    conversation_id: str | None = None
    document_name: str | None = None


@app.post("/api/ask")
def ask_question(request: QuestionRequest):
    try:
        result = ask_foundry_agent(
            request.question,
            request.conversation_id,
            request.document_name
        )
        result["document_name"] = request.document_name
        return result
    except ConversationMismatchError as error:
        raise HTTPException(status_code=409, detail=str(error))
    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error))
