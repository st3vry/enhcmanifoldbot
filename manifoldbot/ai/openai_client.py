"""manifoldbot.ai.openai_client

Helpers to call an LLM for market analysis. Parsing is intentionally
robust: accepts percentage formats and tolerates extra whitespace.
"""

import os
import re
import time
import logging
from typing import Dict, Any, Optional


_LOGGER = logging.getLogger(__name__)


def _parse_percentage(text: str) -> Optional[float]:
    """Parse a numeric percentage from a string, return 0..1 float or None."""
    if text is None:
        return None
    text = text.strip()
    # Find first number (with optional decimal) and optional %
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*%?", text)
    if not m:
        return None
    try:
        val = float(m.group(1))
        # If percent looks like 0-1, treat as fraction; if >1 treat as percent
        if 0.0 <= val <= 1.0:
            return val
        return val / 100.0
    except Exception:
        return None


def analyze_market_with_gpt(
    question: str,
    description: str,
    current_probability: float,
    model: str = "gpt-4",
    api_key: Optional[str] = None,
    max_retries: int = 2,
    backoff: float = 1.0,
) -> Dict[str, Any]:
    """
    Analyze a market using GPT.
    
    Args:
        question: Market question
        description: Market description
        current_probability: Current market probability
        model: GPT model to use
        api_key: OpenAI API key (defaults to env var)
        
    Returns:
        Dictionary with analysis results
    """
    # Prefer structured JSON output to avoid fragile free-text parsing.
    json_schema = {
        "type": "object",
        "properties": {
            "llm_probability": {"type": "number", "minimum": 0.0, "maximum": 1.0},
            "confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0},
            "reasoning": {"type": "string"}
        },
        "required": ["llm_probability", "confidence", "reasoning"]
    }

    prompt = f"""
Analyze this prediction market and output ONLY a JSON object matching the schema below.

Question: {question}
Description: {description}
Current market probability: {current_probability:.1%}

JSON Schema:
{json_schema}

Your JSON must include the keys: `llm_probability` (0.0-1.0), `confidence` (0.0-1.0), and `reasoning` (string).
If you cannot provide a numeric probability, return `llm_probability` equal to the current market probability.
Do not add extra top-level fields; nested metadata is allowed under `metadata`.

If you cannot output valid JSON, include a brief JSON-like snippet as the first non-empty line.
"""

    # Try calling the OpenAI client with simple retry/backoff.
    last_err = None
    for attempt in range(max_retries + 1):
        try:
            import openai

            api_key_to_use = api_key or os.getenv("OPENAI_API_KEY")
            # Try newer client patterns first, fall back gracefully
            try:
                client = openai.OpenAI(api_key=api_key_to_use)
                response = client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": "You are a market analyst. Provide direct, concise answers."},
                        {"role": "user", "content": prompt},
                    ],
                    max_tokens=500,
                )
                llm_response = response.choices[0].message.content.strip()
            except Exception:
                # Fall back to the classic openai.ChatCompletion.create
                if api_key_to_use:
                    openai.api_key = api_key_to_use
                response = openai.ChatCompletion.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": "You are a market analyst. Provide direct, concise answers."},
                        {"role": "user", "content": prompt},
                    ],
                    max_tokens=500,
                )
                # response may differ between clients
                if hasattr(response, "choices") and response.choices:
                    # New style
                    choice = response.choices[0]
                    if hasattr(choice, "message") and getattr(choice.message, "content", None) is not None:
                        llm_response = choice.message.content.strip()
                    else:
                        llm_response = choice.text.strip()
                else:
                    llm_response = str(response)

            # Try parsing the LLM response as JSON first
            parsed_json = None
            try:
                # Attempt to extract the first JSON object from the response
                import json, re

                m = re.search(r"(\{.*\})", llm_response, re.DOTALL)
                if m:
                    candidate = m.group(1)
                    parsed_json = json.loads(candidate)
                else:
                    # If response starts with [ or plain JSON
                    parsed_json = json.loads(llm_response)
            except Exception:
                parsed_json = None

            # Validate parsed JSON schema
            if isinstance(parsed_json, dict):
                llm_prob = parsed_json.get("llm_probability")
                confidence = parsed_json.get("confidence")
                reasoning = parsed_json.get("reasoning")

                try:
                    # Coerce numeric values and validate ranges
                    llm_prob = float(llm_prob) if llm_prob is not None else None
                    confidence = float(confidence) if confidence is not None else None
                    if llm_prob is None or not (0.0 <= llm_prob <= 1.0):
                        llm_prob = None
                    if confidence is None or not (0.0 <= confidence <= 1.0):
                        confidence = None
                except Exception:
                    llm_prob = None
                    confidence = None

                if llm_prob is not None and confidence is not None and isinstance(reasoning, str):
                    # Attach raw response and return
                    parsed_json.update({"raw_response": llm_response, "model_used": model, "success": True})
                    return parsed_json

            # If structured JSON parsing failed, fall back to flexible parsing
            lines = [ln.strip() for ln in llm_response.splitlines() if ln.strip()]
            llm_prob = None
            confidence = None
            reasoning = None

            for line in lines[:8]:
                low = line.lower()
                if "probab" in low or low.startswith("p:") or low.startswith("prob"):
                    parsed = _parse_percentage(line)
                    if parsed is not None:
                        llm_prob = parsed
                        continue
                if "confidence" in low or low.startswith("conf"):
                    parsed = _parse_percentage(line)
                    if parsed is not None:
                        confidence = parsed
                        continue
                if "reason" in low or low.startswith("r:") or "because" in low:
                    parts = line.split(":", 1)
                    reasoning = parts[1].strip() if len(parts) > 1 else line
                    continue

            if llm_prob is None:
                for ln in lines:
                    p = _parse_percentage(ln)
                    if p is not None:
                        llm_prob = p
                        break

            if confidence is None:
                for ln in lines:
                    if "conf" in ln.lower():
                        c = _parse_percentage(ln)
                        if c is not None:
                            confidence = c
                            break

            if reasoning is None and len(lines) > 1:
                reasoning = "\n".join(lines[1:])

            if llm_prob is None:
                llm_prob = current_probability
            if confidence is None:
                confidence = 0.5
            if reasoning is None:
                reasoning = "No reasoning provided"

            return {
                "llm_probability": float(llm_prob),
                "confidence": float(confidence),
                "reasoning": reasoning,
                "raw_response": llm_response,
                "model_used": model,
                "success": True,
            }

        except Exception as e:
            last_err = e
            _LOGGER.warning(f"LLM call failed (attempt {attempt}): {e}")
            if attempt < max_retries:
                time.sleep(backoff * (2 ** attempt))
                continue

    # If we reach here, all attempts failed
    return {
        "llm_probability": 0.5,
        "confidence": 0.0,
        "reasoning": f"Error: {str(last_err)}",
        "raw_response": "",
        "model_used": model,
        "success": False,
        "error": str(last_err) if last_err is not None else "unknown",
    }
