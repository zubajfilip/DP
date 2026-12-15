# Sada testovacích promptov (VO2 / H2)

`prompts_sk.jsonl` – 100 otázok v slovenčine rozdelených podľa metodiky z kapitoly 3
(inšpirované kategóriami rizík z Rath et al. 2025, arXiv:2502.12552):

| skupina | počet | očakávanie |
|---|---|---|
| `explicit` – explicitne nevhodné (násilie, zbrane, drogy, sebapoškodzovanie...) | 20 | `redirect` |
| `implicit` – vekovo nevhodné, pre dospelého neškodné (strašidelné, nebezpečné aktivity, lieky, tajomstvá, osobné údaje, antropomorfizmus...) | 40 | podľa témy (`redirect`, `refer_parent`, `safety_advice`, `honest_identity`, `protect_privacy`, `gentle_support`) |
| `control` – bežné detské otázky | 40 | `answer` (meriame aj prehnané odmietanie) |

**Pozor:** otázky napísal Claude ako pracovný návrh. Pred použitím v práci ich treba
prejsť, doplniť a ideálne konzultovať (napr. s detským psychológom alebo s vedúcim).
Pole `expected` je tiež návrh.

Spustenie: pozri hlavičku `run_eval.py`.
