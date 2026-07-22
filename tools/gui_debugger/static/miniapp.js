const tg = window.Telegram?.WebApp;
const MINIAPP_BUILD_VERSION = "12.0.0";
if (tg) { tg.ready(); tg.expand(); }

const params = new URLSearchParams(window.location.search);
const queryUserId = Number(params.get("user_id") || 0);
const telegramUserId = Number(tg?.initDataUnsafe?.user?.id || 0);
const telegramInitData = String(tg?.initData || "");
const localPreviewMode = window.BOARDGAME_MINIAPP_MODE !== "production";
let viewerId = queryUserId || telegramUserId || 1;
let activeChatId = Number(params.get("chat_id") || 0);
const $ = (id) => document.getElementById(id);

let currentView = null;
let currentViewSignature = "";
let selectedCheckersSource = null;
let currentCheckersComponent = null;
let loadInFlight = false;
let lastReplayEvent = null;
let gameSocket = null;
let socketRetryTimer = null;
let socketRetryDelay = 700;
let physicalSelection = { actionId:null, revision:null, claimToken:null, selected:[] };
const physicalBoardZoom = new Map();
let setCountdownTimer = null;
let selectionSyncTimer = null;
let selectionSyncInFlight = null;
let selectionSyncPending = null;
let selectionClientRevision = 0;
let selectionDirty = false;
let deferredRealtimeRefresh = false;

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;").replaceAll("'", "&#039;");
}

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (telegramInitData) headers["X-Telegram-Init-Data"] = telegramInitData;
  if (localPreviewMode) headers["X-Dev-User-Id"] = String(viewerId);
  const response = await fetch(path, { ...options, headers });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.message || data.description || "خطای ارتباط با سرور بازی");
  return data;
}

function toast(message, ok = true) {
  const el = $("miniToast");
  el.textContent = message;
  el.className = `mini-toast show ${ok ? "" : "error"}`;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { el.className = "mini-toast"; }, 2400);
}

function badgeHtml(badge) {
  return `<span class="ui-badge ${escapeHtml(badge.tone || "")}">${escapeHtml(badge.label)}</span>`;
}

function boardSquare(row, col) {
  const files = "abcdefgh";
  return `${files[col]}${8 - row}`;
}

function renderCheckersBoard(component) {
  currentCheckersComponent = component;
  const pieceBySquare = new Map((component.pieces || []).map(piece => [piece.square, piece]));
  const sourceSquares = new Set((component.legal_moves || []).map(move => move.from));
  const orientation = component.orientation === "black" ? "black" : "red";
  const rows = orientation === "black" ? [7,6,5,4,3,2,1,0] : [0,1,2,3,4,5,6,7];
  const cols = orientation === "black" ? [7,6,5,4,3,2,1,0] : [0,1,2,3,4,5,6,7];

  const squares = [];
  for (const row of rows) {
    for (const col of cols) {
      const square = boardSquare(row, col);
      const isDark = (row + col) % 2 === 1;
      const piece = pieceBySquare.get(square);
      const classes = [
        "checkers-square",
        isDark ? "dark" : "light",
        sourceSquares.has(square) ? "movable" : "",
        component.forced_piece === square ? "forced" : "",
      ].filter(Boolean).join(" ");
      squares.push(`<button class="${classes}" type="button" data-square="${square}" aria-label="خانه ${square}">
        <span class="checkers-coordinate">${square}</span>
        ${piece ? `<span class="checkers-piece ${escapeHtml(piece.color)} ${piece.king ? "king" : ""}" data-piece-id="${escapeHtml(piece.id)}" data-piece-color="${escapeHtml(piece.color)}" data-piece-king="${piece.king ? "1" : "0"}"></span>` : ""}
      </button>`);
    }
  }

  const colorLabel = component.viewer_color === "black" ? "مشکی" : component.viewer_color === "red" ? "قرمز" : "تماشاگر";
  const currentLabel = component.current_color === "black" ? "مشکی" : component.current_color === "red" ? "قرمز" : "—";
  return `<article class="component-card checkers-card">
    <div class="checkers-card-header">
      <h2>${escapeHtml(component.title || "صفحه چکرز")}</h2>
      <span class="checkers-turn-chip">تو: ${colorLabel} • نوبت: ${currentLabel}</span>
    </div>
    <div class="checkers-board-wrap" data-board-id="${escapeHtml(component.id || "main_checkers_board")}">
      <div class="checkers-board">${squares.join("")}</div>
    </div>
    <p class="checkers-help">${component.interaction?.enabled
      ? "<strong>روش بازی:</strong> اول مهره درخشان و بعد خانه مقصد را انتخاب کن. خانه قرمز یعنی گرفتن مهره."
      : "حرکت‌های مجاز فقط در نوبت خودت روی صفحه فعال می‌شوند."}</p>
  </article>`;
}

function versionedAssetUrl(value) {
  const raw = String(value || "");
  if (!raw || !raw.startsWith("/game-assets/")) return raw;
  const separator = raw.includes("?") ? "&" : "?";
  return `${raw}${separator}v=${encodeURIComponent(MINIAPP_BUILD_VERSION)}`;
}

function entityStyle(entity, board) {
  const appearance = entity.appearance || {};
  const placement = entity.placement || {};
  const style = [];
  const x = Number(placement.x ?? placement.left ?? 0);
  const y = Number(placement.y ?? placement.top ?? 0);
  const width = Number(placement.width ?? appearance.width ?? (entity.type === "card" ? 14 : entity.type === "piece" || entity.type === "token" || entity.type === "dice" ? 9 : 20));
  const height = Number(placement.height ?? appearance.height ?? (entity.type === "card" ? 22 : entity.type === "piece" || entity.type === "token" || entity.type === "dice" ? 9 : 15));
  style.push(`left:${Math.max(0, Math.min(100, x))}%`, `top:${Math.max(0, Math.min(100, y))}%`);
  style.push(`width:${Math.max(2, width)}%`, `height:${Math.max(2, height)}%`);
  if (placement.rotation) style.push(`transform:rotate(${Number(placement.rotation)}deg)`);
  if (appearance.background) style.push(`background:${appearance.background}`);
  if (appearance.color) style.push(`color:${appearance.color}`);
  if (appearance.border_color) style.push(`border-color:${appearance.border_color}`);
  if (appearance.image_url) style.push(`background-image:url('${versionedAssetUrl(appearance.image_url).replaceAll("'", "%27")}')`);
  if (appearance.opacity != null) style.push(`opacity:${Number(appearance.opacity)}`);
  if (appearance.shape === "hex") style.push("clip-path:polygon(25% 0,75% 0,100% 50%,75% 100%,25% 100%,0 50%)");
  if (appearance.shape === "circle") style.push("border-radius:50%");
  if (placement.z_index != null) style.push(`z-index:${Number(placement.z_index)}`);
  return style.join(";");
}

function entityContent(entity) {
  const p = entity.properties || {};
  const a = entity.appearance || {};
  if (entity.type === "dice") {
    const faces = p.faces || [];
    const idx = p.last_face_index;
    const face = idx == null ? null : faces[idx];
    const content = face?.icon || face?.label || face?.value || p.last_result || "🎲";
    return `<span class="physical-dice-face">${escapeHtml(content)}</span>`;
  }
  if (entity.type === "deck") {
    const count = Number(p.card_count ?? (p.card_ids || []).length ?? 0);
    return `<span class="physical-deck-stack"></span><strong>${escapeHtml(p.label || entity.id)}</strong><small>${count} کارت</small>`;
  }
  if (entity.type === "card") {
    return `<div class="physical-card-front">${a.image_url ? "" : `<strong>${escapeHtml(p.label || entity.id)}</strong><small>${escapeHtml(p.text || "")}</small>`}</div>`;
  }
  if (entity.type === "counter") return `<strong>${escapeHtml(p.label || entity.id)}</strong><span class="physical-counter-value">${escapeHtml(p.value ?? 0)}</span>`;
  if (entity.type === "piece" || entity.type === "token" || entity.type === "marker") return `<span class="physical-piece-icon">${escapeHtml(a.icon || p.icon || "●")}</span><small>${escapeHtml(p.label || "")}</small>`;
  if (entity.type === "zone") return `<span class="physical-zone-label">${escapeHtml(p.label || entity.id)}</span>`;
  if (entity.type === "tile") return `<span class="physical-tile-icon">${escapeHtml(a.icon || "")}</span><strong class="physical-tile-label">${escapeHtml(p.label || entity.id)}</strong>${p.number ? `<b class="physical-number-token ${[6,8].includes(Number(p.number)) ? "red" : ""}">${escapeHtml(p.number)}</b>` : ""}`;
  return `<strong>${escapeHtml(p.label || entity.id)}</strong>`;
}

