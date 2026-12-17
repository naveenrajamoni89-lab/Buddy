"""Turn measured resources into an evidence-backed reasoning response."""
import json

from backend.reasoning.ollama import ReasoningError

GIB = 1024**3


async def explain_resources(model, sample):
    ram = sample["ram"]
    disk = sample["disk"]
    facts = (
        f"CPU use was {sample['cpu_percent']:.0f}% in this sample. "
        f"RAM use was {ram['used_percent']:.0f}%, with {ram['available_bytes'] / GIB:.1f} GiB available. "
        f"The data drive has {disk['free_bytes'] / GIB:.1f} GiB free."
    )
    suggestions = {"monitor": "Take another sample if the slowdown continues."}
    if sample["cpu_percent"] >= 80:
        suggestions["processor"] = "Check which apps are using the most CPU."
    if ram["used_percent"] >= 85:
        suggestions["memory"] = "Check which apps are using the most RAM."
    if disk["total_bytes"] and disk["free_bytes"] / disk["total_bytes"] <= 0.10:
        suggestions["storage"] = "Review free space on the Nexus data drive."
    schema = {
        "type": "object",
        "properties": {"focus": {"type": "string", "enum": list(suggestions)}},
        "required": ["focus"],
        "additionalProperties": False,
    }
    text, metrics = await model.answer(
        "choose_resource_focus",
        "Choose one focus from the allowed options for a user reviewing this single system sample.",
        {"cpu_percent": sample["cpu_percent"], "ram_percent": ram["used_percent"],
         "disk_free_percent": round(100 * disk["free_bytes"] / disk["total_bytes"]) if disk["total_bytes"] else None,
         "allowed_options": list(suggestions)},
        schema=schema, max_tokens=48,
    )
    try:
        choice = json.loads(text)
        if not isinstance(choice, dict) or set(choice) != {"focus"}:
            raise ValueError("Unexpected focus response.")
        suggestion = suggestions[choice["focus"]]
    except (ValueError, KeyError, TypeError) as exc:
        raise ReasoningError(f"{facts} The local model could not choose a follow-up.") from exc
    return f"{facts} {suggestion}", {**metrics, "observations": sample, "focus": choice["focus"]}

