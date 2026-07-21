const state = { snapshot: null, debugHidden: false };
const $ = (id) => document.getElementById(id);

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.message || "خطای ارتباط با سرور محلی");
  return data;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function safeJson(value) {
  return JSON.stringify(value ?? {}, null, 2);
}

function showToast(message, ok = true) {
  const toast = $("toast");
  toast.textContent = message;
  toast.className = `toast show ${ok ? "success" : "error"}`;
  window.clearTimeout(showToast.timer);
  showToast.timer = window.setTimeout(() => { toast.className = "toast"; }, 2700);
}

function setSnapshot(snapshot) {
  state.snapshot = snapshot;
  renderAll();
}

function renderAll() {
  const snapshot = state.snapshot;
  if (!snapshot) return;
  renderGames(snapshot.games || []);
  renderPlayers(snapshot.test_players || []);
  renderBoard(snapshot.state);
  renderActions(snapshot.actions || []);
  renderEvents(snapshot.state);
  renderDebug(snapshot.debug_events || [], snapshot.debug_enabled);
}

function renderGames(games) {
  const select = $("gameSelect");
  const selected = select.value;
  select.innerHTML = games.map(game => `<option value="${escapeHtml(game.id)}">${escapeHtml(game.name)} — ${escapeHtml(game.description)}</option>`).join("");
  if (games.some(game => game.id === selected)) select.value = selected;
}

function roleLabel(role) {
  const labels = { mafia: "مافیا", doctor: "دکتر", detective: "کارآگاه", villager: "شهروند" };
  return labels[role] || role || "";
}

function renderPlayers(players) {
  const container = $("playersList");
  if (!players.length) {
    container.className = "players-list empty-state";
    container.textContent = "هنوز بازیکن تستی وجود ندارد.";
    return;
  }
  container.className = "players-list";
  container.innerHTML = players.map(player => {
    const selected = player.user_id === state.snapshot.selected_actor_id;
    const alive = player.vars?.alive;
    const details = [
      player.joined ? "عضو بازی" : "هنوز وارد نشده",
      player.vars?.position !== undefined ? `خانه: ${player.vars.position}` : "",
      player.vars?.color ? `رنگ: ${player.vars.color === "black" ? "مشکی" : "قرمز"}` : "",
    ].filter(Boolean).join(" • ");
    const flags = [
      player.is_host ? '<span class="mini-badge host">HOST</span>' : "",
      player.is_current ? '<span class="mini-badge current">CURRENT</span>' : "",
      alive === true ? '<span class="mini-badge alive">ALIVE</span>' : "",
      alive === false ? '<span class="mini-badge dead">DEAD</span>' : "",
    ].join("");
    return `
      <button class="player-button ${selected ? "selected" : ""}" data-user-id="${player.user_id}">
        <span class="player-avatar">${escapeHtml(player.name.slice(0, 2))}</span>
        <span class="player-info"><strong>${escapeHtml(player.name)}</strong><small>${escapeHtml(details)}</small></span>
        <span class="player-flags">${flags}</span>
      </button>`;
  }).join("");
  container.querySelectorAll(".player-button").forEach(button => {
    button.addEventListener("click", async () => {
      const data = await api("/api/actor/select", { method: "POST", body: JSON.stringify({ user_id: Number(button.dataset.userId) }) });
      setSnapshot(data.snapshot);
    });
  });
}

