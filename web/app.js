/* SPDX-License-Identifier: GPL-3.0-or-later */
/*
 * FART Racer in the browser. The game is racer.c of linht-menu as WebAssembly
 * (racer.js, racer.wasm). This file is the radio around it: a 3D model of the
 * LinHT (assets/linht.glb, made by scripts/linht_model.py in Blender) with the
 * game on its display, its keys and those of the keyboard, and the sound.
 *
 * Two views: the whole radio, which can be turned, and after Play the display
 * from the front, large.
 */
import * as THREE from "./vendor/three.module.min.js";
import { GLTFLoader } from "./vendor/GLTFLoader.js";
import { RoomEnvironment } from "./vendor/RoomEnvironment.js";

/* ---- the game ---------------------------------------------------------------- */

const GW = 160, GH = 128;
const RP = { ent: 0, esc: 1, left: 2, right: 3, music: 4, shell: 5, light: 6, oil: 7, down: 8 };
/* a key of the radio is one press for the game, as in extra.c of linht-menu */
const PRESS = {
  ent: RP.ent, esc: RP.esc, hash: RP.music, up: RP.shell, 2: RP.shell, 5: RP.light, 0: RP.oil,
  down: RP.down, 8: RP.down, left: RP.left, 4: RP.left, right: RP.right, 6: RP.right,
};
const ARROWS = ["up", "down", "left", "right"]; /* these repeat while held, as on the radio */
const HOLD_DELAY = 400, HOLD_PERIOD = 100;
/* the keyboard, by where a key is (code) or by what it types (key) */
const BY_CODE = {
  ArrowLeft: "left", ArrowRight: "right", ArrowUp: "up", ArrowDown: "down",
  Enter: "ent", NumpadEnter: "ent", Escape: "esc", Backspace: "esc", Space: "ptt",
  KeyW: "2", KeyA: "4", KeyS: "8", KeyD: "6", KeyF: "5", KeyX: "0", KeyO: "0", KeyM: "hash",
  NumpadMultiply: "star",
};
const BY_KEY = { "#": "hash", "*": "star" };
const TIPS = {
  ent: "Green key: start, select", esc: "Red key: pause, back", left: "P1: left", right: "P2: right",
  up: "Up: QRM shell", down: "Down: brake", 2: "2: QRM shell, 2 coins", 4: "4: steer left",
  5: "5: Baofeng flashlight, 1 coin", 6: "6: steer right", 8: "8: brake", 0: "0: drop oil, 2 coins",
  hash: "#: title music on or off", ptt: "PTT: turbo, 4 coins",
};
const STORE_BEST = "fart-racer.best", STORE_OPEN = "fart-racer.open";
/* up up down down left right left right, then B A, or 2 2 on the keypad */
const CODE = /UUDDLRLR(BA|22)$/;

const $ = (id) => document.getElementById(id);
const canvas = $("scene"), hint = $("hint"), tip = $("tip"), pad = $("pad"), info = $("info");
const narrow = matchMedia("(max-width: 820px)"), coarse = matchMedia("(pointer: coarse)");
const store = {
  get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* private mode */ } },
};

let game = null; /* the module, when it runs */
let typed = "";

function fatal(text) {
  const p = document.createElement("p");
  p.className = "fatal";
  p.textContent = text;
  document.body.appendChild(p);
  $("btn-play").textContent = "No luck";
}

/* ---- the scene ------------------------------------------------------------------ */

let renderer;
try {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: "high-performance" });
} catch (e) {
  fatal("This demo needs WebGL 2, and this browser does not have it.");
  throw e;
}
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.0;

const scene = new THREE.Scene();
const FOV = 26;
const camera = new THREE.PerspectiveCamera(FOV, 1, 20, 4000);
{
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.03).texture;
  scene.environmentIntensity = 0.32;
  pmrem.dispose();
  /* the radio is black on a dark page: light from the front, and an edge of light from behind on each side */
  const light = (color, power, x, y, z) => {
    const l = new THREE.DirectionalLight(color, power);
    l.position.set(x, y, z);
    scene.add(l);
  };
  light(0xfff1dc, 1.5, -180, 260, 320);
  light(0x5bd9ff, 4.0, 260, 60, -220);
  light(0xffd08a, 2.0, -280, 120, -200);
}

/* the display: the picture of the game, sharp pixels with soft edges when it
 * is large, their mean when it is small, and the grid of the panel */
