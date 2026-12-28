// Krillion: zeigt den Stand des Servers und spielt die Tauchgänge ab. Fragen,
// Antworten und Punkte kommen allein von dort (krillion_engine.py); diese Seite
// schickt Eingaben und kennt nie mehr, als schon aufgedeckt ist.

import { fmt, showLeaderboard } from "./js/arcade.js";
import { motion } from "./js/fx.js";
import { get, set, subscribe } from "./js/prefs.js";
import { ask, toast } from "./js/shell.js";
import { bandFor, diveChart, easeInOut, easeOut, escapeHtml, look, metres, sprite, tierImage } from "./js/krillion/look.js";
import { Ocean } from "./js/krillion/ocean.js";
import { Sound } from "./js/krillion/sound.js";

const $ = (id) => document.getElementById(`kr-${id}`);
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

const RULES = JSON.parse($("rules").textContent);
const TIERS = Object.fromEntries(RULES.tiers.map((tier) => [tier.id, tier]));
const BUDDIES = Object.keys(RULES.buddies);

const stage = $("stage");
const input = $("answer");
const scene = new Ocean({
  canvas: $("ocean"), mascot: $("mascot"), hero: $("hero"), hud: $("hud"), intro: $("intro"),
  card: $("card"), ladder: $("ladder"), landing: $("landing"),
});
const sound = new Sound();

let game = null;            // Ansicht des Servers
let sets = null;            // { new, total }: Fragensätze, die der Account noch nicht kennt
let phase = "loading";      // loading | intro | answering | plunge | landed | done
let busy = false;
let idle = Promise.resolve();   // erfüllt, sobald die laufende Aktion fertig ist
let ending = false;         // „Partie beenden“ ist bestätigt
let shown = [0, 0];         // gerade angezeigte Punkte je Spieler
let skipPlunge = false;
let landedAt = 0;
const buddies = ["krill", "schooler"];

const isDuo = () => game.mode === "duo";
const lastRound = () => game.rounds.at(-1);

// Neustart einer CSS-Animation, die nur einmal läuft.
function replay(element, name) {
  element.classList.remove(name);
  void element.offsetWidth;
  element.classList.add(name);
}

// ---------- Einstellungen ----------
function applySound(on) {
  sound.mute(!on);
  $("mute").setAttribute("aria-label", on ? "Ton ausschalten" : "Ton einschalten");
  $("mute").innerHTML = `<svg viewBox="0 0 20 16" fill="currentColor" aria-hidden="true"><path d="M2 6h3l4-4v12l-4-4H2z"/>${on
    ? '<path d="M11 6h2v4h-2zm4-3h2v10h-2z"/>'
    : '<path d="m12 5 5 6m0-6-5 6" stroke="currentColor" stroke-width="2"/>'}</svg>`;
}
// Browser erlauben Ton erst nach einer Eingabe. Das Spiel wartet nie darauf.
function wakeSound() {
  if (get("krillion.sound")) void sound.init();
}
const applyVivid = (on) => stage.classList.toggle("is-vivid", on);
const applyMotion = () => { scene.reduced = motion() !== "full"; };

subscribe("krillion.sound", (on) => { applySound(on); wakeSound(); });
subscribe("krillion.vivid", applyVivid);
subscribe("ui.motion", applyMotion);

// ---------- Server ----------
const MESSAGES = {
  same_name: "Bitte zwei verschiedene Namen.",
  empty_answer: "Bitte eine Antwort eingeben.",
  offline: "Der Server antwortet gerade nicht. Versuch es gleich noch einmal.",
  not_authenticated: "Deine Anmeldung ist abgelaufen.",
};
const FALLBACK = "Der Server hat einen Fehler gemeldet. Versuch es gleich noch einmal.";
// Der Stand auf dem Server ist weiter als dieser Tab: übernehmen statt meckern.
const STALE = new Set(["conflict", "already_answered", "not_active", "not_revealed", "game_running"]);

class ApiError extends Error {
  constructor(code, body = {}) {
    super(MESSAGES[code] ?? FALLBACK);
    this.code = code;
    this.body = body;
  }
}

