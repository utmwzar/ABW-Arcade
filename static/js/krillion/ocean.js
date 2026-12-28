// Das Meer von Krillion: Himmel, Wasser, Tiefenmesser, Effekte beim Tauchen und
// die Kamera. Tiefe in Metern, ein Punkt sind zehn Meter. Das Modul zeichnet nur
// und schiebt die Elemente mit, die im Wasser stehen; vom Spiel weiß es nichts.
// Aus OpenKrillion (MIT), siehe static/krillion/HERKUNFT.txt.

import { easeInOut } from "./look.js";
import { Seascape } from "./seascape.js";

const mix = (a, b, t) => a + (b - a) * t;
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const stops = [
  [0, [29, 85, 128]],
  [150, [18, 58, 94]],
  [350, [11, 21, 38]],
  [800, [8, 16, 32]],
  [1400, [5, 10, 20]],
  [2600, [3, 7, 15]],
  [5200, [2, 5, 11]],
];

function colorAt(depth) {
  let i = stops.findIndex(([d]) => d > depth);
  if (i < 0) return stops.at(-1)[1];
  if (!i) return stops[0][1];
  const [a, c] = stops[i - 1],
    [b, k] = stops[i];
  return c.map((n, j) => Math.round(mix(n, k[j], (depth - a) / (b - a))));
}

// Wegmarken in der Tiefe: Meter, Text, Seite.
const landmarks = [
  [60, "das Licht wird schwächer", "L"],
  [200, "hier endet fast alles Sonnenlicht", "R"],
  [332, "tiefster Tauchgang mit Gerät: 332 m", "R"],
  [385, "ab hier jagen Pottwale", "L"],
  [535, "so tief tauchen Kaiserpinguine", "R"],
  [660, "67-facher Druck der Oberfläche", "L"],
  [800, "Reich der Staatsquallen", "R"],
  [1040, "MITTERNACHTSZONE", "L"],
  [1240, "Revier der Anglerfische", "R"],
  [1550, "Pottwal gegen Riesenkalmar", "L"],
  [1850, "Revier der Riesenkalmare", "R"],
  [2150, "Augen groß wie Fußbälle: Kolosskalmar", "L"],
  [2500, "2 °C und völlig schwarz", "R"],
  [3000, "TIEFSEE-EBENE", "L"],
  [3800, "hier liegt die Titanic", "R"],
  [4400, "Bartmännchen ziehen vorbei", "L"],
  [4900, "flacher Meeresboden, soweit man sieht", "R"],
  [5500, "tiefer kommt kaum ein U-Boot", "L"],
  [6000, "HADAL", "R"],
  [6500, "benannt nach Hades", "L"],
  [7000, "Grund des Grabens", "R"],
];

function seed(n) {
  const v = Math.sin(n * 127.1 + 311.7) * 43758.5453123;
  return v - Math.floor(v);
}

export class Ocean {
  // ui: { canvas, mascot, hero, hud, intro, card, ladder, landing }
  constructor(ui) {
    this.ui = ui;
    this.canvas = ui.canvas;
    this.ctx = ui.canvas.getContext("2d", { alpha: false });
    this.scenery = new Seascape();
    this.phase = "intro";
    this.depth = 0;
    this.target = 0;
    this.cameraDepth = -45;
    this.cameraTarget = -45;
    this.time = 0;
    this.particles = [];
    this.fx = null;
    this.label = "";
    this.reduced = false;   // weniger Bewegung: das Wasser steht, die Kamera springt
    this.last = 0;
    this.mx = 0.72;
    this.my = 0.66;
    this.sprites = {};
    for (const name of ["krill", "schooler", "tooclever"]) {
      const img = new Image();
      img.src = `/static/krillion/${name}.svg`;
      this.sprites[name] = img;
    }
    this.resize();
    new ResizeObserver(() => this.resize()).observe(this.canvas);
    requestAnimationFrame((t) => this.tick(t));
  }

  layout() {
    // Dieselbe Grenze wie in krillion.css (@container).
    const mobile = this.w < 700;
    return { mobile, height: this.h - (mobile ? 50 : 90), center: this.w / 2 - 24 };
  }