const lcdData = new Uint8Array(GW * GH * 4);
const lcdTex = new THREE.DataTexture(lcdData, GW, GH, THREE.RGBAFormat);
lcdTex.minFilter = THREE.LinearMipmapLinearFilter;
lcdTex.magFilter = THREE.LinearFilter;
lcdTex.generateMipmaps = true;
lcdTex.needsUpdate = true;

const VERT = `varying vec2 vUv;
void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;
const lcdMat = new THREE.ShaderMaterial({
  uniforms: { uGame: { value: lcdTex } },
  vertexShader: VERT,
  fragmentShader: `uniform sampler2D uGame;
varying vec2 vUv;
void main() {
  vec2 size = vec2(${GW}.0, ${GH}.0);
  vec2 tx = vUv * size, w = max(fwidth(tx), vec2(1e-4));
  vec2 seam = floor(tx + 0.5);
  vec2 at = seam + clamp((tx - seam) / w, -0.5, 0.5);
  vec3 g = textureLod(uGame, at / size, max(0.0, log2(max(w.x, w.y)))).rgb;
  vec2 f = abs(fract(tx) - 0.5) * 2.0;
  float line = max(smoothstep(1.0 - 1.6 * w.x, 1.0, f.x), smoothstep(1.0 - 1.6 * w.y, 1.0, f.y));
  g *= 1.0 - 0.18 * line * clamp((1.0 / max(w.x, w.y) - 3.0) / 3.0, 0.0, 1.0);
  gl_FragColor = vec4(g * (1.0 - 0.06 * vUv.y) + vec3(0.010, 0.014, 0.026), 1.0);
}`,
});
/* and its light on the glass around it */
const HALO = 1.8;
const haloMat = new THREE.ShaderMaterial({
  uniforms: { uGame: { value: lcdTex } },
  vertexShader: VERT,
  fragmentShader: `uniform sampler2D uGame;
