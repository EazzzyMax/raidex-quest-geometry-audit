const state = { data: null };

const $ = (selector) => document.querySelector(selector);
const escapeText = (value) => String(value ?? "");
const normalize = (value) => escapeText(value).toLocaleLowerCase("ru-RU");
const fmt = new Intl.NumberFormat("ru-RU");

function node(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = escapeText(text);
  return element;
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

function evidence(status, label) {
  const classes = {
    game_current: "evidence--exact",
    game_spt: "evidence--restored",
    game_derived: "evidence--derived",
    unresolved: "evidence--missing",
    tdev_possible: "evidence--derived",
    rule_only: "evidence--neutral",
    other_map: "evidence--neutral",
  };
  return node("span", `evidence ${classes[status] || "evidence--neutral"}`, label);
}

function deltaNode(delta) {
  if (!delta) return null;
  const warn = delta.max > 5;
  return node("span", `delta${warn ? " delta--warn" : ""}`, `Δ median ${delta.median} м · max ${delta.max} м`);
}

function objectiveSearchText(row) {
  return normalize([
    row.taskName, row.taskNameEn, row.taskId, row.objective, row.objectiveEn, row.objectiveId,
    row.type, ...(row.tarkovDev.zoneIds || []), ...(row.game.zoneIds || []), ...(row.sptBridge.zoneIds || []),
  ].join(" "));
}

function renderSummary(data) {
  $("#verdict-copy").textContent = data.verdict;
  $("#audit-status").textContent = data.safety.passed ? "PASS" : "FAIL";
  $("#audit-status").style.color = data.safety.passed ? "var(--green)" : "var(--red)";
  $("#audit-date").textContent = new Date(data.generatedAtUtc).toLocaleString("ru-RU", { dateStyle: "medium", timeStyle: "short" });
  $("#footer-build").textContent = `EFT ${data.safety.gameBuild} · Atlas ${data.safety.atlasCommit.slice(0, 8)}`;

  const metrics = [
    [data.summary.tasksAudited, "квестов в полном аудите", ""],
    [data.summary.currentTarkovDevTasks, "из них сейчас признаёт Tarkov.dev", ""],
    [data.summary.recoveredTaskBindings, "привязок к Берегу потеряно upstream", "metric--alert"],
    [data.summary.gameTriggerRecords, "trigger-записи прочитано из текущей игры", ""],
    [data.summary.currentExactObjectives + data.summary.sptRestoredObjectives + data.summary.derivedObjectives, "целей получили геометрию текущей игры", ""],
  ];
  const rail = $("#summary-rail");
  metrics.forEach(([value, label, extra]) => {
    const item = node("div", `metric ${extra}`.trim());
    item.append(node("strong", "", fmt.format(value)), node("span", "", label));
    rail.append(item);
  });

  const legacyDeltas = data.objectives.map((row) => row.delta.legacyToGame?.max).filter((value) => value !== undefined);
  const currentDeltas = data.objectives.map((row) => row.delta.tarkovDevToGame?.max).filter((value) => value !== undefined);
  const findings = [
    {
      number: `${data.summary.currentTarkovDevTasks} → ${data.summary.tasksAudited}`,
      title: "Пропали целые привязки к карте",
      body: `${data.summary.recoveredTaskBindings} квестов не входят в текущий список Shoreline от Tarkov.dev, хотя историческая схема и точные zone ID текущей игры подтверждают их связь с Берегом.`,
    },
    {
      number: `${data.summary.currentExactObjectives} + ${data.summary.sptRestoredObjectives} + ${data.summary.derivedObjectives}`,
      title: "Три уровня уверенности",
      body: `${data.summary.currentExactObjectives} целей совпали напрямую, ${data.summary.sptRestoredObjectives} восстановлены старым objectiveId→zoneId мостом и ${data.summary.derivedObjectives} — узкими, раскрытыми в строках правилами для новых целей 1.1.`,
    },
    {
      number: `${Math.max(...currentDeltas).toFixed(2)} м`,
      title: "Текущие совпадения почти побитовые",
      body: `Для всех ${currentDeltas.length} прямых совпадений максимальное расхождение центра Tarkov.dev и текущей Unity-сцены — ${Math.max(...currentDeltas).toFixed(2)} м. Исторический снимок совпал в пределах 5 м для ${legacyDeltas.filter((x) => x <= 5).length} из ${legacyDeltas.length} связанных целей.`,
    },
  ];
  const holder = $("#findings");
  findings.forEach((finding) => {
    const card = node("article", "finding");
    card.append(node("div", "finding__number", finding.number), node("h3", "", finding.title), node("p", "", finding.body));
    holder.append(card);
  });
}

function renderSafety(data) {
  const safe = data.safety.passed;
  const badge = $("#safety-badge");
  badge.textContent = safe ? "PASS · ZERO WRITES" : "FAIL · ПРОВЕРИТЬ";
  badge.className = `evidence ${safe ? "evidence--exact" : "evidence--missing"}`;
  const rows = [
    [fmt.format(data.safety.checkedFileCount), "файлов установки сравнено до и после"],
    [data.safety.filesystemEventCount, "событий записи / создания / удаления"],
    [data.safety.metadataChangeCount, "изменений размера, времени или атрибутов"],
    ["НЕТ", "запуска EFT, BattlEye или attach к процессу"],
  ];
  const grid = $("#safety-grid");
  rows.forEach(([value, label]) => {
    const item = node("div", "safety-item");
    item.append(node("strong", "", value), node("span", "", label));
    grid.append(item);
  });
}

function taskRow(row) {
  const tr = document.createElement("tr");
  tr.dataset.search = normalize([row.name, row.nameEn, row.taskId, row.trader].join(" "));
  tr.dataset.scope = row.recoveredMapBinding ? "recovered" : "current";

  const name = node("td");
  const title = detailTitle(row.name, row.nameEn, row.taskId);
  if (row.wiki) {
    const link = node("a", "table-link", "Wiki");
    link.href = row.wiki; link.target = "_blank"; link.rel = "noreferrer";
    title.append(link);
  }
  name.append(title);

  const trader = node("td");
  trader.append(node("span", "cell-title", row.trader || "—"), node("span", "cell-sub", `уровень ${row.minLevel}`));

  const tdev = node("td");
  tdev.append(evidence(row.currentTarkovDevSaysShoreline ? "game_current" : "unresolved", row.currentTarkovDevSaysShoreline ? "Берег указан" : "Привязка потеряна"));

  const other = node("td");
  if (row.currentGameBridgeSaysShoreline) other.append(node("span", "yes", "Текущая игра: да"));
  if (row.legacySaysShoreline) other.append(node("span", "cell-sub", "Снимок Raidex: да"));

  const counts = node("td");
  counts.append(node("span", "cell-title", `${row.shorelineObjectiveCount} / ${row.objectiveCount}`), node("span", "cell-sub", "целей Берега / всего"));

  const verdict = node("td");
  verdict.append(evidence(row.status, row.recoveredMapBinding ? "Восстановлена карта" : "В каталоге"));
  tr.append(name, trader, tdev, other, counts, verdict);
  return tr;
}

function renderTasks(data) {
  const tbody = $("#tasks-table tbody");
  data.tasks.forEach((row) => tbody.append(taskRow(row)));
  const apply = () => {
    const query = normalize($("#task-search").value.trim());
    const scope = $("#task-scope").value;
    let shown = 0;
    tbody.querySelectorAll("tr").forEach((tr) => {
      const visible = (!query || tr.dataset.search.includes(query)) && (scope === "all" || tr.dataset.scope === scope);
      tr.hidden = !visible;
      if (visible) shown += 1;
    });
    $("#task-count").textContent = `${shown} из ${data.tasks.length}`;
  };
  $("#task-search").addEventListener("input", apply);
  $("#task-scope").addEventListener("change", apply);
  apply();
}

function objectiveRow(row) {
  const tr = document.createElement("tr");
  tr.dataset.search = objectiveSearchText(row);
  tr.dataset.status = row.status;
  tr.dataset.scope = row.shorelineRelevant ? "shoreline" : "other";

  const title = node("td");
  title.append(detailTitle(row.taskName, row.objective, `${row.taskId} / ${row.objectiveId}`));

  const type = node("td");
  type.append(node("span", "cell-title mono", row.type));
  type.append(node("span", "cell-sub", row.shorelineRelevant ? "Берег" : (row.explicitMaps.join(", ") || "общая цель")));

  const tdev = node("td");
  if (row.tarkovDev.zoneIds.length) {
    tdev.append(node("code", "cell-code", row.tarkovDev.zoneIds.join("\n")), coords(row.tarkovDev.positions));
  } else if (row.tarkovDev.possiblePositions.length) {
    tdev.append(node("span", "cell-sub", `possibleLocations: ${row.tarkovDev.possiblePositions.length}`), coords(row.tarkovDev.possiblePositions));
  } else {
    tdev.append(node("span", "empty", "zones: []"));
  }

  const game = node("td");
  if (row.game.zoneIds.length) {
    game.append(node("code", "cell-code", row.game.zoneIds.join("\n")), coords(row.game.positions));
    const directDelta = deltaNode(row.delta.tarkovDevToGame);
    if (directDelta) game.append(directDelta);
  } else {
    game.append(node("span", "empty", "нет связанного trigger ID"));
  }

  const legacy = node("td");
  if (row.legacy.positions.length) {
    legacy.append(coords(row.legacy.positions));
    const oldDelta = deltaNode(row.delta.legacyToGame);
    if (oldDelta) legacy.append(oldDelta);
  } else {
    legacy.append(node("span", "empty", "нет строки"));
  }

  const verdict = node("td");
  const stack = node("div", "status-stack");
  stack.append(evidence(row.status, row.statusLabel));
  if (row.sptBridge.used) stack.append(node("code", "cell-code", `SPT: ${row.sptBridge.zoneIds.join(", ")}`));
  if (row.derivation) {
    const why = node("div", "derivation");
    why.append(node("strong", "", row.derivation.method), document.createTextNode(` — ${row.derivation.reason}`));
    stack.append(why);
  }
  verdict.append(stack);
  tr.append(title, type, tdev, game, legacy, verdict);
  return tr;
}

function renderObjectives(data) {
  const tbody = $("#objectives-table tbody");
  data.objectives.forEach((row) => tbody.append(objectiveRow(row)));
  const apply = () => {
    const query = normalize($("#objective-search").value.trim());
    const status = $("#objective-status").value;
    const scope = $("#objective-scope").value;
    let shown = 0;
    tbody.querySelectorAll("tr").forEach((tr) => {
      const visible = (!query || tr.dataset.search.includes(query))
        && (status === "all" || tr.dataset.status === status)
        && (scope === "all" || tr.dataset.scope === "shoreline");
      tr.hidden = !visible;
      if (visible) shown += 1;
    });
    $("#objective-count").textContent = `${shown} из ${data.objectives.length}`;
  };
  $("#objective-search").addEventListener("input", apply);
  $("#objective-status").addEventListener("change", apply);
  $("#objective-scope").addEventListener("change", apply);
  apply();
}

function triggerRow(row) {
  const tr = document.createElement("tr");
  tr.dataset.search = normalize(`${row.zoneId} ${row.kind} ${row.family}`);
  tr.dataset.family = row.family;
  const id = node("td"); id.append(node("code", "cell-code", row.zoneId));
  const kind = node("td", "mono", row.kind || "—");
  const family = node("td"); family.append(evidence(row.family === "event" ? "game_derived" : "rule_only", row.family));
  tr.append(id, kind, node("td", "", row.family), node("td", "mono", row.parts), node("td"), node("td", row.active ? "yes" : "no", row.active ? "yes" : "no"));
  tr.children[2].replaceWith(family);
  tr.children[4].append(coords(row.positions));
  return tr;
}

function renderTriggers(data) {
  const tbody = $("#triggers-table tbody");
  data.gameOnlyTriggers.forEach((row) => tbody.append(triggerRow(row)));
  const apply = () => {
    const query = normalize($("#trigger-search").value.trim());
    const family = $("#trigger-family").value;
    let shown = 0;
    tbody.querySelectorAll("tr").forEach((tr) => {
      const visible = (!query || tr.dataset.search.includes(query)) && (family === "all" || tr.dataset.family === family);
      tr.hidden = !visible;
      if (visible) shown += 1;
    });
    $("#trigger-count").textContent = `${shown} из ${data.gameOnlyTriggers.length}`;
  };
  $("#trigger-search").addEventListener("input", apply);
  $("#trigger-family").addEventListener("change", apply);
  apply();
}

function renderMethod(data) {
  const list = $("#method-list");
  data.method.forEach((step) => list.append(node("li", "", step)));
  const ledger = $("#source-ledger");
  const sources = [
    ["Tarkov.dev · current REST", data.sources.tarkovDev.tasksUrl, `tasks sha256 ${data.sources.tarkovDev.tasksSha256}`],
    ["Atlas · current scene extractor", `${data.sources.atlas.repository}/commit/${data.sources.atlas.commit}`, `commit ${data.sources.atlas.commit} · MIT`],
    ["SPT 4.1.2 · ID bridge only", data.sources.spt.url, `${data.sources.spt.version} · ${data.sources.spt.license}`],
    ["Raidex · historical snapshot", null, `2026-05-06 · commit ${data.sources.legacy.commit} · sha256 ${data.sources.legacy.sha256}`],
  ];
  sources.forEach(([name, href, detail]) => {
    const row = node("div", "source-row");
    row.append(node("strong", "", name));
    if (href) {
      const link = node("a", "", href); link.href = href; link.target = "_blank"; link.rel = "noreferrer"; row.append(link);
    }
    row.append(node("span", "mono", detail));
    ledger.append(row);
  });
}

async function init() {
  try {
    const response = await fetch("data/report.json", { cache: "no-store" });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    state.data = await response.json();
    renderSummary(state.data);
    renderSafety(state.data);
    renderTasks(state.data);
    renderObjectives(state.data);
    renderTriggers(state.data);
    renderMethod(state.data);
  } catch (error) {
    $("#verdict-copy").textContent = `Отчёт не загрузился: ${error.message}. Откройте data/report.json или обновите страницу.`;
    $("#audit-status").textContent = "ERROR";
    $("#audit-status").style.color = "var(--red)";
    console.error(error);
  }
}

init();
