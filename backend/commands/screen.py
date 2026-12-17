"""Resolve conversational requests into bounded actions shared by voice and text."""
import asyncio
import json
import re

from backend.reasoning.ollama import ReasoningError

ORDINALS = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth")


async def screen_intent(command, model):
    text = command.strip().casefold().rstrip(".!?")
    text = re.sub(r"^(?:(?:hey |okay )?nexus[, ]+|please |would you mind |(?:can|could|would|will) you |"
                  r"(?:just|kindly|go ahead and) |i (?:want|need) you to )+", "", text)
    text = re.sub(r"(?:[, ]+(?:please|for me|now|thanks|thank you))+$", "", text)
    if re.search(r"\b(?:not|never|don't|dont|except|unless|instead|without)\b", text):
        return None
    if re.match(r"^(ask|remember|explain|summarize|browser|update|find|type|write|search|how|why|what)\b", text):
        return None
    if re.fullmatch(r"(?:close|closing|shut|dismiss|remove|get rid of)(?: down)? "
                    r"(?:(?:the|this|that|my|current|active|browser|chrome|open) )*tab(?: down)?", text):
        return "close", ""
    if re.fullmatch(r"(?:go|take me|navigate) back(?: a page| to the previous page)?", text):
        return "back", ""
    if scroll := re.fullmatch(r"(?:scroll|move|go)(?: (?:this|the) page)? (up|down)(?: a bit| a little)?", text):
        return "scroll", scroll[1]
    if re.fullmatch(r"(?:play|open|start|choose|select) (?:song|track|video|result) (?:number )?([1-9]|10)", text):
        return "result", int(text.split()[-1])
    if re.match(r"^(play|start|put on|open|click|tap|choose|select|hit|pick|press)\b", text):
        item = re.fullmatch(r"(?:play|start|put on|open|click|tap|choose|select|hit|pick|press) "
                            r"(?:(?:on|the|that|this|very|number) )*"
                            r"(\w+)(?: (?:song|video|track|result|one|item|link))?(?: on youtube)?", text)
        if item:
            word = item[1]
            if word == "top":
                return "result", 1
            if word in ORDINALS:
                return "result", ORDINALS.index(word) + 1
            if number := re.fullmatch(r"(10|[1-9])(?:st|nd|rd|th)?", word):
                return "result", int(number[1])
    click = re.fullmatch(r"(?:click|clicking|tap|press|hit|select|activate|push)(?: on)? (?:the )?"
                         r"(?:(?:button|link) (?:called |labeled )?)?(.+?)(?: button| link)?", text)
    if click:
        label = click[1].strip("\"'“”")
        return "click", label
    # Require a user-supplied target and a single action before asking the local classifier.
    if not re.search(r"\b(tab|button|link|result|song|track|video)\b", text) or re.search(
            r"\b(and|or|if|all|other|open|launch|new|play|switch|next|previous)\b", text):
        return None
    choices = ["unclear"]
    if re.search(r"\b(?:(?:this|that|current|active) )tab$", text):
        choices.append("close_current_tab")
    if text.endswith((" button", " link")):
        choices.append("click_named_control")
    if len(choices) == 1:
        return None
    schema = {"type": "object", "properties": {"intent": {"enum": choices}, "label": {"type": "string"}},
              "required": ["intent", "label"], "additionalProperties": False}
    try:
        async with asyncio.timeout(12):
            output, _ = await model.answer("classify", "Identify a single explicit requested action. "
                "For a click copy the exact control name. Use unclear for questions or ambiguous requests.",
                {"utterance": text}, schema=schema, max_tokens=60)
            value = json.loads(output)
            if value["intent"] not in choices:
                return None
            if value["intent"] == "close_current_tab":
                return "confirm_close", ""
            label = value["label"]
            if value["intent"] == "click_named_control" and isinstance(label, str) and label and label in text:
                return "confirm_click", label
    except (ReasoningError, TimeoutError, ValueError, TypeError, KeyError):
        return None
    return None
