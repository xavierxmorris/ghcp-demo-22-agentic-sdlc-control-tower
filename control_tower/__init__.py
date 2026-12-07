"""Agentic SDLC control tower: planning, context (code graph, memory, knowledge), guardrails and run visibility.

Standard library only. Everything runs offline against synthetic fixtures;
live GitHub, Jira and Foundry IQ paths are opt-in and clearly labelled.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
