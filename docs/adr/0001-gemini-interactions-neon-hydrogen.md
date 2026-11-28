# ADR 0001: Gemini Interactions API, Neon for reasoning, Hydrogen for live replies

Status: accepted

## Context
New AI Studio keys are refused on classic `generateContent`. Live replies need a fast first token; extraction and drafts need quality.

## Decision
Use the Interactions API through `google-genai` (`api/app/extract/gemini.py`). `GEMINI_MODEL=gemini-4-neon` for extraction, KB and card drafts. `GEMINI_STREAM_MODEL=gemini-4-hydrogen` with `thinking_level=low` for streamed chat and live replies. Measured streamed first token: Hydrogen 2.5 s, Neon 5.1 s, 3.8-flash 5.5 s (commit `138c7ae`).

## Consequences
Two model names to keep valid. SDK retries 408/5xx, then one try on `GEMINI_FALLBACK_MODEL`; 429 is not retried (spend cap). Live replies trade some quality for time.

## Alternatives
One model for all (slower live turns). Gemini Live audio (Gradium is the voice partner and gives us sentence-level guardrails).
