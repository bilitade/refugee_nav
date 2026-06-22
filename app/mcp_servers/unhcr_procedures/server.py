# app/mcp_servers/unhcr_procedures/server.py

import asyncio
import json
import pathlib

import mcp.types as types
from mcp.server import Server
from mcp.server.stdio import stdio_server

app = Server("unhcr-procedures")

DATA_PATH = pathlib.Path(__file__).parent / "data" / "procedures.json"
DATA = json.loads(DATA_PATH.read_text())

@app.list_tools()
async def list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name="get_procedure",
            description=(
                "Returns the step-by-step UNHCR/ARRA procedure applicable to a "
                "refugee's situation, including required documents, timelines, "
                "appeal rights, and known workarounds for missing documents."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "procedure_type": {
                        "type": "string",
                        "enum": [
                            "initial_registration",
                            "rsd_preparation",
                            "rsd_appeal",
                            "family_reunification",
                            "resettlement",
                            "documentation_renewal",
                            "statelessness_claim"
                        ],
                        "description": "The specific procedure to look up"
                    },
                    "nationality": {
                        "type": "string",
                        "description": "Refugee's country of origin (affects prima facie vs individual RSD)"
                    },
                    "has_documentation": {
                        "type": "boolean",
                        "description": "Whether the person has existing UNHCR documentation"
                    },
                    "family_case": {
                        "type": "boolean",
                        "description": "Whether this is a family case vs individual"
                    }
                },
                "required": ["procedure_type"]
            }
        ),
        types.Tool(
            name="get_workaround",
            description=(
                "Given a missing document type, returns the legally accepted "
                "substitute or workaround under UNHCR ExCom conclusions and "
                "ARRA administrative guidelines."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "missing_document": {
                        "type": "string",
                        "description": "The document the refugee does not have"
                    },
                    "procedure_context": {
                        "type": "string",
                        "description": "Which procedure this document is needed for"
                    }
                },
                "required": ["missing_document"]
            }
        )
    ]

@app.call_tool()
async def call_tool(name: str, arguments: dict):
    if name == "get_procedure":
        proc_type    = arguments["procedure_type"]
        nationality  = arguments.get("nationality", "")
        family_case  = arguments.get("family_case", False)
        arguments.get("has_documentation", False)

        procedure = DATA["procedures"].get(proc_type)
        if not procedure:
            return [types.TextContent(type="text",
                text=f"No procedure found for '{proc_type}'.")]

        # Nationality-specific overrides (prima facie vs individual RSD)
        prima_facie_nationalities = DATA.get("prima_facie_nationalities", [])
        if nationality in prima_facie_nationalities:
            procedure["rsd_type"] = "prima_facie"
            procedure["note"] = (
                f"{nationality} nationals qualify for prima facie refugee "
                f"status. Individual RSD interview may still be required "
                f"for documentation purposes."
            )
        else:
            procedure["rsd_type"] = "individual"

        if family_case:
            procedure["additional_docs"] = procedure.get(
                "family_additional_docs", [])

        return [types.TextContent(type="text",
            text=json.dumps(procedure, indent=2, ensure_ascii=False))]

    elif name == "get_workaround":
        missing = arguments["missing_document"].lower()
        arguments.get("procedure_context", "")

        workarounds = DATA.get("document_workarounds", {})
        result = workarounds.get(missing) or workarounds.get("default")

        return [types.TextContent(type="text",
            text=json.dumps(result, indent=2, ensure_ascii=False))]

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