  // So weit oben steht die Karte mit der Frage: unter dem Spielstand und mit
  // Luft über dem Eingabefeld.
  cardAnchor() {
    const l = this.layout(),
      { card, hud } = this.ui,
      free = (l.height - 120 - (card.offsetHeight || 180)) / 2;
    return Math.max(hud.offsetTop + hud.offsetHeight + 8, Math.min(l.mobile ? 175 : 210, free));
  }

  resize() {
    const previousHeight = this.h,
      previousWidth = this.w;
    this.w = this.canvas.clientWidth;
    this.h = this.canvas.clientHeight;
    this.canvas.width = Math.ceil(this.w / 2);
    this.canvas.height = Math.ceil(this.h / 2);
    this.ctx.setTransform(0.5, 0, 0, 0.5, 0, 0);
    this.ctx.imageSmoothingEnabled = false;
    if (
      previousHeight &&
      (previousHeight !== this.h || previousWidth !== this.w) &&
      this.phase === "answering"
    ) {
      this.cameraDepth = this.cameraTarget =
        (this.roundBase || 0) + (this.layout().height / 2 - this.cardAnchor()) / 2;
      this.cameraJob = null;
    }
    this.draw();
  }

  moveCamera(to, duration = 2200, ease = easeInOut) {
    this.cameraTarget = to;
    this.cameraJob = {
      from: this.cameraDepth,
      to,
      start: performance.now(),
      duration: this.reduced ? 1 : duration,
      ease,
    };
  }

  setPhase(phase) {
    this.phase = phase;
    if (phase === "intro") this.moveCamera(this.introCamera(), 700);
  }

  // Auf dem Startbild liegt die Wasserlinie knapp über den Bedienelementen.
  introCamera() {
    const middle = this.layout().height / 2,
      sea = Math.min(middle + 90, this.ui.intro.offsetTop - 44);
    return (middle - sea) / 2;
  }

  setDepth(value) {
    this.target = this.depth = value;
  }

  round(depth) {
    this.target = depth;
    this.depth = depth;
    this.fx = null;
    this.roundBase = depth;
    this.moveCamera(depth + (this.layout().height / 2 - this.cardAnchor()) / 2, 1600);
  }

  drop(oldDepth, result, progress) {
    this.cameraJob = null;
    this.fx = { tier: result.tier, progress, startDepth: oldDepth };
    const eased = result.tier === "plankton" ? (1 - Math.cos(Math.PI * progress)) / 2 : easeInOut(progress);
    this.cameraDepth = mix(oldDepth + 120, oldDepth + result.score * 10 + 30, eased);
    this.cameraTarget = oldDepth + result.score * 10 + 30;
    this.depth = result.tier === "krillion" ? oldDepth : mix(oldDepth, oldDepth + result.score * 10, eased);
    this.target = oldDepth + result.score * 10;
  }

  typeAt(x, y, n = 2) {
    if (this.reduced) return;
    for (let i = 0; i < n; i++)
      this.particles.push({
        x: x + (Math.random() - 0.5) * 8,
        y: y + Math.random() * 10,
        vx: (Math.random() - 0.5) * 8,
        vy: -35 - Math.random() * 15,
        life: 1,
        color: "#b2dce8",
        bubble: true,
        r: 1 + Math.random() * 2,
      });
  }

  burst(color = "#4de3ff", n = 30) {
    if (this.reduced) return;
    const l = this.layout();
    for (let i = 0; i < n; i++)
      this.particles.push({
        x: l.center,
        y: l.height / 2 - 60,
        vx: (Math.random() - 0.5) * 220,
        vy: (Math.random() - 0.5) * 240 - 40,
        life: 1,
        color,
      });
  }

  tick(now) {
    const dt = Math.min(0.05, (now - this.last) / 1000 || 0.016);
    // Ohne Bewegung im Wasser genügen 20 Bilder je Sekunde.
    if (!document.hidden && (!this.reduced || now - this.last >= 50)) {
      this.dt = dt;
      this.last = now;
      this.time += this.reduced ? 0 : dt;
      if (this.cameraJob) {
        const job = this.cameraJob,
          t = clamp((now - job.start) / job.duration, 0, 1);
        this.cameraDepth = mix(job.from, job.to, job.ease(t));
        if (t === 1) this.cameraJob = null;
      } else if (this.phase === "intro") {
        this.cameraDepth = this.introCamera();   // die Höhe ändert sich mit „Zu zweit“ und dem Fenster
      }
      for (const p of this.particles) {
        p.x += p.vx * dt;
        p.y += p.vy * dt;
        if (!p.bubble) p.vy += 90 * dt;
        p.life -= dt * 0.65;
      }
      this.particles = this.particles.filter((p) => p.life > 0);
      this.draw();
    }
    requestAnimationFrame((t) => this.tick(t));
  }