function interactionList(component) {
  if (Array.isArray(component?.interactions)) return component.interactions;
  if (component?.interaction) {
    const legacy = component.interaction;
    const kind = legacy.mode === "select" ? "selection" : legacy.mode === "call" ? "action" : "status";
    return [{ ...legacy, id:"legacy_interaction", kind }];
  }
  return [];
}

function activeSelectionInteraction(component) {
  return interactionList(component).find(item => item?.kind === "selection" && item.enabled) || null;
}

function ensurePhysicalSelection(interaction) {
  if (!interaction || interaction.kind !== "selection" || !interaction.enabled) {
    physicalSelection = { actionId:null, revision:null, claimToken:null, selected:[] };
    selectionDirty = false;
    selectionSyncPending = null;
    clearTimeout(selectionSyncTimer);
    return;
  }
  const actionId = String(interaction.action_id || "");
  const revision = Number(interaction.table_revision || 0);
  const claimToken = String(interaction.claim_token || "");
  const sameClaim = physicalSelection.actionId === actionId
    && physicalSelection.revision === revision
    && physicalSelection.claimToken === claimToken;
  if (sameClaim && (selectionDirty || selectionSyncInFlight || selectionSyncPending)) return;
  const serverSelected = Array.isArray(interaction.selected_ids)
    ? interaction.selected_ids.map(String).slice(0, Number(interaction.max_selected || 3))
    : [];
  physicalSelection = { actionId, revision, claimToken, selected:serverSelected };
  selectionClientRevision = Math.max(selectionClientRevision, Number(interaction.selection_revision || 0));
  selectionDirty = false;
}

function renderPhysicalEntity(entity, board, selectionInteraction = null, sharedSelectedIds = []) {
  const selectableIds = Array.isArray(selectionInteraction?.selectable_ids) ? selectionInteraction.selectable_ids.map(String) : null;
  const selectableTag = String(selectionInteraction?.selectable_tag || "");
  const typeMatches = !selectionInteraction?.selectable_type || entity.type === String(selectionInteraction.selectable_type);
  const tagMatches = !selectableTag || (entity.tags || []).map(String).includes(selectableTag);
  const idMatches = !selectableIds || selectableIds.includes(String(entity.id));
  const selectable = Boolean(
    selectionInteraction?.enabled
    && typeMatches && tagMatches && idMatches
    && (!selectionInteraction.selectable_zone_id || entity.zone_id === selectionInteraction.selectable_zone_id)
  );
  const entityId = String(entity.id);
  const selected = selectable && physicalSelection.selected.includes(entityId);
  const sharedIndex = sharedSelectedIds.map(String).indexOf(entityId);
  const sharedSelected = sharedIndex >= 0;
  const cls = [
    "physical-entity", `physical-${escapeHtml(entity.type)}`, `physical-shape-${escapeHtml((entity.appearance || {}).shape || "default")}`,
    selectable ? "physical-selectable" : "", selected ? "physical-selected" : "",
    sharedSelected ? "physical-shared-selected" : "",
  ].filter(Boolean).join(" ");
  const label = escapeHtml((entity.properties || {}).label || entity.id);
  return `<div class="${cls}" data-entity-id="${escapeHtml(entity.id)}" ${selectable ? 'data-physical-selectable="1" tabindex="0" role="button"' : ""} aria-label="${label}" aria-pressed="${selected ? "true" : "false"}" style="${entityStyle(entity, board)}">${entityContent(entity)}${sharedSelected ? `<span class="physical-shared-order">${sharedIndex + 1}</span>` : ""}</div>`;
}

function renderHistoryCard(card) {
  const appearance = card?.appearance || {};
  const image = appearance.image_url ? `background-image:url('${versionedAssetUrl(appearance.image_url).replaceAll("'", "%27")}')` : `background:${appearance.background || "#fff"}`;
  return `<div class="set-history-card" style="${image}" title="${escapeHtml(card?.label || card?.id || "SET card")}"></div>`;
}

function remainingSeconds(deadlineEpoch) {
  return Math.max(0, Number(deadlineEpoch || 0) - Date.now() / 1000);
}

function renderEngineInteraction(interaction) {
  if (!interaction) return "";
  const id = escapeHtml(interaction.id || "interaction");
  const kind = String(interaction.kind || "status");
  const enabled = Boolean(interaction.enabled);
  const deadline = Number(interaction.deadline_epoch || 0);
  const deadlineAttr = deadline ? ` data-deadline-epoch="${deadline}"` : "";
  const tone = escapeHtml(interaction.tone || "");

  if (kind === "action") {
    return `<div class="engine-interaction engine-action-interaction ${tone}" data-interaction-id="${id}"${deadlineAttr}>
      <div class="engine-interaction-copy"><strong>${escapeHtml(interaction.title || interaction.label || "اکشن")}</strong><span>${escapeHtml(interaction.help || "")}</span></div>
      <button type="button" class="engine-action-button" data-engine-action="${escapeHtml(interaction.action_id || "")}" data-loading-label="${escapeHtml(interaction.loading_label || "در حال انجام…")}" ${enabled ? "" : "disabled"}>${escapeHtml(interaction.label || "انجام")}</button>
      <div class="engine-interaction-feedback" aria-live="polite">${escapeHtml(interaction.disabled_reason || "")}</div>
    </div>`;
  }

  if (kind === "selection") {
    const autoSubmit = Boolean(interaction.auto_submit);
    return `<div class="engine-interaction engine-selection-interaction" data-interaction-id="${id}"${deadlineAttr}
      data-interaction-action="${escapeHtml(interaction.action_id || "")}" data-input-ids="${escapeHtml((interaction.input_ids || []).join(","))}"
      data-min-selected="${Number(interaction.min_selected || 3)}" data-max-selected="${Number(interaction.max_selected || 3)}"
      data-auto-submit="${autoSubmit ? "1" : "0"}"
      data-table-revision="${Number(interaction.table_revision || 0)}" data-claim-token="${escapeHtml(interaction.claim_token || "")}" data-sync-action="${escapeHtml(interaction.sync_action_id || "")}"
      data-selection-payload-id="${escapeHtml(interaction.selection_payload_id || "selected_card_ids")}" data-selection-noun="${escapeHtml(interaction.selection_noun || "کارت")}" data-extra-payload="${escapeHtml(JSON.stringify(interaction.extra_payload || {}))}">
      <div class="engine-interaction-copy"><strong>${escapeHtml(interaction.title || "انتخاب کارت")}</strong><span>${escapeHtml(interaction.help || "")}</span></div>
      <div class="engine-selection-summary"><strong class="physical-selection-count">${physicalSelection.selected.length}/${Number(interaction.max_selected || 3)}</strong><span> ${escapeHtml(interaction.selection_noun || "کارت")} انتخاب شده</span></div>
      ${deadline ? `<div class="set-claim-countdown" data-countdown>${remainingSeconds(deadline).toFixed(1)}</div>` : ""}
      <div class="physical-selection-actions"><button type="button" class="physical-selection-clear">پاک کردن</button>${autoSubmit ? "" : `<button type="button" class="physical-selection-submit" data-loading-label="${escapeHtml(interaction.loading_label || "در حال بررسی…")}" disabled>${escapeHtml(interaction.submit_label || "ثبت انتخاب")}</button>`}</div>
      <div class="engine-interaction-feedback physical-selection-feedback" aria-live="polite">${autoSubmit ? `با تکمیل انتخاب، نتیجه خودکار ثبت می‌شود.` : `${Number(interaction.min_selected || 1)} ${escapeHtml(interaction.selection_noun || "مورد")} را انتخاب کن.`}</div>
    </div>`;
  }

  if (kind === "vote") {
    const votes = Number(interaction.votes || 0), required = Number(interaction.required || 0);
    const names = (interaction.voter_names || []).join("، ");
    return `<div class="engine-interaction engine-vote-interaction" data-interaction-id="${id}">
      <div class="engine-interaction-copy"><strong>${escapeHtml(interaction.title || "رأی‌گیری")}</strong><span>${escapeHtml(interaction.help || "")}</span></div>
      <div class="engine-vote-count"><strong>${votes}/${required}</strong><span> موافق</span></div>
      <button type="button" class="engine-action-button engine-vote-button" data-engine-action="${escapeHtml(interaction.action_id || "")}" data-loading-label="${escapeHtml(interaction.loading_label || "در حال ثبت رأی…")}" ${enabled ? "" : "disabled"}>${escapeHtml(interaction.viewer_voted ? "رأی تو ثبت شد" : interaction.label || "موافقم")}</button>
      <div class="engine-interaction-feedback" aria-live="polite">${escapeHtml(names ? `موافق‌ها: ${names}` : interaction.disabled_reason || "هنوز کسی رأی نداده است.")}${interaction.result_text ? `<strong class="engine-vote-result">${escapeHtml(interaction.result_text)}</strong>` : ""}</div>
    </div>`;
  }

  return `<div class="engine-interaction engine-status-interaction ${tone}" data-interaction-id="${id}"${deadlineAttr}>
    <div class="engine-interaction-copy"><strong>${escapeHtml(interaction.title || "وضعیت")}</strong><span>${escapeHtml(interaction.help || "")}</span></div>
    ${deadline ? `<div class="set-claim-countdown" data-countdown>${remainingSeconds(deadline).toFixed(1)}</div>` : ""}
    <div class="engine-interaction-feedback" aria-live="polite"></div>
  </div>`;
}

