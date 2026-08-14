# Raidex quest geometry source comparison

Публичное сравнение **полноты доступных координат квестов** для трёх карт EFT 1.1:

- [Берег](https://eazzzymax.github.io/raidex-quest-geometry-audit/?map=shoreline);
- [Завод](https://eazzzymax.github.io/raidex-quest-geometry-audit/?map=factory);
- [Таможня](https://eazzzymax.github.io/raidex-quest-geometry-audit/?map=customs).

Сравниваются ровно три источника:

1. **Новая Tarkov.dev** — текущий публичный REST-каталог.
2. **Старая база Raidex** — сохранённый снимок Tarkov.dev GraphQL от 6 мая 2026 года.
3. **Свежий Atlas-датамайн** — сырые quest trigger ID и координаты, безопасно извлечённые из Unity-сцен установленного EFT build `1.1.0.1.46777`.

## Что именно измеряется

Единица сравнения — пространственная цель типа `visit`, `mark`, `plantItem` или `plantQuestItem`. Источник засчитывается только тогда, когда он даёт хотя бы одну координату. Пустой objective или одно название без позиции не считаются данными.

Atlas не является независимой готовой базой квестов. Он отлично извлекает свежие игровые триггеры, но сам не знает, к какому objective относится каждый trigger. Поэтому в основной метрике Atlas-координата привязывается к цели только при точном совпадении `Tarkov.dev zone.id == Unity trigger name`. Все остальные Atlas triggers опубликованы отдельной таблицей и не превращаются в квестовые точки с помощью догадок.

SPT, ручные смысловые правила и поиск ближайшей координаты в основной трёхсторонней метрике не участвуют.

## Результат

| Карта | Пространственные цели | Новая Tarkov.dev | Старая база | Atlas, строго связано | Объединение трёх | Нет нигде |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Берег | 65 | 34 (52,3%) | 60 (92,3%) | 34 (52,3%) | 61 (93,8%) | 4 |
| Завод | 45 | 22 (48,9%) | 42 (93,3%) | 21 (46,7%) | 42 (93,3%) | 3 |
| Таможня | 70 | 20 (28,6%) | 62 (88,6%) | 20 (28,6%) | 62 (88,6%) | 8 |

Практический вывод: **старый снимок сейчас даёт самый полный готовый набор координат**, а Atlas — самый свежий источник геометрии, но для полного использования его необходимо дополнительно и надёжно связать с objective ID.

## Safety model

- EFT, BattlEye и BSG Launcher были закрыты;
- Atlas и Python работали вне установки игры;
- выходные данные записывались только за пределы папки EFT;
- 10 747 файлов установки были сверены до и после чтения;
- `FileSystemWatcher` зафиксировал 0 write/create/delete/rename событий;
- изменения размера, времени или атрибутов: 0;
- EFT, BattlEye и BSG не запускались, к их процессам ничего не подключалось;
- сырые Unity-данные и локальные пути не публикуются.

## Rebuild

```powershell
git clone https://github.com/ConocoFieldsForever/atlas vendor/atlas
git -C vendor/atlas checkout 5779530d9a45654df0027b6876bc1060e03cef94
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r vendor\atlas\extraction\requirements.txt
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run-map-extraction.ps1 -MapSlug shoreline
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run-map-extraction.ps1 -MapSlug factory_rework
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run-map-extraction.ps1 -MapSlug customs
.\.venv\Scripts\python.exe .\scripts\fetch-sources.py --legacy-dump <tracked-dump_ru.json>
.\.venv\Scripts\python.exe .\scripts\build-report.py --map shoreline --out data\report.json --consistency <EFT-ConsistencyInfo>
.\.venv\Scripts\python.exe .\scripts\build-report.py --map factory --out data\factory-report.json --consistency <EFT-ConsistencyInfo>
.\.venv\Scripts\python.exe .\scripts\build-report.py --map customs --out data\customs-report.json --consistency <EFT-ConsistencyInfo>
python -m http.server 8765 --bind 127.0.0.1
```

`vendor/`, `.venv/` и `data/private/` исключены из Git. Публичные JSON содержат только производные координаты, идентификаторы, агрегаты и provenance.

## Source licenses

- Atlas extractor: MIT.
- Game assets are not redistributed.
- Historical snapshot is published only as derived coordinate comparisons.
- See [NOTICE.md](NOTICE.md) for exact provenance.

Код и оформление отчёта распространяются по MIT. Производные данные внешних источников подчиняются условиям, перечисленным в `NOTICE.md`.