async function api(path, data) {
  const options = data && {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  };
  let response;
  try {
    response = await fetch(`/api/krillion/${path}`, options);
  } catch {
    throw new ApiError("offline");
  }
  const body = await response.json().catch(() => ({}));
  if (body.sets) sets = body.sets;
  if (!response.ok) throw new ApiError(body.error, body);
  return body;
}

// Führt eine Aktion aus und sperrt solange alle anderen.
async function run(task) {
  if (busy) return;
  busy = true;
  let release;
  idle = new Promise((resolve) => { release = resolve; });
  try {
    await task();
  } catch (error) {
    if (!(error instanceof ApiError)) throw error;
    if (STALE.has(error.code) && error.body.sets) {
      toast("In einem anderen Tab ging es schon weiter. Hier ist der aktuelle Stand.");
      show(error.body.game);
    } else if (error.code === "not_authenticated") {
      toast(error.message, {
        action: "Neu anmelden", href: `/login?next=${encodeURIComponent(location.pathname)}`, ms: 12000,
      });
    } else {
      showError(error.message);
    }
  } finally {
    busy = false;
    release();
  }
}

function showError(message) {
  if (phase === "loading") showIntro();
  if (phase === "answering") {
    setStatus("warn", escapeHtml(message));
  } else if (phase === "intro") {
    $("error").textContent = message;
    $("error").hidden = false;
  } else {
    toast(message);
  }
}

// ---------- Zustand und Anzeige ----------
function setPhase(value) {
  const leaving = value === "plunge" && phase === "answering";
  phase = value;
  stage.dataset.phase = value;
  scene.setPhase(value);
  $("card").classList.toggle("leaving", leaving);
  $("card").hidden = !(leaving || value === "answering");
  $("intro").hidden = value !== "intro";
  $("dock").hidden = value !== "answering";
  $("falling").hidden = value !== "plunge";
  $("ladder").hidden = value !== "plunge";
  $("landing").hidden = value !== "landed";
  $("next-wrap").hidden = value !== "landed";
  $("results").hidden = value !== "done";
  $("quit").disabled = !["answering", "landed"].includes(value);
  fitKeyboard();
}

// Zeigt den Stand vom Server: beim Laden, nach „Nächste Frage“ und wenn ein
// anderer Tab weitergespielt hat.
function show(next) {
  game = next;
  if (!game) return showIntro();
  shown = game.players.map((player) => player.score);
  if (game.phase === "answer") showTurn();
  else if (game.phase === "reveal") showLanding();
  else showResults();
}

function renderHud() {
  const labels = isDuo() ? game.players.map((player) => player.name) : ["Tiefe", "Score"];
  labels.forEach((label, i) => {
    const pod = $(`pod-${i}`);
    pod.querySelector("span").textContent = label;
    pod.classList.toggle("waiting", isDuo() && game.active !== null && game.active !== i);
  });
  renderScores();
  $("round").textContent = `Frage ${game.round + 1} von ${RULES.rounds}`;
  $("dots").innerHTML = Array.from({ length: RULES.rounds }, (_, i) =>
    `<i class="${i < game.rounds.length ? "done" : i === game.round ? "active" : ""}"></i>`).join("");
}

function renderScores() {
  const values = isDuo()
    ? shown.map(Math.round)
    : [`${Math.round(scene.depth).toLocaleString("de-DE")} m`, Math.round(shown[0])];
  values.forEach((value, i) => { $(`pod-${i}`).querySelector("strong").textContent = value; });
}

// Der Begleiter gehört dem Spieler, der gerade dran ist. Nach einem Volltreffer leuchtet er golden.
function showBuddy(player) {
  const buddy = game?.players[player].buddy ?? buddies[player];
  const gold = game?.rounds.some((round) => round.results[player]?.tier === "krillion") ?? false;
  $("mascot").classList.toggle("gold", gold);
  $("mascot").querySelector("img").src = sprite(gold && buddy === "krill" ? "krill-gold" : buddy);
}

