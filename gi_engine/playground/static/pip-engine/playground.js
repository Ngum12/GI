// The playground's Pip: the body engine in the Pip panel. The page's own code calls
// window.pipEngine.show() with the server's pose for each turn (gi_engine/playground/pip.py)
// and window.pipEngine.say() with each reply. If this fails to load, the page keeps its
// pose images. The character is Pip or a character pack (the same choice as /pip-lab).

import { createStage, actForTurn } from "./pip.js";
import { voicePicker } from "./voices.js";
import { PIP, chosenCharacter, rememberCharacter, listCharacters, loadCharacter } from "./character.js";

const box = document.getElementById("pipBox");
const holder = document.getElementById("pipBody");

try {
  const cid = chosenCharacter();
  const [ch, options, characters] = await Promise.all([loadCharacter(cid), fetch("/api/options").then((r) => r.json()), listCharacters()]);
  const greetings = options.pip?.cues?.greetings || {};
  // Pip's voice for replies: the chosen /tts setting per language (shared with /pip-lab).
  const pick = document.getElementById("voicePick");
  holder.hidden = false;
  box.classList.add("engine");
  const app = await createStage(holder, { transparent: true });
  const pip = ch.make(cid === PIP ? { seed: 7 } : {});
  app.stage.addChild(pip.root);
  const fit = () => pip.fit(app.screen.width, app.screen.height, 0.04);
  fit();
  app.renderer.on("resize", fit);
  app.ticker.add((tk) => pip.update(tk.deltaMS / 1000));
  pip.warmUp(app.renderer);
  if (pick && options.voices) {
    voicePicker(pick, options.voices, pip, () => {}, ch);
    pick.hidden = false;
  }
  const charPick = document.getElementById("charPick");
  if (charPick && characters.length > 1) {
    for (const c of characters) charPick.append(new Option(c.name, c.id));
    charPick.value = cid;
    charPick.hidden = false;
    charPick.onchange = (e) => { rememberCharacter(e.target.value); location.reload(); };
  }

  // A panel's centre in canvas pixels (it may lie outside the canvas: a direction is enough).
  const centreOf = (sel) => {
    const el = document.querySelector(sel);
    if (!el) return null;
    const a = el.getBoundingClientRect(), c = app.canvas.getBoundingClientRect();
    return { x: a.left + a.width / 2 - c.left, y: Math.min(a.top + 80, a.top + a.height / 2) - c.top };
  };
  const greeting = (text, lang) => {
    const t = (text || "").trim().toLowerCase();
    return (greetings[lang] || []).some((g) => t === g || t.startsWith(g + " ") || t.startsWith(g + ",") || t.startsWith(g + "!"));
  };

  // Awareness: Pip follows the pointer and the last tap anywhere on the page, and watches
  // the chat box while the child types (Pip ignores typing while it speaks).
  const toCanvas = (e) => {
    const c = app.canvas.getBoundingClientRect();
    return [e.clientX - c.left, e.clientY - c.top];
  };
  window.addEventListener("pointermove", (e) => pip.pointer(...toCanvas(e)), { passive: true });
  window.addEventListener("pointerdown", (e) => pip.tap(...toCanvas(e)), { passive: true });
  const sayBox = document.getElementById("say");
  if (sayBox) sayBox.addEventListener("input", (e) => pip.typing(centreOf("#say"), e.data || ""));
  const placeBoard = () => pip.setBoard(centreOf("#brain"));
  placeBoard();
  window.addEventListener("resize", placeBoard);

  window.pipEngine = {
    pip,
    show(pose, why, memoryIds, childText, lang = "en", count = null) {
      pip.lookAt(null);
      // Waiting or typing: the awareness layer reacts, no action.
      if (pose === "listening" && /typing|waiting/.test(why || "")) {
        pip.calm();
        return Promise.resolve();
      }
      return actForTurn(pip, { pose, why, count }, {
        greeting: greeting(childText, lang),
        memoryTarget: centreOf("#brain"),
        chatTarget: centreOf("#chat"),
      });
    },
    say(text, lang, silent) { return pip.say(text, lang, { silent }); },
    stop() { pip.stopSpeaking(); },
  };
} catch (e) {
  console.warn("Pip body engine not loaded; showing pose images.", e);
  holder.hidden = true;
  box.classList.remove("engine");
}
