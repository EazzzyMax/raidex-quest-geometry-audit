const REPORTS = {
  shoreline: "data/report.json",
  factory: "data/factory-report.json",
  customs: "data/customs-report.json",
};

const requestedMap = new URLSearchParams(window.location.search).get("map") || "shoreline";
const state = { data: null, map: REPORTS[requestedMap] ? requestedMap : "shoreline" };
const $ = (selector) => document.querySelector(selector);
const normalize = (value) => String(value ?? "").toLocaleLowerCase("ru-RU");
const fmt = new Intl.NumberFormat("ru-RU");

function node(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = String(text);
  return element;
}

function pluralRu(value, one, few, many) {
  const mod100 = Math.abs(value) % 100;
  const mod10 = mod100 % 10;
  if (mod100 > 10 && mod100 < 20) return many;
  if (mod10 === 1) return one;
  if (mod10 >= 2 && mod10 <= 4) return few;
  return many;
}

function coords(points, empty = "—") {
  if (!points?.length) return node("span", "empty", empty);
  const wrap = node("div", "coords");
  points.forEach((point) => wrap.append(node("code", "coord", point.map((value) => Number(value).toFixed(2)).join(", "))));
  return wrap;
}

function detailTitle(title, subtitle, id) {
  const wrap = node("div");
  wrap.append(node("span", "cell-title", title));
  if (subtitle) wrap.append(node("span", "cell-sub", subtitle));
  if (id) wrap.append(node("code", "cell-code", id));
  return wrap;
}

function evidence(kind, label) {
  const classes = {
    current: "evidence--current",
    old: "evidence--old",
    atlas: "evidence--atlas",
    complete: "evidence--complete",
    partial: "evidence--partial",
    missing: "evidence--missing",
    neutral: "evidence--neutral",
  };
  return node("span", `evidence ${classes[kind] || classes.neutral}`, label);
}

function deltaNode(delta, label) {
  if (!delta) return null;
  const warn = delta.max > 5;
  return node("span", `delta${warn ? " delta--warn" : ""}`, `${label}: median ${delta.median} м · max ${delta.max} м`);
}

function objectiveSearchText(row) {
  return normalize([
    row.taskName, row.taskNameEn, row.taskId, row.objective, row.objectiveEn,
    row.objectiveId, row.type, ...row.current.zoneIds, ...row.atlas.zoneIds,
  ].join(" "));
}

