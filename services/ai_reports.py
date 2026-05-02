"""
services/ai_reports.py
-----------------------
AI-powered narrative generation via the Anthropic API.

Two public functions:

  summarise_incident(incident)
    → Produces a concise operational summary of a single incident,
      including key facts, actions taken, and outcome.
      Used in the incident detail panel and audit exports.

  generate_monthly_report(summary, hotspots, incidents)
    → Produces a full natural-language monthly report for community
      leaders: trends, hotspot analysis, recommendations, and KPIs.
      Returned as plain text — pipe through ReportLab/WeasyPrint for PDF.
"""

import os
import json
import requests

ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"
MODEL             = "claude-sonnet-4-20250514"


# ---------------------------------------------------------------------------
# Shared API caller
# ---------------------------------------------------------------------------

def _call_claude(prompt: str, max_tokens: int = 1024) -> str | None:
    """
    Send a prompt to Claude and return the text response.
    Returns None on any error so callers can handle gracefully.
    """
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        return None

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
                "max_tokens": max_tokens,
                "messages": [
                    {"role": "user", "content": prompt}
                ],
            },
            timeout=20,
        )
        response.raise_for_status()
        return response.json()["content"][0]["text"].strip()

    except (requests.RequestException, KeyError, IndexError):
        return None


# ---------------------------------------------------------------------------
# 1. Incident Summary
# ---------------------------------------------------------------------------

def _build_incident_summary_prompt(incident: dict) -> str:
    logs_text = "\n".join(
        f"  [{e['time']}] {e['action']} (by {e['author']})"
        for e in incident.get("logs", [])
    ) or "  No log entries."

    return f"""You are an emergency dispatch analyst for ERCA (Emergency Response Coordination App).

Write a concise operational summary of the following incident for the admin dashboard.
The summary will be read by a dispatch coordinator reviewing the incident.

INCIDENT DATA:
  ID          : {incident.get("id")}
  Type        : {incident.get("type")}
  Location    : {incident.get("location")}
  Zone        : {incident.get("zone")}
  Status      : {incident.get("status")}
  Priority    : P{incident.get("priority")}
  Responder   : {incident.get("responder_name") or "Unassigned"}
  Reported at : {incident.get("created_at")}

AUDIT LOG:
{logs_text}

Write a summary in 3–4 sentences. Cover: what happened, current status, who is handling it,
and any notable actions. Be factual and concise. Do not use bullet points."""


def summarise_incident(incident: dict) -> str:
    """
    Generate a plain-text operational summary for a single incident.

    Returns a fallback string if the API is unavailable.
    """
    prompt = _build_incident_summary_prompt(incident)
    result = _call_claude(prompt, max_tokens=300)

    if result:
        return result

    # Fallback: structured template
    responder = incident.get("responder_name") or "no responder assigned"
    return (
        f"{incident.get('type')} incident reported at {incident.get('location')} "
        f"(Zone {incident.get('zone')}) at {incident.get('created_at')}. "
        f"Current status is {incident.get('status')} with priority P{incident.get('priority')}. "
        f"Currently handled by {responder}."
    )


# ---------------------------------------------------------------------------
# 2. Monthly Report
# ---------------------------------------------------------------------------

def _build_monthly_report_prompt(summary: dict, hotspots: list, incidents: list) -> str:
    hotspot_lines = "\n".join(
        f"  - {h['zone']}: {h['incident_count']} incidents, {h['responder_count']} responders"
        for h in hotspots
    )

    type_counts: dict = {}
    for inc in incidents:
        t = inc.get("type", "Unknown")
        type_counts[t] = type_counts.get(t, 0) + 1
    type_lines = "\n".join(f"  - {k}: {v}" for k, v in type_counts.items())

    return f"""You are a public safety analyst writing a monthly emergency response report for ERCA.

The report will be read by community leaders, council members, and emergency coordinators.
Write in clear, professional prose. Structure your report with these sections:

1. Executive Summary (2–3 sentences)
2. Key Metrics
3. Hotspot Analysis (which zones need attention and why)
4. Incident Type Breakdown
5. Recommendations (2–3 specific, actionable suggestions)

DATA FOR THIS MONTH:

Overall KPIs:
  Total incidents        : {summary.get("total_incidents")}
  Avg response time      : {summary.get("avg_response_minutes")} minutes
  Resolution rate        : {summary.get("resolution_rate_pct")}%
  Currently open         : {summary.get("open_incidents")}

Zone Hotspots:
{hotspot_lines}

Incident Types:
{type_lines}

Write the full report now. Use plain text with section headers in UPPERCASE. No markdown, no bullet points — use prose paragraphs."""


def generate_monthly_report(summary: dict, hotspots: list, incidents: list) -> str:
    """
    Generate a full natural-language monthly report.

    Args:
        summary:   dict from get_monthly_summary()
        hotspots:  list from get_zone_hotspots()
        incidents: list of incident dicts for the month

    Returns:
        Plain text report string. Falls back to a structured template
        if the API is unavailable.
    """
    prompt = _build_monthly_report_prompt(summary, hotspots, incidents)
    result = _call_claude(prompt, max_tokens=1024)

    if result:
        return result

    # Fallback: minimal structured report
    top_zone = hotspots[0]["zone"] if hotspots else "N/A"
    return (
        f"ERCA MONTHLY REPORT\n"
        f"{'=' * 40}\n\n"
        f"EXECUTIVE SUMMARY\n"
        f"This month recorded {summary.get('total_incidents')} incidents "
        f"with an average response time of {summary.get('avg_response_minutes')} minutes "
        f"and a resolution rate of {summary.get('resolution_rate_pct')}%.\n\n"
        f"HOTSPOT ANALYSIS\n"
        f"The highest-activity zone was {top_zone}.\n\n"
        f"[Full AI report unavailable — ANTHROPIC_API_KEY not configured]"
    )
