#!/usr/bin/env python3
"""Build a public three-source quest-geometry completeness report.

The compared sources are deliberately kept distinct:

1. current Tarkov.dev REST quest data;
2. the tracked May 2026 Raidex/Tarkov.dev backup;
3. raw quest triggers extracted by Atlas from the currently installed EFT client.

Atlas is not treated as an independent quest catalogue: its public task builder consumes
Tarkov.dev. Only the raw current-client scene triggers count as Atlas evidence here. A trigger is
attached to an objective only when the current Tarkov.dev zone ID exactly equals its scene name.
No SPT bridge, nearest-neighbour matching, or manual semantic rule contributes to source coverage.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable


MAPS = {
    "shoreline": {
        "atlasSlug": "shoreline",
        "name": "Берег",
        "nameEn": "Shoreline",
        "genitive": "Берега",
        "locative": "Берегу",
        "ids": {"5704e554d2720bac5b8b456e"},
    },
    "factory": {
        "atlasSlug": "factory_rework",
        "name": "Завод",
        "nameEn": "Factory",
        "genitive": "Завода",
        "locative": "Заводе",
        "ids": {"55f2d3fd4bdc2d5f408b4567", "59fc81d786f774390775787e"},
    },
    "customs": {
        "atlasSlug": "customs",
        "name": "Таможня",
        "nameEn": "Customs",
        "genitive": "Таможни",
        "locative": "Таможне",
        "ids": {"56f40101d2720b2a4d8b45d6"},
    },
}

SPATIAL_TYPES = {"visit", "mark", "plantItem", "plantQuestItem"}
PATTERN_LABELS = {
    "all_three": "Есть во всех трёх",
    "current_old": "Новая + старая",
    "current_atlas": "Новая + Atlas",
    "old_atlas": "Старая + Atlas",
    "current_only": "Только новая",
    "old_only": "Только старая",
    "atlas_only": "Только Atlas",
    "none": "Нет координат",
}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def values(value: Any) -> list[dict[str, Any]]:
    return list(value.values()) if isinstance(value, dict) else list(value or [])


def unique(items: Iterable[str | None]) -> list[str]:
    return list(dict.fromkeys(item for item in items if item))


def rounded_pos(position: dict[str, Any] | list[Any] | None) -> list[float] | None:
    if isinstance(position, dict) and all(key in position for key in "xyz"):
        return [
            round(float(position["x"]), 2),
            round(float(position["y"]), 2),
            round(float(position["z"]), 2),
        ]
    if isinstance(position, list) and len(position) >= 3:
        return [round(float(position[0]), 2), round(float(position[1]), 2), round(float(position[2]), 2)]
    return None


def unique_positions(points: Iterable[list[float] | None]) -> list[list[float]]:
    seen: set[tuple[float, float, float]] = set()
    result: list[list[float]] = []
    for point in points:
        if not point:
            continue
        key = (point[0], point[1], point[2])
        if key not in seen:
            seen.add(key)
            result.append(point)
    return result


def game_unity_pos(viewer_position: list[Any]) -> list[float]:
    # Atlas stores viewer = diag(-1,1,1) * Unity. All comparisons use Unity world coordinates.
    return [round(-float(viewer_position[0]), 2), round(float(viewer_position[1]), 2), round(float(viewer_position[2]), 2)]


def nearest_distances(source: list[list[float]], target: list[list[float]]) -> list[float]:
    if not source or not target:
        return []
    return [min(math.dist(point, other) for other in target) for point in source]


def delta_summary(source: list[list[float]], target: list[list[float]]) -> dict[str, float] | None:
    distances = nearest_distances(source, target)
    if not distances:
        return None
    return {"median": round(statistics.median(distances), 3), "max": round(max(distances), 3)}


def current_task_has_map(task: dict[str, Any] | None, map_ids: set[str]) -> bool:
    if not task:
        return False
    if task.get("map") in map_ids:
        return True
    for objective in task.get("objectives", []):
        if any(map_id in map_ids for map_id in (objective.get("maps") or [])):
            return True
        if any(zone.get("map") in map_ids for zone in (objective.get("zones") or [])):
            return True
        if any(location.get("map") in map_ids for location in (objective.get("possibleLocations") or [])):
            return True
    return False


def old_task_has_map(task: dict[str, Any] | None, map_ids: set[str]) -> bool:
    if not task:
        return False
    if (task.get("map") or {}).get("id") in map_ids:
        return True
    for objective in task.get("objectives", []):
        if any((row or {}).get("id") in map_ids for row in (objective.get("maps") or [])):
            return True
        if any((zone.get("map") or {}).get("id") in map_ids for zone in (objective.get("zones") or [])):
            return True
    return False


def current_objective_map_link(objective: dict[str, Any], map_ids: set[str]) -> bool:
    return bool(
        any(map_id in map_ids for map_id in (objective.get("maps") or []))
        or any(zone.get("map") in map_ids for zone in (objective.get("zones") or []))
        or any(location.get("map") in map_ids for location in (objective.get("possibleLocations") or []))
    )


def old_objective_map_link(objective: dict[str, Any], map_ids: set[str]) -> bool:
    return bool(
        any((row or {}).get("id") in map_ids for row in (objective.get("maps") or []))
        or any((zone.get("map") or {}).get("id") in map_ids for zone in (objective.get("zones") or []))
    )


def objective_has_any_explicit_map(current: dict[str, Any], old: dict[str, Any]) -> bool:
    return bool(
        current.get("maps")
        or current.get("zones")
        or current.get("possibleLocations")
        or old.get("maps")
        or old.get("zones")
    )


def presence_pattern(current: bool, old: bool, atlas: bool) -> str:
    return {
        (True, True, True): "all_three",
        (True, True, False): "current_old",
        (True, False, True): "current_atlas",
        (False, True, True): "old_atlas",
        (True, False, False): "current_only",
        (False, True, False): "old_only",
        (False, False, True): "atlas_only",
        (False, False, False): "none",
    }[(current, old, atlas)]


def trigger_family(name: str) -> str:
    lowered = name.lower()
    families = (
        ("event", ("ny25_", "ny24_", "new_year_", "q_ny_", "nosquests_", "halloween_", "nf2024_", "event_", "shootable_duck", "flarefirecollector", "rshg_event")),
        ("achievement", ("achiv_",)),
        ("transit", ("mark_transits_", "_place_transit", "transition_from_")),
        ("extract", ("exit", "caseextr", "case_extraction", "secret_extraction")),
    )
    for family, patterns in families:
        if any(pattern in lowered for pattern in patterns):
            return family
    return "quest"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_consistency(path: Path | None) -> str:
    if not path or not path.is_file():
        return "unknown"
    try:
        return str(load_json(path).get("Version") or "unknown")
    except (OSError, ValueError):
        return "unknown"


def pct(value: int, total: int) -> float:
    return round(value * 100 / total, 1) if total else 0.0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--map", choices=sorted(MAPS), default="shoreline")
    parser.add_argument("--private", default="data/private")
    parser.add_argument("--out", default="data/report.json")
    parser.add_argument("--consistency")
    args = parser.parse_args()

    map_config = MAPS[args.map]
    map_ids = map_config["ids"]
    atlas_slug = map_config["atlasSlug"]
    private = Path(args.private).resolve()
    current_path = private / "tarkov-json-cache" / "tasks.json"
    current_ru_path = private / "sources" / "tarkov_dev_tasks_ru.json"
    old_path = private / "sources" / "raidex_legacy_dump_ru.json"
    game_path = private / f"{atlas_slug}-gamedata.json"
    atlas_tasks_path = private / "atlas-workspace" / "out" / "tasks.json"
    safety_path = private / "safety-audit" / atlas_slug / "verdict.json"
    manifest_path = private / "sources" / "manifest.json"

    current_doc = load_json(current_path)
    current_tasks = current_doc["data"]["tasks"]
    translations = load_json(current_ru_path)["data"]
    old_tasks_list = load_json(old_path)["data"]["tasks"]
    old_tasks = {task["id"]: task for task in old_tasks_list}
    atlas_task_labels = {task["id"]: task for task in load_json(atlas_tasks_path)["tasks"]}
    gamedata = load_json(game_path)
    safety = load_json(safety_path)
    manifest = load_json(manifest_path)["sources"]

    if not safety.get("safe"):
        raise SystemExit(f"Safety verdict is not PASS for {args.map}: {safety_path}")
    if safety.get("mapSlug") != atlas_slug:
        raise SystemExit(f"Safety verdict map mismatch: expected {atlas_slug}, got {safety.get('mapSlug')}")
    if safety.get("outputSha256") != sha256(game_path):
        raise SystemExit(f"Extracted gamedata hash does not match safety verdict: {game_path}")

    game_by_name: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for trigger in gamedata.get("quest_triggers", []):
        game_by_name[trigger["name"]].append(trigger)
    game_names = set(game_by_name)

    task_ids = {
        task_id
        for task_id in set(current_tasks) | set(old_tasks)
        if current_task_has_map(current_tasks.get(task_id), map_ids)
        or old_task_has_map(old_tasks.get(task_id), map_ids)
    }

    objective_rows: list[dict[str, Any]] = []
    task_rows: list[dict[str, Any]] = []
    atlas_claims: dict[str, list[dict[str, str]]] = defaultdict(list)

    for task_id in task_ids:
        current_task = current_tasks.get(task_id) or {}
        old_task = old_tasks.get(task_id) or {}
        atlas_label = atlas_task_labels.get(task_id) or {}
        current_by_objective = {
            row["id"]: row for row in current_task.get("objectives", []) if row.get("id")
        }
        old_by_objective = {
            row["id"]: row for row in old_task.get("objectives", []) if row.get("id")
        }
        atlas_by_objective = {
            row["id"]: row for row in atlas_label.get("objectives", []) if row.get("id")
        }
        task_name = (
            translations.get(current_task.get("name"))
            or old_task.get("name")
            or current_task.get("normalizedName")
            or task_id
        )
        task_name_en = atlas_label.get("name") or current_task.get("normalizedName")
        task_spatial_rows: list[dict[str, Any]] = []

        ordered_ids = unique(
            [row.get("id") for row in current_task.get("objectives", [])]
            + [row.get("id") for row in old_task.get("objectives", [])]
        )
        for objective_index, objective_id in enumerate(ordered_ids, start=1):
            current_objective = current_by_objective.get(objective_id) or {}
            old_objective = old_by_objective.get(objective_id) or {}
            atlas_objective_label = atlas_by_objective.get(objective_id) or {}
            objective_type = current_objective.get("type") or old_objective.get("type")
            if objective_type not in SPATIAL_TYPES:
                continue

            current_map_link = current_objective_map_link(current_objective, map_ids)
            old_map_link = old_objective_map_link(old_objective, map_ids)
            implicit_task_map = bool(
                not objective_has_any_explicit_map(current_objective, old_objective)
                and (
                    current_task.get("map") in map_ids
                    or (old_task.get("map") or {}).get("id") in map_ids
                )
            )
            if not (current_map_link or old_map_link or implicit_task_map):
                continue

            current_zones = [
                zone for zone in (current_objective.get("zones") or []) if zone.get("map") in map_ids
            ]
            current_zone_ids = unique(zone.get("id") for zone in current_zones)
            current_zone_positions = unique_positions(rounded_pos(zone.get("position")) for zone in current_zones)
            current_possible_positions: list[list[float]] = []
            for location in current_objective.get("possibleLocations") or []:
                if location.get("map") in map_ids:
                    current_possible_positions.extend(
                        point
                        for point in (rounded_pos(position) for position in (location.get("positions") or []))
                        if point
                    )
            current_possible_positions = unique_positions(current_possible_positions)
            current_positions = unique_positions(current_zone_positions + current_possible_positions)

            old_zones = [
                zone
                for zone in (old_objective.get("zones") or [])
                if (zone.get("map") or {}).get("id") in map_ids
            ]
            old_positions = unique_positions(rounded_pos(zone.get("position")) for zone in old_zones)

            atlas_zone_ids = [zone_id for zone_id in current_zone_ids if zone_id in game_names]
            atlas_records = [record for zone_id in atlas_zone_ids for record in game_by_name[zone_id]]
            atlas_positions = unique_positions(game_unity_pos(record["pos"]) for record in atlas_records)
            for zone_id in atlas_zone_ids:
                atlas_claims[zone_id].append({"taskId": task_id, "objectiveId": objective_id})

            has_current = bool(current_positions)
            has_old = bool(old_positions)
            has_atlas = bool(atlas_positions)
            pattern = presence_pattern(has_current, has_old, has_atlas)
            row = {
                "taskId": task_id,
                "taskName": task_name,
                "taskNameEn": task_name_en,
                "objectiveIndex": objective_index,
                "objectiveId": objective_id,
                "objective": (
                    translations.get(current_objective.get("description"))
                    or old_objective.get("description")
                    or current_objective.get("description")
                    or objective_id
                ),
                "objectiveEn": atlas_objective_label.get("desc"),
                "type": objective_type,
                "implicitTaskMap": implicit_task_map,
                "pattern": pattern,
                "patternLabel": PATTERN_LABELS[pattern],
                "current": {
                    "objectiveExists": bool(current_objective),
                    "mapLinked": current_map_link,
                    "zoneIds": current_zone_ids,
                    "positions": current_zone_positions,
                    "possiblePositions": current_possible_positions,
                    "pointCount": len(current_positions),
                },
                "old": {
                    "objectiveExists": bool(old_objective),
                    "mapLinked": old_map_link,
                    "positions": old_positions,
                    "pointCount": len(old_positions),
                },
                "atlas": {
                    "zoneIds": atlas_zone_ids,
                    "positions": atlas_positions,
                    "pointCount": len(atlas_positions),
                    "linkBasis": "exact_current_zone_id" if atlas_zone_ids else None,
                },
                "delta": {
                    "currentToOld": delta_summary(current_positions, old_positions),
                    "currentToAtlas": delta_summary(current_positions, atlas_positions),
                    "oldToAtlas": delta_summary(old_positions, atlas_positions),
                },
            }
            objective_rows.append(row)
            task_spatial_rows.append(row)

        if not task_spatial_rows:
            continue
        source_counts = {
            "current": sum(bool(row["current"]["pointCount"]) for row in task_spatial_rows),
            "old": sum(bool(row["old"]["pointCount"]) for row in task_spatial_rows),
            "atlas": sum(bool(row["atlas"]["pointCount"]) for row in task_spatial_rows),
        }
        source_points = {
            "current": sum(row["current"]["pointCount"] for row in task_spatial_rows),
            "old": sum(row["old"]["pointCount"] for row in task_spatial_rows),
            "atlas": sum(row["atlas"]["pointCount"] for row in task_spatial_rows),
        }
        task_rows.append(
            {
                "taskId": task_id,
                "name": task_name,
                "nameEn": task_name_en,
                "trader": atlas_label.get("trader"),
                "wiki": current_task.get("wikiLink"),
                "currentMapBinding": current_task_has_map(current_task, map_ids),
                "oldMapBinding": old_task_has_map(old_task, map_ids),
                "spatialObjectiveCount": len(task_spatial_rows),
                "sourceObjectiveCounts": source_counts,
                "sourcePointCounts": source_points,
                "patternCounts": dict(Counter(row["pattern"] for row in task_spatial_rows)),
                "coveredByUnion": sum(
                    any(row[source]["pointCount"] for source in ("current", "old", "atlas"))
                    for row in task_spatial_rows
                ),
            }
        )

    objective_rows.sort(key=lambda row: (row["taskName"].casefold(), row["objectiveIndex"], row["objectiveId"]))
    task_rows.sort(key=lambda row: (row["name"].casefold(), row["taskId"]))
    pattern_counts = Counter(row["pattern"] for row in objective_rows)
    objective_total = len(objective_rows)

    source_summary: dict[str, dict[str, Any]] = {}
    for source in ("current", "old", "atlas"):
        covered = sum(bool(row[source]["pointCount"]) for row in objective_rows)
        source_summary[source] = {
            "objectivesWithCoordinates": covered,
            "objectiveCoveragePct": pct(covered, objective_total),
            "pointCount": sum(row[source]["pointCount"] for row in objective_rows),
        }
    source_summary["current"]["mapTaskBindings"] = sum(
        current_task_has_map(current_tasks.get(task_id), map_ids) for task_id in task_ids
    )
    source_summary["old"]["mapTaskBindings"] = sum(
        old_task_has_map(old_tasks.get(task_id), map_ids) for task_id in task_ids
    )
    source_summary["atlas"].update(
        {
            "rawTriggerRecords": len(gamedata.get("quest_triggers", [])),
            "rawTriggerIds": len(game_by_name),
            "linkedTriggerIds": len(atlas_claims),
            "unlinkedTriggerIds": len(game_by_name) - len(atlas_claims),
        }
    )

    atlas_triggers: list[dict[str, Any]] = []
    for name, records in sorted(game_by_name.items()):
        atlas_triggers.append(
            {
                "zoneId": name,
                "kind": records[0].get("kind"),
                "family": trigger_family(name),
                "parts": len(records),
                "positions": [game_unity_pos(record["pos"]) for record in records],
                "active": any(record.get("active", True) for record in records),
                "linkedObjectives": atlas_claims.get(name, []),
            }
        )

    union_covered = objective_total - pattern_counts["none"]
    source_info = manifest
    consistency_path = Path(args.consistency).resolve() if args.consistency else None
    game_build = str(safety.get("gameBuild") or parse_consistency(consistency_path))
    public = {
        "schemaVersion": 2,
        "generatedAtUtc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "map": {
            "slug": args.map,
            "atlasSlug": atlas_slug,
            "name": map_config["name"],
            "nameEn": map_config["nameEn"],
            "genitive": map_config["genitive"],
            "locative": map_config["locative"],
            "ids": sorted(map_ids),
        },
        "title": f"Полнота координат квестов: {map_config['name']}",
        "verdict": (
            f"Из {objective_total} известных пространственных целей на карте «{map_config['name']}» "
            f"новая Tarkov.dev содержит координаты для {source_summary['current']['objectivesWithCoordinates']}, "
            f"старая база — для {source_summary['old']['objectivesWithCoordinates']}, а свежий Atlas удалось "
            f"надёжно связать с {source_summary['atlas']['objectivesWithCoordinates']}. Без догадок объединение "
            f"трёх источников покрывает {union_covered} из {objective_total}; пустыми остаются "
            f"{pattern_counts['none']}."
        ),
        "summary": {
            "tasksCompared": len(task_rows),
            "spatialObjectives": objective_total,
            "unionCoveredObjectives": union_covered,
            "unionCoveragePct": pct(union_covered, objective_total),
            "uncoveredObjectives": pattern_counts["none"],
            "sources": source_summary,
            "patterns": {key: pattern_counts[key] for key in PATTERN_LABELS},
        },
        "safety": {
            "passed": bool(safety.get("safe")),
            "gameBuild": game_build,
            "gameWasStopped": bool(safety.get("gameWasStopped")),
            "launchedOrAttachedToGame": bool(safety.get("launchedOrAttachedToGame")),
            "checkedFileCount": safety.get("checkedFileCount"),
            "filesystemEventCount": safety.get("filesystemEventCount"),
            "metadataChangeCount": safety.get("metadataChangeCount"),
            "atlasCommit": safety.get("atlasCommit"),
            "extractorSha256": safety.get("extractorSha256"),
            "derivedOutputSha256": safety.get("outputSha256"),
        },
        "sources": {
            "current": {
                "label": "Новая Tarkov.dev",
                "url": "https://json.tarkov.dev/regular/tasks",
                "tasksSha256": sha256(current_path),
                "translationsUrl": source_info["tarkov_dev_tasks_ru"]["url"],
                "translationsLastModified": source_info["tarkov_dev_tasks_ru"].get("last_modified"),
                "role": "current public quest catalogue and coordinates",
            },
            "old": {
                "label": "Старая база Raidex",
                "sha256": source_info["raidex_legacy_dump_ru"]["sha256"],
                "commit": "2cf6a7bca01212787b1efe0712384052e4b6bb02",
                "captured": "2026-05-06",
                "role": "tracked historical Tarkov.dev GraphQL snapshot",
            },
            "atlas": {
                "label": "Atlas · текущий клиент EFT",
                "repository": "https://github.com/ConocoFieldsForever/atlas",
                "commit": safety.get("atlasCommit"),
                "gameBuild": game_build,
                "license": "MIT extractor; raw game assets are not redistributed",
                "role": "fresh raw scene-trigger geometry, not an independent quest catalogue",
            },
        },
        "method": [
            "Строим объединённый список пространственных целей, которые новая или старая база относит к выбранной карте.",
            "Считаем источник полным по цели только если он даёт хотя бы одну координату; наличие названия или пустого objective не засчитывается.",
            "Для Atlas используем только сырые triggers из текущего клиента EFT. Публичный Atlas tasks.json не считается отдельной базой, потому что собирается поверх Tarkov.dev.",
            "Atlas trigger прикрепляется к цели только при полном равенстве current Tarkov.dev zone.id и имени trigger в Unity-сцене.",
            "SPT, ручные смысловые правила и поиск ближайшей координаты не участвуют в сравнении трёх источников.",
            "Отдельно публикуем все Atlas trigger ID, включая те, для которых ни новая, ни старая база не дают строгого objective-to-zone ключа.",
        ],
        "tasks": task_rows,
        "objectives": objective_rows,
        "atlasTriggers": atlas_triggers,
    }

    out = Path(args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(public, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[report] {len(task_rows)} tasks, {objective_total} spatial objectives -> {out}")
    print(f"[report] current={source_summary['current']}, old={source_summary['old']}")
    print(f"[report] atlas={source_summary['atlas']}, patterns={dict(pattern_counts)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
