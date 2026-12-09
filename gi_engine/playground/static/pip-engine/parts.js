// Pip's parts: which kit image each part uses, its parent, and how its pivot is guessed.
// Limbs and hands are drawn for Pip's right side (on the viewer's left); the left side is the
// same chain mirrored. Face parts come in _r and _l art; the left one sits mirrored.

export const KIT_URL = "/pip-kit";
export const RIGHT = -1;  // screen x direction of Pip's right side (the viewer's left)

// Families share one placement (pos, scale, rot); each variant has its own pivot.
export const HANDS = ["relaxed", "wave", "fist", "thumbs_up", "point", "point_up", "chin",
  "scratch", "pencil_hold", "pencil", "palm_up", "clap"];
export const MOUTHS = ["closed", "rest", "MBP", "FV", "TH", "L", "A", "E", "I", "O", "U",
  "smile_small", "smile_big", "laugh", "surprised", "worried"];
export const BROWS = ["neutral", "raised", "curious", "focused", "worried"];
export const LIDS_UPPER = ["open", "half", "closed"];
export const LIDS_LOWER = ["relaxed", "smile"];
export const EYES_CLOSED = ["happy", "sleepy"];

const HAND_FILES = {
  relaxed: "01_relaxed", wave: "02_wave", fist: "03_fist", thumbs_up: "04_thumbs_up",
  point: "05_point", point_up: "06_point_up", chin: "07_chin", scratch: "08_scratch",
  pencil_hold: "09_pencil_hold", pencil: "10_pencil", palm_up: "11_palm_up", clap: "12_clap",
};
const MOUTH_FILES = {
  closed: "01_closed", rest: "01_rest", MBP: "02_MBP", FV: "03_FV", TH: "04_TH", L: "05_L",
  A: "06_A", E: "07_E", I: "08_I", O: "09_O", U: "10_U", smile_small: "11_smile_small",
  smile_big: "12_smile_big", laugh: "13_laugh", surprised: "14_surprised", worried: "15_worried",
};

// Hands whose tip matters (pointing, writing): direction in the image to find the tip.
export const HAND_TIPS = { point: [1, -0.25], point_up: [0.1, -1], pencil_hold: [0.75, 0.7] };

// id -> { group, file, parent, family, guess }.
// guess: how the pivot is found from the shape: top / bottom (centre of the end band),
// centre, mouth (centre, upper third), or [dx, dy] (the extreme end in that direction).
export const PARTS = {
  shadow: { group: "body", file: "pip_body_13_shadow.png", parent: null, guess: "centre" },
  body: { group: "body", file: "pip_body_01_body.png", parent: null, guess: "bottom" },
  stem: { group: "body", file: "pip_body_02_stem.png", parent: "body", guess: "bottom" },
  leaf_left: { group: "body", file: "pip_body_03_leaf_left.png", parent: "stem", guess: [1, 0.55] },
  leaf_right: { group: "body", file: "pip_body_04_leaf_right.png", parent: "stem", guess: [-1, 0.6] },
  bud: { group: "body", file: "pip_body_05_leaf_bud.png", parent: "stem", guess: [-0.55, 1] },
  arm_upper: { group: "body", file: "pip_body_06_arm_upper.png", parent: "body", guess: "top" },
  arm_lower: { group: "body", file: "pip_body_07_arm_lower.png", parent: "arm_upper", guess: "top" },
  leg_upper: { group: "body", file: "pip_body_08_leg_upper.png", parent: "body", guess: "top" },
  leg_lower: { group: "body", file: "pip_body_09_leg_lower.png", parent: "leg_upper", guess: "top" },
  foot: { group: "body", file: "pip_body_10_foot.png", parent: "leg_lower", guess: "top" },
  heart: { group: "body", file: "pip_body_11_heart_dim.png", parent: "body", guess: "centre" },
  heart_glow: { group: "body", file: "pip_body_12_heart_glow.png", parent: "heart", guess: "centre", variantOf: "heart" },
  eye: { group: "face", file: "pip_face_eye_white_r.png", parent: "body", guess: "centre" },
  pupil: { group: "face", file: "pip_face_pupil_r.png", parent: "eye", guess: "centre" },
  blush: { group: "face", file: "pip_face_blush_r.png", parent: "body", guess: "centre" },
  cheek: { group: "face", file: "pip_face_cheek_lift_r.png", parent: "body", guess: "centre" },
  hand: { group: "hands", file: null, parent: "arm_lower", family: "hand" },
  mouth: { group: "mouth", file: null, parent: "body", family: "mouth" },
  brow: { group: "face", file: null, parent: "eye", family: "brow" },
  lid_upper: { group: "face", file: null, parent: "eye", family: "lid_upper" },
  lid_lower: { group: "face", file: null, parent: "eye", family: "lid_lower" },
  eye_closed: { group: "face", file: null, parent: "eye", family: "eye_closed" },
};

// Variant parts: "<family>_<variant>", own pivot, placed by the family part.
export const FAMILIES = {
  hand: HANDS.map((v) => [v, "hands", `pip_hand_${HAND_FILES[v]}.png`, "bottom"]),
  mouth: MOUTHS.map((v) => [v, "mouth", `pip_mouth_${MOUTH_FILES[v]}.png`, "mouth"]),
  brow: BROWS.map((v) => [v, "face", `pip_face_brow_${v}_r.png`, "centre"]),
  lid_upper: LIDS_UPPER.map((v) => [v, "face", `pip_face_lid_upper_${v}_r.png`, "centre"]),
  lid_lower: LIDS_LOWER.map((v) => [v, "face", `pip_face_lid_lower_${v}_r.png`, "centre"]),
  eye_closed: EYES_CLOSED.map((v) => [v, "face", `pip_face_eye_closed_${v}_r.png`, "centre"]),
};

// The left-hand twin of an _r face file.
export const leftFile = (file) => file.replace(/_r\.png$/, "_l.png");

// Every image file the engine needs: { key, url, group, file, left }.
export function imageList(available) {
  const have = (g, f) => !available || (available[g] || []).includes(f);
  const out = [];
  const add = (key, group, file) => {
    if (!have(group, file)) return;
    out.push({ key, url: `${KIT_URL}/${group}/${file}`, group, file });
    if (group === "face" && file.endsWith("_r.png") && have(group, leftFile(file))) {
      out.push({ key: key + "@l", url: `${KIT_URL}/${group}/${leftFile(file)}`, group, file: leftFile(file) });
    }
  };
  for (const [id, p] of Object.entries(PARTS)) if (p.file) add(id, p.group, p.file);
  for (const [fam, variants] of Object.entries(FAMILIES)) {
    for (const [v, group, file] of variants) add(`${fam}_${v}`, group, file);
  }
  return out;
}

// The order parts are drawn in (back to front).
export const DRAW_ORDER = ["shadow", "stem", "leaf_left", "leaf_right", "bud", "leg_L", "leg_R",
  "body", "heart", "face", "arm_L", "arm_R"];