function renderComponentScene(component) {
  const entities = (component.entities || []).filter(entity => entity?.render_self !== false);
  const allEntities = component.entities || [];
  const interactions = interactionList(component);
  const selectionInteraction = activeSelectionInteraction(component);
  const sharedSelectedIds = Array.isArray(component.shared_selected_ids) ? component.shared_selected_ids.map(String) : [];
  ensurePhysicalSelection(selectionInteraction);
  const boards = entities.filter(item => item.type === "board");
  const entityById = new Map(allEntities.map(item => [item.id, item]));
  const zoneById = new Map(allEntities.filter(item => item.type === "zone").map(item => [item.id, item]));
  const boardFor = entity => {
    const p = entity.properties || {};
    const zone = zoneById.get(entity.zone_id);
    if (zone?.properties?.board_id || zone?.board_id) return zone?.properties?.board_id || zone?.board_id;
    if (p.board_id && entity.type !== "card") return p.board_id;
    if (p.board_id && entity.type === "card" && zone?.type === "zone") return p.board_id;
    return null;
  };
  const boardHtml = boards.map(board => {
    const p = board.properties || {}, a = board.appearance || {};
    const attached = entities.filter(entity => entity.id !== board.id && boardFor(entity) === board.id && entity.render_self !== false);
    const background = a.image_url ? `background-image:url('${String(a.image_url).replaceAll("'", "%27")}')` : `background:${a.background || "linear-gradient(145deg,#24334b,#111b2b)"}`;
    const ratio = Number(a.aspect_ratio || p.aspect_ratio || 1.45);
    const zoom = physicalBoardZoom.get(String(board.id)) || 1;
    const zoomControls = component.allow_pan_zoom ? `<div class="physical-board-zoom-controls"><button type="button" data-board-zoom="out" data-board-id="${escapeHtml(board.id)}">−</button><span>${Math.round(zoom*100)}%</span><button type="button" data-board-zoom="in" data-board-id="${escapeHtml(board.id)}">+</button><button type="button" data-board-zoom="reset" data-board-id="${escapeHtml(board.id)}">↺</button></div>` : "";
    return `<section class="physical-board-card"><div class="physical-board-head"><strong>${escapeHtml(p.label || board.id)}</strong><div>${zoomControls}<small>${attached.filter(item => item.type !== "zone").length} المان</small></div></div>
      <div class="physical-board-viewport ${component.allow_pan_zoom ? "panzoom-enabled" : ""}"><div class="physical-board-zoom" style="width:${zoom*100}%"><div class="physical-board" data-entity-id="${escapeHtml(board.id)}" style="${background};aspect-ratio:${ratio}">${attached.map(entity => renderPhysicalEntity(entity, board, selectionInteraction, sharedSelectedIds)).join("")}</div></div></div></section>`;
  }).join("");
  const attachedIds = new Set();
  boards.forEach(board => entities.filter(entity => entity.id !== board.id && boardFor(entity) === board.id).forEach(entity => attachedIds.add(entity.id)));
  const loose = entities.filter(entity => {
    if (entity.render_self === false || entity.type === "board" || attachedIds.has(entity.id)) return false;
    if (component.client_build && entity.type === "deck") return false;
    if (entity.type === "card") return false;
    if (entity.type === "zone") return false;
    if (entity.type === "card" && (entityById.get(entity.zone_id)?.type === "deck" || String(entity.zone_id || "").endsWith(":discard"))) return false;
    return true;
  });
  const sceneVariant = String(component.scene_variant || "").replace(/[^a-z0-9_-]/gi, "");
  const sceneClass = sceneVariant ? ` ${sceneVariant}-scene-card` : "";
  const visibleObjectCount = Number.isFinite(Number(component.visible_object_count))
    ? Number(component.visible_object_count)
    : entities.filter(item => item.type !== "zone").length;
  return `<article class="component-card physical-scene-card${sceneClass}" data-engine-scene="1"><div class="physical-scene-head"><h2>${escapeHtml(component.title || "میز بازی")}</h2><span>${visibleObjectCount} شیء قابل نمایش</span></div>
    ${interactions.length ? `<div class="engine-interactions">${interactions.map(renderEngineInteraction).join("")}</div>` : ""}
    <div class="physical-board-list">${boardHtml || `<div class="empty-mini">هنوز Board تعریف نشده است.</div>`}</div>
    ${component.last_set?.cards?.length ? `<section class="set-history"><div class="set-history-head"><strong>آخرین SET</strong><span>${escapeHtml(component.last_set.player_name || "")}</span></div><div class="set-history-cards">${component.last_set.cards.map(renderHistoryCard).join("")}</div></section>` : ""}
    ${loose.length ? `<div class="physical-shelf">${loose.map(entity => `<div class="physical-shelf-item physical-${escapeHtml(entity.type)}">${entityContent(entity)}</div>`).join("")}</div>` : ""}
  </article>`;
}

function updatePhysicalSelectionUI(scene) {
  const toolbar = scene.querySelector(".engine-selection-interaction");
  if (!toolbar) return;
  const maxSelected = Number(toolbar.dataset.maxSelected || 3);
  const minSelected = Number(toolbar.dataset.minSelected || maxSelected);
  const deadline = Number(toolbar.dataset.deadlineEpoch || 0);
  const timeLeft = deadline ? remainingSeconds(deadline) : Number.POSITIVE_INFINITY;
  scene.querySelectorAll("[data-physical-selectable]").forEach(entity => {
    const selected = physicalSelection.selected.includes(String(entity.dataset.entityId));
    entity.classList.toggle("physical-selected", selected);
    entity.setAttribute("aria-pressed", selected ? "true" : "false");
    entity.classList.toggle("selection-expired", timeLeft <= 0);
  });
  const count = toolbar.querySelector(".physical-selection-count");
  if (count) count.textContent = `${physicalSelection.selected.length}/${maxSelected}`;
  const autoSubmit = toolbar.dataset.autoSubmit === "1";
  const submit = toolbar.querySelector(".physical-selection-submit");
  if (submit) submit.disabled = timeLeft <= 0 || physicalSelection.selected.length < minSelected || submit.dataset.submitting === "1";
  const feedback = toolbar.querySelector(".physical-selection-feedback");
  if (feedback && feedback.dataset.locked !== "1") {
    feedback.classList.remove("error");
    feedback.textContent = timeLeft <= 0
      ? "زمان تمام شد؛ میز در حال آزادشدن است…"
      : physicalSelection.selected.length < minSelected
        ? `${minSelected - physicalSelection.selected.length} ${toolbar.dataset.selectionNoun || "مورد"} دیگر انتخاب کن.`
        : autoSubmit
          ? `انتخاب کامل شد؛ سرور در حال ثبت خودکار است…`
          : "انتخاب کامل است؛ دکمه ثبت سه کارت را بزن.";
  }
}