function renderSummary(data) {
  const map = data.map;
  const summary = data.summary;
  const sources = summary.sources;
  document.title = `Raidex — полнота координат квестов ${map.genitive}`;
  $("#page-description").setAttribute("content", `Полнота координат квестов карты «${map.name}» в новой Tarkov.dev, старой базе Raidex и свежем Atlas-датамайне.`);
  $("#page-eyebrow").textContent = `SOURCE COMPLETENESS · ${map.nameEn.toUpperCase()} · EFT 1.1`;
  $("#page-title").textContent = `Сколько координат квестов реально есть на ${map.locative}`;
  $("#sources-heading").textContent = `Новая база, старая база и свежая сцена «${map.name}»`;
  $("#tasks-heading").textContent = `Сводка по квестам карты «${map.name}»`;
  $("#verdict-copy").textContent = data.verdict;
  $("#trigger-search").placeholder = `Например, ${map.atlasSlug}_ или place_`;
  $("#source-json-link").href = REPORTS[state.map];
  $("#footer-label").textContent = `Raidex · ${map.nameEn} three-source comparison`;
  $("#footer-build").textContent = `EFT ${data.safety.gameBuild} · Atlas ${data.safety.atlasCommit.slice(0, 8)}`;
  $("#audit-status").textContent = data.safety.passed ? "PASS" : "FAIL";
  $("#audit-status").style.color = data.safety.passed ? "var(--green)" : "var(--red)";
  $("#audit-date").textContent = new Date(data.generatedAtUtc).toLocaleString("ru-RU", { dateStyle: "medium", timeStyle: "short" });
  $("#limitations-copy").textContent = `Atlas нашёл ${sources.atlas.rawTriggerIds} уникальных игровых маркеров в текущем клиенте, но только ${sources.atlas.linkedTriggerIds} из них удалось надёжно связать с квестовыми целями по точному zone ID новой Tarkov.dev. Остальные ${sources.atlas.unlinkedTriggerIds} нельзя честно назвать конкретными целями без четвёртого источника или ручной разметки.`;
  $("#atlas-intro").textContent = `Atlas нашёл ${sources.atlas.rawTriggerRecords} записей / ${sources.atlas.rawTriggerIds} уникальных игровых маркеров. Надёжно связаны с квестовыми целями ${sources.atlas.linkedTriggerIds}; без точного objective-ключа остаются ${sources.atlas.unlinkedTriggerIds}.`;

  document.querySelectorAll("[data-map-link]").forEach((link) => {
    const active = link.dataset.mapLink === state.map;
    link.classList.toggle("is-active", active);
    if (active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });

  const metrics = [
    [summary.spatialObjectives, "пространственных целей в объединённом списке", ""],
    [`${summary.unionCoveredObjectives} / ${summary.spatialObjectives}`, `имеют координаты хотя бы в одном источнике · ${summary.unionCoveragePct}%`, ""],
    [`${sources.current.objectiveCoveragePct}%`, "покрытие новой Tarkov.dev", "metric--current"],
    [`${sources.old.objectiveCoveragePct}%`, "покрытие старой базы", "metric--old"],
    [`${sources.atlas.objectiveCoveragePct}%`, "целей строго связаны со свежим Atlas", "metric--atlas"],
  ];
  metrics.forEach(([value, label, extra]) => {
    const item = node("div", `metric ${extra}`.trim());
    item.append(node("strong", "", value), node("span", "", label));
    $("#summary-rail").append(item);
  });
}

function sourceCard(kind, title, subtitle, source, total) {
  const article = node("article", `source-card source-card--${kind}`);
  const header = node("div", "source-card__header");
  header.append(node("h3", "", title), evidence(kind, subtitle));
  const score = node("div", "source-card__score");
  score.append(
    node("strong", "", `${source.objectivesWithCoordinates} / ${total}`),
    node("span", "", `${source.objectiveCoveragePct}% целей с координатами`),
  );
  const track = node("div", "coverage-track");
  const fill = node("span", "");
  fill.style.width = `${source.objectiveCoveragePct}%`;
  track.append(fill);
  const facts = node("dl", "source-card__facts");
  const addFact = (label, value) => {
    facts.append(node("dt", "", label), node("dd", "", value));
  };
  addFact("Координатных точек", fmt.format(source.pointCount));
  addFact("Целей без координат", fmt.format(total - source.objectivesWithCoordinates));
  if (kind === "atlas") {
    addFact("Всего игровых маркеров", fmt.format(source.rawTriggerIds));
    addFact("Надёжно связанных маркеров", fmt.format(source.linkedTriggerIds));
  }
  article.append(header, score, track, facts);
  return article;
}

function renderSources(data) {
  const summary = data.summary;
  const sources = summary.sources;
  const comparison = $("#source-comparison");
  comparison.append(
    sourceCard("current", "Новая Tarkov.dev", "актуальный REST", sources.current, summary.spatialObjectives),
    sourceCard("old", "Старая база Raidex", "снимок 06.05", sources.old, summary.spatialObjectives),
    sourceCard("atlas", "Atlas · текущая игра", `EFT ${data.safety.gameBuild}`, sources.atlas, summary.spatialObjectives),
  );

  const recovered = summary.patterns.old_only;
  const findings = [
    {
      number: `${sources.old.objectiveCoveragePct}% vs ${sources.current.objectiveCoveragePct}%`,
      title: "Старая база сейчас полнее новой",
      body: `Старая база содержит координаты для ${sources.old.objectivesWithCoordinates} целей, новая — для ${sources.current.objectivesWithCoordinates}. Разница не теория: ${recovered} целей остались с координатами только в старом снимке.`,
    },
    {
      number: `${summary.unionCoveredObjectives} / ${summary.spatialObjectives}`,
      title: "Что можем получить объединением",
      body: `Если использовать все три источника без догадок, координаты есть для ${summary.unionCoveredObjectives} целей. Полностью пустыми остаются ${summary.uncoveredObjectives}.`,
    },
    {
      number: `${sources.atlas.linkedTriggerIds} / ${sources.atlas.rawTriggerIds}`,
      title: "Atlas свежий, но не самодостаточный",
      body: `Atlas видит ${sources.atlas.rawTriggerIds} игровых маркеров, однако надёжно связать с квестовыми целями удалось только ${sources.atlas.linkedTriggerIds}. Это свежая геометрия, а не независимая база квестов.`,
    },
  ];
  findings.forEach((finding) => {
    const card = node("article", "finding");
    card.append(node("div", "finding__number", finding.number), node("h3", "", finding.title), node("p", "", finding.body));
    $("#findings").append(card);
  });
}

function sourceCountCell(count, points, total, kind) {
  const cell = node("td");
  const complete = count === total;
  const badgeKind = count === 0 ? "missing" : complete ? kind : "partial";
  cell.append(
    evidence(badgeKind, `${count} / ${total} целей`),
    node("span", "cell-sub", `${points} ${pluralRu(points, "точка", "точки", "точек")}`),
  );
  return cell;
}

function taskRow(row) {
  const tr = document.createElement("tr");
  const total = row.spatialObjectiveCount;
  const current = row.sourceObjectiveCounts.current;
  const old = row.sourceObjectiveCounts.old;
  const atlas = row.sourceObjectiveCounts.atlas;
  tr.dataset.search = normalize([row.name, row.nameEn, row.taskId, row.trader].join(" "));
  tr.dataset.currentGap = current < total ? "yes" : "no";
  tr.dataset.oldRecovers = old > current ? "yes" : "no";
  tr.dataset.uncovered = row.coveredByUnion < total ? "yes" : "no";

  const name = node("td");
  const title = detailTitle(row.name, row.nameEn, row.taskId);
  if (row.wiki) {
    const link = node("a", "table-link", "Wiki");
    link.href = row.wiki; link.target = "_blank"; link.rel = "noreferrer";
    title.append(link);
  }
  name.append(title);
  const objectiveCount = node("td");
  objectiveCount.append(node("strong", "cell-title", total), node("span", "cell-sub", "целей сравнивается"));
  const union = node("td");
  union.append(evidence(row.coveredByUnion === total ? "complete" : "partial", `${row.coveredByUnion} / ${total}`));
  if (row.patternCounts.old_only) union.append(node("span", "cell-sub recovered", `только старая: ${row.patternCounts.old_only}`));
  if (row.patternCounts.none) union.append(node("span", "cell-sub missing-text", `нет нигде: ${row.patternCounts.none}`));
  tr.append(
    name,
    objectiveCount,
    sourceCountCell(current, row.sourcePointCounts.current, total, "current"),
    sourceCountCell(old, row.sourcePointCounts.old, total, "old"),
    sourceCountCell(atlas, row.sourcePointCounts.atlas, total, "atlas"),
    union,
  );
  return tr;
}

function renderTasks(data) {
  const tbody = $("#tasks-table tbody");
  data.tasks.forEach((row) => tbody.append(taskRow(row)));
  const apply = () => {
    const query = normalize($("#task-search").value.trim());
    const filter = $("#task-filter").value;
    let shown = 0;
    tbody.querySelectorAll("tr").forEach((tr) => {
      const flag = filter === "all" || (filter === "current_gap" && tr.dataset.currentGap === "yes")
        || (filter === "old_recovers" && tr.dataset.oldRecovers === "yes")
        || (filter === "uncovered" && tr.dataset.uncovered === "yes");
      const visible = (!query || tr.dataset.search.includes(query)) && flag;
      tr.hidden = !visible;
      if (visible) shown += 1;
    });
    $("#task-count").textContent = `${shown} из ${data.tasks.length}`;
  };
  $("#task-search").addEventListener("input", apply);
  $("#task-filter").addEventListener("change", apply);
  apply();
}

function sourceObjectiveCell(source, kind, deltas = []) {
  const cell = node("td");
  if (!source.pointCount) {
    cell.append(evidence("missing", "0 точек"));
    if (source.objectiveExists) cell.append(node("span", "cell-sub", "objective есть, координат нет"));
    else cell.append(node("span", "cell-sub", "objective отсутствует"));
    return cell;
  }
  cell.append(evidence(kind, `${source.pointCount} ${pluralRu(source.pointCount, "точка", "точки", "точек")}`));
  if (source.zoneIds?.length) cell.append(node("code", "cell-code", source.zoneIds.join("\n")));
  if (source.possiblePositions?.length) cell.append(node("span", "cell-sub", `possibleLocations: ${source.possiblePositions.length}`));
  const allPositions = source.positions?.length ? source.positions : source.possiblePositions;
  if (source.positions?.length && source.possiblePositions?.length) cell.append(coords([...source.positions, ...source.possiblePositions]));
  else cell.append(coords(allPositions));
  deltas.filter(Boolean).forEach((delta) => cell.append(delta));
  return cell;
}

function patternEvidence(row) {
  if (row.pattern === "all_three") return evidence("complete", row.patternLabel);
  if (row.pattern === "old_only") return evidence("old", row.patternLabel);
  if (row.pattern === "none") return evidence("missing", row.patternLabel);
  return evidence("partial", row.patternLabel);
}

function objectiveRow(row) {
  const tr = document.createElement("tr");
  tr.dataset.search = objectiveSearchText(row);
  tr.dataset.pattern = row.pattern;
  const title = node("td");
  title.append(detailTitle(row.taskName, row.objective, `${row.taskId} / ${row.objectiveId}`));
  const type = node("td");
  type.append(node("span", "cell-title mono", row.type));
  if (row.implicitTaskMap) type.append(node("span", "cell-sub", "карта взята из task.map"));
  const coverage = node("td");
  coverage.append(patternEvidence(row));
  const atlasDelta = deltaNode(row.delta.currentToAtlas, "к новой");
  const oldAtlasDelta = !atlasDelta ? deltaNode(row.delta.oldToAtlas, "к старой") : null;
  tr.append(
    title,
    type,
    sourceObjectiveCell(row.current, "current", [deltaNode(row.delta.currentToOld, "к старой")]),
    sourceObjectiveCell(row.old, "old"),
    sourceObjectiveCell(row.atlas, "atlas", [atlasDelta, oldAtlasDelta]),
    coverage,
  );
  return tr;
}

function renderObjectives(data) {
  const tbody = $("#objectives-table tbody");
  data.objectives.forEach((row) => tbody.append(objectiveRow(row)));
  const apply = () => {
    const query = normalize($("#objective-search").value.trim());
    const pattern = $("#objective-pattern").value;
    let shown = 0;
    tbody.querySelectorAll("tr").forEach((tr) => {
      const visible = (!query || tr.dataset.search.includes(query))
        && (pattern === "all" || tr.dataset.pattern === pattern);
      tr.hidden = !visible;
      if (visible) shown += 1;
    });
    $("#objective-count").textContent = `${shown} из ${data.objectives.length}`;
  };
  $("#objective-search").addEventListener("input", apply);
  $("#objective-pattern").addEventListener("change", apply);
  apply();
}

function triggerRow(row) {
  const tr = document.createElement("tr");
  const linked = row.linkedObjectives.length > 0;
  tr.dataset.search = normalize(`${row.zoneId} ${row.kind} ${row.family} ${row.linkedObjectives.map((item) => item.objectiveId).join(" ")}`);
  tr.dataset.link = linked ? "linked" : "unlinked";
  const id = node("td"); id.append(node("code", "cell-code", row.zoneId));
  const kind = node("td"); kind.append(node("span", "cell-title mono", row.kind || "—"), node("span", "cell-sub", row.family));
  const positions = node("td"); positions.append(coords(row.positions));
  const links = node("td");
  if (linked) {
    links.append(evidence("atlas", `${row.linkedObjectives.length} ${pluralRu(row.linkedObjectives.length, "цель", "цели", "целей")}`));
    row.linkedObjectives.forEach((item) => links.append(node("code", "cell-code", `${item.taskId} / ${item.objectiveId}`)));
  } else links.append(evidence("missing", "нет строгого ключа"));
  tr.append(id, kind, positions, links, node("td", row.active ? "yes" : "no", row.active ? "yes" : "no"));
  return tr;
}

function renderTriggers(data) {
  const tbody = $("#triggers-table tbody");
  data.atlasTriggers.forEach((row) => tbody.append(triggerRow(row)));
  const apply = () => {
    const query = normalize($("#trigger-search").value.trim());
    const link = $("#trigger-link").value;
    let shown = 0;
    tbody.querySelectorAll("tr").forEach((tr) => {
      const visible = (!query || tr.dataset.search.includes(query)) && (link === "all" || tr.dataset.link === link);
      tr.hidden = !visible;
      if (visible) shown += 1;
    });
    $("#trigger-count").textContent = `${shown} из ${data.atlasTriggers.length}`;
  };
  $("#trigger-search").addEventListener("input", apply);
  $("#trigger-link").addEventListener("change", apply);
  apply();
}

function renderSafety(data) {
  const safe = data.safety.passed;
  const badge = $("#safety-badge");
  badge.textContent = safe ? "PASS · ZERO WRITES" : "FAIL · ПРОВЕРИТЬ";
  badge.className = `evidence ${safe ? "evidence--atlas" : "evidence--missing"}`;
  const rows = [
    [fmt.format(data.safety.checkedFileCount), "файлов установки сравнено до и после"],
    [data.safety.filesystemEventCount, "событий записи / создания / удаления"],
    [data.safety.metadataChangeCount, "изменений размера, времени или атрибутов"],
    ["НЕТ", "запуска EFT, BattlEye или attach к процессу"],
  ];
  rows.forEach(([value, label]) => {
    const item = node("div", "safety-item");
    item.append(node("strong", "", value), node("span", "", label));
    $("#safety-grid").append(item);
  });
}

function renderMethod(data) {
  data.method.forEach((step) => $("#method-list").append(node("li", "", step)));
  const sourceRows = [
    [data.sources.current.label, data.sources.current.url, `REST · sha256 ${data.sources.current.tasksSha256}`],
    [data.sources.old.label, null, `${data.sources.old.captured} · commit ${data.sources.old.commit} · sha256 ${data.sources.old.sha256}`],
    [data.sources.atlas.label, `${data.sources.atlas.repository}/commit/${data.sources.atlas.commit}`, `EFT ${data.sources.atlas.gameBuild} · commit ${data.sources.atlas.commit} · MIT extractor`],
  ];
  sourceRows.forEach(([name, href, detail]) => {
    const row = node("div", "source-row");
    row.append(node("strong", "", name));
    if (href) {
      const link = node("a", "", href); link.href = href; link.target = "_blank"; link.rel = "noreferrer"; row.append(link);
    }
    row.append(node("span", "mono", detail));
    $("#source-ledger").append(row);
  });
}

async function init() {
  try {
    const response = await fetch(REPORTS[state.map], { cache: "no-store" });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    state.data = await response.json();
    if (state.data.schemaVersion !== 2) throw new Error("устаревшая схема отчёта");
    renderSummary(state.data);
    renderSources(state.data);
    renderTasks(state.data);
    renderObjectives(state.data);
    renderTriggers(state.data);
    renderSafety(state.data);
    renderMethod(state.data);
  } catch (error) {
    $("#verdict-copy").textContent = `Отчёт не загрузился: ${error.message}. Откройте JSON или обновите страницу.`;
    $("#audit-status").textContent = "ERROR";
    $("#audit-status").style.color = "var(--red)";
    console.error(error);
  }
}

init();
