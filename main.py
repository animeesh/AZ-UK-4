import json
import os
import tempfile
from pathlib import Path
from typing import Any, Dict

from fastapi import FastAPI, File, HTTPException, UploadFile

from utils import extract_and_append_to_csv, extract_from_pdf

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CSV_FILE = BASE_DIR / "test.csv"

app = FastAPI(title="AZ-UK-4 PDF Service")


def build_invoice_prompt() -> str:
    invoice_template = {
        "total_amount": "",
        "invoice_date": "",
        "session": "",
    }

    return (
        "Extract the following fields from the PDF content below and fill in this dictionary.\n"
        "Note: session refers to the specific session of the invoice or a small consolidated session of any rows.\n"
        f"JSON template: {json.dumps(invoice_template, indent=2)}\n\n"
        "PDF content:\n"
        "Return only valid JSON matching the template structure.\n"
    )


@app.get("/")
def health_check() -> Dict[str, Any]:
    return {"status": "ok", "service": "AZ-UK-4 PDF claim service"}


@app.get("/health")
def health_check_alias() -> Dict[str, Any]:
    return health_check()


@app.post("/extract/invoice")
async def extract_invoice(file: UploadFile = File(...)) -> Dict[str, Any]:
    if not file.filename:
        raise HTTPException(status_code=400, detail="A PDF filename is required.")

    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    contents = await file.read()
    if not contents:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    temp_pdf = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp_file:
            tmp_file.write(contents)
            temp_pdf = tmp_file.name

        extraction = extract_from_pdf(temp_pdf, build_invoice_prompt())

        csv_file = str(DEFAULT_CSV_FILE)
        extract_and_append_to_csv(extraction, csv_file=csv_file)

        return {
            "status": "success",
            "extraction": extraction,
            "csv_file": csv_file,
        }
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=f"Extraction configuration error: {exc}") from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"PDF extraction failed: {exc}") from exc
    finally:
        if temp_pdf and os.path.exists(temp_pdf):
            os.remove(temp_pdf)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
