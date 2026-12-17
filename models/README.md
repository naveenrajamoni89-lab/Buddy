# Offline voice models

Run `python models/provision_voice.py` once from the project root with internet access, or copy the verified directories from another machine. The provisioner pins commits and validates the SHA-256 of every downloaded file.

Nexus loads the local English Faster-Whisper tiny.en model and Piper Lessac voice only on the first applicable request. Set `NEXUS_WHISPER_DIR` and `NEXUS_PIPER_MODEL` to replace them. The Piper configuration must sit alongside the ONNX model as `<voice>.onnx.json`. See [third-party notices](../THIRD_PARTY_NOTICES.md) for upstream model and runtime licensing.