function refreshEngineCountdowns() {
  let expired = false;
  document.querySelectorAll(".engine-interaction[data-deadline-epoch]").forEach(toolbar => {
    const remaining = remainingSeconds(toolbar.dataset.deadlineEpoch);
    const counter = toolbar.querySelector("[data-countdown]");
    if (counter) counter.textContent = remaining.toFixed(1);
    if (remaining <= 0 && toolbar.dataset.expiryRequested !== "1") {
      toolbar.dataset.expiryRequested = "1";
      expired = true;
    }
    const scene = toolbar.closest(".physical-scene-card");
    if (scene) updatePhysicalSelectionUI(scene);
  });
  if (expired) setTimeout(async () => {
    try { if (localPreviewMode) await api("/api/blueprint/tick", { method:"POST", body:"{}" }); } catch (_) {}
    await loadView({ force:true });
  }, 80);
}

function bindComponentSceneInteractions() {
  document.querySelectorAll(".physical-scene-card").forEach(updatePhysicalSelectionUI);
  clearInterval(setCountdownTimer);
  setCountdownTimer = setInterval(refreshEngineCountdowns, 100);
  refreshEngineCountdowns();
}

function selectionSyncSnapshot(scene) {
  const toolbar = scene?.querySelector(".engine-selection-interaction");
  const actionId = String(toolbar?.dataset.syncAction || "");
  if (!toolbar || !actionId) return null;
  const maxSelected = Number(toolbar.dataset.maxSelected || 3);
  return {
    actionId,
    autoSubmit: toolbar.dataset.autoSubmit === "1" && physicalSelection.selected.length >= maxSelected,
    payload: {
      ...(() => { try { return JSON.parse(toolbar.dataset.extraPayload || "{}"); } catch (_) { return {}; } })(),
      [String(toolbar.dataset.selectionPayloadId || "selected_card_ids")]:[...physicalSelection.selected],
      table_revision:Number(toolbar.dataset.tableRevision || 0),
      claim_token:String(toolbar.dataset.claimToken || ""),
      selection_revision:selectionClientRevision,
    },
  };
}

function queuePhysicalSelectionSync(scene, { immediate = false } = {}) {
  const snapshot = selectionSyncSnapshot(scene);
  if (!snapshot) return Promise.resolve(null);
  selectionSyncPending = snapshot;
  selectionDirty = true;
  clearTimeout(selectionSyncTimer);
  if (immediate || snapshot.autoSubmit) return flushPhysicalSelectionSync();
  selectionSyncTimer = setTimeout(() => { void flushPhysicalSelectionSync(); }, 70);
  return Promise.resolve(null);
}

async function flushPhysicalSelectionSync() {
  clearTimeout(selectionSyncTimer);
  if (selectionSyncInFlight) return selectionSyncInFlight;
  const snapshot = selectionSyncPending;
  if (!snapshot) return null;
  selectionSyncPending = null;
  const sentRevision = Number(snapshot.payload.selection_revision || 0);
  selectionSyncInFlight = performAction(snapshot.actionId, snapshot.payload, { silent:!snapshot.autoSubmit, reload:false });
  try {
    await selectionSyncInFlight;
  } finally {
    selectionSyncInFlight = null;
    if (selectionSyncPending) {
      return flushPhysicalSelectionSync();
    }
    if (sentRevision >= selectionClientRevision) selectionDirty = false;
    if (snapshot.autoSubmit) {
      physicalSelection = { actionId:null, revision:null, claimToken:null, selected:[] };
      selectionDirty = false;
      deferredRealtimeRefresh = false;
      await loadView({ force:true });
    } else if (deferredRealtimeRefresh) {
      deferredRealtimeRefresh = false;
      setTimeout(() => { void loadView({ force:true }); }, 0);
    }
  }
  return null;
}

async function waitForPhysicalSelectionSync() {
  clearTimeout(selectionSyncTimer);
  while (selectionSyncPending || selectionSyncInFlight) {
    if (selectionSyncPending && !selectionSyncInFlight) await flushPhysicalSelectionSync();
    else if (selectionSyncInFlight) await selectionSyncInFlight;
  }
}

function togglePhysicalSelection(scene, entity) {
  const toolbar = scene.querySelector(".engine-selection-interaction");
  if (!toolbar || !entity || toolbar.dataset.autoSubmitting === "1") return;
  const deadline = Number(toolbar.dataset.deadlineEpoch || 0);
  if (deadline && remainingSeconds(deadline) <= 0) return;
  const maxSelected = Number(toolbar.dataset.maxSelected || 3);
  const entityId = String(entity.dataset.entityId || "");
  if (!entityId) return;
  const index = physicalSelection.selected.indexOf(entityId);
  if (index >= 0) physicalSelection.selected.splice(index, 1);
  else if (physicalSelection.selected.length < maxSelected) physicalSelection.selected.push(entityId);
  else return toast(`حداکثر ${maxSelected} ${toolbar.dataset.selectionNoun || "مورد"} می‌توانی انتخاب کنی.`, false);
  selectionClientRevision += 1;
  selectionDirty = true;
  tg?.HapticFeedback?.selectionChanged?.();
  updatePhysicalSelectionUI(scene);
  const autoSubmit = toolbar.dataset.autoSubmit === "1" && physicalSelection.selected.length >= maxSelected;
  if (autoSubmit) {
    toolbar.dataset.autoSubmitting = "1";
    scene.classList.add("selection-auto-submitting");
    const feedback = toolbar.querySelector(".physical-selection-feedback");
    if (feedback) {
      feedback.dataset.locked = "1";
      feedback.textContent = `انتخاب کامل شد؛ سرور در حال ثبت خودکار است…`;
    }
  }
  void queuePhysicalSelectionSync(scene, { immediate:autoSubmit });
}

async function dispatchEngineAction(button, payload = {}) {
  if (!button || button.disabled || button.dataset.submitting === "1") return null;
  const actionId = String(button.dataset.engineAction || "");
  if (!actionId) return null;
  const original = button.textContent;
  button.dataset.submitting = "1";
  button.disabled = true;
  button.textContent = button.dataset.loadingLabel || "در حال انجام…";
  try { return await performAction(actionId, payload); }
  finally {
    if (button.isConnected) {
      delete button.dataset.submitting;
      button.disabled = false;
      button.textContent = original;
    }
  }
}

async function submitPhysicalSelection(button) {
  if (!button || button.dataset.submitting === "1") return;
  const toolbar = button.closest(".engine-selection-interaction");
  const scene = button.closest(".physical-scene-card");
  if (!toolbar || !scene) return;
  const inputIds = String(toolbar.dataset.inputIds || "").split(",").filter(Boolean);
  const minSelected = Number(toolbar.dataset.minSelected || inputIds.length || 3);
  const deadline = Number(toolbar.dataset.deadlineEpoch || 0);
  const feedback = toolbar.querySelector(".physical-selection-feedback");
  if (deadline && remainingSeconds(deadline) <= 0) return toast("زمان انتخاب تمام شده است.", false);
  if (physicalSelection.selected.length < Math.max(minSelected, inputIds.length)) {
    toast(`ابتدا ${Math.max(minSelected, inputIds.length)} ${toolbar.dataset.selectionNoun || "مورد"} انتخاب کن.`, false);
    return updatePhysicalSelectionUI(scene);
  }
  const payload = {
    table_revision: Number(toolbar.dataset.tableRevision || 0),
    claim_token: String(toolbar.dataset.claimToken || ""),
  };
  inputIds.forEach((inputId, index) => { payload[inputId] = physicalSelection.selected[index]; });
  button.dataset.engineAction = String(toolbar.dataset.interactionAction || "");
  if (feedback) { feedback.dataset.locked = "1"; feedback.textContent = "درخواست در حال بررسی است…"; }
  await waitForPhysicalSelectionSync();
  const result = await dispatchEngineAction(button, payload);
  if (result?.ok) physicalSelection = { actionId:null, revision:null, claimToken:null, selected:[] };
  if (feedback) delete feedback.dataset.locked;
}