function renderBoard(gameState) {
  const frame = $("miniAppFrame");
  const placeholder = $("miniAppPlaceholder");
  const selectedActorId = state.snapshot.selected_actor_id || 1;
  const miniAppUrl = `/miniapp?user_id=${selectedActorId}&embedded=1`;
  $("openMiniAppLink").href = miniAppUrl;

  if (!gameState) {
    placeholder.classList.remove("hidden");
    frame.classList.add("hidden");
    frame.removeAttribute("src");
    $("phaseBadge").textContent = "phase: —";
    $("turnBadge").textContent = "turn: —";
    $("rawState").textContent = "{}";
    return;
  }

  placeholder.classList.add("hidden");
  frame.classList.remove("hidden");
  if (frame.dataset.viewerId !== String(selectedActorId)) {
    frame.dataset.viewerId = String(selectedActorId);
    frame.src = miniAppUrl;
  } else {
    frame.contentWindow?.postMessage({ type: "boardgame-refresh" }, "*");
  }

  $("phaseBadge").textContent = `phase: ${gameState.phase_id}`;
  $("turnBadge").textContent = `turn: ${gameState.turn_id || "—"}`;
  const raw = {
    game_type: gameState.game_type,
    phase_id: gameState.phase_id,
    turn_id: gameState.turn_id,
    started: gameState.started,
    ended: gameState.ended,
    current_player_id: gameState.current_player_id,
    vars: gameState.vars,
    private_vars: gameState.private_vars,
    winner_ids: gameState.winner_ids,
    winner_text: gameState.winner_text,
  };
  $("rawState").textContent = safeJson(raw);
}

function inputControl(action, input) {
  if (input.options?.length) {
    return `
      <label>${escapeHtml(input.label)}
        <select data-input-id="${escapeHtml(input.id)}">
          <option value="">انتخاب کن…</option>
          ${input.options.map(option => `<option value="${escapeHtml(option.value)}">${escapeHtml(option.label)}</option>`).join("")}
        </select>
      </label>`;
  }
  const inputType = input.kind === "number" ? "number" : "text";
  return `<label>${escapeHtml(input.label)}<input type="${inputType}" data-input-id="${escapeHtml(input.id)}"></label>`;
}

function renderActions(actions) {
  const container = $("actionsList");
  if (!state.snapshot.state || !actions.length) {
    container.className = "actions-list empty-state";
    container.textContent = state.snapshot.state?.ended ? "بازی تمام شده و اکشنی باقی نمانده." : "اکشنی برای نمایش وجود ندارد.";
    return;
  }
  container.className = "actions-list";
  container.innerHTML = actions.map(action => `
    <article class="action-card ${action.allowed ? "" : "disabled"}" data-action-id="${escapeHtml(action.id)}">
      <div class="action-title"><strong>${escapeHtml(action.label)}</strong><span class="action-id">${escapeHtml(action.id)}</span></div>
      ${action.inputs?.length ? `<div class="input-stack">${action.inputs.map(input => inputControl(action, input)).join("")}</div>` : ""}
      <button class="button ${action.allowed ? "primary" : ""} action-run" ${action.allowed ? "" : "disabled"}>اجرای اکشن</button>
      ${action.allowed ? "" : `<p class="denied-reason">${escapeHtml(action.unavailable_reason || "این اکشن برای بازیکن انتخاب‌شده مجاز نیست.")}</p>`}
    </article>`).join("");

  container.querySelectorAll(".action-card").forEach(card => {
    card.querySelector(".action-run").addEventListener("click", async () => {
      const payload = {};
      let missing = false;
      card.querySelectorAll("[data-input-id]").forEach(input => {
        if (!input.value) missing = true;
        payload[input.dataset.inputId] = input.value;
      });
      if (missing) {
        showToast("اول ورودی موردنیاز اکشن را انتخاب کن.", false);
        return;
      }
      const data = await api("/api/action/perform", {
        method: "POST",
        body: JSON.stringify({
          user_id: state.snapshot.selected_actor_id,
          action_id: card.dataset.actionId,
          payload,
        }),
      });
      setSnapshot(data.snapshot);
      showToast(data.message, data.ok);
    });
  });
}

