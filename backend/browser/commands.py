"""Allowlisted browser requests shared by text and voice."""
import re
from typing import Literal
from urllib.parse import urlencode, urlsplit

from pydantic import BaseModel, ConfigDict, Field

Kind = Literal["open", "new", "search", "tabs", "switch", "close", "back", "read", "summarize",
               "links", "follow", "fill_search", "submit_search", "screenshot", "end", "play",
               "result", "click", "scroll"]


class BrowserCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    kind: Kind
    value: str = Field(default="", max_length=256)
    tab: int = Field(default=0, ge=0, le=999)


def browser_url(value: str) -> str:
    if any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in value) or "\\" in value:
        raise ValueError("Use an HTTP or HTTPS address without spaces.")
    parsed = urlsplit(value)
    if (parsed.scheme not in ("http", "https") or not parsed.hostname
            or parsed.username is not None or parsed.password is not None):
        raise ValueError("Use an HTTP or HTTPS address without embedded credentials.")
    _ = parsed.port  # Reject malformed and out-of-range ports.
    return value


DIRECT = {"tabs": "tabs", "close tab": "close", "back": "back", "read": "read",
          "read page": "read", "read the page": "read", "read this page": "read",
          "summarize": "summarize", "links": "links", "submit search": "submit_search",
          "screenshot": "screenshot", "end": "end"}
WITH_TEXT = {"open": "open", "new tab": "new", "search for": "search",
             "follow": "follow", "fill search with": "fill_search"}


SITES = {
    "google": "www.google.com", "youtube": "www.youtube.com", "you tube": "www.youtube.com",
    "gmail": "mail.google.com", "google maps": "maps.google.com", "google drive": "drive.google.com",
    "github": "github.com", "git hub": "github.com", "wikipedia": "www.wikipedia.org",
    "reddit": "www.reddit.com", "instagram": "www.instagram.com", "facebook": "www.facebook.com",
    "linkedin": "www.linkedin.com", "spotify": "open.spotify.com", "whatsapp web": "web.whatsapp.com",
    "chatgpt": "chatgpt.com", "chat gpt": "chatgpt.com", "amazon": "www.amazon.com",
}


def natural_browser(command):
    body = re.sub(r"^(?:(?:can|could|would) (?:you|i) )?(?:just )?(?:please )?", "", command.strip(), flags=re.I)
    body = re.split(r"[, ]+(?:sorry|i mean)[, ]+(?=(?:open|visit|go to) )", body, flags=re.I)[-1]
    body = re.sub(r"[, ]+please[.!?]?$", "", body, flags=re.I)
    if play := re.fullmatch(r"play\s+(.+?)\s+(?:on|in)\s+you\s*tube[.!?]*", body, re.I):
        return BrowserCommand(kind="play", value=play[1].strip())
    if search := re.fullmatch(r"(?:search(?: (?:google|the web))? for|google) (.+)", body, re.I):
        return BrowserCommand(kind="search", value=search[1])
    if search := re.fullmatch(r"(?:search youtube for|open youtube and search for) (.+)", body, re.I):
        return BrowserCommand(kind="open", value="https://www.youtube.com/results?" + urlencode({"search_query": search[1]}))
    opening = re.fullmatch(r"(?:open|visit|go to|navigate to|launch|take me to)\s+(.+)", body, re.I)
    if not opening:
        return None
    target = opening[1].strip()
    if re.fullmatch(r"(?:(?:some|a|the) )?(?:new )?(?:(?:google )?chrome |browser )?tab[.!?]*", target, re.I):
        return BrowserCommand(kind="new", value="https://www.google.com/")
    target = re.sub(r"^(?:(?:the|a) )?(?:website|site)(?: for)?\s+", "", target, flags=re.I)
    target = re.sub(r"\s+(?:in|on) (?:google )?chrome[.!?]?$", "", target, flags=re.I)
    if target.lower().startswith(("https://", "http://")):
        return BrowserCommand(kind="open", value=browser_url(target))
    target = target.rstrip(".!?")
    target = SITES.get(target.casefold(), target)
    target = re.sub(r"\s+dot\s+|\s*\.\s*", ".", target, flags=re.I)
    if re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}(?::\d+)?(?:[/?#]\S*)?", target, re.I):
        return BrowserCommand(kind="open", value=browser_url("https://" + target))
    raise ValueError("Please give the exact website address or a supported app name.")


def route_browser(command: str) -> BrowserCommand | None:
    match = re.fullmatch(r"\s*browser\s+(.+?)\s*", command, re.IGNORECASE)
    if not match:
        if re.match(r"\s*open (?:google )?chrome and search for ", command, re.I):
            return None
        return natural_browser(command)
    body = match[1]
    lowered = body.lower().rstrip(".!?")
    if lowered in DIRECT:
        return BrowserCommand(kind=DIRECT[lowered])
    if tab := re.fullmatch(r"switch to tab ([1-9][0-9]{0,2})", lowered):
        return BrowserCommand(kind="switch", tab=int(tab[1]))
    for prefix, kind in WITH_TEXT.items():
        if body.lower().startswith(prefix + " ") and body[len(prefix) + 1:].strip():
            return BrowserCommand(kind=kind, value=body[len(prefix) + 1:])
    raise ValueError("Unknown browser command. Try Browser open, Browser tabs, or Browser read.")