// ---------- Startbildschirm ----------
function countedText(mode) {
  if (!sets) return "";
  if (mode === "duo") {
    return sets.new ? "Ohne Leaderboard. Der Fragensatz zählt danach auch allein nicht mehr." : "Ohne Leaderboard.";
  }
  return sets.new
    ? `Zählt fürs Leaderboard. Neu für dich: ${sets.new} von ${sets.total} Fragensätzen.`
    : "Zählt nicht fürs Leaderboard: Du kennst schon alle Fragensätze.";
}

function renderIntro() {
  const mode = get("krillion.mode");
  for (const button of stage.querySelectorAll("[data-mode]")) {
    button.setAttribute("aria-pressed", String(button.dataset.mode === mode));
  }
  stage.querySelector('.kr-player[data-player="1"]').hidden = mode === "solo";
  buddies.forEach((buddy, i) => {
    const button = stage.querySelector(`[data-buddy="${i}"]`);
    button.querySelector("img").src = sprite(buddy);
    button.setAttribute("aria-label", `Begleiter: ${RULES.buddies[buddy]}. Wechseln`);
    button.title = RULES.buddies[buddy];
  });
  $("counted").textContent = countedText(mode);
}

function showIntro() {
  game = null;
  shown = [0, 0];
  scene.fx = null;
  scene.label = "";
  scene.setDepth(0);
  $("error").hidden = true;
  $("name").value = "Spieler 2";   // nie der Name aus der letzten Partie
  setPhase("intro");
  renderIntro();
  showBuddy(0);
}

async function start(mode, players) {
  ({ game } = await api("start", { mode, players }));
  shown = [0, 0];
  sound.event("begin");
  showTurn();
  stage.scrollIntoView({ block: "nearest" });
}

// ---------- Eine Frage beantworten ----------
function setStatus(kind, html) {
  $("status").className = `kr-status ${kind}`;
  $("status").innerHTML = html;
}

function showTurn() {
  const player = game.active;
  const { name, score } = game.players[player];
  const first = game.answered.findIndex(Boolean);
  $("turn").textContent = isDuo() ? `${name} ist dran` : "";
  $("card").dataset.player = player;
  $("dock").dataset.player = player;
  $("question").textContent = game.question.text;
  $("hint").textContent = game.question.hint;
  input.value = "";
  input.placeholder = isDuo() ? `Antwort von ${name}` : "Deine Antwort";
  setStatus("", first < 0 ? "" : `Die Antwort von ${escapeHtml(game.players[first].name)} steht.`);
  setPhase("answering");
  scene.setDepth(score * 10);
  scene.label = name;
  renderHud();                // zeigt die Tiefe der Szene
  scene.round(score * 10);    // misst Karte und Spielstand, also erst jetzt
  showBuddy(player);
  input.focus({ preventScroll: true });
}

// extra: { skip: true } für „Keine Idee“, { honor: true } für „Zählt trotzdem“.
async function submit(text, extra = {}) {
  if (phase !== "answering" || (!text && !extra.skip)) return;
  const reply = await api("answer", {
    game_id: game.id, round: game.round, player: game.active, answer: text, ...extra,
  });

  if (reply.status !== "accepted") {
    const { suggestion } = reply;
    // Allein geht es um einen Platz im Leaderboard, dort zählt nur die Liste.
    const honor = isDuo()
      ? `<button type="button" data-honor="${escapeHtml(text)}">${suggestion ? `„${escapeHtml(text)}“ zählt trotzdem` : "Zählt trotzdem"}</button>`
      : "";
    if (suggestion) {
      input.value = suggestion;
      setStatus("fix", `<span>Meinst du „${escapeHtml(suggestion)}“?</span><button type="button" data-confirm-answer>Ja</button>${honor}`);
      input.focus({ preventScroll: true });
    } else {
      sound.event("reject");
      replay(input, "shake");
      setStatus("warn", `<span>„${escapeHtml(text)}“ steht nicht in der Liste. Neuer Versuch?</span>${honor}`);
      input.select();
    }
    return;
  }

  const before = game.players.map((entry) => entry.score);
  game = reply.game;
  sound.event("submit");
  if (game.phase === "answer") showTurn();
  else await reveal(before);
}