  cloud(x, y, scale) {
    const c = this.ctx;
    const blocks = [
      [0, 4, 5, 2],
      [2, 3, 7, 3],
      [4, 1, 5, 5],
      [6, 0, 4, 5],
      [9, 2, 4, 4],
      [12, 3, 5, 2],
      [15, 4, 5, 1],
      [1, 5, 6, 1],
      [8, 5, 5, 1],
    ];
    c.fillStyle = "#eaf6fa";
    for (const [a, b, w, h] of blocks)
      c.fillRect(Math.round(x + a * scale), Math.round(y + b * scale), w * scale, h * scale);
    c.fillStyle = "#c8e0e8";
    for (const [a, b, w, h] of [
      [1, 5, 4, 1],
      [5, 4, 2, 1],
      [8, 5, 4, 1],
      [13, 4, 3, 1],
    ])
      c.fillRect(x + a * scale, y + b * scale, w * scale, h * scale);
  }

  boat(x, y, s) {
    const c = this.ctx;
    c.save();
    c.translate(Math.round(x), Math.round(y));
    c.scale(s, s);
    c.fillStyle = "#061e2c";
    for (const [a, b, w, h] of [
      [0, -5, 2, 3],
      [1, -6, 3, 5],
      [3, -4, 23, 3],
      [4, -1, 20, 1],
      [5, 0, 18, 1],
      [23, -5, 4, 2],
      [26, -7, 4, 1],
      [25, -6, 3, 2],
      [10, -10, 10, 1],
      [11, -9, 2, 5],
      [17, -9, 2, 5],
      [14, -20, 1, 11],
    ])
      c.fillRect(a, b, w, h);
    c.fillStyle = "#ff5682";
    for (const [a, b, w, h] of [
      [9, -17, 5, 3],
      [10, -19, 4, 2],
      [8, -16, 6, 2],
      [7, -15, 3, 1],
    ])
      c.fillRect(a, b, w, h);
    c.fillStyle = "#e6386a";
    c.fillRect(8, -15, 6, 1);
    c.fillStyle = "#9cc9d8";
    c.fillRect(13, -9, 1, 3);
    c.fillRect(16, -9, 1, 3);
    c.restore();
  }

  fish(x, y, s, dir = 1, glow = false) {
    const c = this.ctx;
    c.save();
    c.translate(x, y);
    c.scale(dir * s, s);
    c.fillStyle = glow ? "#0b515e" : "#031522";
    c.beginPath();
    c.ellipse(0, 0, 8, 3.5, 0, 0, Math.PI * 2);
    c.fill();
    c.beginPath();
    c.moveTo(-7, 0);
    c.lineTo(-14, -4);
    c.lineTo(-14, 4);
    c.closePath();
    c.fill();
    if (glow) {
      c.fillStyle = "#52cdd6";
      c.fillRect(4, -1, 1, 1);
    }
    c.restore();
  }

  bubble(x, y, r, alpha = 0.5) {
    const c = this.ctx;
    c.strokeStyle = `rgba(173,218,238,${alpha})`;
    c.lineWidth = 1;
    c.beginPath();
    c.arc(x, y, r, 0, Math.PI * 2);
    c.stroke();
    if (r > 4) {
      c.strokeStyle = `rgba(224,247,255,${alpha * 0.7})`;
      c.beginPath();
      c.arc(x - 1, y - 1, r - 2, Math.PI, Math.PI * 1.5);
      c.stroke();
    }
  }

