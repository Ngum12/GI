// The grown-up area of the child app, behind a simple gate: hold a button for 3 seconds, then a
// sum. The gate keeps small hands out; it is not security (the app runs on the device's own
// server). Inside: children's profiles (nickname, colour, animal, language, age), the consent
// record, the study conditions, a session's logs to export, and deleting a child's data.

const $ = (id) => document.getElementById(id);

// ---- the gate -----------------------------------------------------------------------------
export function openGate({ t, icon, onPass }) {
  const gate = $("gate");
  const { hold_s: hold = 3, sum_max: max = 9 } = window.pipApp?.boot?.gate || {};
  gate.innerHTML = `<div class="card gate">
      <h2 id="gateTitle">${esc(t("gate_title"))}</h2>
      <p id="gateHint">${esc(t("gate_hold"))}</p>
      <button id="gateHold" class="gate-hold" aria-describedby="gateHint" aria-label="${esc(t("gate_title"))}"><span>${icon("lock")}</span></button>
      <div id="gateSum" hidden></div>
      <div class="sheet-row"><button id="gateClose" class="big secondary">${icon("back")}<span>${esc(t("close"))}</span></button></div>
    </div>`;
  gate.hidden = false;
  const btn = $("gateHold");
  let start = 0, raf = 0;
  const reset = () => { cancelAnimationFrame(raf); start = 0; btn.style.setProperty("--p", 0); };
  const tick = (now) => {
    const p = Math.min(1, (now - start) / (hold * 1000));
    btn.style.setProperty("--p", p);
    if (p >= 1) return askSum();
    raf = requestAnimationFrame(tick);
  };
  const down = (e) => { if (e.repeat || start) return; start = performance.now(); raf = requestAnimationFrame(tick); };
  btn.addEventListener("pointerdown", down);
  for (const ev of ["pointerup", "pointerleave", "pointercancel"]) btn.addEventListener(ev, reset);
  btn.addEventListener("keydown", (e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); down(e); } });
  btn.addEventListener("keyup", reset);
  btn.addEventListener("contextmenu", (e) => e.preventDefault());
  $("gateClose").onclick = close;
  btn.focus();

  function close() { reset(); gate.hidden = true; gate.innerHTML = ""; $("grownBtn")?.focus(); }

  function askSum() {
    reset();
    btn.hidden = true;
    const a = 1 + Math.floor(Math.random() * max), b = 1 + Math.floor(Math.random() * max);
    const box = $("gateSum");
    box.hidden = false;
    let typed = "";
    box.innerHTML = `<p id="sumQ">${esc(t("gate_sum", { a, b }))}</p><p class="sum-show" id="sumShow" aria-live="polite"></p>
      <div class="keypad" role="group" aria-labelledby="sumQ">${[1, 2, 3, 4, 5, 6, 7, 8, 9, "", 0, "⌫"]
        .map((k) => (k === "" ? "<span></span>" : `<button data-k="${k}" aria-label="${k === "⌫" ? esc(t("back")) : k}">${k}</button>`)).join("")}</div>`;
    $("gateHint").hidden = true;
    for (const k of box.querySelectorAll("[data-k]")) {
      k.onclick = () => {
        typed = k.dataset.k === "⌫" ? typed.slice(0, -1) : (typed + k.dataset.k).slice(0, 2);
        $("sumShow").textContent = typed;
        if (Number(typed) === a + b) { close(); onPass(); }
        else if (typed.length >= String(a + b).length) {
          $("sumShow").textContent = t("gate_wrong");
          typed = "";
        }
      };
    }
    box.querySelector("[data-k='1']").focus();
  }
}

