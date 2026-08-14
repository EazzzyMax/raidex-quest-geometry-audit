#!/usr/bin/env python3
"""Build the public, derived Shoreline comparison dataset.

Raw Unity assets, Atlas gamedata, full SPT data, historical dumps and local paths stay in the
ignored private directory. The public JSON contains only quest metadata, trigger identifiers,
derived centers/extents and audit provenance required by the HTML report.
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
STATUS_ORDER = {
    "unresolved": 0,
    "game_derived": 1,
    "game_spt": 2,
    "game_current": 3,
    "tdev_possible": 4,
    "rule_only": 5,
    "other_map": 6,
}

# Four current 1.1 objectives were added after SPT's catalog froze. They remain derivable from the
# current scene and current Tarkov.dev task structure. Each rule is deliberately narrow and is
# exposed verbatim in the report rather than silently treated as an upstream fact.
MANUAL_LINKS = {
    "6a5de9b9fee6abb95244f018": {
        "map": "shoreline",
        "zone_ids": ["shoreline_car_artem"],
        "reason": (
            "Current objective says to mark Artyom's car; the same task's visit objective is at "
            "the car and the current scene ships the colocated place trigger shoreline_car_artem."
        ),
        "method": "Семантика внутри одного квеста + совпадающий текущий триггер",
    },
    "6a6072ab2b1e6883ea9d9311": {
        "map": "shoreline",
        "zone_ids": ["ter_013_area_4"],
        "reason": (
            "The objective is the newly added fourth ambulance. The first three objective/trigger "
            "pairs are ter_013_area_1..3 and the current scene ships the indexed sibling area_4."
        ),
        "method": "Индексированный соседний триггер внутри того же квеста",
    },
    "6a61fc7472fae1c698d421eb": {
        "map": "shoreline",
        "zone_ids": ["place_SIGNAL_01_1"],
        "reason": (
            "Ill-Wisher is the current rewrite of Signal - Part 1. Tarkov.dev still locates the "
            "paired first visit objective at this exact current scene trigger."
        ),
        "method": "Парная текущая visit-цель после переработки квеста",
    },
    "6a61fc76ed2d982d9dea238d": {
        "map": "shoreline",
        "zone_ids": ["place_SIGNAL_01_2"],
        "reason": (
            "Ill-Wisher is the current rewrite of Signal - Part 1. Tarkov.dev still locates the "
            "paired second visit objective at this exact current scene trigger."
        ),
        "method": "Парная текущая visit-цель после переработки квеста",
    },
    "6a576ccec23300f0309ab511": {
        "map": "factory",
        "zone_ids": ["factory_gas_leave_item"],
        "reason": (
            "Цель требует оставить газоанализатор в лаборатории Завода; текущая сцена содержит "
            "однозначный place-item trigger factory_gas_leave_item."
        ),
        "method": "Типизированный trigger с точным назначением внутри того же помещения",
    },
    "6a56800fc1311a6bb4cecf9b": {
        "map": "factory",
        "zone_ids": ["factory_gas_visit_place"],
        "reason": (
            "Цель требует найти лабораторию с газоанализаторами; текущая сцена содержит "
            "однозначный visit trigger factory_gas_visit_place."
        ),
        "method": "Типизированный trigger с точным назначением внутри того же помещения",
    },
    "675c0444db2b69f48942f37c": {
        "map": "customs",
        "zone_ids": [
            "TerragroupBOX_1",
            "TerragroupBOX_2",
            "TerragroupBOX_3",
            "TerragroupBOX_4",
            "TerragroupBOX_5",
            "TerragroupBOX_6",
            "TerragroupBOX_7",
        ],
        "reason": (
            "Текущая цель объединяет семь старых mark-условий в «пометить любой груз». "
            "Сцена содержит все семь типизированных TerragroupBOX_1…7."
        ),
        "method": "Объединённая current-цель → полное одноимённое семейство текущих triggers",
    },
    "6a574fe188bf38e4f6c954f6": {
        "map": "customs",
        "zone_ids": ["TerragroupBOX_1_visit_place"],
        "reason": "Первая visit-цель и текущий индексированный trigger BOX_1 совпадают по номеру и назначению.",
        "method": "Индексированное семейство внутри одного квеста",
    },
    "6a574ff13e5804d879146872": {
        "map": "customs",
        "zone_ids": ["TerragroupBOX_2_visit_place"],
        "reason": "Вторая visit-цель и текущий индексированный trigger BOX_2 совпадают по номеру и назначению.",
        "method": "Индексированное семейство внутри одного квеста",
    },
    "6a574ff78f1b3fc8bdbb8755": {
        "map": "customs",
        "zone_ids": ["TerragroupBOX_3_visit_place"],
        "reason": "Третья visit-цель и текущий индексированный trigger BOX_3 совпадают по номеру и назначению.",
        "method": "Индексированное семейство внутри одного квеста",
    },
    "6a574ffc261a237f28375818": {
        "map": "customs",
        "zone_ids": ["TerragroupBOX_4_visit_place"],
        "reason": "Четвёртая visit-цель и текущий индексированный trigger BOX_4 совпадают по номеру и назначению.",
        "method": "Индексированное семейство внутри одного квеста",
    },
    "6a575000eddb07c675a2567c": {
        "map": "customs",
        "zone_ids": ["TerragroupBOX_5_visit_place"],
        "reason": "Пятая visit-цель и текущий индексированный trigger BOX_5 совпадают по номеру и назначению.",
        "method": "Индексированное семейство внутри одного квеста",
    },
    "6a575004d14917ff71ab6aec": {
        "map": "customs",
        "zone_ids": ["TerragroupBOX_6_visit_place"],
        "reason": "Шестая visit-цель и текущий индексированный trigger BOX_6 совпадают по номеру и назначению.",
        "method": "Индексированное семейство внутри одного квеста",
    },
    "6a57500b923ac62ea96d47aa": {
        "map": "customs",
        "zone_ids": ["TerragroupBOX_7_visit_place"],
        "reason": "Седьмая visit-цель и текущий индексированный trigger BOX_7 совпадают по номеру и назначению.",
        "method": "Индексированное семейство внутри одного квеста",
    },
    "6a5c10e883a51e292d11b976": {
        "map": "customs",
        "zone_ids": ["customs_medblock_leave_item"],
        "reason": (
            "Цель требует оставить шланг в медлаборатории Таможни; текущая сцена содержит "
            "однозначный place-item trigger customs_medblock_leave_item."
        ),
        "method": "Типизированный trigger с точным назначением внутри того же помещения",
    },
}

# The row remains in the full task table, but the objective is not counted as relevant to this map.
# This prevents a task-level map from overriding an objective that explicitly names another map.
MAP_RELEVANCE_EXCLUSIONS = {
    ("factory", "6a6070549ba7daf0a3ca7ae9"): (
        "Цель явно требует комнату Санитара на Лаборатории; task.map=Factory не делает её целью Завода."
    ),
}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def values(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, dict):
        return list(value.values())
    return list(value or [])


def unique(items: Iterable[str | None]) -> list[str]:
    return list(dict.fromkeys(item for item in items if item))


def rounded_pos(position: dict[str, Any] | list[Any] | None) -> list[float] | None:
    if isinstance(position, dict) and all(key in position for key in "xyz"):
        return [round(float(position["x"]), 2), round(float(position["y"]), 2), round(float(position["z"]), 2)]
    if isinstance(position, list) and len(position) >= 3:
        return [round(float(position[0]), 2), round(float(position[1]), 2), round(float(position[2]), 2)]
    return None


def game_unity_pos(viewer_position: list[Any]) -> list[float]:
    # Atlas stores viewer = diag(-1,1,1) * Unity. The report compares everything in Unity world.
    return [round(-float(viewer_position[0]), 2), round(float(viewer_position[1]), 2), round(float(viewer_position[2]), 2)]


def distance(left: list[float], right: list[float]) -> float:
    return math.dist(left, right)


def nearest_distances(source: list[list[float]], target: list[list[float]]) -> list[float]:
    if not source or not target:
        return []
    return [min(distance(point, other) for other in target) for point in source]


def delta_summary(source: list[list[float]], target: list[list[float]]) -> dict[str, float] | None:
    distances = nearest_distances(source, target)
    if not distances:
        return None
    return {
        "median": round(statistics.median(distances), 3),
        "max": round(max(distances), 3),
    }


def spt_zone_ids(condition: Any) -> list[str]:
    found: list[str] = []

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for key in ("zoneId", "zoneIds"):
                raw = value.get(key)
                if isinstance(raw, str):
                    found.append(raw)
                elif isinstance(raw, list):
                    found.extend(item for item in raw if isinstance(item, str))
            if value.get("conditionType") in {"VisitPlace", "LaunchFlare"}:
                raw = value.get("target")
                candidates = [raw] if isinstance(raw, str) else raw if isinstance(raw, list) else []
                found.extend(
                    item for item in candidates if isinstance(item, str) and len(item) != 24
                )
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)

    walk(condition)
    return unique(found)


def spt_objectives(task: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    if not task:
        return result
    for bucket in (task.get("conditions") or {}).values():
        if not isinstance(bucket, list):
            continue
        for condition in bucket:
            if isinstance(condition, dict) and condition.get("id"):
                result[condition["id"]] = condition
    return result


def legacy_objectives(task: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    return {row["id"]: row for row in (task or {}).get("objectives", []) if row.get("id")}


def task_has_current_map(task: dict[str, Any], map_ids: set[str]) -> bool:
    if task.get("map") in map_ids:
        return True
    for objective in task.get("objectives", []):
        if any(map_id in map_ids for map_id in (objective.get("maps") or [])):
            return True
        if any(zone.get("map") in map_ids for zone in objective.get("zones", [])):
            return True
        if any(row.get("map") in map_ids for row in objective.get("possibleLocations", [])):
            return True
    return False


def task_has_legacy_map(task: dict[str, Any] | None, map_ids: set[str]) -> bool:
    if not task:
        return False
    if (task.get("map") or {}).get("id") in map_ids:
        return True
    for objective in task.get("objectives", []):
        if any((row or {}).get("id") in map_ids for row in objective.get("maps", [])):
            return True
        if any((zone.get("map") or {}).get("id") in map_ids for zone in objective.get("zones", [])):
            return True
    return False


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
    raw_tasks_path = private / "tarkov-json-cache" / "tasks.json"
    raw_maps_path = private / "tarkov-json-cache" / "maps.json"
    tasks_ru_path = private / "sources" / "tarkov_dev_tasks_ru.json"
    spt_path = private / "sources" / "spt_quests_4_1_2.json"
    legacy_path = private / "sources" / "raidex_legacy_dump_ru.json"
    game_path = private / f"{atlas_slug}-gamedata.json"
    atlas_tasks_path = private / "atlas-workspace" / "out" / "tasks.json"
    safety_path = private / "safety-audit" / atlas_slug / "verdict.json"
    source_manifest_path = private / "sources" / "manifest.json"

    raw_document = load_json(raw_tasks_path)
    raw_tasks = values(raw_document["data"]["tasks"])
    raw_by_id = {task["id"]: task for task in raw_tasks}
    maps_document = load_json(raw_maps_path)
    maps = values(maps_document["data"]["maps"])
    map_names = {row["id"]: row.get("normalizedName") for row in maps}
    translations = load_json(tasks_ru_path)["data"]
    spt = load_json(spt_path)
    legacy_tasks = load_json(legacy_path)["data"]["tasks"]
    legacy_by_id = {task["id"]: task for task in legacy_tasks}
    atlas_tasks = load_json(atlas_tasks_path)
    atlas_by_id = {task["id"]: task for task in atlas_tasks["tasks"]}
    gamedata = load_json(game_path)
    safety = load_json(safety_path)
    source_manifest = load_json(source_manifest_path)

    if not safety.get("safe"):
        raise SystemExit(f"Safety verdict is not PASS for {args.map}: {safety_path}")
    if safety.get("mapSlug") != atlas_slug:
        raise SystemExit(
            f"Safety verdict map mismatch: expected {atlas_slug}, got {safety.get('mapSlug')}"
        )
    if safety.get("outputSha256") != sha256(game_path):
        raise SystemExit(f"Extracted gamedata hash does not match the safety verdict: {game_path}")

    game_by_name: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for trigger in gamedata.get("quest_triggers", []):
        game_by_name[trigger["name"]].append(trigger)
    game_names = set(game_by_name)

    current_task_ids = {task["id"] for task in raw_tasks if task_has_current_map(task, map_ids)}
    legacy_task_ids = {
        task["id"]
        for task in raw_tasks
        if task_has_legacy_map(legacy_by_id.get(task["id"]), map_ids)
    }
    spt_game_task_ids: set[str] = set()
    for task in raw_tasks:
        for condition in spt_objectives(spt.get(task["id"])).values():
            if any(zone_id in game_names for zone_id in spt_zone_ids(condition)):
                spt_game_task_ids.add(task["id"])
                break
    manual_task_ids = {
        task["id"]
        for task in raw_tasks
        if any(
            objective.get("id") in MANUAL_LINKS
            and MANUAL_LINKS[objective["id"]].get("map") == args.map
            for objective in task.get("objectives", [])
        )
    }
    task_ids = current_task_ids | legacy_task_ids | spt_game_task_ids | manual_task_ids

    objective_rows: list[dict[str, Any]] = []
    task_rows: list[dict[str, Any]] = []
    claimed_names: set[str] = set()

    for task in raw_tasks:
        if task["id"] not in task_ids:
            continue
        task_id = task["id"]
        atlas_task = atlas_by_id.get(task_id, {})
        legacy_task = legacy_by_id.get(task_id)
        legacy_by_obj = legacy_objectives(legacy_task)
        spt_task = spt.get(task_id)
        spt_by_obj = spt_objectives(spt_task)
        task_current = task_id in current_task_ids
        task_legacy = task_id in legacy_task_ids
        task_spt = task_id in spt_game_task_ids
        task_ru = translations.get(task.get("name")) or task.get("normalizedName") or task_id
        task_objectives: list[dict[str, Any]] = []

        for index, objective in enumerate(task.get("objectives", []), start=1):
            objective_id = objective.get("id")
            legacy_objective = legacy_by_obj.get(objective_id, {})
            current_zones = [
                zone for zone in objective.get("zones", []) if zone.get("map") in map_ids
            ]
            current_zone_ids = unique(zone.get("id") for zone in current_zones)
            current_coords = [
                point for point in (rounded_pos(zone.get("position")) for zone in current_zones) if point
            ]
            possible_coords: list[list[float]] = []
            for location in objective.get("possibleLocations", []):
                if location.get("map") in map_ids:
                    possible_coords.extend(
                        point
                        for point in (rounded_pos(row) for row in location.get("positions", []))
                        if point
                    )
            legacy_zones = [
                zone
                for zone in legacy_objective.get("zones", [])
                if (zone.get("map") or {}).get("id") in map_ids
            ]
            legacy_coords = [
                point for point in (rounded_pos(zone.get("position")) for zone in legacy_zones) if point
            ]
            spt_ids = spt_zone_ids(spt_by_obj.get(objective_id, {}))
            manual = MANUAL_LINKS.get(objective_id)
            if manual and manual.get("map") != args.map:
                manual = None
            manual_ids = manual["zone_ids"] if manual else []

            current_game_ids = [zone_id for zone_id in current_zone_ids if zone_id in game_names]
            spt_game_ids = [zone_id for zone_id in spt_ids if zone_id in game_names]
            manual_game_ids = [zone_id for zone_id in manual_ids if zone_id in game_names]
            matched_ids = unique(current_game_ids + spt_game_ids + manual_game_ids)
            for name in matched_ids:
                claimed_names.add(name)

            game_records = [record for name in matched_ids for record in game_by_name[name]]
            game_coords = [game_unity_pos(record["pos"]) for record in game_records]
            game_parts = [
                {
                    "zoneId": record["name"],
                    "position": game_unity_pos(record["pos"]),
                    "kind": record.get("kind"),
                    "extent": rounded_pos([*(record.get("extent") or [None, None]), 0])[:2]
                    if record.get("extent")
                    else None,
                    "active": bool(record.get("active", True)),
                }
                for record in game_records
            ]

            explicit_maps = unique(
                [map_names.get(mid, mid) for mid in objective.get("maps", [])]
                + [map_names.get(zone.get("map"), zone.get("map")) for zone in objective.get("zones", [])]
                + [map_names.get(row.get("map"), row.get("map")) for row in objective.get("possibleLocations", [])]
            )
            legacy_relevant = bool(legacy_coords) or any(
                (row or {}).get("id") in map_ids for row in legacy_objective.get("maps", [])
            )
            task_map_is_current = task.get("map") in map_ids
            relevance_note = MAP_RELEVANCE_EXCLUSIONS.get((args.map, objective_id))
            objective_relevant = bool(
                current_zones
                or possible_coords
                or any(map_id in map_ids for map_id in (objective.get("maps") or []))
                or legacy_relevant
                or matched_ids
                or (task_map_is_current and not explicit_maps)
            )
            if relevance_note:
                objective_relevant = False

            if current_game_ids:
                status = "game_current"
                status_label = "Tarkov.dev ↔ текущая игра"
            elif manual_game_ids and set(manual_game_ids) - set(spt_game_ids):
                status = "game_derived"
                status_label = "Восстановлено строгим правилом"
            elif spt_game_ids:
                status = "game_spt"
                status_label = "Восстановлено: SPT ID ↔ текущая игра"
            elif manual_game_ids:
                status = "game_derived"
                status_label = "Восстановлено строгим правилом"
            elif current_zones:
                status = "unresolved"
                status_label = "Tarkov.dev не совпал с игрой"
            elif possible_coords:
                status = "tdev_possible"
                status_label = "Точки предмета только в Tarkov.dev"
            elif objective_relevant and objective.get("type") in SPATIAL_TYPES:
                status = "unresolved"
                status_label = "Координаты не найдены"
            elif objective_relevant:
                status = "rule_only"
                status_label = "Зональный триггер не требуется"
            else:
                status = "other_map"
                status_label = "Цель относится к другой карте/общая"

            row = {
                "taskId": task_id,
                "taskName": task_ru,
                "taskNameEn": atlas_task.get("name") or task.get("normalizedName"),
                "trader": atlas_task.get("trader"),
                "objectiveIndex": index,
                "objectiveId": objective_id,
                "objective": translations.get(objective.get("description")) or objective.get("description"),
                "objectiveEn": next(
                    (row.get("desc") for row in atlas_task.get("objectives", []) if row.get("id") == objective_id),
                    objective.get("description"),
                ),
                "type": objective.get("type"),
                "mapRelevant": objective_relevant,
                "relevanceNote": relevance_note,
                "explicitMaps": explicit_maps,
                "status": status,
                "statusLabel": status_label,
                "tarkovDev": {
                    "zoneIds": current_zone_ids,
                    "positions": current_coords,
                    "possiblePositions": possible_coords,
                },
                "game": {
                    "zoneIds": matched_ids,
                    "parts": game_parts,
                    "positions": game_coords,
                },
                "sptBridge": {
                    "zoneIds": spt_ids,
                    "taskName": (spt_task or {}).get("QuestName"),
                    "used": bool(spt_game_ids and not current_game_ids),
                },
                "legacy": {
                    "positions": legacy_coords,
                    "taskName": (legacy_task or {}).get("name"),
                },
                "delta": {
                    "tarkovDevToGame": delta_summary(current_coords, game_coords),
                    "legacyToGame": delta_summary(legacy_coords, game_coords),
                },
                "derivation": manual,
            }
            objective_rows.append(row)
            task_objectives.append(row)

        task_counts = Counter(row["status"] for row in task_objectives)
        task_status = min(task_counts, key=lambda status: STATUS_ORDER[status])
        recovered_map = not task_current and (task_legacy or task_spt or task_id in manual_task_ids)
        task_rows.append(
            {
                "taskId": task_id,
                "name": task_ru,
                "nameEn": atlas_task.get("name") or task.get("normalizedName"),
                "normalizedName": task.get("normalizedName"),
                "trader": atlas_task.get("trader"),
                "minLevel": task.get("minPlayerLevel") or 0,
                "wiki": task.get("wikiLink"),
                "currentTarkovDevSaysMap": task_current,
                "legacySaysMap": task_legacy,
                "currentGameBridgeSaysMap": task_spt or task_id in manual_task_ids,
                "recoveredMapBinding": recovered_map,
                "status": task_status,
                "objectiveCount": len(task_objectives),
                "mapObjectiveCount": sum(row["mapRelevant"] for row in task_objectives),
                "statusCounts": dict(task_counts),
            }
        )

    game_only: list[dict[str, Any]] = []
    for name, records in sorted(game_by_name.items()):
        if name in claimed_names:
            continue
        first = records[0]
        game_only.append(
            {
                "zoneId": name,
                "kind": first.get("kind"),
                "family": trigger_family(name),
                "parts": len(records),
                "positions": [game_unity_pos(record["pos"]) for record in records],
                "active": any(record.get("active", True) for record in records),
            }
        )

    objective_status_counts = Counter(row["status"] for row in objective_rows)
    relevant_rows = [row for row in objective_rows if row["mapRelevant"]]
    relevant_status_counts = Counter(row["status"] for row in relevant_rows)
    source_info = source_manifest["sources"]
    consistency_path = Path(args.consistency).resolve() if args.consistency else None
    game_build = parse_consistency(consistency_path)
    safety["gameBuild"] = game_build

    public = {
        "schemaVersion": 1,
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
        "title": f"Аудит координат квестов: {map_config['name']}",
        "verdict": (
            f"Atlas безопасно извлёк {len(gamedata.get('quest_triggers', []))} trigger-записей "
            f"из текущей сцены карты «{map_config['name']}». Tarkov.dev напрямую сохраняет "
            "лишь часть привязок; строгие ID-мосты показывают, что можно восстановить без "
            "координатного угадывания."
        ),
        "summary": {
            "tasksAudited": len(task_rows),
            "currentTarkovDevTasks": len(current_task_ids),
            "recoveredTaskBindings": sum(row["recoveredMapBinding"] for row in task_rows),
            "objectivesAudited": len(objective_rows),
            "mapRelevantObjectives": len(relevant_rows),
            "gameTriggerRecords": len(gamedata.get("quest_triggers", [])),
            "gameTriggerIds": len(game_by_name),
            "claimedGameTriggerIds": len(claimed_names),
            "gameOnlyTriggerIds": len(game_only),
            "currentExactObjectives": relevant_status_counts["game_current"],
            "sptRestoredObjectives": relevant_status_counts["game_spt"],
            "derivedObjectives": relevant_status_counts["game_derived"],
            "unresolvedObjectives": relevant_status_counts["unresolved"],
            "possibleLocationObjectives": relevant_status_counts["tdev_possible"],
            "ruleOnlyObjectives": relevant_status_counts["rule_only"],
        },
        "statusCounts": dict(objective_status_counts),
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
            "tarkovDev": {
                "tasksUrl": "https://json.tarkov.dev/regular/tasks",
                "translationsUrl": source_info["tarkov_dev_tasks_ru"]["url"],
                "translationsLastModified": source_info["tarkov_dev_tasks_ru"].get("last_modified"),
                "tasksSha256": sha256(raw_tasks_path),
                "translationsSha256": source_info["tarkov_dev_tasks_ru"]["sha256"],
            },
            "atlas": {
                "repository": "https://github.com/ConocoFieldsForever/atlas",
                "commit": safety.get("atlasCommit"),
                "license": "MIT (extractor source); game-derived raw assets are not redistributed",
            },
            "spt": {
                "url": source_info["spt_quests_4_1_2"]["url"],
                "sha256": source_info["spt_quests_4_1_2"]["sha256"],
                "version": "SPT 4.1.2 / EFT 0.16.9.5.40743",
                "license": "CC BY-NC-SA 4.0; used only as an attributed objectiveId-to-zoneId verifier",
            },
            "legacy": {
                "sha256": source_info["raidex_legacy_dump_ru"]["sha256"],
                "commit": "2cf6a7bca01212787b1efe0712384052e4b6bb02",
                "captured": "2026-05-06",
                "role": "historical coordinate cross-check only",
            },
        },
        "method": [
            "Берём актуальный граф квестов Tarkov.dev и его текущие русские переводы.",
            f"При полностью закрытом EFT читаем Atlas-экстрактором типизированные quest triggers из Unity-сцен карты «{map_config['name']}».",
            "Соединяем Tarkov.dev zone.id только с полностью совпадающим именем trigger в текущей игре.",
            "Для пустых zones используем SPT 4.1.2 лишь как старый мост objectiveId → zoneId, после чего обязательно требуем этот zoneId в текущей сцене EFT.",
            "Если применяется узкое ручное или индексированное правило, оно раскрывается прямо в строке; свободного поиска по радиусу в результате нет.",
            "Сравниваем центры текущей игры с отслеживаемым снимком Raidex от мая и не скрываем строки без уверенного соответствия.",
        ],
        "tasks": sorted(task_rows, key=lambda row: (row["name"].casefold(), row["taskId"])),
        "objectives": sorted(
            objective_rows,
            key=lambda row: (row["taskName"].casefold(), row["objectiveIndex"], row["objectiveId"]),
        ),
        "gameOnlyTriggers": game_only,
    }

    out = Path(args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(public, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[report] {len(task_rows)} tasks, {len(objective_rows)} objectives -> {out}")
    print(f"[report] relevant statuses: {dict(relevant_status_counts)}")
    print(f"[report] {len(game_only)} current game trigger ids remain unlinked")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
