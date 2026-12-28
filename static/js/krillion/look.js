// Krillion: Farben, Zeiten und kleine Bausteine für das Spielfeld. Stufen und
// Punkte kommen vom Server (krillion_engine.py), hier steht nur ihr Aussehen.
// Geprüft in tests/js/krillion.test.mjs.

// Je Stufe: Farbe, Figur, Dauer des Falls in ms und Tiefe im Tauchprofil in %.
export const LOOK = {
  plankton: { color: "#8fa3c4", icon: "plankton", drop: 3400, depth: 8 },
  tooclever: { color: "#ff9f43", icon: "tooclever", drop: 3000, depth: 18 },
  schooler: { color: "#4de3ff", icon: "schooler", drop: 3000, depth: 36 },
  rare: { color: "#ff5252", icon: "rare", drop: 3400, depth: 60 },
  deepcut: { color: "#9d7bff", icon: "deepcut", drop: 4300, depth: 82 },
  krillion: { color: "#ffd166", icon: "krill", drop: 4600, depth: 97 },
};
const MISS = { color: "#7d93b8", drop: 900, depth: 3 };   // „Keine Idee“

export const look = (tier) => LOOK[tier] ?? MISS;

export const easeInOut = (t) => (t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2);
export const easeOut = (t) => 1 - (1 - t) ** 3;

const ENTITIES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

// Namen und Antworten tippen Menschen ein; jeder Text geht hier durch, bevor er
// in HTML landet.
export const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ENTITIES[c]);

export const sprite = (name) => `/static/krillion/${name}.svg`;

export const tierImage = (tier) => (LOOK[tier]
  ? `<img src="${sprite(LOOK[tier].icon)}" alt="" width="24" height="24">`
  : '<i class="kr-miss"></i>');

export const metres = (score) => `${score ? "−" : ""}${(score * 10).toLocaleString("de-DE")} m`;

// Einordnung eines Scores allein. bands ist aufsteigend sortiert.
export const bandFor = (bands, score) => bands.findLast((band) => score >= band.min) ?? bands[0];

// Tauchprofil: je Frage eine Spalte, darin je Spieler ein Punkt in der Tiefe seiner Antwort.
export function diveChart(rounds, players) {
  const grid = [0, 25, 50, 75, 100]
    .map((n) => `<div class="kr-chart-grid" style="top:${n}%"><span>${n}</span></div>`).join("");
  const columns = rounds.map(({ results }, i) => {
    const lanes = results.map((result, player) => {
      const { color, depth } = look(result.tier);
      const label = `Frage ${i + 1}, ${players[player].name}: ${result.answer ?? "keine Idee"}, ${result.score} Punkte`;
      return `<div class="kr-lane" title="${escapeHtml(label)}" data-player="${player}"
        style="--drop:${depth}%;--delay:${i * 90}ms;--dot:${color}"><div class="kr-stem"></div>
        <div class="kr-dot">${tierImage(result.tier)}</div></div>`;
    }).join("");
    return `<div class="kr-column">${lanes}<span>${i + 1}</span></div>`;
  }).join("");
  return `<div class="kr-chart" aria-hidden="true">${grid}<div class="kr-columns">${columns}</div></div>`;
}