function renderEvents(gameState) {
  const logs = gameState?.logs || [];
  const outbox = gameState?.outbox || [];
  $("logsTab").innerHTML = logs.length
    ? [...logs].reverse().map(item => `<div class="event-row"><strong>${escapeHtml(item.label)}</strong><code>${escapeHtml(safeJson(item.data))}</code></div>`).join("")
    : '<div class="empty-state">هنوز رویدادی ثبت نشده.</div>';
  $("messagesTab").innerHTML = outbox.length
    ? [...outbox].reverse().map(item => `<div class="message-row"><strong>${item.is_private ? `پیام خصوصی به #${item.target_user_id}` : "پیام عمومی"}</strong><div>${escapeHtml(item.text)}</div></div>`).join("")
    : '<div class="empty-state">Outbox خالی است.</div>';
}

function renderDebug(events, enabled) {
  $("debugToggle").checked = Boolean(enabled);
  const container = $("debugList");
  if (!events.length) {
    container.className = "debug-list empty-state";
    container.textContent = enabled ? "هنوز رویداد Debug ثبت نشده." : "ثبت Debug خاموش است.";
    return;
  }
  container.className = "debug-list";
  container.innerHTML = [...events].reverse().map(event => `
    <article class="debug-row ${escapeHtml(event.level || "info")}">
      <div class="debug-number">#${String(event.n).padStart(3, "0")}</div>
      <div>
        <p class="debug-description">${escapeHtml(event.description || event.function)}</p>
        <div class="debug-meta">
          <span>${escapeHtml(event.stage)}</span>
          <span>${escapeHtml(event.function)}</span>
          <span>phase=${escapeHtml(event.phase_id)}</span>
          <span>turn=${escapeHtml(event.turn_id)}</span>
        </div>
      </div>
    </article>`).join("");
}

async function refresh() {
  try {
    const data = await api("/api/snapshot");
    setSnapshot(data.snapshot);
    $("serverStatus").textContent = "Local server online";
    $("serverStatus").classList.add("online");
  } catch (error) {
    $("serverStatus").textContent = "Connection failed";
    showToast(error.message, false);
  }
}

$("createButton").addEventListener("click", async () => {
  try {
    const data = await api("/api/game/create", {
      method: "POST",
      body: JSON.stringify({
        game_type: $("gameSelect").value,
        player_count: Number($("playerCount").value),
        seed: $("seedInput").value,
        auto_join: $("autoJoin").checked,
        debug_enabled: $("debugOnCreate").checked,
      }),
    });
    setSnapshot(data.snapshot);
    showToast(data.message, data.ok);
  } catch (error) { showToast(error.message, false); }
});

$("resetButton").addEventListener("click", async () => {
  const data = await api("/api/game/reset", { method: "POST", body: "{}" });
  setSnapshot(data.snapshot);
  showToast(data.message, data.ok);
});

$("debugToggle").addEventListener("change", async (event) => {
  const data = await api("/api/debug/toggle", { method: "POST", body: JSON.stringify({ enabled: event.target.checked }) });
  setSnapshot(data.snapshot);
  showToast(event.target.checked ? "ثبت Debug روشن شد." : "ثبت Debug خاموش شد.", true);
});

$("clearDebugButton").addEventListener("click", async () => {
  const data = await api("/api/debug/clear", { method: "POST", body: "{}" });
  setSnapshot(data.snapshot);
  showToast("تاریخچه Debug پاک شد.");
});

$("hideDebugButton").addEventListener("click", () => {
  $("debugPanel").classList.add("hidden");
  $("showDebugButton").classList.remove("hidden");
});
$("showDebugButton").addEventListener("click", () => {
  $("debugPanel").classList.remove("hidden");
  $("showDebugButton").classList.add("hidden");
  $("debugPanel").scrollIntoView({ behavior: "smooth", block: "start" });
});

document.querySelectorAll(".tab").forEach(tab => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach(item => item.classList.remove("active"));
    document.querySelectorAll(".tab-content").forEach(item => item.classList.remove("active"));
    tab.classList.add("active");
    $(`${tab.dataset.tab}Tab`).classList.add("active");
  });
});

window.addEventListener("message", event => {
  if (event.data?.type === "boardgame-action-complete") refresh();
});

refresh();