  draw() {
    if (!this.w || !this.h) return;
    const c = this.ctx,
      w = this.w,
      h = this.h,
      t = this.time,
      l = this.layout(),
      sea = l.height / 2 - this.cameraDepth * 2,
      worldY = (d) => l.height / 2 + (d - this.cameraDepth) * 2;
    c.fillStyle = "#050a14";
    c.fillRect(0, 0, w, h);
    if (sea > 0) {
      const sky = c.createLinearGradient(0, sea - 620, 0, sea);
      sky.addColorStop(0, "#81cbe8");
      sky.addColorStop(0.6, "#a8dcef");
      sky.addColorStop(1, "#f1f9ff");
      c.fillStyle = sky;
      c.fillRect(0, 0, w, sea + 8);
      if (sea < 520 && this.cameraDepth < 0) {
        // Niedriges Feld: Sonne und Wolken stehen tiefer und sind kleiner.
        const s = l.mobile ? 1 : 1.5,
          sunX = w * 0.79,
          sunY = sea - 151 * s;
        c.fillStyle = "#ffdf85";
        c.fillRect(sunX, sunY, 38 * s, 38 * s);
        c.fillStyle = "#ffeaa7";
        c.fillRect(sunX - 4 * s, sunY + 8 * s, 46 * s, 22 * s);
        this.cloud(w * 0.1, sea - 147 * s, 6.5 * s);
        this.cloud(w * 0.54, sea - 140 * s, 3.5 * s);
        this.cloud(w * 0.36, sea - 105 * s, 4 * s);
        this.cloud(w * -0.06, sea - 100 * s, 3 * s);
        this.cloud(w * 0.86, sea - 110 * s, 5 * s);
      } else {
        const sy = sea - 600,
          sunX = w * 0.84,
          sunY = sy + 80;
        c.fillStyle = "#ffdf85";
        c.fillRect(sunX, sunY, 128, 128);
        c.fillStyle = "#ffeaa7";
        c.fillRect(sunX - 8, sunY + 12, 144, 104);
        this.cloud(w * 0.1, sy + 20, 24);
        this.cloud(w * 0.54, sy + 40, 13);
        this.cloud(w * 0.36, sy + 205, 17);
        this.cloud(-120, sy + 215, 12);
        this.cloud(w * 0.85, sy + 230, 16);
      }
      this.boat(w * 0.25, sea + 3, w / 288);
    }
    for (let y = Math.max(0, Math.floor(sea) - 3); y < h; y += 6) {
      const d = Math.max(0, this.cameraDepth + (y - l.height / 2) / 2);
      const color = colorAt(d);
      c.fillStyle = `rgb(${color.join(",")})`;
      c.fillRect(0, y, w, 7);
    }
    if (sea > -10 && sea < h + 10) {
      c.fillStyle = "#1d5580";
      c.beginPath();
      c.moveTo(0, sea + 8);
      for (let x = 0; x <= w + 12; x += 12)
        c.lineTo(x, sea + Math.sin(x * 0.011 + t * 0.7) * 3 + Math.sin(x * 0.024 - t * 0.3) * 2);
      c.lineTo(w, sea + 14);
      c.lineTo(0, sea + 14);
      c.fill();
    }
    this.scenery.draw(c, w, h, worldY);
    for (let i = 0; i < (this.reduced ? 65 : 220); i++) {
      const x = seed(i + 91) * w,
        yy = (((seed(i + 331) * h + t * (1 + seed(i) * 4) + this.cameraDepth * 0.35) % h) + h) % h;
      if (yy < sea) continue;
      c.fillStyle = `rgba(190,224,248,${0.08 + seed(i + 2) * 0.26})`;
      c.fillRect(x, yy, seed(i + 20) > 0.8 ? 2 : 1, seed(i + 20) > 0.8 ? 2 : 1);
    }
    for (let i = 0; i < (l.mobile ? 14 : 26); i++) {
      const d =
          i < (l.mobile ? 5 : 10) ? 75 + seed(i + 7) * 45 : this.cameraDepth + (seed(i + 7) - 0.5) * 400,
        yy = worldY(d);
      if (yy < sea + 20 || yy < -20 || yy > h + 20) continue;
      const direction = i % 2 ? 1 : -1,
        x =
          ((((seed(i + 32) * w + t * (4 + seed(i + 40) * 13) * direction) % (w + 60)) + w + 60) % (w + 60)) -
          30;
      this.fish(x, yy, 0.6 + seed(i + 9) * 0.8, direction, this.cameraDepth > 600 && i % 7 === 0);
    }
    this.seaLife(worldY, l);
    if (this.cameraDepth > 3200) {
      const floorY = worldY(7000);
      c.fillStyle = "#09192b";
      c.beginPath();
      c.moveTo(0, floorY);
      for (let x = 0; x <= w + 20; x += 12)
        c.lineTo(x, floorY + Math.sin(x * 0.014) * 30 + Math.sin(x * 0.045) * 9);
      c.lineTo(w, h);
      c.lineTo(0, h);
      c.fill();
    }
    const rulerX = w - 14;
    c.lineWidth = 1.5;
    c.strokeStyle = "#7d93b88c";
    c.fillStyle = "#7d93b8e6";
    c.font = "13px VT323";
    c.textAlign = "right";
    c.beginPath();
    c.moveTo(rulerX, Math.max(0, sea));
    c.lineTo(rulerX, l.height);
    c.stroke();
    const minD = Math.max(0, Math.floor((this.cameraDepth - l.height / 4) / 10) * 10),
      maxD = this.cameraDepth + l.height / 4;
    for (let d = minD; d <= maxD; d += 10) {
      const yy = worldY(d);
      if (yy < 0 || yy > l.height) continue;
      const size = d % 100 === 0 ? 16 : d % 50 === 0 ? 10 : 5;
      c.beginPath();
      c.moveTo(rulerX - size, yy);
      c.lineTo(rulerX, yy);
      c.stroke();
      if (d % 100 === 0 && (!this.label || Math.abs(yy - worldY(this.target)) > 14))
        c.fillText(d === 0 ? "0 m" : `−${d.toLocaleString("de-DE")} m`, rulerX - size - 5, yy + 4);
    }
    if (this.label && !["intro", "done"].includes(this.phase)) {
      const yy = worldY(this.target);
      if (yy > 0 && yy < l.height) {
        c.fillStyle = "#ff5d8f";
        c.beginPath();
        c.moveTo(rulerX + 4, yy);
        c.lineTo(rulerX + 12, yy - 5);
        c.lineTo(rulerX + 12, yy + 5);
        c.fill();
        c.strokeStyle = "#ff5d8f";
        c.beginPath();
        c.moveTo(rulerX - 20, yy);
        c.lineTo(rulerX + 4, yy);
        c.stroke();
        c.fillText(this.label, rulerX - 24, yy + 4);
      }
    }
    c.font = `${l.mobile ? 13 : 17}px VT323`;
    c.fillStyle = this.phase === "plunge" ? "#7d93b8d9" : "#7d93b81a";
    for (const [d, text, side] of landmarks) {
      const yy = worldY(d);
      if (yy < 90 || yy > l.height - 100) continue;
      if (["intro", "done"].includes(this.phase)) continue;
      c.textAlign = side === "L" ? "left" : "right";
      c.fillText(
        side === "L" ? `── ${text}` : `${text} ──`,
        side === "L" ? w * 0.05 : w - 96,
        yy,
      );
    }
    c.textAlign = "left";
    if (this.fx && (this.phase === "plunge" || (this.phase === "landed" && this.fx.tier === "krillion")))
      this.drawEffect(l);
    for (const p of this.particles) {
      c.globalAlpha = p.life;
      if (p.bubble) this.bubble(p.x, p.y, p.r || 2, p.life * 0.65);
      else {
        c.fillStyle = p.color;
        c.fillRect(p.x, p.y, 3, 4);
      }
    }
    c.globalAlpha = 1;
    const introTop = this.ui.intro.offsetTop || l.height - 190,
      fadeTop = this.phase === "intro" ? introTop - 14 : l.height - 85,
      fade = c.createLinearGradient(0, fadeTop, 0, this.phase === "intro" ? fadeTop + 85 : l.height + 40);
    fade.addColorStop(0, "#050a1400");
    fade.addColorStop(0.35, "#050a14de");
    fade.addColorStop(1, "#050a14");
    c.fillStyle = fade;
    c.fillRect(0, fadeTop, w, h - fadeTop + 2);   // der Canvas ist bis zu 1 px höher als das Feld
    for (let i = 0; i < (this.reduced ? 3 : 10); i++) {
      const x = seed(i + 741) * w + Math.sin(t * 0.3 + i) * 10,
        yy = h - ((t * 16 + seed(i + 94) * h) % (h * 0.9));
      if (yy > sea) this.bubble(x, yy, 2 + (i % 3), 0.38);
    }
    this.place(worldY, sea, l);
  }