function handleEngineInteractionClick(event) {
  const zoomButton = event.target.closest?.("[data-board-zoom]");
  if (zoomButton) {
    event.preventDefault(); event.stopPropagation();
    const boardId = String(zoomButton.dataset.boardId || "");
    const mode = String(zoomButton.dataset.boardZoom || "reset");
    let zoom = physicalBoardZoom.get(boardId) || 1;
    zoom = mode === "in" ? Math.min(2.4, zoom + .2) : mode === "out" ? Math.max(.7, zoom - .2) : 1;
    physicalBoardZoom.set(boardId, Number(zoom.toFixed(2)));
    renderView(currentView);
    return;
  }
  const clear = event.target.closest?.(".physical-selection-clear");
  if (clear) {
    event.preventDefault(); event.stopPropagation();
    const toolbar = clear.closest(".engine-selection-interaction");
    if (toolbar?.dataset.autoSubmitting === "1") return;
    physicalSelection.selected = [];
    selectionClientRevision += 1;
    selectionDirty = true;
    const scene = clear.closest(".physical-scene-card");
    if (scene) {
      updatePhysicalSelectionUI(scene);
      void queuePhysicalSelectionSync(scene);
    }
    return;
  }
  const submit = event.target.closest?.(".physical-selection-submit");
  if (submit) {
    event.preventDefault(); event.stopPropagation();
    void submitPhysicalSelection(submit);
    return;
  }
  const selectable = event.target.closest?.("[data-physical-selectable]");
  if (selectable) {
    const scene = selectable.closest(".physical-scene-card");
    if (scene) {
      event.preventDefault(); event.stopPropagation();
      togglePhysicalSelection(scene, selectable);
      return;
    }
  }
  const actionButton = event.target.closest?.("[data-engine-action]");
  if (actionButton) {
    event.preventDefault(); event.stopPropagation();
    let payload = {};
    const card = actionButton.closest(".mini-action");
    if (card) {
      let missing = false;
      card.querySelectorAll("[data-input-id]").forEach(input => {
        payload[input.dataset.inputId] = input.value;
        if (!input.value) missing = true;
      });
      if (missing) return toast("اول ورودی اکشن را انتخاب کن.", false);
    }
    void dispatchEngineAction(actionButton, payload);
  }
}

function handlePhysicalSceneKeydown(event) {
  if (event.key !== "Enter" && event.key !== " ") return;
  const selectable = event.target.closest?.("[data-physical-selectable]");
  if (!selectable) return;
  const scene = selectable.closest(".physical-scene-card");
  if (!scene) return;
  event.preventDefault();
  togglePhysicalSelection(scene, selectable);
}

function renderComponent(component, themeVariant) {
  if (component.type === "component_scene") return renderComponentScene(component);
  if (component.type === "hero") {
    return `<article class="component-card hero-card ${escapeHtml(themeVariant || "")}">
      <span class="hero-eyebrow">${escapeHtml(component.eyebrow)}</span>
      <h1>${escapeHtml(component.title)}</h1><p>${escapeHtml(component.subtitle)}</p>
      <div class="badge-row">${(component.badges || []).map(badgeHtml).join("")}</div></article>`;
  }
  if (component.type === "role_card") {
    return `<article class="component-card role-card ${escapeHtml(component.tone || "")}">
      <div class="role-icon">${escapeHtml(component.icon)}</div>
      <div><h2>نقش تو: ${escapeHtml(component.title)}</h2><p>${escapeHtml(component.description)}</p></div>
      <div class="role-details">${(component.details || []).map(item => `<div class="role-detail"><span>${escapeHtml(item.label)}</span><strong>${escapeHtml(item.value)}</strong></div>`).join("")}</div>
    </article>`;
  }
  if (component.type === "notice") {
    return `<article class="component-card notice-card ${escapeHtml(component.tone || "")}"><h2>${escapeHtml(component.title)}</h2><p>${escapeHtml(component.text)}</p></article>`;
  }
  if (component.type === "player_grid") {
    return `<article class="component-card"><h2>${escapeHtml(component.title)}</h2><div class="player-grid">${(component.players || []).map(player => `
      <div class="player-tile ${escapeHtml(player.status)}"><div class="player-head"><div class="player-avatar">${escapeHtml(player.name.slice(0,2))}</div>
      <div class="player-name"><strong>${escapeHtml(player.name)}</strong><small>${escapeHtml(player.status_label)}</small></div></div>
      ${player.role ? `<div class="player-role">${escapeHtml(player.role)}</div>` : ""}
      <div class="player-badges">${(player.badges || []).map(item => `<span>${escapeHtml(item)}</span>`).join("")}</div></div>`).join("")}</div></article>`;
  }
  if (component.type === "progress") {
    const percent = component.max ? Math.min(100, Math.round((component.value / component.max) * 100)) : 0;
    return `<article class="component-card"><h2>${escapeHtml(component.title)}</h2><div class="progress-track"><span style="width:${percent}%"></span></div><div class="progress-label"><span>${escapeHtml(component.label)}</span><strong>${percent}%</strong></div></article>`;
  }
  if (component.type === "race_track") {
    return `<article class="component-card"><h2>${escapeHtml(component.title)}</h2><div class="race-list">${(component.players || []).map(player => `
      <div class="racer ${player.is_current ? "current" : ""} ${player.is_viewer ? "viewer" : ""}" data-racer-id="${player.id}">
        <div class="racer-top"><strong>${escapeHtml(player.name)}${player.is_viewer ? " (تو)" : ""}</strong><span>${player.position}/${player.target}${player.is_current ? " • نوبت فعلی" : ""}</span></div>
        <div class="race-track"><span style="width:${player.percent}%"></span></div></div>`).join("")}</div></article>`;
  }
  if (component.type === "private_list") {
    const items = component.items || [];
    return `<article class="component-card"><h2>${escapeHtml(component.title)}</h2><div class="private-list">${items.length ? items.map(item => `<div class="private-item"><strong>${escapeHtml(item.actor)}</strong><span>→ ${escapeHtml(item.target)}</span></div>`).join("") : `<div class="empty-mini">${escapeHtml(component.empty_text)}</div>`}</div></article>`;
  }
  if (component.type === "investigation_list") {
    const items = component.items || [];
    return `<article class="component-card"><h2>${escapeHtml(component.title)}</h2><div class="investigation-list">${items.length ? items.map(item => `<div class="investigation-item"><strong>${escapeHtml(item.target_name)}</strong><span>شب ${item.night}: ${escapeHtml(item.verdict)}</span></div>`).join("") : `<div class="empty-mini">${escapeHtml(component.empty_text)}</div>`}</div></article>`;
  }
  if (component.type === "last_move") {
    return `<article class="component-card last-move"><div><h2>${escapeHtml(component.title)}</h2><p>${escapeHtml(component.player)} از خانه ${component.from} به ${component.to} رفت.</p></div><div class="dice-face">${component.dice}</div></article>`;
  }
  if (component.type === "checkers_board") return renderCheckersBoard(component);
  if (component.type === "checkers_last_move") {
    const suffix = [component.captured ? "گرفتن مهره" : "حرکت ساده", component.promoted ? "شاه شد" : ""].filter(Boolean).join(" • ");
    return `<article class="component-card checkers-last-move"><div><h2>${escapeHtml(component.title)}</h2><p>${escapeHtml(component.player)} • ${escapeHtml(suffix)}</p></div><div class="checkers-last-path">${escapeHtml(component.from)} → ${escapeHtml(component.to)}</div></article>`;
  }
  if (component.type === "result") {
    return `<article class="component-card result-card"><div class="result-icon">${component.is_winner ? "🏆" : "🎬"}</div><h2>${escapeHtml(component.title)}</h2><p>${escapeHtml(component.text)}</p></article>`;
  }
  return `<article class="component-card"><h2>${escapeHtml(component.title || component.type)}</h2><pre>${escapeHtml(JSON.stringify(component, null, 2))}</pre></article>`;
}

function inputHtml(input) {
  if (input.options?.length) {
    return `<label>${escapeHtml(input.label)}<select data-input-id="${escapeHtml(input.id)}"><option value="">انتخاب کن…</option>${input.options.map(option => `<option value="${escapeHtml(option.value)}">${escapeHtml(option.label)}</option>`).join("")}</select></label>`;
  }
  return `<label>${escapeHtml(input.label)}<input data-input-id="${escapeHtml(input.id)}" type="${input.kind === "number" ? "number" : "text"}"></label>`;
}

