import json


def extract_first_json_object(text: str) -> str:
    start = text.find("{")
    end = text.rfind("}")

    if start == -1 or end == -1 or end <= start:
        return ""

    return text[start : end + 1]


def parse_json_or_fallback(text: str) -> dict:
    candidate = extract_first_json_object(text) or text
    try:
        return json.loads(candidate)
    except Exception:
        return {}


def normalize_whitespace(text: str) -> str:
    return " ".join(str(text).split()).strip()


def normalize_tts_text(text: str) -> str:
    normalized = normalize_whitespace(text)
    if normalized and normalized[-1] not in ".!?":
        normalized += "."
    return normalized
