# Raidex Shoreline quest geometry audit

Публичный воспроизводимый отчёт о координатах квестов на карте «Берег» в EFT 1.1.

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
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run-shoreline-extraction.ps1
.\.venv\Scripts\python.exe .\scripts\fetch-sources.py --legacy-dump <tracked-dump_ru.json>
.\.venv\Scripts\python.exe .\scripts\build-report.py --consistency <EFT-ConsistencyInfo>
python -m http.server 8765 --bind 127.0.0.1
```

`vendor/`, `.venv/` и `data/private/` намеренно исключены из Git. Публичный `data/report.json` содержит только производные координаты, идентификаторы и provenance.

## Source licenses

- Atlas extractor: MIT.
- SPT 4.1.2 catalog: CC BY-NC-SA 4.0; используется с атрибуцией только для проверки связки ID.
- Official EFT Wiki links may point to CC BY-NC-SA content; wiki content is not copied into the dataset.
- Game assets are not redistributed.

Код и оформление отчёта распространяются по MIT. Производные данные и материалы внешних
источников подчиняются условиям, перечисленным в [NOTICE.md](NOTICE.md).