varying vec2 vUv;
void main() {
  vec2 uv = (vUv - 0.5) * ${HALO.toFixed(1)} + 0.5;
  uv.y = 1.0 - uv.y;
  vec2 o = max(max(-uv, uv - 1.0), 0.0) * vec2(1.25, 1.0);
  float d = length(o);
  vec3 c = textureLod(uGame, clamp(uv, 0.04, 0.96), 5.0).rgb;
  gl_FragColor = vec4(c * 0.30 * exp(-d * 10.0) * step(1e-4, d), 1.0);
}`,
  blending: THREE.AdditiveBlending, depthWrite: false, transparent: true,
});

const radio = new THREE.Group(); /* it floats a little */
scene.add(radio);
const keys = new Map(); /* its name: the object, where it rests, how far it is pressed */
const lcdAt = new THREE.Vector3(0, 31.6, 18.8), lcdSize = new THREE.Vector2(36, 28.8);
let lcdMesh = null, loaded = false;

new GLTFLoader().load("assets/linht.glb", (gltf) => {
  gltf.scene.traverse((o) => {
    if (o.isMesh && o.name === "LCD") {
      lcdMesh = o;
      o.material = lcdMat;
      o.geometry.computeBoundingBox();
      o.geometry.boundingBox.getCenter(lcdAt);
      const s = o.geometry.boundingBox.getSize(new THREE.Vector3());
      lcdSize.set(s.x, s.y);
    }
    if (o.name.startsWith("key_") && !(o.parent && o.parent.name.startsWith("key_")))
      keys.set(o.name.slice(4), { o, rest: o.position.clone(), at: 0 });
  });
  const halo = new THREE.Mesh(new THREE.PlaneGeometry(lcdSize.x * HALO, lcdSize.y * HALO), haloMat);
  halo.position.copy(lcdAt).z += 0.02;
  halo.renderOrder = 2;
  radio.add(gltf.scene, halo);
  loaded = true;
  ready();
}, undefined, (e) => {
  console.error(e);
  fatal("The model of the radio did not load.");
});

/* while the game loads: its title picture, 160 x 120, in the middle */
const title = new Image();
title.onload = () => {
  if (game)
    return;
  const c = document.createElement("canvas");
  c.width = GW;
  c.height = GH;
  const x = c.getContext("2d", { willReadFrequently: true });
  x.fillRect(0, 0, GW, GH);
  x.drawImage(title, 0, (GH - title.height) >> 1);
  lcdData.set(x.getImageData(0, 0, GW, GH).data);
  lcdTex.needsUpdate = true;
};
title.src = "assets/racer-title.png";

/* ---- the two views ------------------------------------------------------------------ */

let mode = "hero", playAt = 0; /* 0 the radio, 1 the display */
let yaw = -0.55, pitch = 0.10, idle = 9, swayFrom = 0; /* how the user has turned it, seconds since */
let vw = 1, vh = 1;

function padShown() {
  return mode === "play" && coarse.matches;
}

/* what has to fit where, in pixels of the page: its middle, its size in mm */
function shot(play) {
  if (!play) {
    const t = $("hero-text").getBoundingClientRect(), c = $("hero-cta").getBoundingClientRect();
    const r = narrow.matches ? { x: 0, y: t.bottom + 4, w: vw, h: c.top - t.bottom - 10 }
                             : { x: t.right + 10, y: 16, w: vw - t.right - 26, h: vh - 32 };
    /* Keep the whip clear of the mobile heading. On wide screens frame the case. */
    return { r, w: 92, h: narrow.matches ? 310 : 178, at: new THREE.Vector3(0, narrow.matches ? 87 : 18, 0) };
  }
  let r = { x: 0, y: 58, w: vw, h: vh - 58 - 58 };
  if (coarse.matches) {
    const p = pad.hidden ? 170 : pad.offsetHeight;
    r = vw > vh * 1.2 ? { x: 190, y: 52, w: vw - 190 - 270, h: vh - 60 } /* the buttons are beside it */
                      : { x: 0, y: 56, w: vw, h: vh - 56 - p - 12 };
  }
  return { r, w: lcdSize.x + 4.5, h: lcdSize.y + 4.5, at: lcdAt.clone() };
}

function aim(now) {
  const a = shot(false), b = shot(true);
  const t = playAt * playAt * (3 - 2 * playAt), mix = (x, y) => x + (y - x) * t;
  const scale = (s) => Math.max(0.2, Math.min(s.r.w * 0.94 / s.w, s.r.h * 0.94 / s.h)); /* pixels a mm */
  const px = Math.exp(mix(Math.log(scale(a)), Math.log(scale(b))));
  const dist = vh / (2 * Math.tan(THREE.MathUtils.degToRad(FOV / 2)) * px);
  const sway = idle > 2.5 ? 0.20 * Math.sin((now / 1000 - swayFrom) * 0.45) : 0;
  const az = mix(yaw + sway, 0), el = mix(pitch, 0);
  const at = a.at.lerp(b.at, t);

  camera.position.set(at.x + dist * Math.sin(az) * Math.cos(el), at.y + dist * Math.sin(el), at.z + dist * Math.cos(az) * Math.cos(el));
  camera.lookAt(at);
  /* the middle of what is looked at is not the middle of the page */
  const cx = mix(a.r.x + a.r.w / 2, b.r.x + b.r.w / 2), cy = mix(a.r.y + a.r.h / 2, b.r.y + b.r.h / 2);
  camera.aspect = vw / vh;
  camera.setViewOffset(vw, vh, vw / 2 - cx, vh / 2 - cy, vw, vh);
  radio.position.y = (1 - t) * 1.6 * Math.sin(now / 1000 * 0.9);
}

function resize() {
  vw = canvas.clientWidth || 1;
  vh = canvas.clientHeight || 1;
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(vw, vh, false);
  pad.hidden = !padShown();
}
addEventListener("resize", resize);
narrow.addEventListener("change", resize);
coarse.addEventListener("change", resize);

let sayTimer = 0;
function say(text, ms) {
  clearTimeout(sayTimer);
  hint.classList.toggle("gone", !text);
  if (text) {
    hint.textContent = text;
    sayTimer = setTimeout(() => hint.classList.add("gone"), ms);
  }
}

function sheet(open) {
  info.classList.toggle("open", open);
  $("btn-info").setAttribute("aria-expanded", open);
}

function setMode(m) {
  if (m === mode)
    return;
  mode = m;
  if (m === "hero") { /* back to how it stood, the display to the visitor */
    yaw = -0.55;
    pitch = 0.10;
    idle = 9;
  }
  document.body.dataset.mode = m;
  pad.hidden = !padShown();
  sheet(false);
  tip.hidden = true;
  if (m === "play" && !coarse.matches)
    say("Enter: start   ← →: steer   ↓: brake   Space: turbo   Esc: pause", 7000);
  else
    say("");
}

/* Play: to the display, and past the title of the game */
function play() {
  if (!game)
    return;
  startAudio();
  setMode("play");
  if (game._web_state() & 16)
    game._web_press(RP.ent); /* a demo race runs: any key ends it */
  if (game._web_state() === 0)
    game._web_press(RP.ent);
}

/* ---- keys ---------------------------------------------------------------------- */

const held = new Map(); /* a key of the radio: who holds it (a key of the keyboard, a finger) */
const repeat = new Map();

function isHeld(id) {
  return held.has(id);
}

function token(t) {
  typed = (typed + t).slice(-10);
  if (CODE.test(typed)) {
    typed = "";
    unlock();
  }
}

function fire(id) {
  if (game && id in PRESS)
    game._web_press(PRESS[id]);
}

function press(id, who) {
  let by = held.get(id);
  startAudio();
  if (!by)
    held.set(id, by = new Set());
  if (by.size === 0) {
    token({ up: "U", down: "D", left: "L", right: "R", 2: "2" }[id] || "-");
    fire(id);
    if (ARROWS.includes(id))
      repeat.set(id, performance.now() + HOLD_DELAY);
  }
  by.add(who);
}

function release(who) {
  for (const [id, by] of held)
    if (by.delete(who) && by.size === 0) {
      held.delete(id);
      repeat.delete(id);
    }
}

function repeats(now) {
  for (const [id, at] of repeat)
    if (now >= at) {
      fire(id);
      repeat.set(id, Math.max(at + HOLD_PERIOD, now - 200));
    }
}

function keyOf(e) {
  if (e.code in BY_CODE)
    return BY_CODE[e.code];
  if (/^(Digit|Numpad)[0-9]$/.test(e.code))
    return e.code.slice(-1);
  return BY_KEY[e.key];
}

addEventListener("keydown", (e) => {
  if (e.ctrlKey || e.metaKey || e.altKey || e.target.closest("a, button"))
    return;
  if (e.code === "KeyZ") {
    if (!e.repeat && game)
      mode === "play" ? setMode("hero") : play();
    return;
  }
  const id = keyOf(e);
  if (!e.repeat && (e.code === "KeyB" || e.code === "KeyA"))
    token(e.code.slice(-1)); /* for the code only, A steers as well */
  if (!id)
    return;
  e.preventDefault();
  if (e.repeat)
    return;
  press(id, "k" + e.code);
  /* B A must stay B A: the A of the code is not also a 4 */
  if (e.code === "KeyA") {
    typed = typed.slice(0, -1);
    if (CODE.test(typed)) {
      typed = "";
      unlock();
    }
  }
  if (mode === "hero" && id === "ent" && game)
    setMode("play"); /* who starts on the keyboard wants to see it */
});
addEventListener("keyup", (e) => release("k" + e.code));
addEventListener("blur", () => {
  held.clear();
  repeat.clear();
});

/* the keys of the model: what is under a point of the page */
const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();

function under(x, y) {
  if (!loaded)
    return null;
  ndc.set(x / vw * 2 - 1, 1 - y / vh * 2);
  ray.setFromCamera(ndc, camera);
  const hit = ray.intersectObject(radio, true).find((h) => h.object.material !== haloMat);
  if (!hit)
    return null;
  if (hit.object === lcdMesh)
    return { lcd: true };
  let name = null;
  for (let o = hit.object; o && o !== radio; o = o.parent)
    if (o.name.startsWith("key_"))
      name = o.name.slice(4);
  if (!name || !keys.has(name))
    return { body: true };
  if (name !== "dpad")
    return { id: name };
  return { id: keys.get(name).o.worldToLocal(hit.point.clone()).y >= 0 ? "up" : "down" };
}

let drag = null;
canvas.addEventListener("pointerdown", (e) => {
  const u = under(e.clientX, e.clientY);
  if (u && u.id) {
    e.preventDefault();
    canvas.setPointerCapture(e.pointerId);
    press(u.id, "p" + e.pointerId);
  } else if (mode === "hero") {
    canvas.setPointerCapture(e.pointerId);
    drag = { id: e.pointerId, x: e.clientX, y: e.clientY, far: 0, lcd: !!(u && u.lcd) };
  }
});
canvas.addEventListener("pointermove", (e) => {
  if (drag && drag.id === e.pointerId) {
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    drag.x = e.clientX;
    drag.y = e.clientY;
    drag.far += Math.abs(dx) + Math.abs(dy);
    yaw -= dx * 0.008;
    pitch = Math.max(-0.35, Math.min(0.7, pitch + dy * 0.005));
    idle = 0;
    return;
  }
  if (e.pointerType !== "mouse")
    return;
  const u = under(e.clientX, e.clientY), t = u && u.id && TIPS[u.id];
  canvas.style.cursor = u && u.id ? "pointer" : mode !== "hero" ? "default" : u && u.lcd ? "zoom-in" : "grab";
  tip.hidden = !t;
  if (t) {
    tip.textContent = t;
    tip.style.left = Math.min(e.clientX + 16, vw - tip.offsetWidth - 8) + "px";
    tip.style.top = e.clientY + 18 + "px";
  }
});
for (const n of ["pointerup", "pointercancel", "lostpointercapture"])
  canvas.addEventListener(n, (e) => {
    release("p" + e.pointerId);
    if (drag && drag.id === e.pointerId) {
      if (n === "pointerup" && drag.lcd && drag.far < 8)
        play(); /* a click on the display */
      drag = null;
    }
  });
canvas.addEventListener("pointerleave", () => { tip.hidden = true; });
canvas.addEventListener("contextmenu", (e) => e.preventDefault());

for (const b of pad.querySelectorAll("button")) {
  b.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    b.setPointerCapture(e.pointerId);
    b.classList.add("down");
    press(b.dataset.key, "b" + e.pointerId);
  });
  for (const n of ["pointerup", "pointercancel", "lostpointercapture"])
    b.addEventListener(n, (e) => {
      b.classList.remove("down");
      release("b" + e.pointerId);
    });
  b.addEventListener("contextmenu", (e) => e.preventDefault());
}

/* the keys of the model go in while they are held */
function moveKeys(dt) {
  for (const [name, k] of keys) {
    const on = name === "dpad" ? (isHeld("up") ? 1 : isHeld("down") ? -1 : 0) : isHeld(name) ? 1 : 0;
    k.at += (on - k.at) * Math.min(1, dt * 28);
    k.o.position.copy(k.rest);
    if (name === "dpad") {
      k.o.rotation.x = -0.075 * k.at;
      k.o.position.z -= 0.35 * Math.abs(k.at);
    } else if (name === "ptt" || name === "side") {
      k.o.position.x += 1.0 * k.at;
    } else {
      k.o.position.z -= 0.75 * k.at;
    }
  }
}

/* ---- the easter egg -------------------------------------------------------------- */

function shown(open) {
  const n = $("demo-note");
  n.classList.toggle("open", open);
  if (open)
    n.textContent = "Unlocked: three drivers, seven tracks. 73!";
}

function unlock() {
  if (!game || game._web_unlocked())
    return;
  game._web_unlock(1);
  store.set(STORE_OPEN, "1");
  shown(true);
  document.body.classList.remove("cheer");
  void document.body.offsetWidth;
  document.body.classList.add("cheer");
}

/* ---- sound ----------------------------------------------------------------------- */

const SR = 48000, AHEAD = 0.1 * SR;
let actx = null, out = null, gain = null, sound = true;
let audioFrom = -1, audioMade = 0;

function startAudio() {
  const AC = window.AudioContext || window.webkitAudioContext;
  if (actx) {
    if (actx.state === "suspended")
      actx.resume();
    return;
  }
  if (!AC)
    return;
  try {
    actx = new AC({ sampleRate: SR, latencyHint: "interactive" });
  } catch (e) {
    actx = new AC();
  }
  if (!actx.audioWorklet) /* not over plain http */
    return;
  actx.audioWorklet.addModule("audio-worklet.js").then(() => {
    gain = actx.createGain();
    gain.gain.value = sound ? 0.8 : 0;
    gain.connect(actx.destination);
    out = new AudioWorkletNode(actx, "racer-out", { numberOfInputs: 0, numberOfOutputs: 1, outputChannelCount: [2] });
    out.connect(gain);
  }).catch((e) => console.warn("no sound:", e));
}

function pumpAudio() {
  if (!out || !game || actx.state !== "running")
    return;
  const now = actx.currentTime;
  let want = Math.floor((now - audioFrom) * SR + AHEAD) - audioMade;
  if (audioFrom < 0 || want > 0.5 * SR) { /* the first time, or the page was in the background */
    audioFrom = now;
    audioMade = 0;
    want = AHEAD;
  }
  while (want >= 128) {
    const n = Math.min(want, 4800), at = game._web_audio(n) >> 1, block = new Float32Array(n);
    const pcm = game.HEAP16;
    for (let i = 0; i < n; i++)
      block[i] = pcm[at + i] / 32768;
    out.port.postMessage(block, [block.buffer]);
    audioMade += n;
    want -= n;
  }
}

/* ---- buttons ---------------------------------------------------------------------- */

$("btn-play").addEventListener("click", play);
$("btn-back").addEventListener("click", () => setMode("hero"));
$("btn-about").addEventListener("click", () => sheet(true));
$("btn-info").addEventListener("click", () => sheet(!info.classList.contains("open")));
$("btn-close").addEventListener("click", () => sheet(false));
$("btn-sound").addEventListener("click", (e) => {
  sound = !sound;
  e.currentTarget.textContent = sound ? "Sound on" : "Sound off";
  e.currentTarget.setAttribute("aria-pressed", sound);
  startAudio();
  if (gain)
    gain.gain.value = sound ? 0.8 : 0;
});
$("btn-full").addEventListener("click", () => {
  if (document.fullscreenElement)
    document.exitFullscreen();
  else if (document.documentElement.requestFullscreen)
    document.documentElement.requestFullscreen().catch(() => {});
});

/* ---- every frame ------------------------------------------------------------------- */

let last = 0, saved = "", saveAt = 0;

function save(now) {
  if (now < saveAt)
    return;
  saveAt = now + 2000;
  try {
    const s = game.FS.readFile("/racer-best", { encoding: "utf8" });
    if (s !== saved)
      store.set(STORE_BEST, saved = s);
  } catch (e) { /* nothing saved yet */ }
}

function frame(now) {
  requestAnimationFrame(frame);
  const dt = Math.min(0.2, (now - last) / 1000);
  last = now;
  const to = mode === "play" ? 1 : 0;
  if (playAt !== to) /* only on the way: at the display nothing moves */
    playAt = to > playAt ? Math.min(1, playAt + dt / 0.85) : Math.max(0, playAt - dt / 0.85);
  if (idle <= 2.5 && idle + dt > 2.5)
    swayFrom = now / 1000; /* it begins to sway again from where it was left */
  idle += dt;
  if (game) {
    repeats(now);
    const h = (isHeld("left") || isHeld("4") ? 1 : 0) | (isHeld("right") || isHeld("6") ? 2 : 0) |
              (isHeld("down") || isHeld("8") ? 4 : 0) | (isHeld("ptt") ? 8 : 0);
    const at = game._web_frame(dt, h);
    lcdData.set(game.HEAPU8.subarray(at, at + GW * GH * 4));
    lcdTex.needsUpdate = true;
    pumpAudio();
    save(now);
  }
  moveKeys(dt);
  aim(now);
  renderer.render(scene, camera);
}

resize();
requestAnimationFrame(frame);

/* ---- go ----------------------------------------------------------------------------- */

function ready() {
  if (!game || !loaded)
    return;
  const b = $("btn-play");
  b.disabled = false;
  b.textContent = "▶  Play";
}

if (typeof createRacer !== "function") {
  fatal("The game did not load (racer.js is missing).");
} else {
  createRacer().then((m) => {
    const best = store.get(STORE_BEST), open = store.get(STORE_OPEN) === "1";
    if (best) {
      m.FS.writeFile("/racer-best", best);
      saved = best;
    }
    m._web_init(open ? 1 : 0);
    shown(open);
    game = m;
    window.fartRacer = { /* for the console, and for tests */
      state: () => m._web_state(), unlocked: () => !!m._web_unlocked(), mode: () => mode,
      where(name) { /* a key of the model on the page */
        const p = keys.get(name).o.getWorldPosition(new THREE.Vector3()).project(camera);
        return [(p.x + 1) / 2 * vw, (1 - p.y) / 2 * vh];
      },
    };
    ready();
  }).catch((e) => {
    console.error(e);
    fatal("The game could not start: " + (e && e.message ? e.message : e));
  });
}
