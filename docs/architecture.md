# Architektúra

## Komponenty

```mermaid
flowchart LR
  subgraph Zariadenie[XiaoZhi ESP32-S3 – firmvér xiaozhi-esp32]
    WW[WakeNet / MultiNet „Ahoj Mimi“] --> MIC[Mikrofón → Opus 16 kHz]
    MCPD[MCP nástroje: hlasitosť, stav]
    SPK[Reproduktor ← Opus 24 kHz]
    DISP[Displej – emócie]
  end
  subgraph Server[Robo server – FastAPI]
    OTA[/POST /xiaozhi/ota//]
    WS[/WS /xiaozhi/v1//]
    S[Session – stavový automat]
    VAD[VAD energy / Silero]
    ASR[ASR]
    HAL[filter halucinácií + povely]
    LLM[LLM stream]
    SENT[delenie na vety]
    GUARD[výstupná kontrola – voliteľná]
    TTS[TTS → Opus]
    MEM[(pamäť podľa Device-Id, RAM 5 min)]
    DB[(SQLite: profil, témy)]
    API[/rodic + /api/devices/]
  end
  MIC -- WebSocket --> WS --> S --> VAD --> ASR --> HAL --> LLM --> SENT --> GUARD --> TTS --> S -- WebSocket --> SPK
  HAL -. hlasitosť .-> MCPD
  S <--> MEM
  S -. emócie .-> DISP
  S <--> DB
  API <--> DB
  ASR -.-> X1[(OpenAI / Groq / Gemini / faster-whisper)]
  LLM -.-> X2[(GPT-4o / Gemini / Ollama)]
  TTS -.-> X3[(ElevenLabs / Gemini / Piper)]
```

## Jedna konverzačná otočka

```mermaid
sequenceDiagram
  participant D as Zariadenie
  participant S as Server
  participant A as ASR
  participant L as LLM
  participant T as TTS
  D->>S: hello (opus 16 kHz, 60 ms)
  S-->>D: hello (session_id, opus 24 kHz)
  D->>S: listen start (auto)
  loop kým hovorí
    D->>S: Opus rámce
  end
  Note over S: VAD: 800 ms ticha → koniec otázky (t0)
  S->>A: WAV
  A-->>S: text
  S-->>D: stt + emócia "thinking"
  S->>L: systémový prompt + pamäť + otázka (stream)
  L-->>S: tokeny…
  Note over S: prvá celá veta
  S->>T: veta 1
  S-->>D: tts start, sentence_start
  T-->>S: PCM
  S-->>D: Opus rámce (prvý rámec = latencia od t0)
  S->>T: veta 2 …
  S-->>D: tts stop
  Note over S: na pozadí: klasifikácia témy → SQLite (iba kategória)
```

## Stavy relácie na serveri

`CONNECTED → IDLE → LISTENING → PROCESSING → SPEAKING → LISTENING (auto) / IDLE (manual)`

Počas `PROCESSING` a `SPEAKING` sa audio z mikrofónu zahadzuje (bez AEC by inak
server počul vlastnú odpoveď). Výnimka: v režime `realtime` (firmvér s AEC) server počas
`SPEAKING` sleduje reč dieťaťa a pri nej odpoveď preruší (barge-in, D10). `abort` zo zariadenia
zruší rozbehnutú otočku a server pošle `tts stop`.
