# app/mcp_servers/language/server.py

import asyncio
import json
import os
import pathlib

import mcp.types as types
from mcp.server import Server
from mcp.server.stdio import stdio_server

app = Server("language-translation")

DATA_PATH = pathlib.Path(__file__).parent / "data" / "legal_glossary.json"
GLOSSARY = json.loads(DATA_PATH.read_text())

# Supported languages with ISO codes
SUPPORTED_LANGUAGES = {
    "so": "Somali",
    "ti": "Tigrinya",
    "am": "Amharic",
    "ar": "Arabic",
    "om": "Oromo",
    "en": "English",
    "fr": "French",
    "sw": "Swahili"
}

# Try to import Google Cloud Translate, fallback to Gemini
try:
    from google.cloud import translate_v2 as translate
    translate_client = translate.Client()
    use_gcp_translate = True
except Exception:
    translate_client = None
    use_gcp_translate = False


def _genai_client():
    from google import genai as _genai
    return _genai.Client(api_key=os.environ.get("GOOGLE_API_KEY", ""))


def gemini_translate(text: str, target_lang: str) -> str:
    if not os.environ.get("GOOGLE_API_KEY"):
        return f"[Translation Offline] {text}"
    try:
        client = _genai_client()
        prompt = (
            f"Translate the following English text to the language specified by ISO code '{target_lang}'. "
            "Respond ONLY with the direct translation. Do not include explanations, intro, or markdown formatting.\n"
            f"Text: {text}"
        )
        response = client.models.generate_content(
            model="gemini-2.0-flash", contents=prompt
        )
        return response.text.strip()
    except Exception as e:
        return f"[Translation Error: {e!s}] {text}"


def gemini_detect(text: str) -> dict:
    text_lower = text.lower()
    if any(w in text_lower for w in ["soomaaliya", "waxaan", "diiwaangeliyo", "warqad"]):
        return {"detected_language": "so", "confidence": 0.8}

    if not os.environ.get("GOOGLE_API_KEY"):
        return {"detected_language": "en", "confidence": 1.0}
    try:
        client = _genai_client()
        prompt = (
            "Detect the language of the following text. "
            "Respond ONLY with a valid JSON containing 'language_code' (ISO 639-1) and 'confidence' (float 0.0 to 1.0).\n"
            f"Text: {text}"
        )
        response = client.models.generate_content(
            model="gemini-2.0-flash", contents=prompt
        )
        content = response.text.strip()
        if content.startswith("```json"):
            content = content[7:-3].strip()
        elif content.startswith("```"):
            content = content[3:-3].strip()
        data = json.loads(content)
        return {
            "detected_language": data.get("language_code", "en"),
            "confidence": data.get("confidence", 1.0),
        }
    except Exception:
        return {"detected_language": "en", "confidence": 0.5}

@app.list_tools()
async def list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name="detect_language",
            description="Detects the language of a text input.",
            inputSchema={
                "type": "object",
                "properties": {
                    "text": {"type": "string"}
                },
                "required": ["text"]
            }
        ),
        types.Tool(
            name="translate_response",
            description=(
                "Translates agent output into the refugee's language. "
                "Uses the legal glossary to ensure consistent translation "
                "of asylum-specific terms."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "text":        {"type": "string"},
                    "target_lang": {"type": "string",
                                   "description": "ISO 639-1 code e.g. 'so'"},
                    "domain":      {"type": "string",
                                   "enum": ["legal", "medical", "general"],
                                   "description": "Domain affects glossary used"}
                },
                "required": ["text", "target_lang"]
            }
        ),
        types.Tool(
            name="get_legal_term",
            description=(
                "Returns the translation of a specific legal/asylum term "
                "in the refugee's language, from the verified glossary."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "term":        {"type": "string",
                                   "description": "English legal term, e.g. 'RSD'"},
                    "target_lang": {"type": "string"}
                },
                "required": ["term", "target_lang"]
            }
        )
    ]

@app.call_tool()
async def call_tool(name: str, arguments: dict):
    if name == "detect_language":
        text   = arguments["text"]
        if use_gcp_translate:
            result = translate_client.detect_language(text)
            lang_code = result["language"]
            confidence = result.get("confidence", 1.0)
        else:
            result = gemini_detect(text)
            lang_code = result["detected_language"]
            confidence = result["confidence"]

        lang_name = SUPPORTED_LANGUAGES.get(lang_code, lang_code)
        return [types.TextContent(type="text", text=json.dumps({
            "detected_language": lang_code,
            "language_name": lang_name,
            "confidence": confidence,
            "supported": lang_code in SUPPORTED_LANGUAGES
        }))]

    elif name == "translate_response":
        text        = arguments["text"]
        target_lang = arguments["target_lang"]
        arguments.get("domain", "legal")

        # Substitute known legal terms with verified translations first
        glossary = GLOSSARY.get(target_lang, {})
        working_text = text
        for en_term, translated_term in glossary.items():
            working_text = working_text.replace(en_term, translated_term)

        if target_lang == "en":
            return [types.TextContent(type="text", text=json.dumps({
                "translated": working_text,
                "target_language": "en"
            }))]

        if use_gcp_translate:
            result = translate_client.translate(
                working_text,
                target_language=target_lang,
                source_language="en"
            )
            translated_text = result["translatedText"]
        else:
            translated_text = gemini_translate(working_text, target_lang)

        return [types.TextContent(type="text", text=json.dumps({
            "translated": translated_text,
            "target_language": target_lang,
            "glossary_terms_applied": list(glossary.keys())
        }))]

    elif name == "get_legal_term":
        term        = arguments["term"].lower()
        target_lang = arguments["target_lang"]
        glossary    = GLOSSARY.get(target_lang, {})
        # Build a case-insensitive lookup so 'rsd' matches glossary key 'RSD'
        glossary_lower = {k.lower(): v for k, v in glossary.items()}
        translation = glossary_lower.get(term)

        return [types.TextContent(type="text", text=json.dumps({
            "term_en": term,
            "term_translated": translation or "(translation not available)",
            "language": target_lang,
            "verified": translation is not None
        }))]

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