  // Schiebt mit, was als HTML-Element im Wasser steht.
  place(worldY, sea, l) {
    const { hero, card, ladder, landing, mascot } = this.ui,
      w = this.w,
      h = this.h;
    // Im niedrigen Feld bliebe vom Schriftzug sonst nur der untere Teil.
    hero.style.top = (this.phase === "intro" ? Math.max(12, sea - 336) : sea - 336) + "px";
    hero.style.opacity = ["intro", "done"].includes(this.phase)
      ? "1"
      : this.phase === "answering"
        ? String(clamp((sea - 175) / 360, 0, 1))
        : "0";
    if (["answering", "plunge"].includes(this.phase)) card.style.top = worldY(this.roundBase || 0) + "px";
    if (this.phase === "plunge") {
      for (const line of ladder.children) {
        line.style.top = worldY((this.fx?.startDepth || 0) + Number(line.dataset.score) * 10) + "px";
      }
    }
    if (this.phase === "landed") {
      landing.style.top =
        clamp(worldY(this.target) - 190, 72, Math.max(72, l.height - 86 - landing.offsetHeight)) + "px";
    }
    const target =
      this.phase === "intro"
        ? l.mobile
          ? { x: w * 0.8, y: sea - 6 }
          : { x: Math.min(w - 44, w / 2 + 356), y: sea + 95 }
        : this.phase === "done"
          ? l.mobile
            ? { x: w / 2, y: 32 }
            : { x: Math.min(w - 44, w / 2 + 310), y: l.height * 0.16 }
          : this.phase === "landed"
            ? { x: l.mobile ? 46 : Math.max(40, w / 2 - 346), y: l.mobile ? l.height - 52 : l.height * 0.3 }
            : this.phase === "plunge"
              ? { x: Math.min(l.center + 95, w - 44), y: l.height / 2 - 74 }
              : { x: 48, y: Math.max(l.height - 168, card.offsetTop + card.offsetHeight + 40) };
    const follow = 1 - Math.exp(-2.6 * (this.dt || 0.016));
    this.mx = mix(this.mx * w, target.x, follow) / w;
    this.my = mix(this.my * h, target.y, follow) / h;
    mascot.style.left = this.mx * w - 32 + "px";   // 64 px groß, siehe krillion.css
    mascot.style.top = this.my * h - 32 + "px";
  }