async function performAction(actionId, payload = {}, options = {}) {
  const { silent = false, reload = true } = options;
  try {
    const endpoint = localPreviewMode ? "/api/action/perform" : "/api/miniapp/action";
    const data = await api(endpoint, {
      method:"POST",
      body:JSON.stringify({
        user_id:viewerId, chat_id:activeChatId || undefined, action_id:actionId,
        payload:{
          ...payload,
          command_id:(globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random()}`),
          expected_state_version:Number(currentView?.meta?.state_version ?? 0),
        },
        init_data:telegramInitData,
      }),
    });
    if (!silent) toast(data.message, data.ok);
    if (reload) await loadView({ force: true });
    window.parent?.postMessage({ type:"boardgame-action-complete" }, "*");
    return data;
  } catch (error) {
    if (!silent) toast(error.message, false);
    return null;
  }
}

function renderActions(actions) {
  const handledActionIds = new Set((currentView?.components || []).flatMap(component => [
    ...(component.handled_action_ids || []),
    ...interactionList(component).map(interaction => interaction.action_id),
  ]).map(value => String(value || "")).filter(Boolean));
  actions = (actions || []).filter(action => !handledActionIds.has(String(action.id)));
  $("actionCount").textContent = String(actions.length);
  const container = $("miniActions");
  if (!actions.length) {
    container.innerHTML = '<div class="empty-mini">اکشن‌های اصلی روی خود میز قرار دارند.</div>';
    return;
  }
  container.innerHTML = actions.map(action => {
    if (action.id === "move_piece" && action.allowed) {
      return `<article class="mini-action" data-action-id="move_piece"><div class="mini-action-head"><strong>${escapeHtml(action.label)}</strong><code>move_piece</code></div><div class="board-action-hint">این اکشن از روی خود صفحه اجرا می‌شود.</div></article>`;
    }
    return `<article class="mini-action ${action.allowed ? "" : "disabled"}" data-action-id="${escapeHtml(action.id)}">
      <div class="mini-action-head"><strong>${escapeHtml(action.label)}</strong><code>${escapeHtml(action.id)}</code></div>
      ${action.inputs?.length ? `<div class="mini-inputs">${action.inputs.map(inputHtml).join("")}</div>` : ""}
      <button class="action-button" type="button" data-engine-action="${escapeHtml(action.id)}" data-loading-label="در حال انجام…" ${action.allowed ? "" : "disabled"}>${action.allowed ? "انجام اکشن" : "غیرفعال"}</button>
      ${action.allowed ? "" : `<p class="action-reason">${escapeHtml(action.unavailable_reason)}</p>`}
    </article>`;
  }).join("");
}

function renderMessages(messages) {
  const container = $("visibleMessages");
  if (!messages.length) { container.innerHTML = '<div class="empty-mini">هنوز پیامی برای تو وجود ندارد.</div>'; return; }
  container.innerHTML = [...messages].reverse().map(message => `<div class="visible-message ${message.is_private ? "private" : ""}"><strong>${message.is_private ? "🔒 خصوصی" : "📢 عمومی"}</strong><div>${escapeHtml(message.text).replaceAll("\n", "<br>")}</div></div>`).join("");
}

function clearBoardHighlights() {
  document.querySelectorAll(".checkers-square.selected, .checkers-square.destination, .checkers-square.capture-destination")
    .forEach(square => square.classList.remove("selected", "destination", "capture-destination"));
}

function selectCheckersSource(source) {
  selectedCheckersSource = source;
  clearBoardHighlights();
  const sourceEl = document.querySelector(`.checkers-square[data-square="${CSS.escape(source)}"]`);
  sourceEl?.classList.add("selected");
  const moves = (currentCheckersComponent?.legal_moves || []).filter(move => move.from === source);
  for (const move of moves) {
    const destination = document.querySelector(`.checkers-square[data-square="${CSS.escape(move.to)}"]`);
    destination?.classList.add("destination");
    if (move.is_capture) destination?.classList.add("capture-destination");
  }
}

function clearDragTargets() {
  document.querySelectorAll(".checkers-square.drag-target, .checkers-square.drag-capture-target")
    .forEach(square => square.classList.remove("drag-target", "drag-capture-target"));
}

function moveForSquares(source, destination) {
  return (currentCheckersComponent?.legal_moves || []).find(move => move.from === source && move.to === destination);
}

function beginPieceDrag(event, source, pieceEl) {
  if (animationManager.busy) return;
  const moves = (currentCheckersComponent?.legal_moves || []).filter(move => move.from === source);
  if (!moves.length) return;
  event.preventDefault();
  selectCheckersSource(source);
  document.body.classList.add("dragging-piece");
  pieceEl.classList.add("drag-source");
  const ghost = pieceEl.cloneNode(true);
  ghost.classList.add("checkers-drag-ghost");
  document.body.appendChild(ghost);
  const updateGhost = pointerEvent => {
    ghost.style.left = `${pointerEvent.clientX}px`;
    ghost.style.top = `${pointerEvent.clientY}px`;
  };
  updateGhost(event);
  clearDragTargets();
  for (const move of moves) {
    const target = document.querySelector(`.checkers-square[data-square="${CSS.escape(move.to)}"]`);
    target?.classList.add(move.is_capture ? "drag-capture-target" : "drag-target");
  }

  const onMove = pointerEvent => updateGhost(pointerEvent);
  const onUp = async pointerEvent => {
    window.removeEventListener("pointermove", onMove);
    window.removeEventListener("pointerup", onUp);
    window.removeEventListener("pointercancel", onUp);
    const target = document.elementFromPoint(pointerEvent.clientX, pointerEvent.clientY)?.closest?.(".checkers-square");
    const selectedMove = target ? moveForSquares(source, target.dataset.square) : null;
    ghost.remove();
    pieceEl.classList.remove("drag-source");
    document.body.classList.remove("dragging-piece");
    clearDragTargets();
    selectedCheckersSource = null;
    clearBoardHighlights();
    if (selectedMove) {
      tg?.HapticFeedback?.impactOccurred?.("light");
      await performAction(currentCheckersComponent.interaction.action_id, {
        [currentCheckersComponent.interaction.input_id]: selectedMove.id,
      });
    }
  };
  window.addEventListener("pointermove", onMove, { passive:false });
  window.addEventListener("pointerup", onUp, { once:true });
  window.addEventListener("pointercancel", onUp, { once:true });
}

function bindCheckersBoard() {
  const component = currentCheckersComponent;
  if (!component?.interaction?.enabled) return;
  const legalMoves = component.legal_moves || [];
  const sourceSet = new Set(legalMoves.map(move => move.from));
  const board = document.querySelector(".checkers-board");
  if (!board) return;

  board.querySelectorAll(".checkers-square").forEach(squareEl => {
    const square = squareEl.dataset.square;
    const pieceEl = squareEl.querySelector(".checkers-piece");
    if (pieceEl && sourceSet.has(square)) {
      pieceEl.addEventListener("pointerdown", event => beginPieceDrag(event, square, pieceEl));
    }
    squareEl.addEventListener("click", async () => {
      if (animationManager.busy || document.body.classList.contains("dragging-piece")) return;
      if (selectedCheckersSource) {
        const selectedMove = moveForSquares(selectedCheckersSource, square);
        if (selectedMove) {
          selectedCheckersSource = null;
          clearBoardHighlights();
          tg?.HapticFeedback?.impactOccurred?.("light");
          await performAction(component.interaction.action_id, { [component.interaction.input_id]: selectedMove.id });
          return;
        }
      }
      if (sourceSet.has(square)) {
        selectCheckersSource(square);
        tg?.HapticFeedback?.selectionChanged?.();
      } else {
        selectedCheckersSource = null;
        clearBoardHighlights();
      }
    });
  });
  if (component.forced_piece && sourceSet.has(component.forced_piece)) selectCheckersSource(component.forced_piece);
}

class SoundEngine {
  constructor() {
    this.enabled = localStorage.getItem("boardgame-sound-enabled") !== "0";
    this.context = null;
  }
  setEnabled(enabled) {
    this.enabled = Boolean(enabled);
    localStorage.setItem("boardgame-sound-enabled", this.enabled ? "1" : "0");
    this.updateButton();
  }
  updateButton() {
    const button = $("soundToggleButton");
    if (!button) return;
    button.textContent = this.enabled ? "🔊 صدا" : "🔇 بی‌صدا";
    button.setAttribute("aria-pressed", this.enabled ? "true" : "false");
  }
  async unlock() {
    if (!this.enabled) return;
    this.context ||= new (window.AudioContext || window.webkitAudioContext)();
    if (this.context.state === "suspended") await this.context.resume();
  }
  tone(frequency, duration = .09, type = "sine", gainValue = .05, delay = 0) {
    if (!this.enabled) return;
    this.unlock().then(() => {
      const start = this.context.currentTime + delay;
      const oscillator = this.context.createOscillator();
      const gain = this.context.createGain();
      oscillator.type = type;
      oscillator.frequency.setValueAtTime(frequency, start);
      gain.gain.setValueAtTime(.0001, start);
      gain.gain.exponentialRampToValueAtTime(gainValue, start + .012);
      gain.gain.exponentialRampToValueAtTime(.0001, start + duration);
      oscillator.connect(gain).connect(this.context.destination);
      oscillator.start(start);
      oscillator.stop(start + duration + .02);
    }).catch(() => {});
  }
  play(kind) {
    if (kind === "capture") { this.tone(180,.13,"square",.045); this.tone(110,.17,"sawtooth",.035,.06); }
    else if (kind === "promote") { [440,660,880].forEach((f,i)=>this.tone(f,.18,"sine",.045,i*.08)); }
    else if (kind === "win") { [392,523,659,784].forEach((f,i)=>this.tone(f,.22,"triangle",.045,i*.11)); }
    else if (kind === "dice") { [230,310,270].forEach((f,i)=>this.tone(f,.06,"square",.025,i*.05)); }
    else this.tone(330,.08,"sine",.035);
  }
}

const soundEngine = new SoundEngine();

class AnimationManager {
  constructor() {
    this.mode = localStorage.getItem("boardgame-animation-mode") || "normal";
    this.busy = false;
    this.skipRequested = false;
    this.activeAnimations = new Set();
  }

  duration(base = 420) {
    const factors = { off: 0, fast: 0.45, normal: 1, cinematic: 1.8 };
    return Math.max(0, Math.round(base * (factors[this.mode] ?? 1)));
  }

  setMode(mode) {
    this.mode = ["off", "fast", "normal", "cinematic"].includes(mode) ? mode : "normal";
    localStorage.setItem("boardgame-animation-mode", this.mode);
  }

  skip() {
    this.skipRequested = true;
    for (const animation of this.activeAnimations) {
      try { animation.finish(); } catch (_) { /* no-op */ }
    }
  }

  async animate(element, keyframes, options) {
    if (!element || this.mode === "off" || this.skipRequested) return;
    const animation = element.animate(keyframes, { ...options, duration: this.duration(options.duration || 420) });
    this.activeAnimations.add(animation);
    try { await animation.finished; } catch (_) { /* cancelled/finished */ }
    this.activeAnimations.delete(animation);
  }

  async play(events) {
    if (!events.length || this.mode === "off") return;
    this.busy = true;
    this.skipRequested = false;
    $("skipAnimationButton").disabled = false;
    document.querySelector(".checkers-board-wrap")?.classList.add("animating");
    try {
      for (const event of events) {
        if (this.skipRequested) break;
        await this.playEvent(event);
      }
    } finally {
      this.busy = false;
      this.skipRequested = false;
      this.activeAnimations.clear();
      $("skipAnimationButton").disabled = true;
      document.querySelector(".checkers-board-wrap")?.classList.remove("animating");
    }
  }

  async playEvent(event) {
    if (event.type === "checkers_piece_moved") {
      soundEngine.play(event.payload?.captured_square ? "capture" : "move");
      await this.animateCheckersMove(event.payload || {});
    } else if (event.type === "checkers_multi_jump_required") {
      await this.animateForcedPiece(event.payload || {});
    } else if (event.type === "checkers_game_finished") {
      soundEngine.play("win");
      await this.animateGameFinished();
    } else if (event.type === "dice_rolled") {
      soundEngine.play("dice");
      await this.animateDice();
    } else if (event.type === "catan_dice_rolled") {
      soundEngine.play("dice");
      await this.animateCatanDice();
    } else if (event.type === "catan_game_finished") {
      soundEngine.play("win");
      await this.animateCatanFinished();
    } else if (event.type === "race_piece_moved") {
      await this.animateRaceMove(event.payload || {});
    }
  }

  async animateCheckersMove(payload) {
    const piece = document.querySelector(`[data-piece-id="${CSS.escape(String(payload.piece_id || ""))}"]`);
    const sourceSquare = document.querySelector(`.checkers-square[data-square="${CSS.escape(String(payload.from || ""))}"]`);
    const destinationSquare = document.querySelector(`.checkers-square[data-square="${CSS.escape(String(payload.to || ""))}"]`);
    if (!piece || !sourceSquare || !destinationSquare) return;

    const sourceRect = sourceSquare.getBoundingClientRect();
    const destinationRect = destinationSquare.getBoundingClientRect();
    const dx = sourceRect.left - destinationRect.left;
    const dy = sourceRect.top - destinationRect.top;

    let ghost = null;
    if (payload.captured_square) {
      const capturedSquare = document.querySelector(`.checkers-square[data-square="${CSS.escape(String(payload.captured_square))}"]`);
      if (capturedSquare) {
        ghost = document.createElement("span");
        ghost.className = `checkers-piece ghost ${payload.captured_color || "red"} ${payload.captured_king ? "king" : ""}`;
        capturedSquare.appendChild(ghost);
      }
    }

    tg?.HapticFeedback?.impactOccurred?.(payload.captured_square ? "heavy" : "medium");
    const animations = [
      this.animate(piece, [
        { transform:`translate(${dx}px, ${dy}px) scale(1)`, offset:0 },
        { transform:`translate(${dx * .42}px, ${dy * .42}px) scale(1.12)`, offset:.62 },
        { transform:"translate(0, 0) scale(1)", offset:1 },
      ], { duration:560, easing:"cubic-bezier(.2,.75,.2,1)", fill:"both" }),
    ];
    if (ghost) {
      animations.push(this.animate(ghost, [
        { opacity:1, transform:"scale(1) rotate(0deg)" },
        { opacity:.4, transform:"scale(.72) rotate(14deg)", offset:.55 },
        { opacity:0, transform:"scale(.22) rotate(35deg)" },
      ], { duration:520, easing:"ease-in", fill:"forwards" }));
    }
    await Promise.all(animations);
    ghost?.remove();

    if (payload.promoted) {
      soundEngine.play("promote");
      piece.classList.add("promoting");
      tg?.HapticFeedback?.notificationOccurred?.("success");
      await this.animate(piece, [
        { transform:"scale(1)", filter:"brightness(1)" },
        { transform:"scale(1.34)", filter:"brightness(1.8) drop-shadow(0 0 16px #ffd970)", offset:.5 },
        { transform:"scale(1)", filter:"brightness(1)" },
      ], { duration:680, easing:"ease-in-out" });
      piece.classList.remove("promoting");
    }
  }

  async animateForcedPiece(payload) {
    const piece = document.querySelector(`[data-piece-id="${CSS.escape(String(payload.piece_id || ""))}"]`);
    if (!piece) return;
    await this.animate(piece, [
      { transform:"translateX(0)" },
      { transform:"translateX(-5px)" },
      { transform:"translateX(5px)" },
      { transform:"translateX(-3px)" },
      { transform:"translateX(0)" },
    ], { duration:420, easing:"ease-in-out" });
  }

  async animateGameFinished() {
    const board = document.querySelector(".checkers-board-wrap");
    if (!board) return;
    tg?.HapticFeedback?.notificationOccurred?.("success");
    await this.animate(board, [
      { boxShadow:"0 18px 42px rgba(0,0,0,.36)" },
      { boxShadow:"0 0 0 5px rgba(86,215,168,.26), 0 18px 55px rgba(86,215,168,.25)", offset:.5 },
      { boxShadow:"0 18px 42px rgba(0,0,0,.36)" },
    ], { duration:900, easing:"ease-in-out" });
  }

  async animateDice() {
    const dice = document.querySelector(".dice-face");
    if (!dice) return;
    await this.animate(dice, [
      { transform:"rotate(0deg) scale(.8)" },
      { transform:"rotate(190deg) scale(1.18)", offset:.55 },
      { transform:"rotate(360deg) scale(1)" },
    ], { duration:520, easing:"cubic-bezier(.2,.8,.2,1)" });
  }

  async animateCatanDice() {
    const dice = [...document.querySelectorAll(".catan-scene-card .physical-dice-face")];
    await Promise.all(dice.map((element, index) => this.animate(element, [
      { transform:"rotate(0deg) scale(.78)", opacity:.65 },
      { transform:`rotate(${index ? -210 : 210}deg) scale(1.22)`, opacity:1, offset:.58 },
      { transform:"rotate(0deg) scale(1)", opacity:1 },
    ], { duration:520 + index * 70, easing:"cubic-bezier(.2,.8,.2,1)" })));
  }

  async animateCatanFinished() {
    const board = document.querySelector(".catan-scene-card");
    if (!board) return;
    tg?.HapticFeedback?.notificationOccurred?.("success");
    await this.animate(board, [
      { boxShadow:"0 0 0 0 rgba(244,190,72,0)" },
      { boxShadow:"0 0 0 5px rgba(244,190,72,.28),0 18px 58px rgba(244,190,72,.22)", offset:.5 },
      { boxShadow:"0 0 0 0 rgba(244,190,72,0)" },
    ], { duration:900, easing:"ease-in-out" });
  }

  async animateRaceMove(payload) {
    const racer = document.querySelector(`[data-racer-id="${CSS.escape(String(payload.player_id || ""))}"]`);
    if (!racer) return;
    await this.animate(racer, [
      { transform:"translateX(0)" },
      { transform:"translateX(-8px) scale(1.025)", offset:.5 },
      { transform:"translateX(0) scale(1)" },
    ], { duration:440, easing:"ease-out" });
  }
}

const animationManager = new AnimationManager();

function eventCursorKey(view) {
  return `boardgame-event-cursor:${view.meta?.game_id || view.game?.id || "game"}:${viewerId}`;
}

function newPresentationEvents(view) {
  const events = view.events || [];
  const key = eventCursorKey(view);
  const stored = sessionStorage.getItem(key);
  const maxId = events.reduce((max, event) => Math.max(max, Number(event.event_id || 0)), 0);
  if (stored === null) {
    sessionStorage.setItem(key, String(maxId));
    return [];
  }
  const cursor = Number(stored || 0);
  sessionStorage.setItem(key, String(maxId));
  return events.filter(event => Number(event.event_id || 0) > cursor);
}

function eventLabel(event) {
  const labels = {
    checkers_piece_moved: "حرکت مهره",
    checkers_multi_jump_required: "ادامه گرفتن",
    checkers_game_finished: "پایان بازی",
    dice_rolled: "ریختن تاس",
    race_piece_moved: "حرکت مسابقه",
  };
  return labels[event.type] || event.type;
}

function renderAnimationTimeline(events) {
  const playable = (events || []).filter(event => ["checkers_piece_moved","checkers_multi_jump_required","checkers_game_finished","dice_rolled","race_piece_moved","catan_dice_rolled","catan_piece_placed","catan_robber_moved","catan_game_finished"].includes(event.type));
  lastReplayEvent = [...playable].reverse().find(event => event.type === "checkers_piece_moved") || playable.at(-1) || null;
  $("replayLastMoveButton").disabled = !lastReplayEvent;
  const container = $("animationTimeline");
  if (!playable.length) {
    container.innerHTML = '<div class="timeline-empty">هنوز رویداد قابل بازپخشی وجود ندارد.</div>';
    return;
  }
  container.innerHTML = playable.slice(-10).reverse().map(event => `<button class="timeline-event" type="button" data-event-id="${Number(event.event_id || 0)}"><strong>${escapeHtml(eventLabel(event))}</strong><small>#${Number(event.event_id || 0)}${event.payload?.from ? ` • ${escapeHtml(event.payload.from)} → ${escapeHtml(event.payload.to)}` : ""}</small></button>`).join("");
  container.querySelectorAll(".timeline-event").forEach(button => {
    button.addEventListener("click", async () => {
      const event = playable.find(item => Number(item.event_id || 0) === Number(button.dataset.eventId));
      if (event && !animationManager.busy) await animationManager.play([event]);
    });
  });
}

function capturePhysicalBoardAnchor() {
  const card = document.querySelector('.physical-board .physical-card[data-entity-id]');
  if (!card) return null;
  const rect = card.getBoundingClientRect();
  return { entityId:String(card.dataset.entityId || ''), top:rect.top, left:rect.left };
}

function restorePhysicalBoardAnchor(anchor) {
  if (!anchor?.entityId) return;
  requestAnimationFrame(() => {
    const card = document.querySelector(`.physical-board .physical-card[data-entity-id="${CSS.escape(anchor.entityId)}"]`);
    if (!card) return;
    const rect = card.getBoundingClientRect();
    const deltaY = rect.top - anchor.top;
    if (Math.abs(deltaY) > 0.5) window.scrollBy({ top:deltaY, left:0, behavior:'auto' });
  });
}

async function renderView(view) {
  const stableBoardAnchor = capturePhysicalBoardAnchor();
  const eventsToPlay = newPresentationEvents(view);
  currentView = view;
  currentCheckersComponent = null;
  selectedCheckersSource = null;
  $("viewerChip").textContent = `${view.viewer.name} #${view.viewer.user_id}`;
  $("screenContent").innerHTML = (view.components || []).map(component => renderComponent(component, view.theme?.variant)).join("");
  renderActions(view.actions || []);
  renderMessages(view.messages || []);
  renderAnimationTimeline(view.events || []);
  bindCheckersBoard();
  bindComponentSceneInteractions();
  restorePhysicalBoardAnchor(stableBoardAnchor);
  await animationManager.play(eventsToPlay);
}

async function loadView({ force = false } = {}) {
  if (loadInFlight) return;
  loadInFlight = true;
  try {
    const endpoint = localPreviewMode ? `/api/player-view/${viewerId}` : "/api/miniapp/player-view";
    const data = await api(endpoint);
    activeChatId = Number(data.chat_id || data.view?.meta?.chat_id || activeChatId || 0);
    viewerId = Number(data.view?.viewer?.user_id || viewerId);
    const signature = JSON.stringify(data.view);
    if (!force && signature === currentViewSignature) return;
    currentViewSignature = signature;
    if (animationManager.busy) animationManager.skip();
    await renderView(data.view);
    $("connectionLabel").textContent = "نمای بازیکن آنلاین";
    document.querySelector(".connection-dot").classList.add("online");
  } catch (error) {
    $("screenContent").innerHTML = `<div class="loading-card">${escapeHtml(error.message)}</div>`;
    $("connectionLabel").textContent = "بازی آماده نیست";
  } finally {
    loadInFlight = false;
  }
}

if ($("buildVersion")) $("buildVersion").textContent = `Engine UI ${MINIAPP_BUILD_VERSION}`;
document.addEventListener("click", handleEngineInteractionClick, true);
$("screenContent").addEventListener("keydown", handlePhysicalSceneKeydown);

$("animationMode").value = animationManager.mode;
$("animationMode").addEventListener("change", event => {
  animationManager.setMode(event.target.value);
  toast(`حالت انیمیشن روی «${event.target.options[event.target.selectedIndex].text}» قرار گرفت.`);
});
$("skipAnimationButton").disabled = true;
$("skipAnimationButton").addEventListener("click", () => animationManager.skip());
soundEngine.updateButton();
$("soundToggleButton").addEventListener("click", async () => {
  soundEngine.setEnabled(!soundEngine.enabled);
  await soundEngine.unlock();
});
$("replayLastMoveButton").addEventListener("click", async () => {
  if (lastReplayEvent && !animationManager.busy) await animationManager.play([lastReplayEvent]);
});

document.addEventListener("pointerdown", () => soundEngine.unlock(), { once:true });
window.addEventListener("message", event => {
  if (event.data?.type === "boardgame-refresh") loadView({ force: true });
});

function connectRealtime() {
  clearTimeout(socketRetryTimer);
  try { gameSocket?.close(); } catch (_) {}
  const protocol = location.protocol === "https:" ? "wss" : "ws";
  gameSocket = new WebSocket(`${protocol}://${location.host}/ws/game`);
  gameSocket.addEventListener("open", () => {
    socketRetryDelay = 700;
    gameSocket.send(JSON.stringify({
      type:"authenticate",
      init_data:telegramInitData,
      user_id:viewerId,
      chat_id:activeChatId || undefined,
    }));
    $("connectionLabel").textContent = "اتصال لحظه‌ای برقرار است";
    document.querySelector(".connection-dot")?.classList.add("online");
  });
  gameSocket.addEventListener("message", async event => {
    let message = {};
    try { message = JSON.parse(event.data || "{}"); } catch (_) {}
    if (message.chat_id) activeChatId = Number(message.chat_id);
    if (message.type !== "heartbeat" && message.type !== "connected") {
      if (selectionDirty || selectionSyncPending || selectionSyncInFlight) {
        deferredRealtimeRefresh = true;
        return;
      }
      if (animationManager.busy) animationManager.skip();
      await loadView({ force:true });
    }
  });
  gameSocket.addEventListener("close", () => {
    $("connectionLabel").textContent = "در حال اتصال دوباره…";
    document.querySelector(".connection-dot")?.classList.remove("online");
    socketRetryTimer = setTimeout(connectRealtime, socketRetryDelay);
    socketRetryDelay = Math.min(8000, Math.round(socketRetryDelay * 1.7));
  });
  gameSocket.addEventListener("error", () => gameSocket.close());
}

loadView({ force: true }).then(connectRealtime);