// ---------- Aufdecken ----------
async function reveal(before) {
  skipPlunge = ending;
  for (const player of game.order) await plunge(player, before[player]);
  showLanding();
}

function animateScore(player, from, to) {
  const pod = $(`pod-${isDuo() ? player : 1}`);
  const started = performance.now();
  const frame = (time) => {
    const part = Math.max(0, Math.min(1, (time - started) / 700));
    if (phase !== "plunge" && phase !== "landed") return;
    shown[player] = from + (to - from) * (1 - (1 - part) ** 4);
    renderScores();
    if (part < 1) requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
  if (to - from >= 60) replay(pod, "slam");
}

async function plunge(player, from) {
  const result = lastRound().results[player];
  const { tier, score } = result;
  const { color, drop } = look(tier);

  // Kamera zuerst zur Tiefe dieses Spielers.
  if (Math.abs(scene.target - from * 10) > 5 && !skipPlunge) {
    scene.moveCamera(from * 10 + 120, 600);
    await wait(scene.reduced ? 0 : 600);
  }
  setPhase("plunge");
  showBuddy(player);
  scene.label = game.players[player].name;
  stage.dataset.tier = tier ?? "miss";

  const chip = $("falling");
  chip.dataset.player = player;
  chip.style.setProperty("--tier", color);
  chip.innerHTML = `${isDuo() ? `<small>${escapeHtml(game.players[player].name)}</small>` : ""}${escapeHtml(result.answer ?? "Keine Idee")}`;
  $("ladder").innerHTML = tier ? RULES.tiers.map(({ id, name, score: points }) =>
    `<div class="kr-line" data-score="${points}" style="--line-color:${look(id).color}"><span>${tierImage(id)}${name} · ${points}</span></div>`).join("") : "";
  sound.event(tier ? "sink" : "miss");

  const lines = [...$("ladder").children];
  const duration = scene.reduced ? 500 : drop;
  const started = performance.now();
  await new Promise((resolve) => {
    const frame = (time) => {
      const part = skipPlunge ? 1 : Math.max(0, Math.min(1, (time - started) / duration));
      scene.drop(from * 10, result, part);
      const sway = scene.reduced ? 0 : Math.sin(part * 16) * (1 - part) * 14;
      chip.style.marginLeft = `${sway}px`;
      chip.style.rotate = `${sway * 0.4}deg`;
      chip.style.top = `${scene.layout().height / 2 - 60}px`;
      const travelled = 90 + (score * 10 - 90) * easeInOut(part);
      for (const line of lines) {
        if (travelled < line.dataset.score * 10 - 4 || line.classList.contains("active")) continue;
        line.classList.add("active");
        sound.event("tier");
      }
      renderScores();
      if (part < 1) requestAnimationFrame(frame);
      else resolve();
    };
    requestAnimationFrame(frame);
  });

  if (tier) sound.event(tier);
  if (score >= 60) {
    scene.burst(color, score === 100 ? 42 : 22);
    $("flash").style.background = color;
    if (motion() === "full") replay($("flash"), "on");
  }
  if (tier === "krillion") replay($("mascot"), "celebrate");
  if (!tier) replay(stage, "shake");
  animateScore(player, from, from + score);
  if (isDuo() && !skipPlunge && player !== game.order.at(-1)) await wait(900);
}

const resultCard = (result, player) => `<article class="kr-land-card" data-player="${player}" style="--tier:${look(result.tier).color}">
  ${isDuo() ? `<p class="kr-land-name">${escapeHtml(game.players[player].name)}</p>` : ""}
  <div class="kr-land-icon">${tierImage(result.tier)}</div>
  <h2>${escapeHtml(result.answer ?? "Keine Idee")}</h2>
  <p class="kr-land-tier">${result.tier ? `${TIERS[result.tier].name} · ` : ""}+${result.score}</p>
  ${result.honor ? '<p class="kr-honor">auf Ehrenwort</p>' : ""}
</article>`;

function showLanding() {
  const { results, missed } = lastRound();
  const [a, b] = game.players;
  setPhase("landed");
  shown = game.players.map((player) => player.score);
  const last = game.order.at(-1);
  scene.label = game.players[last].name;
  scene.target = scene.depth = game.players[last].score * 10;
  scene.moveCamera(scene.target + 30, 500);
  if (results.some((result) => result.tier === "krillion")) {
    scene.fx = { tier: "krillion", progress: 1 };
    scene.goldLandAt = performance.now();
  }
  renderHud();
  showBuddy(last);

  const total = isDuo()
    ? `<span data-player="0">${escapeHtml(a.name)} <b>${a.score}</b></span> : <span data-player="1"><b>${b.score}</b> ${escapeHtml(b.name)}</span>`
    : `Score <span data-player="1"><b>${a.score}</b></span>`;
  const rare = missed.map(({ answer, tier }) =>
    `<li style="--tier:${look(tier).color}">${tierImage(tier)}${escapeHtml(answer)}</li>`).join("");
  $("landing").innerHTML = `<div class="kr-land-cards">${results.map(resultCard).join("")}</div>
    <p class="kr-land-total">${total}</p>
    ${rare ? `<div class="kr-land-missed"><p>${isDuo() ? "Darauf kam niemand" : "Auch richtig"}</p><ul>${rare}</ul></div>` : ""}`;
  $("landing").scrollTop = 0;
  $("next").textContent = game.round + 1 < RULES.rounds ? "WEITER ▼" : "ERGEBNIS ▲";
  landedAt = performance.now();
  $("next").focus({ preventScroll: true });
}

async function next() {
  // Ein noch gedrücktes Enter soll das Ergebnis nicht gleich wegblättern.
  if (phase !== "landed" || performance.now() - landedAt < 500) return;
  ({ game } = await api("next", { game_id: game.id }));
  scene.fx = null;
  if (game.phase === "answer") {
    sound.event("begin");
    showTurn();
    return;
  }
  sound.event("surface");
  const deepest = Math.max(...game.players.map((player) => player.score)) * 10;
  scene.moveCamera(-45, Math.min(9000, Math.max(2500, deepest * 3)), easeOut);
  showResults();
  if (game.standing) loadLeaderboard(true);
}

// ---------- Ergebnis ----------
// Was mit dem Score geschah, in denselben Worten wie auf der Ergebniskarte der
// anderen Spiele (static/js/arcade.js).
function savedText(score) {
  if (isDuo()) return "";
  const st = game.standing;
  if (!st) return "<p>Ohne Leaderboard: Diesen Fragensatz kanntest du schon.</p>";
  if (!score) return "<p>Ohne Punkte kommt die Partie nicht ins Leaderboard.</p>";
  const place = `Gespeichert · Platz ${st.rank} von ${st.players}`;
  if (!st.new_best) return `<p>${place}</p><p>Dein Highscore bleibt ${fmt(st.best)}</p>`;
  const best = st.previous_rank === null ? "Dein erster Highscore" : "Neuer Highscore";
  return `<p class="kr-best">${best}</p><p>${place}${st.previous_best ? ` · bisher ${fmt(st.previous_best)}` : ""}</p>`;
}

function showResults() {
  setPhase("done");
  scene.label = "";
  scene.setDepth(0);
  const scores = game.players.map((player) => player.score);
  const winner = !isDuo() || scores[0] === scores[1] ? null : scores[0] > scores[1] ? 0 : 1;
  showBuddy(winner ?? 0);

  const band = bandFor(RULES.bands, scores[0]);
  const headline = !isDuo() ? TIERS[band.tier].name
    : winner === null ? "Unentschieden" : `${escapeHtml(game.players[winner].name)} gewinnt`;
  // Allein bekommt der Score die Farbe seiner Stufe, zu zweit die des Spielers.
  const color = isDuo() ? "" : ` style="--player:${look(band.tier).color}"`;
  const finals = game.players.map(({ name, score }, i) =>
    `<div data-player="${i}"${color}>${isDuo() ? `<span>${escapeHtml(name)}</span>` : ""}<strong>${score}</strong><small>${metres(score)}</small></div>`).join("");
  const bands = isDuo() ? "" : `<p class="kr-rule">Einordnung</p><ul class="kr-bands">${RULES.bands.map((entry) =>
    `<li class="${entry === band ? "current" : ""}">${tierImage(entry.tier)}<span>${TIERS[entry.tier].name}</span><span>${entry.min}–${entry.max}</span></li>`).join("")}</ul>`;
  const rows = game.rounds.map((round, i) => `<li>
    <button type="button" class="kr-review-toggle" data-review="${i}" aria-expanded="false">
      <span class="kr-review-question"><b>${i + 1}</b><span>${escapeHtml(round.question)}</span></span>
      ${round.results.map((result, player) => `<span class="kr-review-answer" data-player="${player}">${tierImage(result.tier)}<span>${isDuo() ? `<em>${escapeHtml(game.players[player].name)}</em> ` : ""}${escapeHtml(result.answer ?? "Keine Idee")}${result.honor ? ' <small class="kr-honor">auf Ehrenwort</small>' : ""}</span><span>${result.score}</span></span>`).join("")}
    </button>
    <div class="kr-review-box" hidden></div>
  </li>`).join("");

  $("results").innerHTML = `<h2 class="kr-winner"${winner === null ? color : ` data-player="${winner}"`}>${headline}</h2>
    <div class="kr-final">${finals}</div>
    <div class="kr-saved" role="status">${savedText(scores[0])}</div>
    <div class="kr-actions"><button type="button" class="kr-next" data-again>NOCH EINE RUNDE</button><button type="button" class="kr-quiet" data-home>Zum Start</button></div>
    <p class="kr-counted">${countedText(game.mode)}</p>
    <p class="kr-rule">Tauchgang</p>${diveChart(game.rounds, game.players)}${bands}
    <p class="kr-rule">Alle Fragen</p><ul class="kr-review">${rows}</ul>`;
  $("results").scrollTop = 0;
  $("results").focus({ preventScroll: true });
}

// Klappt unter einer Frage die ganze Antwortliste auf.
async function toggleReview(button) {
  const box = button.nextElementSibling;
  const open = button.getAttribute("aria-expanded") !== "true";
  button.setAttribute("aria-expanded", String(open));
  box.hidden = !open;
  if (!open || box.childElementCount) return;
  const round = Number(button.dataset.review);
  const { answers } = await api(`answers?game_id=${encodeURIComponent(game.id)}&round=${round}`);
  const { results } = game.rounds[round];
  const givenBy = (answer) => (isDuo() ? game.players : []).map((player, i) =>
    (results[i].answer === answer ? `<b data-player="${i}">${escapeHtml(player.name)}</b>` : "")).join("");
  box.innerHTML = `<input class="kr-search" type="search" placeholder="${answers.length} Antworten durchsuchen" aria-label="Antworten durchsuchen">
    <ul class="kr-review-list">${answers.map(({ answer, tier }) =>
      `<li style="--tier:${look(tier).color}"><span>${escapeHtml(answer)}${givenBy(answer)}</span><span>${TIERS[tier].score}</span></li>`).join("")}</ul>`;
}

const loadLeaderboard = (highlight = false) => showLeaderboard("krillion", {
  list: document.getElementById("leaderboard"), personal: document.getElementById("personal"), highlight,
});

async function goHome() {
  await api("quit", { game_id: game.id });
  showIntro();
}

async function quit() {
  const lost = game.counted
    ? "Die Partie kommt nicht ins Leaderboard, und dieser Fragensatz zählt danach nicht mehr."
    : "Die Partie endet hier, der Stand geht verloren.";
  const { id } = game;
  if (!await ask(lost, "Partie beenden")) return;
  // Während der Dialog offen war, kann eine Antwort angekommen sein und ihr
  // Tauchgang noch laufen: abkürzen und abwarten, dann beenden.
  ending = skipPlunge = true;
  while (busy) await idle;
  ending = false;
  if (game?.id === id && game.phase !== "done") await run(goHome);
}

// ---------- Bedienung ----------
$("intro").addEventListener("submit", (event) => {
  event.preventDefault();
  void run(() => start(get("krillion.mode"), [{ buddy: buddies[0] }, { name: $("name").value, buddy: buddies[1] }]));
});
$("form").addEventListener("submit", (event) => {
  event.preventDefault();
  void run(() => submit(input.value.trim()));
});
input.addEventListener("input", () => {
  const box = input.getBoundingClientRect();
  const field = stage.getBoundingClientRect();
  scene.typeAt(box.left - field.left + 14 + Math.min(11 * input.value.length, box.width - 28), box.top - field.top + 5);
  setStatus("", "");
});
$("skip").addEventListener("click", () => void run(() => submit("", { skip: true })));
$("next").addEventListener("click", () => void run(next));
$("quit").addEventListener("click", () => void quit());
$("mute").addEventListener("click", () => set("krillion.sound", !get("krillion.sound")));
$("mascot").addEventListener("click", () => {
  sound.event("blub");
  replay($("mascot"), "poked");
  setTimeout(() => $("mascot").classList.remove("poked"), 1000);
});
stage.addEventListener("pointerdown", wakeSound);
stage.addEventListener("keydown", wakeSound);

stage.addEventListener("click", (event) => {
  if (phase === "plunge") skipPlunge = true;
  const hit = (selector) => event.target.closest(selector);
  let button;
  if ((button = hit("[data-mode]"))) {
    set("krillion.mode", button.dataset.mode);
    renderIntro();
  } else if ((button = hit("[data-buddy]"))) {
    const player = Number(button.dataset.buddy);
    buddies[player] = BUDDIES[(BUDDIES.indexOf(buddies[player]) + 1) % BUDDIES.length];
    renderIntro();
    showBuddy(player);
  } else if ((button = hit("[data-honor]"))) {
    void run(() => submit(button.dataset.honor, { honor: true }));
  } else if (hit("[data-confirm-answer]")) {
    void run(() => submit(input.value.trim()));
  } else if ((button = hit("[data-review]"))) {
    void run(() => toggleReview(button));
  } else if (hit("[data-again]")) {
    void run(() => start(game.mode, game.players));
  } else if (hit("[data-home]")) {
    void run(goHome);
  }
});
stage.addEventListener("input", (event) => {
  if (!event.target.matches(".kr-search")) return;
  const text = event.target.value.trim().toLowerCase();
  for (const item of event.target.nextElementSibling.children) {
    item.hidden = !item.textContent.toLowerCase().includes(text);
  }
});
document.addEventListener("keydown", (event) => {
  if (phase !== "plunge" || event.repeat || document.querySelector("dialog[open]")) return;
  if (!["Enter", " ", "Escape"].includes(event.key)) return;
  event.preventDefault();   // die Leertaste scrollt sonst die Seite
  skipPlunge = true;
});

// Auf dem Handy nimmt die Tastatur fast die halbe Höhe. Solange sie offen ist,
// schrumpft das Spielfeld auf den sichtbaren Rest, damit Frage und Eingabefeld
// zusammen zu sehen sind.
function fitKeyboard() {
  const visible = window.visualViewport;
  const field = stage.parentElement;
  const open = visible && phase === "answering" && document.activeElement === input
    && visible.scale === 1 && visible.height < window.innerHeight * 0.8;
  field.style.height = open ? `${Math.round(visible.height) - 16}px` : "";
  if (open) window.scrollBy(0, field.getBoundingClientRect().top - visible.offsetTop - 8);
}
window.visualViewport?.addEventListener("resize", fitKeyboard);
input.addEventListener("blur", fitKeyboard);

// ---------- Start ----------
applySound(get("krillion.sound"));
applyVivid(get("krillion.vivid"));
applyMotion();
$("logo").innerHTML = [..."KRILLION"].map((letter, i) => `<span style="--letter:${i}">${letter}</span>`).join("");
loadLeaderboard();
void run(async () => show((await api("state")).game));