  seaLife(worldY, l) {
    const c = this.ctx,
      t = this.time,
      w = this.w;
    const y = worldY(800);
    if (y > -100 && y < this.h + 100)
      for (let i = 0; i < 22; i++) {
        c.fillStyle = `rgba(77,227,255,${0.22 + 0.18 * Math.sin(t * 3 + i)})`;
        c.beginPath();
        c.arc(w * (0.12 + i * 0.034), y + Math.sin(t * 0.7 + i * 0.55) * 22, 2.2, 0, Math.PI * 2);
        c.fill();
      }
    const eyeY = worldY(980);
    if (eyeY > -100 && eyeY < this.h + 100)
      for (let i = 0; i < 6; i++) {
        const x = ((t * 14 + i * 110) % (w + 200)) - 100,
          yy = eyeY + Math.sin(t + i * 2) * 20 + i * 8;
        this.fish(x, yy, 0.6, -1);
        c.fillStyle = `rgba(232,241,255,${0.25 + 0.25 * Math.sin(t * 5 + i)})`;
        c.fillRect(x - 1, yy - 1, 2, 2);
      }
    const wreckY = worldY(3800);
    if (wreckY > -160 && wreckY < this.h + 160) {
      c.save();
      c.translate(w * 0.5, wreckY);
      c.rotate(0.06);
      c.fillStyle = "#040912df";
      c.fillRect(-108, -8, 137, 22);
      c.beginPath();
      c.moveTo(-108, -8);
      c.lineTo(-132, 14);
      c.lineTo(-108, 14);
      c.fill();
      for (let i = 0; i < 3; i++) c.fillRect(-92 + i * 34, -22, 8, 14);
      c.fillRect(58, -4, 60, 18);
      c.restore();
    }
    const sparkY = worldY(4400);
    if (sparkY > -80 && sparkY < this.h + 80)
      for (let i = 0; i < 8; i++) {
        c.fillStyle = `rgba(255,93,143,${0.15 + 0.2 * Math.sin(t * 4 + i * 3)})`;
        c.fillRect(
          w * (0.05 + i * 0.13) + Math.sin(t * 0.8 + i * 2) * 14,
          sparkY + Math.sin(t * 1.3 + i) * 18 + (i % 3) * 10,
          2,
          2,
        );
      }
  }

