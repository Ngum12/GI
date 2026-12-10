// Characters for the body engine: Pip (its own kit and rig) or a human character pack
// (design/characters/packs/<id>). The pages pick one with ?character=<id> (or the last one
// chosen, kept in localStorage); every character has Pip's public API (pip.js).

import { loadKit, loadRig, Pip } from "./pip.js";
import { Human } from "./human.js";
import { loadHumanKit } from "./human-kit.js";
import { autoRigHuman, completeHumanRig } from "./human-autorig.js";

export const PIP = "pip";
const KEY = "pip-character";

// The character a page should show: ?character=, then the last choice, then Pip.
export function chosenCharacter() {
  const q = new URLSearchParams(location.search).get("character");
  return q || localStorage.getItem(KEY) || PIP;
}
export function rememberCharacter(id) { localStorage.setItem(KEY, id); }

export async function listCharacters() {
  const r = await fetch("/api/characters");
  return r.ok ? r.json() : [{ id: PIP, name: "Pip", kind: "pip" }];
}

// { kit, rig, auto, saved, rigFile, make(opts) -> character }
export async function loadCharacter(id = PIP) {
  if (id === PIP) {
    const kit = await loadKit();
    const { rig, auto, saved } = await loadRig(kit);
    return { id, kit, rig, auto, saved, rigFile: "design/characters/pip-rig.json", name: "Pip",
      make: (opts) => new Pip(kit, rig, opts), defaultVoices: {} };
  }
  const kit = await loadHumanKit(id);
  const auto = autoRigHuman(kit);
  const r = await fetch(`/api/character/${encodeURIComponent(id)}/rig`);
  let rig = auto, saved = false;
  if (r.ok) { rig = completeHumanRig(await r.json(), auto); saved = true; }
  else if (r.status !== 404) throw new Error(`rig file: ${(await r.json()).detail || r.status}`);
  return { id, kit, rig, auto, saved, rigFile: `design/characters/packs/${id}/rig.json`, name: kit.pack.name,
    make: (opts) => new Human(kit, rig, { seed: kit.pack.settings.seed, ...opts }), defaultVoices: kit.pack.settings.voice || {} };
}
