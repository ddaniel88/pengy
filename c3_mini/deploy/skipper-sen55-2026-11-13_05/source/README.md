# Pengy firmware

MicroPython firmware za ESP32 uređaje za merenje kvaliteta vazduha. Podržani
profili i drajveri su u `boards/` i `sensors/`; aktivnu kombinaciju bira konfiguracija.

## Dokumentacija projekta

- [Kontekst, arhitektura i funkcionalnosti](docs/PENGY_CONTEXT.md)
- [Istorija rada, odluke i izvori iz chatova](docs/HISTORY_AND_DECISIONS.md)
- [Otvoreni problemi, provera i sledeći koraci](docs/ISSUES_AND_NEXT_STEPS.md)
- [Poređenje SPS30 verzija i plan testa na Kowalskom](docs/SPS30_UPGRADE_REVIEW.md)
- [OTA: mogućnosti, reprodukovani nedostaci i plan testa](docs/OTA_REVIEW.md)
- [Uputstvo za buduće agente](AGENTS.md)

Prvi pregled je sačinjen 2026-10-28 iz tri dostupna Pengy razgovora, aktuelne
prepiske i lokalnog koda. To nije potpun izvoz svih ranijih ChatGPT razgovora.
Dokumenti odvajaju implementirano od predloženog i provereno od nepotvrđenog.

## Provera bez uređaja

```powershell
python -B -m unittest discover -s tests -v
```

Za rad sa uređajem postoje [skripta za upload](tools/upload.ps1) i VS Code zadaci
u `.vscode/tasks.json`. Pregled postupka i ograničenja je u
[sledećim koracima](docs/ISSUES_AND_NEXT_STEPS.md#prenos-na-uređaj).