  drawEffect(l) {
    const c = this.ctx,
      t = this.time,
      p = this.fx.progress,
      x = l.center,
      landed = this.phase === "landed",
      y = l.height / 2 - 60,
      tier = this.fx.tier,
      scatter = landed
        ? clamp((performance.now() - (this.goldLandAt || performance.now()) - 1000) / 1500, 0, 1)
        : 0;
    if (tier === "deepcut") {
      const g = c.createRadialGradient(x, y, 66, x, y, 330);
      g.addColorStop(0, "#02040a00");
      g.addColorStop(0.55, "#02040ab8");
      g.addColorStop(1, "#02040af5");
      c.fillStyle = g;
      c.fillRect(0, 0, this.w, this.h);
    }
    if (tier === "rare") {
      for (let i = 0; i < 9; i++) {
        const xx = x + Math.sin(i * 4 + t) * 55,
          yy = y + Math.cos(i * 3 + t) * 35,
          r = 30 + seed(i) * 50;
        const g = c.createRadialGradient(xx, yy, 0, xx, yy, r);
        g.addColorStop(0, "#3c040ed0");
        g.addColorStop(1, "#14000600");
        c.fillStyle = g;
        c.fillRect(xx - r, yy - r, r * 2, r * 2);
      }
    }
    if (tier === "tooclever" && this.sprites.tooclever.complete) {
      for (let i = 0; i < 11; i++) {
        const direction = i % 2 ? 1 : -1,
          progress = clamp(p * 2 - i * 0.07, 0, 1),
          xx = mix(direction > 0 ? -70 : this.w + 70, direction > 0 ? this.w + 70 : -70, progress),
          yy = l.height * 0.42 + (seed(i + 8) - 0.5) * 260;
        c.save();
        c.translate(xx, yy);
        c.scale(-direction, 1);
        c.rotate(Math.sin(t + i) * 0.2);
        c.drawImage(this.sprites.tooclever, -27, -27, 54, 54);
        c.restore();
      }
    }
    if (!landed) {
      const glow = c.createRadialGradient(x, y - 32, 6, x, y - 32, 80);
      glow.addColorStop(0, "#4de3ff24");
      glow.addColorStop(1, "#4de3ff00");
      c.fillStyle = glow;
      c.fillRect(x - 80, y - 112, 160, 160);
    }
    if (tier === "schooler" && this.sprites.schooler.complete) {
      for (const [dx, dy] of [
        [-64, -26],
        [-88, 10],
        [64, -18],
        [88, 18],
        [-40, 34],
        [44, 38],
      ]) {
        c.save();
        c.translate(x + dx, y + dy + Math.sin(t * 4 + dx) * 6);
        c.scale(dx > 0 ? -1 : 1, 1);
        c.drawImage(this.sprites.schooler, -16, -16, 32, 32);
        c.restore();
      }
    }
    if (tier === "krillion" && this.sprites.krill.complete) {
      for (let i = 0; i < 18; i++) {
        const angle = t * (i % 2 ? 1 : -1) + i * 2.4,
          r = (30 + seed(i) * 48) * (landed ? 0.62 : 1) * (1 + scatter * 7),
          xx = x + Math.cos(angle) * r * 1.12,
          yy = y + Math.sin(angle) * r * 0.62,
          size = 15 + seed(i + 3) * 13;
        c.save();
        c.globalAlpha = Math.max(0, 0.92 - scatter * 1.15);
        c.translate(xx, yy);
        c.scale(-Math.sin(angle) * (i % 2 ? 1 : -1) > 0 ? -1 : 1, 1);
        c.drawImage(this.sprites.krill, -size / 2, -size / 2, size, size);
        c.restore();
      }
    }
    for (let i = 0; i < (landed ? 24 : 18); i++) {
      const yy = y - ((seed(i + 62) * 180 + t * (landed ? 38 : 24)) % 180),
        xx = x + Math.sin(i * 3 + t) * 30;
      this.bubble(xx, yy, 1.5 + seed(i) * 3, landed ? 0.35 : 0.5);
    }
  }
}
