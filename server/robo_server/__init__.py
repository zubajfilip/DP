"""Robo – serverová časť hlasového spoločníka pre deti.

Server implementuje WebSocket protokol open-source firmvéru XiaoZhi ESP32
(https://github.com/78/xiaozhi-esp32, licencia MIT) a reťazí
ASR (Whisper) -> LLM (GPT-4o) -> TTS (ElevenLabs / OpenAI TTS).
"""

__version__ = "0.1.0"
