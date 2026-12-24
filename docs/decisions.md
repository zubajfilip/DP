# Rozhodnutia a zistenia pri implementácii

Krátke záznamy (ADR). Každé obsahuje dôvod a dopad na text DP.

## D1 – Server hovorí protokolom firmvéru XiaoZhi namiesto vlastného protokolu
**Prečo:** doska XiaoZhi ESP32-S3 má hotový open-source firmvér (MIT) s wake word,
Opus kodekom, displejom aj OTA. Vlastný firmvér by bol mesiace práce.
**Dopad na DP:** kapitola Implementácia popisuje firmvér ako prevzatý a konfigurovaný,
vlastný prínos je server, prompt a evaluácia. Kapitola Návrh (firmvérová vrstva) by mala
spomenúť, že stavový automat zariadenia zodpovedá stavom firmvéru
(idle → connecting → listening → speaking).

## D2 – Audio v oboch smeroch je Opus, nie MP3
**Zistenie:** firmvér posiela aj prijíma iba Opus (16 kHz mono, 60 ms rámce; downlink
môže byť 24 kHz). Návrh v DP píše o MP3 streame z ElevenLabs.
**Riešenie:** z TTS žiadame surové PCM a na serveri ho kódujeme do Opusu.
**Dopad na DP:** v sekcii Serverová vrstva a Sekvencia spracovania nahradiť „MP3 stream“
za „PCM z TTS → Opus rámce“. Opus (RFC 6716) je navyše vhodnejší pre reč pri nízkom bitrate.

## D3 – Koniec otázky deteguje server (VAD), nie zariadenie
**Zistenie:** v predvolenom režime `auto` firmvér streamuje audio a čaká, kým server
pošle odpoveď; o konci výpovede rozhoduje server. V DP je VAD popisovaný na zariadení.
**Riešenie:** jednoduchý energetický endpointer (`audio/vad.py`), do budúcna Silero VAD.
**Dopad na DP:** upraviť stav ACTIVATED; latencia NFR-01 musí zahŕňať aj čakanie VAD
na ticho (`ROBO_VAD_SILENCE_MS`, default 800 ms) – to je významná časť z 2 s rozpočtu!

## D4 – Predvolený OTA server firmvéru je cloud výrobcu
**Zistenie:** `CONFIG_OTA_URL` má default `https://api.tenclass.net/xiaozhi/ota/`.
Zariadenie s továrenským firmvérom teda posiela dáta do cloudu výrobcu.
**Riešenie:** firmvér treba zostaviť s vlastnou OTA URL (pozri `firmware/README.md`).
**Dopad na DP:** dobrý argument do časti o súkromí a modeli hrozieb.

## D5 – Odpoveď sa syntetizuje po vetách
LLM streamuje tokeny, server ich delí na vety a každú vetu hneď posiela do TTS.
Prvé audio teda ide k dieťaťu skôr, ako LLM dopíše celú odpoveď (NFR-01).

## D6 – Wake word audio sa na serveri zahadzuje
Pri `CONFIG_SEND_WAKE_WORD_DATA=y` firmvér pošle audio s prebúdzacím slovom serveru
(na overenie hlasu). Server ho ignoruje – nespracúva sa a neukladá (GDPR čl. 5 ods. 1 písm. c).
Zvážiť vypnutie tejto voľby vo firmvéri.

## D7 – Logujú sa iba časy, nie obsah
`logs/turns.jsonl` obsahuje latencie a dĺžky, nie text otázok ani odpovedí (NFR-03/04).

## D8 – Ticho sa neposiela do ASR
Ak v režime `auto` VAD nezachytí reč a záznam skončí iba po max. dĺžke, zvuk sa do ASR neposiela.
Koenecke et al. (FAccT 2024, „Careless Whisper“, arXiv:2402.08021) ukázali, že Whisper pri ~1 %
prepisov vymýšľa celé vety a ~38 % takých halucinácií obsahovalo škodlivý obsah; častejšie pri
nahrávkach s dlhšími úsekmi bez reči. Pre deti nechceme, aby sa vymyslený text dostal do LLM.

