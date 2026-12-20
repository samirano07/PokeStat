(() => {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const form = $("#prediction-form");
  const inputs = [...form.querySelectorAll("input")];
  const rows = [...document.querySelectorAll(".stat-row")];
  const search = $("#pokemon-search"), list = $("#pokemon-list"), listStatus = $("#list-status");
  const stage = $("#stage"), sprite = $("#pokemon-sprite"), mystery = $("#mystery");
  const message = $("#result-message"), details = $("#prediction-details");
  const verdict = $("#verdict"), flavor = $("#verdict-flavor"), score = $("#score"), scoreFill = $("#score-fill");
  const marker = $("#threshold-marker"), note = $("#score-note"), actual = $("#actual-label"), quipEl = $("#quip");
  const shinyBtn = $("#btn-shiny");
  const Lab = window.Lab;

  const GEN_ROMAN = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX"];
  const REGION = ["", "Kanto", "Johto", "Hoenn", "Sinnoh", "Unova", "Kalos", "Alola", "Galar", "Paldea"];
  const TYPE_COLOR = {
    normal: "#a8a77a", fire: "#ee8130", water: "#6390f0", electric: "#f7d02c", grass: "#7ac74c", ice: "#96d9d6",
    fighting: "#c22e28", poison: "#a33ea1", ground: "#e2bf65", flying: "#a98ff3", psychic: "#f95587", bug: "#a6b91a",
    rock: "#b6a136", ghost: "#735797", dragon: "#6f35fc", dark: "#705746", steel: "#b7b7ce", fairy: "#d685ad",
    stellar: "#44a8a0", unknown: "#68a090", "???": "#68a090",
  };
  const MISSINGNO = { id: 0, dex: 0, n: "MissingNo.", s: [33, 136, 1, 6, 6, 29], t: ["???"], g: 1, o: 0, ds: false, a: null, glitch: true };
  const QUIPS = {
    129: "Magikarp used Splash! But nothing happened… (Trust the process: it becomes Gyarados.)",
    143: "Snorlax is blocking the route and will not move until someone plays the Poké Flute.",
    25: "Pika pika! ⚡ The most famous face in the whole franchise.",
    151: "Rumor has it Mew is hiding under the truck next to the S.S. Anne.",
    150: "Mewtwo was created in a lab, and it has strong feelings about that. Handle with care.",
    133: "Eevee can evolve into eight different Pokémon. Choose wisely, Trainer!",
    132: "Ditto is just transforming into whatever the model expects. Suspicious.",
    54: "Psyduck is holding its head. Please keep the volume down.",
    79: "Slowpoke’s reaction to this scan will arrive in about five business days.",
    39: "Jigglypuff is singing. Everyone, including the model, is asleep.",
    52: "That’s right! Meowth’s name is Meowth. Team Rocket is probably nearby.",
    493: "Arceus is said to have created the universe. The scanner is… mildly impressed.",
    6: "Charizard is not a Dragon type. (Unless it’s Mega Charizard X. Then it is.)",
    384: "According to the Pokédex, Rayquaza has lived in the ozone layer for hundreds of millions of years.",
    94: "Gengar loves hiding in shadows. If yours ever runs past you, now you know why.",
    448: "Lucario can sense Aura. The scanner can only sense base stats.",
    201: "Unown has 28 shapes. The model can read exactly zero of them.",
    235: "Smeargle can copy any move. The scanner can only copy your stats.",
    383: "Groudon and Kyogre are still arguing about who gets the weather.",
    382: "Groudon and Kyogre are still arguing about who gets the weather.",
  };
  const FLAVOR_LEG = [
    "The scanner is going wild! This one has serious Legendary energy.",
    "Even the Pokédex is standing up straight for this one.",
    "A mighty presence! Time to call the Elite Four.",
    "Hold on to your hat, Trainer: Legendary vibes detected!",
  ];
  const FLAVOR_REG = [
    "A fine, hard-working Pokémon. Every Pokémon is somebody’s champion!",
    "Not Legendary, but plenty of Trainers would trade a gym badge for this one.",
    "Looks like a regular Pokémon to the scanner. Still awesome.",
    "No Legendary aura here, just a great teammate.",
  ];
  const pick = (a) => a[Math.floor(Math.random() * a.length)];
  const norm = (s) => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9#]/g, "");
  const dexLabel = (n) => `No. ${String(n).padStart(3, "0")}`;
  const textOn = (hex) => {
    const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
    return 0.299 * r + 0.587 * g + 0.114 * b > 150 ? "#1b1f2a" : "#fff";
  };

  const state = { roster: [], current: null, shiny: false, gen: 0, matches: [], active: -1, ticket: 0, spriteTicket: 0, timer: null, seen: new Set() };

  /* ---------- Pokédex progress (kept in localStorage when allowed) ---------- */
  const KEY = "psl-seen";
  try { state.seen = new Set(JSON.parse(localStorage.getItem(KEY) || "[]")); } catch { /* storage unavailable */ }
  const MILESTONES = { 10: "10 Pokémon scanned: Rookie Trainer! 🎒", 50: "50 scanned: you’re a Gym Leader now! 🏅", 151: "151 scanned: Professor Oak would be so proud! 🎉", 500: "500 scanned: Champion material! 🏆" };
  function renderSeen() {
    const total = state.roster.length || Number($("#seen-total").textContent) || 1;
    $("#seen-count").textContent = state.seen.size;
    $("#seen-total").textContent = total;
    $("#seen-fill").style.width = `${Math.min(100, (100 * state.seen.size) / total)}%`;
    $("#seen-reset").hidden = state.seen.size === 0;
  }
  function markSeen(mon) {
    if (!mon || mon.glitch || state.seen.has(mon.id)) return;
    state.seen.add(mon.id);
    try { localStorage.setItem(KEY, JSON.stringify([...state.seen])); } catch { /* ignore */ }
    renderSeen();
    const n = state.seen.size;
    if (MILESTONES[n]) Lab.toast(MILESTONES[n]);
    else if (state.roster.length && n === state.roster.length) Lab.toast("You scanned them ALL. Gotta predict ’em all: complete!! 👑");
  }
  $("#seen-reset").addEventListener("click", () => {
    state.seen = new Set();
    try { localStorage.removeItem(KEY); } catch { /* ignore */ }
    renderSeen();
    Lab.toast("Pokédex progress reset. A new adventure begins!");
  });

  /* ---------- stats + bars ---------- */
  function updateBars() {
    inputs.forEach((input, i) => {
      const ok = input.value !== "" && Number(input.value) >= 1 && Number(input.value) <= 255;
      rows[i].querySelector("i").style.width = ok ? `${(100 * input.value) / 255}%` : "0";
    });
  }
  function setStats(values) {
    inputs.forEach((input, i) => (input.value = values ? values[i] : ""));
    updateBars();
  }
  const readStats = () => Object.fromEntries(inputs.map((i) => [i.name, Number(i.value)]));
  const statsValid = () => inputs.every((i) => i.value !== "" && Number.isInteger(Number(i.value)) && Number(i.value) >= 1 && Number(i.value) <= 255);

  /* ---------- stage ---------- */
  function setSprite() {
    const mon = state.current;
    const myTicket = ++state.spriteTicket;
    const useImg = mon && !mon.glitch;
    sprite.hidden = !useImg;
    mystery.hidden = !!useImg;
    mystery.classList.toggle("glitch", !!(mon && mon.glitch));
    $("#sprite-btn").setAttribute("aria-label", mon ? `Hear ${mon.n}’s cry` : "Mystery Pokémon");
    if (!useImg) { sprite.onload = null; sprite.onerror = null; sprite.removeAttribute("src"); return; }
    stage.dataset.loading = "true";
    sprite.alt = mon.n + (state.shiny ? " (shiny)" : "");
    let step = 0;
    const chain = state.shiny ? [Lab.pixel(mon.id, true), Lab.pixel(mon.id, false)] : [Lab.pixel(mon.id, false)];
    sprite.onload = () => {
      if (myTicket !== state.spriteTicket) return;
      stage.dataset.loading = "false";
    };
    sprite.onerror = () => {
      if (myTicket !== state.spriteTicket) return;
      step++;
      if (step < chain.length) sprite.src = chain[step];
      else { sprite.hidden = true; mystery.hidden = false; stage.dataset.loading = "false"; }
    };
    sprite.src = chain[0];
  }

  function renderStage() {
    const mon = state.current;
    const types = mon ? mon.t : [];
    const a = TYPE_COLOR[types[0]] || "#5b6b8c";
    const b = TYPE_COLOR[types[1]] || a;
    stage.style.setProperty("--ta", a);
    stage.style.setProperty("--tb", b);
    stage.dataset.state = mon ? "mon" : "custom";
    $("#stage-name").textContent = mon ? mon.n : "Mystery Pokémon";
    $("#stage-dex").textContent = mon ? (mon.glitch ? "No. ???" : dexLabel(mon.dex)) : "No. ???";
    $("#stage-gen").textContent = mon && !mon.glitch ? `Gen ${GEN_ROMAN[mon.g]} · ${REGION[mon.g]}` : mon ? "Gen ?" : "Custom stats";
    const sum = inputs.reduce((t, i) => t + (Number(i.value) || 0), 0);
    $("#stage-bst").textContent = sum ? `Total ${sum}` : "Total —";
    const typesEl = $("#stage-types");
    typesEl.replaceChildren(...types.map((t) => {
      const s = document.createElement("span");
      s.className = "type";
      s.textContent = t;
      s.style.background = TYPE_COLOR[t] || "#68a090";
      s.style.color = textOn(TYPE_COLOR[t] || "#68a090");
      return s;
    }));
    const badge = $("#stage-badge");
    badge.hidden = !mon || !!mon.glitch;
    if (mon && !mon.glitch) {
      badge.textContent = mon.ds ? "In training data" : "New to the model";
      badge.dataset.kind = mon.ds ? "ds" : "new";
    }
    shinyBtn.setAttribute("aria-pressed", String(state.shiny));
    shinyBtn.classList.toggle("on", state.shiny);
    stage.classList.toggle("is-shiny", state.shiny);
    setSprite();
  }

  /* ---------- result box ---------- */
  function showMessage(text, cls = "") {
    message.textContent = text;
    message.className = "dialog " + cls;
    message.hidden = false;
    details.hidden = true;
  }
  const label = (v) => (v ? "Legendary" : "Non-Legendary");

  async function scan() {
    clearTimeout(state.timer);
    if (!statsValid()) { showMessage("Fill in all six stats (whole numbers from 1 to 255) to scan."); return; }
    const ticket = ++state.ticket;
    const mon = state.current;
    showMessage("📡 Scanning for Legendary energy…", "scanning");
    try {
      const response = await fetch(form.dataset.endpoint, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(readStats()) });
      if (!response.headers.get("content-type")?.includes("application/json")) throw new Error();
      const result = await response.json();
      if (ticket !== state.ticket) return;
      if (!response.ok) throw new Error(result.error);
      renderResult(result, mon);
    } catch (error) {
      if (ticket !== state.ticket) return;
      showMessage(error.message || "Team Rocket blasted the server off again! Please try once more.");
    }
  }

  function renderResult(result, mon) {
    const leg = result.legendary;
    verdict.textContent = leg ? "✨ Legendary! ✨" : "Non-Legendary";
    verdict.dataset.legendary = leg;
    flavor.textContent = pick(leg ? FLAVOR_LEG : FLAVOR_REG);
    score.textContent = `${(result.legendary_score * 100).toFixed(1)}%`;
    scoreFill.style.width = `${result.legendary_score * 100}%`;
    marker.style.left = `${result.threshold * 100}%`;
    note.textContent = `Decision threshold ${(result.threshold * 100).toFixed(0)}%. The score is uncalibrated.`;
    stage.classList.toggle("legendary", leg);

    actual.hidden = true; actual.className = "compare";
    if (mon && mon.ds && mon.a !== null) {
      const right = Boolean(mon.a) === leg;
      actual.textContent = right
        ? `✔ Dataset label: ${label(mon.a)}. The model got ${mon.n} right!`
        : `✘ Dataset label: ${label(mon.a)}. The model missed this one. Even Professor Oak has off days.`;
      actual.classList.add(right ? "hit" : "miss");
      actual.hidden = false;
    } else if (mon && !mon.glitch) {
      actual.textContent = `🆕 ${mon.n} isn’t in the training data, so this is a fresh challenger. Officially, it ${mon.o ? "is a Legendary or Mythical Pokémon" : "is not a Legendary or Mythical Pokémon"} (the dataset’s own labels may differ).`;
      actual.classList.add("fresh");
      actual.hidden = false;
    }

    let quip = "";
    const vals = inputs.map((i) => Number(i.value));
    if (mon && mon.glitch) quip = "MissingNo.’s real Defense is 0, but the model insists on at least 1. Don’t tell the Elite Four about this.";
    else if (mon && QUIPS[mon.dex]) quip = QUIPS[mon.dex];
    else if (!mon && vals.every((v) => v === 255)) quip = "That’s not a Pokémon, that’s an Action Replay code. 🎮";
    else if (!mon && vals.every((v) => v === 1)) quip = "Even Magikarp is rolling its eyes at this one.";
    else if (!mon && vals.every((v) => v === vals[0])) quip = "Perfectly balanced stats. As all things should be.";
    quipEl.textContent = quip ? `💬 ${quip}` : "";
    quipEl.hidden = !quip;

    message.hidden = true;
    details.hidden = false;
    if (mon) markSeen(mon);
  }

  /* ---------- selecting ---------- */
  function select(mon, opts = {}) {
    state.current = mon;
    state.shiny = opts.shiny ?? (Lab.shiny || false);
    setStats(mon.s);
    search.value = mon.n;
    closeList();
    renderStage();
    stage.classList.remove("legendary");
    if (opts.shiny) Lab.toast(`✨ A shiny ${mon.n}! (1 in 50 odds in this lab.)`, { img: Lab.pixel(mon.id) });
    try { history.replaceState(null, "", mon.glitch ? location.pathname : `?p=${mon.id}`); } catch { /* ignore */ }
    stage.classList.remove("pop"); void stage.offsetWidth; stage.classList.add("pop");
    scan();
  }
  function setCustom() {
    if (state.current) {
      state.current = null;
      search.value = "";
      stage.classList.remove("legendary");
      try { history.replaceState(null, "", location.pathname); } catch { /* ignore */ }
    }
    renderStage();
  }
  const step = (delta) => {
    const r = state.roster; if (!r.length) return;
    const i = state.current ? r.indexOf(state.current) : -1;
    const next = r[(i + delta + r.length) % r.length];
    select(next);
  };
  function randomPick(filter) {
    const pool = state.roster.filter(filter);
    const mon = pool[Math.floor(Math.random() * pool.length)];
    select(mon, { shiny: Lab.shiny || Lab.shinyRoll() });
  }

  /* ---------- combobox ---------- */
  function openList() { list.hidden = false; search.setAttribute("aria-expanded", "true"); }
  function closeList() { list.hidden = true; search.setAttribute("aria-expanded", "false"); search.removeAttribute("aria-activedescendant"); state.active = -1; }
  const PICKS = ["Pikachu", "Charizard", "Eevee", "Mewtwo", "Gengar", "Lucario", "Garchomp", "Rayquaza", "Mew", "Snorlax", "Greninja", "Arceus"];

  function findMatches(raw) {
    const q = norm(raw.trim());
    const gen = state.gen;
    let out;
    if (q === "missingno" || q === "missingno.") return [MISSINGNO];
    if (!q) {
      out = gen ? state.roster.filter((p) => p.g === gen && p.n && (!p.n.includes("(") && !/^(Mega|Primal|Alolan|Galarian|Hisuian|Paldean) /.test(p.n))) : PICKS.map((n) => state.roster.find((p) => p.n === n)).filter(Boolean);
      return out.slice(0, 80);
    }
    const num = q.startsWith("#") ? q.slice(1) : /^\d+$/.test(q) ? q : null;
    const scored = [];
    for (const p of state.roster) {
      if (gen && p.g !== gen) continue;
      const name = norm(p.n);
      let s = -1;
      if (name === q) s = 0;
      else if (name.startsWith(q)) s = 1;
      else if (name.includes(q)) s = 2;
      else if (num !== null && String(p.dex) === String(Number(num))) s = 1.5;
      else if (p.t.includes(q)) s = 3;
      if (s >= 0) scored.push([s, p]);
    }
    scored.sort((a, b) => a[0] - b[0] || a[1].dex - b[1].dex || a[1].id - b[1].id);
    return scored.slice(0, 80).map((x) => x[1]);
  }

  function renderList() {
    state.matches = findMatches(search.value);
    list.replaceChildren();
    state.matches.forEach((p, i) => {
      const li = document.createElement("li");
      li.id = `opt-${i}`;
      li.setAttribute("role", "option");
      li.setAttribute("aria-selected", "false");
      const icon = new Image();
      icon.alt = ""; icon.width = 40; icon.height = 30; icon.loading = "lazy";
      icon.src = p.glitch ? "" : Lab.icon(p.id);
      icon.onerror = () => { icon.onerror = () => icon.remove(); icon.src = Lab.pixel(p.id); };
      if (p.glitch) icon.hidden = true;
      const name = document.createElement("span");
      name.className = "opt-name";
      name.textContent = p.n;
      const dex = document.createElement("span");
      dex.className = "opt-dex";
      dex.textContent = p.glitch ? "???" : dexLabel(p.dex);
      const dots = document.createElement("span");
      dots.className = "opt-types";
      p.t.forEach((t) => { const d = document.createElement("i"); d.style.background = TYPE_COLOR[t] || "#68a090"; d.title = t; dots.append(d); });
      li.append(icon, name, dex, dots);
      li.addEventListener("mousedown", (e) => { e.preventDefault(); select(p); });
      list.append(li);
    });
    const n = state.matches.length;
    listStatus.textContent = n
      ? `${n === 80 ? "80+" : n} match${n === 1 ? "" : "es"}${state.gen ? ` in Generation ${GEN_ROMAN[state.gen]}` : ""}. Use ↑ ↓ and Enter to choose.`
      : "No Pokémon found. Try a different name, number or type!";
    if (!n) { const li = document.createElement("li"); li.className = "none"; li.textContent = "No Pokémon found. Is it hiding in the tall grass?"; list.append(li); }
    state.active = -1;
    search.removeAttribute("aria-activedescendant");
    openList();
  }
  function setActive(i) {
    const items = [...list.querySelectorAll("[role=option]")];
    if (!items.length) return;
    state.active = (i + items.length) % items.length;
    items.forEach((el, k) => el.setAttribute("aria-selected", String(k === state.active)));
    search.setAttribute("aria-activedescendant", items[state.active].id);
    items[state.active].scrollIntoView({ block: "nearest" });
  }
  search.addEventListener("input", renderList);
  search.addEventListener("focus", () => { search.select(); renderList(); });
  search.addEventListener("blur", () => setTimeout(closeList, 120));
  search.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); if (list.hidden) renderList(); setActive(state.active + 1); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive(state.active - 1); }
    else if (e.key === "Enter") { e.preventDefault(); const m = state.matches[state.active >= 0 ? state.active : 0]; if (m) select(m); }
    else if (e.key === "Escape") { closeList(); }
  });
  document.querySelectorAll(".gen-chip").forEach((chip) => chip.addEventListener("click", () => {
    state.gen = Number(chip.dataset.gen);
    document.querySelectorAll(".gen-chip").forEach((c) => c.setAttribute("aria-pressed", String(c === chip)));
    if (!search.disabled) { search.focus(); renderList(); }
  }));

  /* ---------- controls ---------- */
  $("#btn-random").addEventListener("click", () => randomPick(() => true));
  $("#btn-legend").addEventListener("click", () => { randomPick((p) => p.o === 1); Lab.toast("Legendary hunt! Let’s see if the scanner agrees…"); });
  $("#btn-prev").addEventListener("click", () => step(-1));
  $("#btn-next").addEventListener("click", () => step(1));
  shinyBtn.addEventListener("click", () => {
    if (!state.current) return;
    state.shiny = !state.shiny;
    renderStage();
  });
  let audio;
  function cry() {
    const mon = state.current;
    if (!mon || mon.glitch) { Lab.toast(mon ? "MissingNo. only makes a horrible screech. We’ve spared you." : "Pick a Pokémon first, Trainer!"); return; }
    try { audio?.pause(); } catch { /* ignore */ }
    audio = new Audio(Lab.cry(mon.id));
    audio.volume = 0.4;
    audio.play().catch(() => Lab.toast(`${mon.n} is feeling shy and won’t cry right now.`));
    const btn = $("#sprite-btn");
    btn.classList.remove("bounce"); void btn.offsetWidth; btn.classList.add("bounce");
  }
  $("#btn-cry").addEventListener("click", cry);
  $("#sprite-btn").addEventListener("click", cry);
  $("#sprite-btn").addEventListener("dblclick", () => shinyBtn.click());

  form.addEventListener("input", (e) => {
    if (!inputs.includes(e.target)) return;
    updateBars();
    if (state.current) setCustom(); else renderStage();
    showMessage("Stats changed. Scanning in a moment…");
    clearTimeout(state.timer);
    state.timer = setTimeout(scan, 550);
  });
  form.addEventListener("reset", (e) => {
    e.preventDefault();
    clearTimeout(state.timer);
    state.ticket++;
    setStats(null);
    search.value = "";
    state.current = null;
    stage.classList.remove("legendary");
    renderStage();
    showMessage("Choose a Pokémon or type some stats to begin.");
  });
  form.addEventListener("submit", (e) => { e.preventDefault(); scan(); });

  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const t = e.target;
    if (t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT" || t.isContentEditable)) return;
    if (e.key === "/") { e.preventDefault(); search.focus(); }
    else if (e.key === "[") step(-1);
    else if (e.key === "]") step(1);
  });
  window.addEventListener("lab:shiny", (e) => { if (state.current) { state.shiny = e.detail; renderStage(); } });
  Lab.onWild = (mon, shiny) => { select(mon, { shiny }); document.getElementById("workspace").scrollIntoView({ behavior: Lab.reduce ? "auto" : "smooth", block: "start" }); };

  /* ---------- boot ---------- */
  renderStage();
  updateBars();
  renderSeen();
  Lab.getRoster().then((roster) => {
    state.roster = roster;
    search.disabled = false;
    search.placeholder = "Type a name, #number or type…";
    renderSeen();
    const params = new URLSearchParams(location.search);
    const id = Number(params.get("p"));
    const start = roster.find((p) => p.id === id) || roster.find((p) => p.n === "Pikachu") || roster[0];
    select(start, { shiny: params.get("s") === "1" });
  }).catch(() => {
    search.placeholder = "Pokédex failed to load. You can still type stats below.";
    listStatus.textContent = "Couldn’t load the Pokédex list. Refresh to try again, or enter stats by hand.";
  });
})();
