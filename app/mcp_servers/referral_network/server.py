# app/mcp_servers/referral_network/server.py

import asyncio
import json
import math
import pathlib

import mcp.types as types
from mcp.server import Server
from mcp.server.stdio import stdio_server

app = Server("referral-network")

DATA_PATH = pathlib.Path(__file__).parent / "data" / "organizations.json"
DATA = json.loads(DATA_PATH.read_text())

def haversine_km(lat1, lon1, lat2, lon2):
    """Distance between two GPS points in km."""
    R = 6371
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(dlam/2)**2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))

@app.list_tools()
async def list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name="find_organizations",
            description=(
                "Finds legal aid, NGO, or support organizations near the "
                "refugee's location that handle their specific need."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "need_type": {
                        "type": "string",
                        "enum": [
                            "legal_aid", "rsd_assistance", "family_tracing",
                            "medical", "psychosocial", "education",
                            "livelihoods", "documentation"
                        ]
                    },
                    "city": {
                        "type": "string",
                        "description": "City or town name in Ethiopia"
                    },
                    "latitude":  {"type": "number"},
                    "longitude": {"type": "number"},
                    "languages_needed": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "ISO language codes the org must support"
                    }
                },
                "required": ["need_type"]
            }
        ),
        types.Tool(
            name="generate_referral_letter",
            description=(
                "Generates a referral letter for a specific organization, "
                "summarizing the refugee's situation without including PII. "
                "The letter explains what kind of help is needed."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "organization_id": {"type": "string"},
                    "need_summary":    {"type": "string",
                                      "description": "Non-PII description of the case need"},
                    "urgency":         {"type": "string",
                                      "enum": ["routine", "urgent", "emergency"]}
                },
                "required": ["organization_id", "need_summary"]
            }
        )
    ]

@app.call_tool()
async def call_tool(name: str, arguments: dict):
    if name == "find_organizations":
        need_type  = arguments["need_type"]
        city       = arguments.get("city", "")
        lat        = arguments.get("latitude")
        lon        = arguments.get("longitude")
        langs      = arguments.get("languages_needed", [])

        # Filter by need type
        orgs = [
            o for o in DATA["organizations"]
            if need_type in o["services"]
        ]

        # Filter by language if specified
        if langs:
            orgs = [
                o for o in orgs
                if any(lang in o.get("languages", []) for lang in langs)
            ]

        # Sort by distance if GPS provided
        if lat and lon:
            for o in orgs:
                o["distance_km"] = round(haversine_km(
                    lat, lon,
                    o["location"]["lat"],
                    o["location"]["lon"]
                ), 1)
            orgs = sorted(orgs, key=lambda o: o.get("distance_km", 999))

        # Filter by city name fallback
        elif city:
            orgs = [o for o in orgs
                    if city.lower() in o["location"]["city"].lower()]

        return [types.TextContent(type="text",
            text=json.dumps(orgs[:5], indent=2, ensure_ascii=False))]

    elif name == "generate_referral_letter":
        org_id  = arguments["organization_id"]
        summary = arguments["need_summary"]
        urgency = arguments.get("urgency", "routine")

        org = next((o for o in DATA["organizations"] if o["id"] == org_id), None)
        if not org:
            return [types.TextContent(type="text",
                text=f"Organization '{org_id}' not found.")]

        letter = f"""To: {org['name']}
Attention: Case Intake Team
From: RefugeeNav AI Navigator
Date: [Today's date]
Priority: {urgency.upper()}

Re: Request for {org['primary_service']} assistance

Dear Team,

A person of concern has been navigating their asylum process through the
RefugeeNav system and requires assistance with the following:

{summary}

This referral has been generated based on a conversation with the individual.
No personally identifiable information has been stored or transmitted.
The individual has been informed of your contact details and opening hours.

Please extend your usual intake procedures.

This letter was generated by RefugeeNav, an AI tool supporting refugee
navigation of UNHCR and ARRA processes in Ethiopia. It does not constitute
legal advice.

Contact: {org['contact']['phone']} | {org['location']['address']} | Walk-in: {org['contact'].get('walk_in_hours', 'Contact for hours')}
"""
        return [types.TextContent(type="text", text=letter)]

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
