"""Deterministic command vocabulary adapted from Open.Jarvis (MIT)."""
import re
import unicodedata
from typing import Literal

from pydantic import BaseModel, ConfigDict

App = Literal["chrome", "notepad", "calculator", "vscode", "paint", "edge", "firefox", "word", "excel", "powerpoint"]


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    tool: Literal["launch", "screenshot", "applications", "ram", "system", "notepad_write", "chrome_search"]
    app: App | None = None
    text: str | None = None


APP_ALIASES: dict[str, App] = {
    "chrome": "chrome", "google chrome": "chrome", "notepad": "notepad",
    "calculator": "calculator", "vs code": "vscode", "vscode": "vscode",
    "visual studio code": "vscode",
    "paint": "paint", "microsoft paint": "paint", "ms paint": "paint",
    "edge": "edge", "microsoft edge": "edge", "firefox": "firefox", "mozilla firefox": "firefox",
    "word": "word", "microsoft word": "word", "excel": "excel", "microsoft excel": "excel",
    "powerpoint": "powerpoint", "power point": "powerpoint", "microsoft powerpoint": "powerpoint",
}
DIRECT = {
    "take a screenshot": "screenshot", "take screenshot": "screenshot",
    "screenshot": "screenshot", "list currently running applications": "applications",
    "list running applications": "applications", "list applications": "applications",
    "report available ram": "ram", "available ram": "ram", "ram": "ram",
    "how much ram is available": "ram", "which applications are running": "applications",
    "system status": "system",
}


def normalize_command(command: str) -> str:
    """Normalize capitalization, accents and ordinary sentence punctuation."""
    decomposed = unicodedata.normalize("NFKD", command.strip().lower())
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return re.sub(r"\s+", " ", plain.rstrip(".!?")).strip()


def route_local_intent(command: str) -> Action | None:
    workflow = re.fullmatch(
        r"\s*open\s+(?:(notepad)\s+and\s+write|((?:google\s+)?chrome)\s+and\s+search\s+for)[ \t]([^\x00-\x1f\x7f]+)",
        command, re.IGNORECASE,
    )
    if workflow and workflow[3].strip():
        return Action(tool="notepad_write" if workflow[1] else "chrome_search", text=workflow[3])
    normalized = normalize_command(command)
    normalized = re.sub(r"^(?:(?:can|could|would) (?:you|i) )?(?:just )?(?:please )?", "", normalized)
    normalized = normalized.removesuffix(" please")
    for alias, app in APP_ALIASES.items():
        if normalized in {f"{alias} open", f"open {alias}", f"launch {alias}"}:
            return Action(tool="launch", app=app)
    tool = DIRECT.get(normalized)
    return Action(tool=tool) if tool else None

