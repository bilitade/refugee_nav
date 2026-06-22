# app/mcp_servers/document_checklist/server.py

import asyncio
import json
import os
import pathlib

import mcp.types as types
from google import genai
from google.genai import types as genai_types
from mcp.server import Server
from mcp.server.stdio import stdio_server

app = Server("document-checklist")

DATA_PATH = pathlib.Path(__file__).parent / "data" / "checklists.json"
DATA = json.loads(DATA_PATH.read_text())

_genai_client: genai.Client | None = None

def _get_client() -> genai.Client | None:
    api_key = os.environ.get("GOOGLE_API_KEY", "")
    if not api_key:
        return None
    global _genai_client
    if _genai_client is None:
        _genai_client = genai.Client(api_key=api_key)
    return _genai_client

@app.list_tools()
async def list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name="generate_checklist",
            description=(
                "Generates a personalized document checklist for a specific "
                "UNHCR procedure based on the refugee's situation."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "procedure_type": {"type": "string"},
                    "nationality":    {"type": "string"},
                    "family_size":    {"type": "integer"},
                    "has_unhcr_card": {"type": "boolean"},
                    "language":       {"type": "string",
                                      "description": "ISO 639-1 code, e.g. 'so' for Somali"}
                },
                "required": ["procedure_type"]
            }
        ),
        types.Tool(
            name="read_document",
            description=(
                "Reads an uploaded document image or PDF and identifies: "
                "document type, key fields (name, date, case number), "
                "expiry status, and whether it is valid for the stated procedure."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "image_base64": {
                        "type": "string",
                        "description": "Base64-encoded image of the document"
                    },
                    "procedure_context": {
                        "type": "string",
                        "description": "Which procedure this document is being checked for"
                    }
                },
                "required": ["image_base64"]
            }
        )
    ]

@app.call_tool()
async def call_tool(name: str, arguments: dict):
    if name == "generate_checklist":
        proc    = arguments["procedure_type"]
        arguments.get("nationality", "")
        size    = arguments.get("family_size", 1)
        has_card = arguments.get("has_unhcr_card", False)
        lang    = arguments.get("language", "en")

        base_checklist = DATA["checklists"].get(proc, DATA["checklists"]["default"])
        items = list(base_checklist["required_documents"])

        # Adjust for family size
        if size > 1:
            items.extend(base_checklist.get("family_additions", []))

        # Remove items they already have
        if has_card:
            items = [i for i in items if "registration" not in i.lower()]

        result = {
            "procedure": proc,
            "checklist": items,
            "notes": base_checklist.get("notes", []),
            "deadline": base_checklist.get("typical_timeline", ""),
            "language": lang
        }
        return [types.TextContent(type="text",
            text=json.dumps(result, indent=2, ensure_ascii=False))]

    elif name == "read_document":
        img_b64  = arguments["image_base64"]
        context  = arguments.get("procedure_context", "")

        client = _get_client()
        if not client:
            return [types.TextContent(type="text", text=json.dumps({
                "document_type": "Unknown (API key not set)",
                "name_on_document": "N/A",
                "validity_notes": "Please configure GOOGLE_API_KEY to extract document information."
            }))]

        prompt = (
            "You are reading a refugee or asylum document. "
            "Extract and return as JSON: document_type, name_on_document, "
            "document_date, expiry_date (if present), case_number (if present), "
            "issuing_authority, is_expired (boolean), "
            "and validity_notes (any issues you see with this document). "
            "Do not return any PII in a way that could identify the person — "
            "truncate names to initials only. "
            f"Context: this document is being checked for: {context}"
        )

        response = client.models.generate_content(
            model="gemini-2.0-flash",
            contents=[
                prompt,
                genai_types.Part.from_bytes(
                    data=__import__("base64").b64decode(img_b64),
                    mime_type="image/jpeg",
                ),
            ],
        )
        return [types.TextContent(type="text", text=response.text)]

    raise ValueError(f"Unknown tool: {name}")

async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(
            read_stream,
            write_stream,
            app.create_initialization_options()
        )

if __name__ == "__main__":
    asyncio.run(main())
