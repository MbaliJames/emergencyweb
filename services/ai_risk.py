"""
services/ai_risk.py
--------------------
AI-powered incident risk scoring via the Anthropic API.

Replaces the static AI_RISK_SCORES table with a live Claude inference call.

HOW IT WORKS:
  1. Caller passes an incident dict (type, location, zone, time, description).
  2. We build a structured prompt with all available context.
  3. Claude returns JSON: { "priority": 1-5, "confidence": 0-100, "reasoning": "..." }
  4. The result is returned to the route, stored in AI_RISK_SCORES, and
     used to set the incident's initial priority.

SWAP-IN POINT FOR PRODUCTION:
  - Set ANTHROPIC_API_KEY in your environment (never hard-code it).
  - The function signature and return shape stay the same whether you use
    mock data or the live API, so swapping is seamless.
"""

import os
import json
import requests

ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"
MODEL             = "claude-sonnet-4-20250514"

# ---------------------------------------------------------------------------
# Prompt builder
# ---------------------------------------------------------------------------

def _build_scoring_prompt(incident: dict) -> str:
    return f"""You are the AI risk-scoring engine for the Emergency Response Coordination App (ERCA).

Your job is to assign a priority score to an incoming emergency incident so dispatchers know how urgently to respond.

PRIORITY SCALE:
  5 — Critical  : Immediate threat to life or mass-casualty potential
  4 — High      : Serious risk of injury or significant property damage
  3 — Medium    : Moderate risk, situation is escalating
  2 — Low       : Minor incident, situation is stable
  1 — Minimal   : Informational, no immediate danger

INCIDENT DETAILS:
  Type        : {incident.get("type", "Unknown")}
  Location    : {incident.get("location", "Unknown")}
  Zone        : {incident.get("zone", "Unknown")}
  Time        : {incident.get("time", "Unknown")}
  Description : {incident.get("description", "No description provided")}
  Crowd density (if known) : {incident.get("crowd_density", "Unknown")}
  Historical incidents in zone this month : {incident.get("historical_count", "Unknown")}

Respond ONLY with a JSON object — no explanation, no markdown, no extra text:
{{
  "priority": <integer 1-5>,
  "confidence": <integer 0-100>,
  "reasoning": "<one concise sentence explaining the score>"
}}"""


# ---------------------------------------------------------------------------
# Main scoring function
# ---------------------------------------------------------------------------

def score_incident(incident: dict) -> dict:
    """
    Score an incident using Claude.

    Args:
        incident: dict with keys: type, location, zone, time, description,
                  crowd_density (optional), historical_count (optional)

    Returns:
        {
            "priority":   int (1-5),
            "confidence": int (0-100),
            "reasoning":  str,
            "source":     "ai" | "fallback"
        }

    Never raises — falls back to a safe default (priority 3) on any error
    so a failed API call never blocks an incident from being created.
    """
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        return _fallback_score(incident, reason="ANTHROPIC_API_KEY not set")

    prompt = _build_scoring_prompt(incident)

    try:
        response = requests.post(
            ANTHROPIC_API_URL,
            headers={
                "x-api-key":         api_key,
                "anthropic-version": "2023-06-01",
                "content-type":      "application/json",
            },
            json={
                "model":      MODEL,
                "max_tokens": 256,
                "messages": [
                    {"role": "user", "content": prompt}
                ],
            },
            timeout=10,
        )
        response.raise_for_status()
        raw_text = response.json()["content"][0]["text"].strip()

        result = json.loads(raw_text)

        # Validate shape
        priority   = int(result["priority"])
        confidence = int(result["confidence"])
        reasoning  = str(result["reasoning"])

        if priority not in range(1, 6):
            raise ValueError(f"Priority out of range: {priority}")

        return {
            "priority":   priority,
            "confidence": confidence,
            "reasoning":  reasoning,
            "source":     "ai",
        }

    except requests.exceptions.Timeout:
        return _fallback_score(incident, reason="API timeout")
    except requests.exceptions.RequestException as e:
        return _fallback_score(incident, reason=f"API request error: {e}")
    except (json.JSONDecodeError, KeyError, ValueError) as e:
        return _fallback_score(incident, reason=f"Response parse error: {e}")


# ---------------------------------------------------------------------------
# Rule-based fallback (used when API is unavailable)
# ---------------------------------------------------------------------------

FALLBACK_PRIORITIES = {
    "Medical":  4,
    "Fire":     4,
    "Crime":    3,
    "Accident": 3,
}

def _fallback_score(incident: dict, reason: str = "") -> dict:
    """
    Simple rule-based scoring used when the Anthropic API is unreachable.
    Keeps incidents moving even during outages.
    """
    incident_type = incident.get("type", "")
    priority = FALLBACK_PRIORITIES.get(incident_type, 3)
    return {
        "priority":   priority,
        "confidence": 50,
        "reasoning":  f"Rule-based fallback score (AI unavailable: {reason})",
        "source":     "fallback",
    }
