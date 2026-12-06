"""Guides for agents (served by the MCP tool read_guide and bundled with the plugin's skill)."""

from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).resolve().parent


def topics() -> list[str]:
    return sorted(p.stem for p in HERE.glob("*.md"))


def guide(topic: str) -> str:
    p = HERE / f"{topic}.md"
    if not p.is_file() or "/" in topic or "\\" in topic:
        raise KeyError(topic)
    return p.read_text(encoding="utf-8")
