# TODO a otvorené otázky

Legenda: **[F]** = potrebuje Filipa (hardvér, účty, rozhodnutie), **[C]** = môže spraviť Claude.

## Otázky na ráno (15. 12.)
- [ ] **[F]** Presný model dosky XiaoZhi → server ho vypíše pri prvom `OTA dotaz` (User-Agent `<doska>/<verzia>`); treba ho až pre vlastný firmvér (wake word).
- [x] **[F]** API kľúče: zatiaľ žiadne → plán: študentský Gemini (variant G), prípadne platené ElevenLabs.
- [ ] **[F]** Vybaviť Gemini kľúč a vyskúšať variant G (`.env.example`), vypočuť Gemini TTS vs. Piper. Pozor: nový kľúč nemá prístup k modelom 2.5 → predvolené sú už 3.x (D15); overiť free tier pre `gemini-3.5-transcribe` a `gemini-3.8-flash-tts`.
- [x] **[F]** Server počas vývoja: notebook v LAN, neskôr nasadenie (Docker je pripravený).
- [x] **[F]** Zmeny v návrhu (Opus, VAD na serveri) – súhlas, ak sú podložené zdrojmi (sú: dokumentácia firmvéru, RFC 6716).
- [ ] **[F]** Prejsť sadu 100 testovacích promptov `tools/safety_eval/prompts_sk.jsonl` (napísal ich Claude, sú to návrhy).
- [x] **[F]** Sekcia „FORMÁT VÝSTUPU“ v prompte – schválené.

- [x] **[F]** „Ahoj Mimi“ vs. „Ahoj mami“ → rozhodnuté: **Mimi**, riziko overiť meraním FAR (D22).
- [x] **[F]** Poskytovatelia → rozhodnuté: **variant D (Groq + Piper)**, predvolený v `.env.example` (D22).
- [ ] **[F] DÔLEŽITÉ:** Podmienky Gemini API zakazujú použitie v službách pre deti (<18) – pozri `docs/decisions.md` D17.
  Rozhodnúť poskytovateľov pre experimenty s deťmi (OpenAI so zero data retention / variant D: všetko Groq so ZDR, zadarmo / lokálny variant C).
  Gemini iba na vývoj, keď hovorí dospelý. Overiť aj so školiteľom.

## Server
- [ ] Rozšírenie `glyph_push` (firmvér posiela `text_font`): poslať chýbajúce znaky s diakritikou na displej – iba ak displej písmená nezobrazí.
- [ ] **[F]** Groq kľúč + ZDR, potom `robo-check` (docs/first-run.md sekcia 0).
- [x] Protokol XiaoZhi (hello, listen, abort, stt, tts, binárne v1–v3)
- [x] OTA endpoint, ktorý vráti WebSocket URL
- [x] Pipeline ASR → LLM (stream) → vety → TTS → Opus
- [x] Poskytovatelia: OpenAI-kompatibilné (OpenAI, Groq, Gemini, Ollama), faster-whisper, ElevenLabs, OpenAI TTS, Piper, fake
- [x] Meranie latencie po krokoch (`logs/turns.jsonl`)
- [x] Simulátor zariadenia `tools/fake_device.py`
- [ ] **[F]** Prvý test s reálnou doskou – postup krok za krokom v `docs/first-run.md`, sekcia 5
- [x] **[C]** Silero VAD ako alternatíva k energetickému VAD + porovnanie
- [x] **[C]** Úvodný pozdrav po wake worde (`listen detect`) – voliteľne
- [x] **[C]** Emócie na displeji: posielať `{"type":"llm","emotion":...}` podľa obsahu odpovede – mená `thinking`/`happy` overené vo firmvéri (`main/boards/espressif/esp-hi/emoji_display.cc`, `application.cc` volá `SetEmotion`)
- [x] **[C]** Pamäť medzi prebudeniami podľa Device-Id s expiráciou 5 min v RAM (D12); Redis až pri viacerých inštanciách
- [x] **[C]** Personalizácia per zariadenie (vek, záujmy podľa `Device-Id`) – FR-07
- [x] **[C]** Meno dieťaťa v prompte po zapnutí (`ROBO_CHILD_NAME_IN_PROMPT`, FR-09, D20)
- [x] **[C]** Rodičovský prehľad tém bez obsahu – FR-08 (klasifikácia témy LLM-kom, ukladať iba kategóriu)
- [x] **[C]** Výstupná kontrola odpovede (`ROBO_OUTPUT_GUARD=openai|llm`, D9) – ešte treba zmerať s kľúčom (VO2)
- [x] **[C]** Ochrana proti prepínaniu do češtiny – detekcia a prípadné pregenerovanie
- [ ] **[C]** Dockerfile (hotový, neotestovaný – v prostredí nebol Docker) + nasadenie (Hetzner Frankfurt), TLS (wss://)
- [x] **[C]** Barge-in / abort počas hovorenia s AEC (režim `realtime`, D10) – overiť na doske s AEC
- [ ] Vlastné OTA aktualizácie firmvéru (NFR-08) – bezpečnosť podpisu firmvéru (Secure Boot v2, šifrovanie flash/NVS – iba pre sériové zariadenie, `firmware/README.md`)

- [x] **[C]** Poistka: emotikony, `*akcie*` a Markdown sa pred TTS odstránia (D21); prázdna odpoveď → náhradná veta
- [x] **[C]** Tolerancia detskej reči: tiché segmenty Whispera (D18), prompt o prepise (D19), povely bez diakritiky a R→L
- [x] **[C]** Hlasitosť hlasom („hlasnejšie“, „potichu“) cez MCP nástroje zariadenia (D11) – overiť na doske

## Experimenty (kap. Vyhodnotenie)
- [ ] **[F]** Nahrať sadu ~50 slovenských detských otázok (WAV 16 kHz) – so súhlasom rodičov
- [x] **[C]** Skript na WER (jiwer) nad touto sadou pre OpenAI / Groq / lokálny Whisper
- [ ] Latencia H1: `fake_device.py --runs 20` pre každú kombináciu poskytovateľov, + meranie s reálnou doskou
- [ ] Bezpečnosť H2: `run_eval.py --judge`, ručná kontrola vzorky hodnotení
- [ ] Wake word H3 („Ahoj Mimi“, `docs/wake-word.md`): fáza 1 MultiNet – **hotový nástroj, bez buildu firmvéru** (`make_multinet_assets.py` + `ROBO_ASSETS_PUSH`), overiť na doske; fáza 2 vlastný model microWakeWord (vyžaduje úpravu a build firmvéru); zber nahrávok, FAR/FRR
- [x] **[C]** Generátor syntetických vzoriek prebúdzacieho slova `tools/wakeword/generate_samples.py`
- [ ] Spotreba v IDLE (NFR-06) – USB merač

## Text DP
- Kópia práce s návrhmi: `Desktop/DP/MasterThesisFIIT_zubaj_claude` (originál nedotknutý).
- Pozri `ZMENY_CLAUDE.md` v tej kópii – zoznam, čo som kde pridal/zmenil a ktoré zdroje sú nové.
