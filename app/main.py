from pathlib import Path

from fastapi import FastAPI, UploadFile, File, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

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

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
SUPPORTED_FILE_SIGNATURES = (
    b"%PDF-",
    b"\xff\xd8\xff",  # JPEG
    b"\x89PNG\r\n\x1a\n",
    b"II*\x00",  # TIFF
    b"MM\x00*",  # TIFF
    b"BM"
)


@app.exception_handler(Exception)
def handle_unexpected_error(request: Request, error: Exception):
    # The full error still goes to the server log. It can contain service
    # addresses and other internal details, so it is not sent to the browser.
    return JSONResponse(
        status_code=500,
        content={"detail": "Something went wrong. Please try again."}
    )


def read_upload(file: UploadFile):
    file_bytes = file.file.read(MAX_UPLOAD_BYTES + 1)

    if len(file_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail="The file is too large. The limit is 10 MB."
        )

    if not file_bytes.startswith(SUPPORTED_FILE_SIGNATURES):
        raise HTTPException(
            status_code=415,
            detail="Please upload a PDF, JPEG, PNG, TIFF or BMP file."
        )

    return file_bytes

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
    return analyze_invoice(read_upload(file))


@app.get("/api/documents")
def get_indexed_documents():
    invoices = list_indexed_invoices()
    return {
        "documents": [invoice["document_name"] for invoice in invoices],
        "invoices": invoices
    }


# The name is a query parameter because filenames can contain any character.
@app.delete("/api/documents")
def delete_indexed_document(document_name: str = Query(min_length=1)):
    deleted_chunks = delete_document(document_name)

    if not deleted_chunks:
        raise HTTPException(status_code=404, detail="Invoice not found.")

    return {"document_name": document_name, "deleted_chunks": deleted_chunks}


@app.post("/api/documents/layout")
def analyze_layout(file: UploadFile = File(...)):
    return analyze_document_layout(read_upload(file))


@app.post("/api/documents/general")
def analyze_general_document_endpoint(file: UploadFile = File(...)):
    return analyze_general_document(read_upload(file))

@app.post(
    "/api/documents/analyze-foundry",
    response_model=IndexedInvoice
)
def analyze_invoice_foundry(file: UploadFile = File(...)):
    file_bytes = read_upload(file)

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


class QuestionRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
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
