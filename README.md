# Raidex quest geometry audit

Публичный воспроизводимый аудит координат квестов в EFT 1.1 для трёх карт:

- [Берег](https://eazzzymax.github.io/raidex-quest-geometry-audit/?map=shoreline);
- [Завод](https://eazzzymax.github.io/raidex-quest-geometry-audit/?map=factory);
- [Таможня](https://eazzzymax.github.io/raidex-quest-geometry-audit/?map=customs).

Отчёт сравнивает четыре слоя:

1. актуальный REST-каталог Tarkov.dev;
2. типизированные quest triggers из Unity-сцен установленного клиента EFT;
3. SPT 4.1.2 как старый `objectiveId → zoneId` мост, но не как источник координат;
4. отслеживаемый снимок Raidex от 2026-05-06 как исторический контроль.

## Safety model

- EFT, BattlEye и BSG Launcher должны быть закрыты до запуска;
- Atlas и Python работают вне установки игры;
- `--out` обязан указывать за пределы EFT;
- полный список файлов установки снимается до и после чтения;
- `FileSystemWatcher` фиксирует любые write/create/delete/rename события;
- при любом изменении safety gate завершается с ошибкой;
- сырая выгрузка Unity и локальные пути не публикуются.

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

`vendor/`, `.venv/` и `data/private/` намеренно исключены из Git. Публичные JSON-отчёты содержат только производные координаты, идентификаторы и provenance. Safety gate каждого запуска отдельно сверяет полный список файлов установки EFT до и после чтения.

## Current result

| Карта | Квесты | Все цели | Цели карты | Прямые | Через SPT ID | Строго выведены | Не разрешены |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Берег | 76 | 237 | 141 | 34 | 28 | 4 | 0 |
| Завод | 43 | 151 | 82 | 22 | 18 | 2 | 2 |
| Таможня | 84 | 266 | 151 | 24 | 29 | 9 | 0 |

Две нерешённые цели Завода относятся к `Health Care Privacy - Part 5`: старый zone ID `ter_017_area_1` отсутствует в текущей сцене. Ближайший по координатам триггер уже принадлежит другому квесту, поэтому отчёт намеренно не подменяет им потерянную зону.

## Source licenses

- Atlas extractor: MIT.
- SPT 4.1.2 catalog: CC BY-NC-SA 4.0; используется с атрибуцией только для проверки связки ID.
- Official EFT Wiki links may point to CC BY-NC-SA content; wiki content is not copied into the dataset.
- Game assets are not redistributed.

Код и оформление отчёта распространяются по MIT. Производные данные и материалы внешних
источников подчиняются условиям, перечисленным в [NOTICE.md](NOTICE.md).
