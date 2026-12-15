# robo-server

Serverová časť hlasového spoločníka. Podrobnosti v [hlavnom README](../README.md).

```bash
pip install -e ".[dev]"      # vývoj a testy
pip install -e ".[local]"    # faster-whisper, Piper, Silero VAD (onnxruntime)
pytest
robo-server
```
