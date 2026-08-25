import asyncio
import os
import tempfile
from pathlib import Path
from typing import Any, Dict

from fastapi import FastAPI, File, HTTPException, UploadFile

from utils import extract_and_append_to_csv, extract_from_pdf

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CSV_FILE = BASE_DIR / "test.csv"
REQUEST_TIMEOUT_SECONDS = 30

app = FastAPI(title="AZ-UK-4 PDF Service")


def build_invoice_prompt() -> str:
    case2_dict = {
        "total_amount": " ",
        "invoice_date": " ",
        "session": " ",
    }
    return (
        "Extract the following fields from the PDF content below and fill in this dictionary:\n"
        "Note: session refers to the specific session of the invoice or small consolidated session of any rows.\n"
        f"{case2_dict}\n\n"
        "PDF content:\n"
        "give the response in the JSON format as shown in the template.\n"
    )


def process_invoice_pdf(temp_pdf: str) -> Dict[str, Any]:
    extraction = extract_from_pdf(temp_pdf, build_invoice_prompt())
    csv_file = str(DEFAULT_CSV_FILE)
    extract_and_append_to_csv(extraction, csv_file=csv_file)
    return extraction


@app.get("/")
def health_check() -> Dict[str, Any]:
    return {"status": "ok", "service": "AZ-UK-4 PDF claim service"}


@app.post("/extract/invoice")
async def extract_invoice(file: UploadFile = File(...)) -> Dict[str, Any]:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    contents = await file.read()
    if not contents:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    temp_pdf = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp_file:
            tmp_file.write(contents)
            temp_pdf = tmp_file.name

        extraction = await asyncio.wait_for(
            asyncio.to_thread(process_invoice_pdf, temp_pdf),
            timeout=REQUEST_TIMEOUT_SECONDS,
        )

        return {
            "status": "success",
            "extraction": extraction,
            "csv_file": str(DEFAULT_CSV_FILE),
        }
    except asyncio.TimeoutError as exc:
        raise HTTPException(
            status_code=504,
            detail=f"PDF extraction timed out after {REQUEST_TIMEOUT_SECONDS} seconds.",
        ) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"PDF extraction failed: {exc}") from exc
    finally:
        if temp_pdf and os.path.exists(temp_pdf):
            os.remove(temp_pdf)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, timeout_keep_alive=30, reload=True)