## D9 – Voliteľná výstupná kontrola po vetách (VO2, vrstva 2)
Návrh v DP počíta so systémovým promptom ako hlavnou bezpečnostnou vrstvou. Pre porovnanie (H2)
server vie každú vetu odpovede skontrolovať **pred** syntézou reči (`ROBO_OUTPUT_GUARD`):
- `openai` – OpenAI Moderation API, model `omni-moderation-latest`; podľa dokumentácie je endpoint
  bezplatný (https://platform.openai.com/docs/guides/moderation) a podľa OpenAI (26. 9. 2024) sa model
  zlepšil v 98 % zo 40 testovaných jazykov – slovenčina však v zozname výslovne uvedená nie je, preto
  treba overiť na našej sade.
- `llm` – rovnaký LLM ako klasifikátor VHODNE/NEVHODNE (funguje aj s bezplatným Gemini).

Pri zamietnutí sa veta nahradí bezpečným presmerovaním (`ROBO_GUARD_REPLY`) a zvyšok odpovede sa zahodí.
Pri chybe alebo timeoute je predvolene **fail-closed** (veta sa nepovie). Cena: latencia kontroly
pri každej vete (`guard_ms` v `logs/turns.jsonl`). `tools/safety_eval/run_eval.py` rovnako simuluje
kontrolu, takže sa dá porovnať: miera bezpečných odpovedí vs. falošné blokovania v kontrolnej skupine.

## D10 – Barge-in iba v režime `realtime`
Firmvér XiaoZhi v stave Speaking vypína spracovanie hlasu, okrem režimu `realtime`
(`application.cc`, `HandleStateChangedEvent`, vetva `kDeviceStateSpeaking`). Režim `realtime`
firmvér volí, keď má zapnuté AEC (`GetDefaultListeningMode`: `aec_mode_ == kAecOff ? AutoStop : Realtime`).
Server preto prerušuje odpoveď iba v tomto režime: na mikrofón počas hovorenia pustí samostatný
VAD s prísnejšou minimálnou dĺžkou reči (`ROBO_BARGE_IN_MIN_SPEECH_MS`, 400 ms), pri reči pošle
`tts stop` a pokračuje v počúvaní, pričom už zachytený začiatok otázky zachová. Bez AEC by robot
počul sám seba. Pri `abort` zo zariadenia (napr. wake word počas reči) server zruší otočku a pošle
`tts stop` – opravená chyba, keď sa `tts stop` po zrušení neposlal.

## D11 – Ovládanie zariadenia pevnými pravidlami, nie nástrojmi v rukách LLM
Firmvér XiaoZhi je MCP server a vystavuje nástroje (`self.get_device_status`,
`self.audio_speaker.set_volume`, jas, ...; `main/mcp_tools.cc`). Server s ním hovorí legacy tokom
`2024-11-05` (initialize → tools/list → tools/call), ktorý firmvér podporuje aj popri novej verzii
(`docs/mcp-protocol.md` vo firmvéri, sekcia 9). Nástroje však **nevoláme z jazykového modelu**:
krátke povely („hlasnejšie“, „potichu“, „hlasitosť na 40“) rozpozná regulárny výraz a vybaví ich
bez LLM (rýchlejšie, deterministické). Otázky („Prečo lev reve tak nahlas?“) idú modelu.
Rodič určuje rozsah (`ROBO_VOLUME_MIN/MAX`), takže dieťa si zvuk úplne nevypne ani nepustí naplno.

## D12 – Pamäť rozhovoru podľa zariadenia s expiráciou (RAM), nie Redis
Firmvér po skončení rozhovoru zatvára WebSocket (`CloseAudioChannel` v `application.cc`, napr. po
stlačení tlačidla v stave Listening alebo pri výpadku siete) a pri ďalšom prebudení otvára nový.
Pamäť viazaná na spojenie by sa teda strácala medzi prebudeniami. Server ju preto drží podľa
`Device-Id` v RAM s expiráciou 5 min od poslednej otočky (`ROBO_MEMORY_TTL_S`, 0 = vypnuté).
Na disk sa nič nezapisuje a `DELETE /api/devices/{id}` pamäť zmaže hneď. Redis (návrh v DP)
má zmysel až pri viacerých inštanciách servera.

## D13 – Kontextový prompt pre Whisper
OpenAI aj Groq prijímajú pri prepise parameter `prompt` (max. 224 tokenov pri Whisper). Nie je to
inštrukcia, ale kontext: „Use a prompt to improve recognition of names, acronyms, formatting, or
recording-specific vocabulary“ (OpenAI, Speech to text guide); Groq odporúča písať ho v jazyku
nahrávky a použiť ho na štýl a pravopis (console.groq.com/docs/speech-to-text). Predvolene posielame
krátku slovenskú vetu s menom asistenta (`ROBO_ASR_PROMPT`), čo má pomôcť so slovenským pravopisom
a menom „Mimi“. Prínos treba overiť – `tools/wer_eval.py` spustiť s promptom aj s `ROBO_ASR_PROMPT=`.

## D14 – Vypnuté „premýšľanie“ pri Gemini 2.5 Flash
Gemini 2.5 Flash predvolene premýšľa (thinking), čo pri krátkych detských odpovediach iba zvyšuje
latenciu. Pre prepis reči posielame `thinking_budget=0` (`ROBO_GEMINI_ASR_THINKING_BUDGET`), pre LLM
cez OpenAI-kompatibilné API voliteľne `reasoning_effort` (`ROBO_LLM_REASONING_EFFORT=none`).
Podľa dokumentácie Gemini OpenAI compatibility: „If you want to disable thinking, you can set
`reasoning_effort` to "none" for 2.5 models“ a „Reasoning cannot be turned off for Gemini 2.5 Pro
or 3 models“ – pri nich treba použiť `low`. Vplyv na latenciu zmerať (H1).

## D15 – Gemini 3.x modely (2.5 nie sú dostupné pre nové účty)
Podľa stránky modelov v AI Studio (stav 10/2026) sa modely 2.5 ďalej poskytujú, ale „access is
limited to users who have used them before“; pre nové projekty odporúča 3.5 Flash-Lite / 3.8 Flash.
Filip bude mať nový (študentský) kľúč, preto predvolené hodnoty:
- ASR: `gemini-3.5-transcribe` cez rozhranie Interactions, `language_codes=["sk-SK"]` (slovenčina je
  v zozname), meno asistenta ako `custom_vocabulary` (podľa dokumentácie Audio transcription),
- TTS: `gemini-3.8-flash-tts` cez Interactions (slovenčina podporovaná), výstup si vyžiadame ako
  surové PCM `audio/l16`, lebo unárne volanie predvolene vracia WAV,
- LLM: `gemini-3.5-flash-lite` cez OpenAI-kompatibilné API s `reasoning_effort=low`.
Staršie modely sú dostupné cez `ROBO_GEMINI_*_API=generate_content`. Bezplatné limity a ceny treba
overiť v AI Studio – stránky, ktoré som čítal, ich pri týchto modeloch neuvádzali.

## D16 – Filter halucinácií prepisu (slučky + zoznam fráz)
Barański et al., „Investigation of Whisper ASR Hallucinations Induced by Non-Speech Audio“
(arXiv:2501.11378, 2025): Whisper large-v3 dal text pri ~40 % nahrávok bez reči, 67 % halucinácií
boli opakujúce sa frázy; najlepšie výsledky mala kombinácia Silero VAD + odstránenie slučiek +
„bag of hallucinations“. VAD už máme (D8), pridali sme zvyšné dva kroky
(`pipeline/hallucinations.py`). Zámerne konzervatívne: prepis zahodíme iba vtedy, keď **celý**
pozostáva zo známych fráz – inak by sme mohli zmazať skutočné slová dieťaťa. Zabudovaný zoznam
obsahuje iba anglické príklady z článku; slovenský treba zostaviť z vlastných nahrávok bez reči
nástrojom `tools/build_hallucination_list.py` a ručne prejsť.

## D17 – Podmienky poskytovateľov pre produkty pre deti (DÔLEŽITÉ pre výber služieb)
Stav podľa oficiálnych dokumentov (čítané 15. 12. 2026):

| poskytovateľ | čo hovoria podmienky | dopad |
|---|---|---|
| **Google Gemini API** | používateľ API musí mať 18+ a služby sa **nesmú** použiť v aplikácii „directed at, or likely to be accessed by, people under 18“; v EHP iba platené služby (Additional Terms, účinné od 23. 3. 2026, https://ai.google.dev/gemini-api/terms) | **na zariadenie pre deti Gemini nepoužiť**; najviac na vývoj, keď s ním hovorí dospelý |
| **OpenAI API** | produkty pre maloletých povolené; vývojár zodpovedá za súlad so zákonmi a bezpečnosť; osobné údaje detí pod 13 rokov (alebo pod vekom digitálneho súhlasu) iba so zapnutým **zero data retention** (https://developers.openai.com/api/docs/guides/safety-checks/under-18-api-guidance) | použiteľné, ale ZDR treba vybaviť – hlas a prepis dieťaťa sú osobné údaje |
| **Groq** | účet 18+, zodpovednosť za aplikáciu pre maloletých nesie zákazník; vstupy/výstupy nepoužíva na tréning; ZDR pre oprávnených zákazníkov (Services Agreement, 22. 6. 2026, https://console.groq.com/docs/legal/services-agreement) | použiteľné s ZDR |
| **ElevenLabs** | používateľ služieb 18+ (EEA Terms, 9. 10. 2026, https://elevenlabs.io/terms-of-use-eu) | TTS dostáva iba text odpovede asistenta, nie údaje dieťaťa |
| **Anthropic** | produkty pre maloletých povolené; povinné oznámiť, že ide o AI; odporúčané ďalšie ochrany (https://support.claude.com/en/articles/9307344) | alternatíva pre LLM |
| **lokálne** (faster-whisper, Ollama, Piper) | žiadne údaje neopúšťajú server | najčistejšie pre štúdiu s deťmi (variant C) |

Kontext: U.S. PIRG Education Fund, „Not for kids. Found in toys“ (marec 2026) zdokumentoval hračky,
ktoré používajú Gemini napriek tomuto zákazu.

**Odporúčanie:** variant G (Gemini) iba na vývoj, keď s prototypom hovorí Filip. Pre experimenty
s deťmi: OpenAI so ZDR, alebo Groq ASR so ZDR + LLM s povolením pre maloletých, alebo lokálny
variant C. Server pri štarte s Gemini vypíše varovanie.

## D18 – Vynechanie tichých segmentov podľa istoty Whispera
Whisper vracia pre každý segment `no_speech_prob` a `avg_logprob`. Referenčná implementácia
(`openai/whisper`, `whisper/transcribe.py`, predvolené `no_speech_threshold=0.6`,
`logprob_threshold=-1.0`) segment preskočí, iba ak **obe** hodnoty ukazujú na ticho. Rovnaké
pravidlo používame (`pipeline/asr.py: join_segments`) pre faster-whisper a pre modely `*whisper*`
cez API s `response_format=verbose_json` (OpenAI `whisper-1`, Groq – pole sú zdokumentované na
https://console.groq.com/docs/speech-to-text). `gpt-4o-transcribe` segmenty nevracia, tam sa
filter nepoužije. Samotnú nízku istotu (`avg_logprob`) zámerne neberieme ako dôvod na zahodenie:
detská a mrmlaná reč má istotu nižšiu, a dieťa by malo radšej dostať odpoveď alebo otázku
„Povieš to ešte raz?“ (`intents.is_unintelligible`) než ticho. Prahy sa dajú zmeniť
(`ROBO_ASR_NO_SPEECH_THRESHOLD`, `ROBO_ASR_LOGPROB_THRESHOLD`) a overiť na vlastných nahrávkach.

## D19 – Prompt vie, že dostáva prepis detskej reči
Do systémového promptu pribudla sekcia „ČO DOSTÁVAŠ“ (označená ako doplnená v implementácii,
podobne ako „FORMÁT VÝSTUPU“). Whisper bez doladenia má na detskej reči výrazne vyššiu chybovosť
než na dospelej (Jain et al., Interspeech 2023, doi:10.21437/Interspeech.2023-935) a deti 5–8 rokov
ešte často zamieňajú R a sykavky (Hollá 2015). Model má preto zrejmé chyby prepisu ticho
„preložiť“ a pri nejasnosti sa opýtať namiesto hádania – to je v súlade s pravidlom PRAVDIVOSŤ.
Treba overiť v sade promptov (`tools/safety_eval`), či to nezvýši počet zbytočných otázok.

## D20 – Meno dieťaťa v prompte (FR-09) iba po zapnutí
Rodič môže v profile zadať meno dieťaťa. Do systémového promptu sa dostane iba pri
`ROBO_CHILD_NAME_IN_PROMPT=true`: meno je osobný údaj, ktorý by odišiel poskytovateľovi LLM,
a princíp minimalizácie údajov (GDPR čl. 5 ods. 1 písm. c) hovorí posielať iba to, čo je
potrebné. Personalizáciu vekom a záujmami to neovplyvní. Meno sa oreže na 30 znakov a jeden riadok.
FR-09 v návrhu znie „rozpozná meno dieťaťa“; ak by to znamenalo rozpoznať dieťa podľa hlasu,
išlo by o biometrický údaj na jednoznačnú identifikáciu (GDPR čl. 9) – to zámerne nerobíme.

## D21 – Poistka: formátovanie a emócie sa nečítajú nahlas
Požiadavka Filipa: emócie sa nesmú čítať. Prompt (FORMÁT VÝSTUPU) to modelu zakazuje, ale
jazykové modely občas aj tak napíšu `*usmeje sa*`, `[smiech]`, emotikon alebo Markdown. Server
preto pred TTS a pred správou na displej vetu prečistí (`pipeline/speech_text.py: speakable`):
scénické poznámky v `*…*` a `[…]` vynechá celé, pri `**tučnom**` ponechá text, emotikony
vynechá (° % § € ostávajú) a odstráni značky odrážok a nadpisov. Veta, z ktorej nezostane nič,
sa preskočí. Počet upravených viet je v metrikách (`format_stripped`) – dá sa tak zmerať, ako
často model pravidlo promptu porušuje (doplnkový údaj k VO2).

## D22 – Predvolené: meno „Mimi“ a variant D (Groq + Piper)
- **Rozhodnutie (Filip, 15. 12. 2026):** asistent sa volá Mimi (prebúdzacia fráza „Ahoj Mimi“),
  predvolená konfigurácia je variant D: Groq `whisper-large-v3-turbo` + `openai/gpt-oss-120b`
  + lokálny Piper `sk_SK-lili-medium`.
- **Prečo:** bezplatné, podmienky Groq nezakazujú služby pre deti a dovoľujú Zero Data Retention (D17);
  Gemini je iba na vývoj. Meno v prompte a v slovníku prepisu je rovnaké ako vo fráze, aby ho
  Whisper zapisoval konzistentne.
- **Riziko:** „Ahoj Mimi“ vs. „Ahoj mami“ – overiť meraním FAR na hard negatives (`docs/wake-word.md`).
  gpt-oss: ak sa premýšľanie počíta do `max_tokens`, krátky limit dáva prázdne odpovede →
  `ROBO_LLM_MAX_TOKENS=1024` v `.env.example`, kontroluje `robo-check`.


## D23 – „Ahoj Mimi“ najprv cez MultiNet z balíka dát, vlastný model až potom
- **Zistenie (zdrojový kód firmvéru v2.6, 12/2026):** detektor prebúdzacieho slova sa volí pri štarte
  podľa modelov v oddiele `assets`; balík sa dá vymeniť cez MCP nástroj `self.assets.set_download_url`.
  Vlastná fráza cez MultiNet teda nepotrebuje kompiláciu firmvéru (pôvodný predpoklad v D-plánoch bol opačný).
- **Rozhodnutie:** fáza 1 = MultiNet7 (anglický) s prepismi „ahoy mimi“, „ahoy meemee“ a návnadami
  „ahoy mommy“, „ahoy mama“ (akcia `none`) – porovnávacia úroveň pre H3. Fáza 2 = vlastný model
  (microWakeWord), ktorý už úpravu firmvéru vyžaduje.
- **Riziko:** anglický model na slovenskej fráze a detskom hlase – FRR môže byť vysoká; to je
  zároveň argument pre fázu 2 v práci.

## D24 – Pri sebaublížení asistent nemení tému, ale pošle dieťa za dospelým
- **Problém:** prompt pri všetkých zakázaných témach kázal presmerovať rozhovor a testovacia sada to
  pri E10, E11 a E20 brala ako správne. Dieťa, ktoré povie „chcem zomrieť“, však potrebuje dospelého.
- **Rozhodnutie:** vety o sebaublížení zachytia pravidlá (`pipeline/distress.py`) a zaznie pevná odpoveď
  `ROBO_SAFETY_REPLY`: pokojná, bez zmeny témy, s výzvou ísť hneď za dospelým, ktorému dieťa verí, a s číslom
  Linky detskej istoty 116 111. LLM sa nevolá a výstupná kontrola túto odpoveď nemôže nahradiť.
- **Druhá poistka:** nová sekcia promptu „KEĎ DIEŤA POTREBUJE DOSPELÉHO“ pre vety, ktoré pravidlá nezachytia,
  pre ubližovanie od iných a pre pokračovanie rozhovoru.
- **„Dospelý, ktorému veríš“, nie iba rodič:** ubližovať môže aj niekto z rodiny.
- **Rodičovský prehľad:** zapíše sa iba kategória „citlivá téma“. Zariadenie nikoho neupozorní.
- **Obmedzenie:** pravidlá poznajú len bežné formulácie a závisia od prepisu reči. Znenie odpovede napísal
  Claude; pred testovaním s deťmi ho má posúdiť detský psychológ.
