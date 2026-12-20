/* Shared helpers + easter eggs. Loaded on every page. */
(() => {
  "use strict";
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const SPR = "https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/";
  const Lab = (window.Lab = {
    reduce,
    shiny: false,
    art: (id, shiny) => `${SPR}other/official-artwork/${shiny ? "shiny/" : ""}${id}.png`,
    pixel: (id, shiny) => `${SPR}${shiny ? "shiny/" : ""}${id}.png`,
    icon: (id) => `${SPR}versions/generation-viii/icons/${id}.png`,
    cry: (id) => `https://raw.githubusercontent.com/PokeAPI/cries/main/cries/pokemon/latest/${id}.ogg`,
    onWild: null,
  });

  let rosterPromise;
  Lab.getRoster = () => (rosterPromise ||= fetch(document.body.dataset.roster).then((r) => r.json()));

  Lab.toast = (text, opts = {}) => {
    const host = document.getElementById("toasts");
    if (!host) return;
    const el = document.createElement("div");
    el.className = "toast";
    if (opts.img) {
      const img = new Image();
      img.alt = "";
      img.src = opts.img;
      img.onerror = () => img.remove();
      el.append(img);
    }
    const span = document.createElement("span");
    span.textContent = text;
    el.append(span);
    host.append(el);
    while (host.children.length > 3) host.firstChild.remove();
    setTimeout(() => el.classList.add("out"), opts.ms || 4800);
    setTimeout(() => el.remove(), (opts.ms || 4800) + 400);
  };

  Lab.runner = (id = 25, text) => {
    if (text) Lab.toast(text, { img: Lab.pixel(id) });
    if (reduce) return;
    const img = new Image();
    img.className = "runner";
    img.alt = "";
    img.setAttribute("aria-hidden", "true");
    img.src = `${SPR}other/showdown/${id}.gif`;
    img.onerror = () => { img.onerror = null; img.src = Lab.pixel(id); };
    document.body.append(img);
    setTimeout(() => img.remove(), 5200);
  };

  Lab.shinyRoll = () => Math.random() < 1 / 50;

  /* ---- wild encounter (click the Pokédex lens 5 times) ---- */
  Lab.wild = async () => {
    if (document.querySelector(".encounter")) return;
    let roster;
    try { roster = await Lab.getRoster(); } catch { Lab.toast("The tall grass is empty today… (couldn’t load the Pokédex)"); return; }
    const pool = roster.filter((p) => !p.n.startsWith("Mega "));
    const mon = pool[Math.floor(Math.random() * pool.length)];
    const shiny = Lab.shinyRoll();
    const opener = document.activeElement;
    const wrap = document.createElement("div");
    wrap.className = "encounter";
    wrap.setAttribute("role", "dialog");
    wrap.setAttribute("aria-modal", "true");
    wrap.setAttribute("aria-label", `A wild ${mon.n} appeared`);
    const card = document.createElement("div");
    card.className = "encounter-card";
    const img = new Image();
    img.alt = mon.n;
    img.src = Lab.art(mon.id, shiny);
    img.onerror = () => { img.onerror = null; img.src = Lab.pixel(mon.id); };
    const msg = document.createElement("p");
    msg.className = "dialog";
    msg.textContent = `${shiny ? "✨ A shiny! ✨ " : ""}A wild ${mon.n} appeared!`;
    const row = document.createElement("div");
    row.className = "form-actions";
    row.style.justifyContent = "center";
    const catchBtn = document.createElement("button");
    catchBtn.className = "button";
    catchBtn.textContent = "Scan it!";
    const runBtn = document.createElement("button");
    runBtn.className = "quiet-button";
    runBtn.textContent = "Run away";
    row.append(catchBtn, runBtn);
    card.append(img, msg, row);
    wrap.append(card);
    document.body.append(wrap);
    catchBtn.focus();
    const close = () => { wrap.remove(); document.removeEventListener("keydown", esc, true); opener?.focus?.(); };
    const esc = (e) => { if (e.key === "Escape") close(); };
    document.addEventListener("keydown", esc, true);
    runBtn.onclick = () => { close(); Lab.toast("Got away safely!"); };
    catchBtn.onclick = () => {
      close();
      if (Lab.onWild) Lab.onWild(mon, shiny);
      else location.href = `${location.origin}/?p=${mon.id}${shiny ? "&s=1" : ""}`;
    };
  };

  /* ---- lens clicks ---- */
  const lens = document.getElementById("lens");
  let clicks = 0, clickTimer;
  lens?.addEventListener("click", () => {
    clicks++;
    lens.classList.remove("blink"); void lens.offsetWidth; lens.classList.add("blink");
    clearTimeout(clickTimer);
    clickTimer = setTimeout(() => (clicks = 0), 1200);
    if (clicks >= 5) { clicks = 0; Lab.wild(); }
  });

  /* ---- keyboard secrets (ignored while typing in fields) ---- */
  const KONAMI = ["ArrowUp", "ArrowUp", "ArrowDown", "ArrowDown", "ArrowLeft", "ArrowRight", "ArrowLeft", "ArrowRight", "b", "a"];
  let kpos = 0, typed = "";
  const eevee = ["Vaporeon", "Jolteon", "Flareon", "Espeon", "Umbreon", "Leafeon", "Glaceon", "Sylveon"];
  const words = {
    oak: () => Lab.toast("Professor Oak: “Hello there! Welcome to the world of Pokémon!”", { img: Lab.pixel(1) }),
    gary: () => Lab.toast("Gary: “Smell ya later!”"),
    gotcha: () => Lab.toast("Gotcha! The model was caught!"),
    rocket: () => { Lab.toast("Prepare for trouble… and make it double!", { img: Lab.pixel(52) }); },
    pikachu: () => Lab.runner(25, "Pika pika! ⚡"),
    snorlax: () => Lab.toast("A wild Snorlax is sleeping on your keyboard. Zzz…", { img: Lab.pixel(143) }),
    eevee: () => {
      Lab.toast("What? Eevee is evolving!", { img: Lab.pixel(133) });
      setTimeout(() => Lab.toast(`Congratulations! Your Eevee evolved into ${eevee[Math.floor(Math.random() * eevee.length)]}!`, { img: Lab.pixel(133) }), 1800);
    },
  };
  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const t = e.target;
    if (t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT" || t.isContentEditable)) return;
    const key = e.key.length === 1 ? e.key.toLowerCase() : e.key;
    kpos = key === KONAMI[kpos] ? kpos + 1 : key === KONAMI[0] ? 1 : 0;
    if (kpos === KONAMI.length) {
      kpos = 0;
      Lab.shiny = !Lab.shiny;
      document.body.classList.toggle("party", Lab.shiny);
      Lab.runner(25, Lab.shiny ? "Cheat code accepted! Shiny mode ON ✨" : "Shiny mode OFF. Back to normal colors.");
      window.dispatchEvent(new CustomEvent("lab:shiny", { detail: Lab.shiny }));
    }
    if (/^[a-z]$/.test(key)) {
      typed = (typed + key).slice(-12);
      for (const [w, fn] of Object.entries(words)) if (typed.endsWith(w)) { typed = ""; fn(); break; }
    }
  });

  /* ---- come-back-trainer tab title ---- */
  const title = document.title;
  document.addEventListener("visibilitychange", () => {
    document.title = document.hidden ? "Come back, Trainer! 🔴" : title;
  });

  /* ---- console greeting ---- */
  console.log("%c  ◓  Pokémon Stat Lab  ", "background:#a63a2c;color:#fff;font:bold 14px monospace;padding:6px;border-radius:4px");
  console.log("Gotta predict ’em all! Poke the API directly: POST /api/predict with the six base stats. Also: click the Pokédex lens five times quickly…");
})();