// ---- the area -----------------------------------------------------------------------------
export async function openGrownups(ctx) {
  const { t, icon, api, applyText, app, onLeave } = ctx;
  const root = $("grown");
  root.hidden = false;
  const kids = await api("/app/api/grownup/profiles");
  root.innerHTML = `<header><h1 id="grownTitle">${esc(t("children"))}</h1>
      <button id="leaveGrown" class="big secondary">${icon("back")}<span>${esc(t("leave_grownups"))}</span></button></header>
    <div id="serverStatus" class="server-status" role="status"></div>
    <div id="kidList"></div>
    <button id="addKid" class="big primary">${icon("add")}<span>${esc(t("add_child"))}</span></button>
    <div id="kidForm"></div>`;
  const list = $("kidList");
  for (const k of kids) {
    const c = app.boot.colours[k.colour];
    const row = document.createElement("div");
    row.className = "kid";
    row.style.setProperty("--tint", c.tint);
    row.style.setProperty("--deep", c.deep);
    row.innerHTML = `<span class="face">${icon(k.animal)}</span>
      <span class="who"><span class="nick"></span><small>${esc(t(`lang_${k.language}`))} · ${esc(t(ageKey(k.age_band)))} · ${
        k.consent ? `${esc(t("consent"))} ${esc(k.consent.date)}` : esc(t("consent_none"))}</small></span>
      <button class="big secondary" data-edit="${k.id}">${icon("edit")}<span>${esc(t("edit"))}</span></button>`;
    row.querySelector(".nick").textContent = k.nickname;
    row.querySelector("[data-edit]").onclick = () => form(k);
    list.append(row);
  }
  $("addKid").onclick = () => form(null);
  $("leaveGrown").onclick = () => { root.hidden = true; root.innerHTML = ""; onLeave(); };
  $("leaveGrown").focus();
  applyText(root);
  showStatus();

  // Are Pip's servers answering (the playground starts them; see docs/voice-serving.md).
  async function showStatus() {
    let st;
    try { st = await api("/app/api/grownup/status"); } catch { return; }
    const box = $("serverStatus");
    if (!box) return;  // the grown-up left before the answer came
    box.innerHTML = ["voice", "listening"].map((k) => {
      const v = st[k];
      const state = v.up ? "up" : v.needed ? "down" : "idle";
      return `<p class="dot-line"><span class="dot ${state}" aria-hidden="true"></span>${esc(t(`status_${k}_${state}`))}</p>`;
    }).join("");
  }

  // Add or edit one child.
  async function form(k) {
    const box = $("kidForm");
    const v = k ? structuredClone(k) : {
      nickname: "", colour: Object.keys(app.boot.colours)[0], animal: app.boot.animals[0], language: app.lang,
      age_band: app.boot.age_bands[app.boot.age_bands.length - 1], consent: null,
      conditions: null,
    };
    box.innerHTML = `<h2 id="formTitle">${esc(k ? t("edit") : t("add_child"))}</h2>
      <div class="row"><label>${esc(t("nickname"))}<input type="text" id="fNick" maxlength="20" autocomplete="off"></label></div>
      <p class="note">${esc(t("nickname_note"))}</p>
      <h2 id="colourTitle">${esc(t("colour"))}</h2>
      <div class="swatches" role="group" aria-labelledby="colourTitle">${Object.entries(app.boot.colours).map(([id, c]) =>
        `<button data-colour="${id}" aria-label="${esc(t(`colour_${id}`))}" aria-pressed="${id === v.colour}" style="background:${c.deep}"></button>`).join("")}</div>
      <h2 id="animalTitle">${esc(t("animal"))}</h2>
      <div class="animals" role="group" aria-labelledby="animalTitle">${app.boot.animals.map((a) =>
        `<button data-animal="${a}" aria-label="${esc(t(`animal_${a}`))}" aria-pressed="${a === v.animal}">${icon(a)}</button>`).join("")}</div>
      <div class="row">
        <label>${esc(t("language"))}<select id="fLang">${app.boot.languages.map((l) => `<option value="${l}">${esc(t(`lang_${l}`))}</option>`).join("")}</select></label>
        <label>${esc(t("age"))}<select id="fAge">${app.boot.age_bands.map((b) => `<option value="${b}">${esc(t(ageKey(b)))}</option>`).join("")}</select></label>
      </div>
      ${k ? `<h2>${esc(t("consent"))}</h2>
      <div class="row"><label>${esc(t("consent_by"))}<input type="text" id="fBy" maxlength="80" autocomplete="off"></label>
        <label>${esc(t("consent_date"))}<input type="date" id="fDate"></label></div>
      <h2 id="condTitle">${esc(t("conditions"))}</h2>
      <div class="row" role="group" aria-labelledby="condTitle">
        <button class="toggle" id="fNotebook" aria-pressed="${v.conditions.notebook}">${esc(t("cond_notebook"))}</button>
        <button class="toggle" id="fReact" aria-pressed="${v.conditions.child_reactions}">${esc(t("cond_reactions"))}</button>
        <button class="toggle" id="fSounds" aria-pressed="${v.conditions.thinking_sounds}">${esc(t("cond_sounds"))}</button>
        <button class="toggle" id="fSpeech" aria-pressed="${v.conditions.speech_input}" aria-describedby="fSpeechNote">${esc(t("cond_speech"))}</button>
        <label>${esc(t("cond_voice"))}<select id="fVoice">${app.boot.voices.map((x) => `<option value="${x}">${esc(t(`voice_${x}`))}</option>`).join("")}</select></label>
      </div>
      <p class="note" id="fSpeechNote">${esc(t("cond_speech_note"))}</p>
      <h2>${esc(t("export"))}</h2><div class="row sessions" id="fSessions"></div>` : ""}
      <div class="row">
        <button class="big secondary" id="fCancel">${icon("back")}<span>${esc(t("cancel"))}</span></button>
        <button class="big primary" id="fSave">${icon("yes")}<span>${esc(t("save"))}</span></button>
        ${k ? `<button class="big danger" id="fDelete">${icon("trash")}<span>${esc(t("delete_child"))}</span></button>` : ""}
      </div>`;
    $("fNick").value = v.nickname;
    $("fLang").value = v.language;
    $("fAge").value = v.age_band;
    const pick = (attr) => (e) => {
      for (const b of box.querySelectorAll(`[data-${attr}]`)) b.setAttribute("aria-pressed", String(b === e.currentTarget));
      v[attr] = e.currentTarget.dataset[attr];
    };
    for (const b of box.querySelectorAll("[data-colour]")) b.onclick = pick("colour");
    for (const b of box.querySelectorAll("[data-animal]")) b.onclick = pick("animal");
    if (k) {
      $("fBy").value = v.consent?.by || "";
      $("fDate").value = v.consent?.date || new Date().toISOString().slice(0, 10);
      $("fVoice").value = v.conditions.voice;
      for (const id of ["fNotebook", "fReact", "fSpeech"]) {
        $(id).onclick = (e) => e.currentTarget.setAttribute("aria-pressed", String(e.currentTarget.getAttribute("aria-pressed") !== "true"));
      }
      const sessions = await api(`/app/api/grownup/profiles/${k.id}/sessions`);
      const links = [{ label: t("export"), href: `/app/api/grownup/profiles/${k.id}/export` }].concat(
        sessions.map((s) => ({ label: `${s.session_id} · ${s.started.slice(0, 10)}`, href: `/app/api/grownup/profiles/${k.id}/export?session=${encodeURIComponent(s.session_id)}` })));
      $("fSessions").innerHTML = links.map((l) => `<a class="big secondary" download href="${l.href}">${icon("export")}<span>${esc(l.label)}</span></a>`).join("");
      $("fDelete").onclick = () => confirmDelete(k);
    }
    $("fCancel").onclick = () => { box.innerHTML = ""; };
    $("fSave").onclick = async () => {
      const body = {
        nickname: $("fNick").value.trim(), colour: v.colour, animal: v.animal,
        language: $("fLang").value, age_band: $("fAge").value,
      };
      if (!body.nickname) { $("fNick").focus(); return; }
      if (k) {
        const by = $("fBy").value.trim();
        if (by) body.consent = { by, date: $("fDate").value };
        else body.clear_consent = true;
        body.conditions = {
          notebook: $("fNotebook").getAttribute("aria-pressed") === "true",
          child_reactions: $("fReact").getAttribute("aria-pressed") === "true",
          thinking_sounds: $("fSounds").getAttribute("aria-pressed") === "true",
          voice: $("fVoice").value,
          speech_input: $("fSpeech").getAttribute("aria-pressed") === "true",
        };
        // Talking to Pip needs a consent record: without one the switch stays off.
        if (body.conditions.speech_input && !by) { $("fSpeechNote").classList.add("warn"); $("fBy").focus(); return; }
        await api(`/app/api/grownup/profiles/${k.id}`, body, "PATCH");
      } else await api("/app/api/grownup/profiles", body);
      openGrownups(ctx);
    };
    $("fNick").focus();
  }

  function confirmDelete(k) {
    const d = $("gate");
    d.innerHTML = `<div class="card"><h2 id="gateTitle">${esc(t("delete_child"))}</h2><p></p>
      <div class="sheet-row"><button class="big secondary" id="dNo">${icon("back")}<span>${esc(t("cancel"))}</span></button>
      <button class="big danger" id="dYes">${icon("trash")}<span>${esc(t("delete_yes"))}</span></button></div></div>`;
    d.querySelector("p").textContent = t("delete_confirm", { nickname: k.nickname });
    d.setAttribute("role", "alertdialog");
    d.hidden = false;
    $("dNo").onclick = () => { d.hidden = true; d.innerHTML = ""; };
    $("dYes").onclick = async () => {
      await api(`/app/api/grownup/profiles/${k.id}`, undefined, "DELETE");
      d.hidden = true; d.innerHTML = "";
      openGrownups(ctx);
    };
    $("dNo").focus();
  }
}

function ageKey(band) { return `age_${band.replace("-", "_")}`; }

function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
