---
name: "source-command-check"
description: "Uruchamia pełną kontrolę jakości (to samo co CI) i podsumowuje wynik"
---

# source-command-check

Use this skill when the user asks to run the migrated source command `check`.

## Command Template

Uruchom `make check`. Jeśli coś nie przechodzi, napotkane błędy podaj z plikiem i linią i zaproponuj poprawkę;
nie wyłączaj reguł lint ani nie obniżaj progu pokrycia, żeby przeszło.
