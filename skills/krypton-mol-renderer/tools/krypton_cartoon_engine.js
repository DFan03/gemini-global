/*!
 * KryptonCartoonViewer (Kr #36) — Zero-CDN PyMOL-Style Cartoon 3D Molecular Engine
 * 100% API-compatible with Stage-1 and Stage-2 ProteinViewer3D callers.
 */
(function (root) {
  "use strict";

  // -------------------- Vector & Matrix Utilities (NaN-safe) --------------------
  function vecSub(a, b) { return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]; }
  function vecAdd(a, b) { return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]; }
  function vecScale(a, s) { return [a[0] * s, a[1] * s, a[2] * s]; }
  function vecDot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
  function vecCross(a, b) {
    return [
      a[1] * b[2] - a[2] * b[1],
      a[2] * b[0] - a[0] * b[2],
      a[0] * b[1] - a[1] * b[0],
    ];
  }
  function vecLen(a) { return Math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2]); }
  function vecDist(a, b) {
    const dx = a[0] - b[0], dy = a[1] - b[1], dz = a[2] - b[2];
    return Math.sqrt(dx * dx + dy * dy + dz * dz);
  }
  function safeNorm(v, fallback) {
    const len = vecLen(v);
    if (!Number.isFinite(len) || len < 1e-5) {
      return fallback ? fallback.slice() : [0, 0, 1];
    }
    return [v[0] / len, v[1] / len, v[2] / len];
  }
  function anyPerp(u) {
    const ref = Math.abs(u[0]) < 0.8 ? [1, 0, 0] : [0, 1, 0];
    return safeNorm(vecCross(u, ref), [0, 1, 0]);
  }
  function matMul(A, B) {
    const C = [[0, 0, 0], [0, 0, 0], [0, 0, 0]];
    for (let i = 0; i < 3; i++) {
      for (let j = 0; j < 3; j++) {
        C[i][j] = A[i][0] * B[0][j] + A[i][1] * B[1][j] + A[i][2] * B[2][j];
      }
    }
    return C;
  }
  function rotY(a) {
    const c = Math.cos(a), s = Math.sin(a);
    return [[c, 0, s], [0, 1, 0], [-s, 0, c]];
  }
  function rotX(a) {
    const c = Math.cos(a), s = Math.sin(a);
    return [[1, 0, 0], [0, c, -s], [0, s, c]];
  }
  function rotVec(R, v) {
    return [
      R[0][0] * v[0] + R[0][1] * v[1] + R[0][2] * v[2],
      R[1][0] * v[0] + R[1][1] * v[1] + R[1][2] * v[2],
      R[2][0] * v[0] + R[2][1] * v[1] + R[2][2] * v[2],
    ];
  }
  function centroidOf(pts) {
    if (!pts || !pts.length) return [0, 0, 0];
    let x = 0, y = 0, z = 0;
    for (let i = 0; i < pts.length; i++) {
      x += pts[i][0]; y += pts[i][1]; z += pts[i][2];
    }
    return [x / pts.length, y / pts.length, z / pts.length];
  }

  // -------------------- Color & Studio Lighting Helpers --------------------
  function hexToRgb(hex) {
    const h = String(hex || "#4da3ff").replace("#", "");
    if (h.length === 3) {
      return [
        parseInt(h[0] + h[0], 16),
        parseInt(h[1] + h[1], 16),
        parseInt(h[2] + h[2], 16),
      ];
    }
    return [
      parseInt(h.slice(0, 2), 16) || 0,
      parseInt(h.slice(2, 4), 16) || 0,
      parseInt(h.slice(4, 6), 16) || 0,
    ];
  }
  function clampByte(v) { return Math.max(0, Math.min(255, Math.round(v))); }
  function rgbStr(rgb, alpha) {
    if (alpha !== undefined && alpha < 0.999) {
      return "rgba(" + clampByte(rgb[0]) + "," + clampByte(rgb[1]) + "," + clampByte(rgb[2]) + "," + alpha.toFixed(3) + ")";
    }
    return "rgb(" + clampByte(rgb[0]) + "," + clampByte(rgb[1]) + "," + clampByte(rgb[2]) + ")";
  }
  function mixRgb(a, b, t) {
    return [
      a[0] + (b[0] - a[0]) * t,
      a[1] + (b[1] - a[1]) * t,
      a[2] + (b[2] - a[2]) * t,
    ];
  }
  function desaturateWarm(rgb, dark) {
    const lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2];
    const warmGrey = dark ? [lum * 0.65 + 22, lum * 0.62 + 20, lum * 0.58 + 18]
                          : [lum * 0.58 + 38, lum * 0.55 + 34, lum * 0.51 + 30];
    return mixRgb(rgb, warmGrey, 0.68);
  }

  const LIGHT_DIR = safeNorm([-0.38, 0.58, 0.72], [0, 0, 1]);
  const VIEW_DIR = [0, 0, 1];
  const HALF_DIR = safeNorm(vecAdd(LIGHT_DIR, VIEW_DIR), [0, 0, 1]);

  function shadeSurface(baseRgb, nCam, isInnerHelix, dark) {
    const n = nCam[2] < 0 ? [-nCam[0], -nCam[1], -nCam[2]] : nCam;
    const ndotl = Math.max(0, vecDot(n, LIGHT_DIR));
    const ndoth = Math.max(0, vecDot(n, HALF_DIR));
    if (isInnerHelix) {
      const innerBase = desaturateWarm(baseRgb, dark);
      const diff = 0.34 + 0.52 * ndotl;
      return [innerBase[0] * diff, innerBase[1] * diff, innerBase[2] * diff];
    }
    const ambient = dark ? 0.38 : 0.40;
    const diffuse = 0.62 * ndotl;
    const spec = 0.38 * Math.pow(ndoth, 22);
    const factor = ambient + diffuse;
    return [
      baseRgb[0] * factor + 255 * spec,
      baseRgb[1] * factor + 255 * spec,
      baseRgb[2] * factor + 255 * spec,
    ];
  }

  // -------------------- Secondary Structure Inference (C-alpha) --------------------
  function angleDeg(a, b, c) {
    const u = safeNorm(vecSub(a, b), [1, 0, 0]);
    const v = safeNorm(vecSub(c, b), [1, 0, 0]);
    const d = Math.max(-1, Math.min(1, vecDot(u, v)));
    return (Math.acos(d) * 180) / Math.PI;
  }

  function inferSecondaryStructure(pts) {
    const n = pts ? pts.length : 0;
    if (n === 0) return [];
    if (n < 3) return new Array(n).fill("L");
    const raw = new Array(n).fill("L");
    for (let i = 0; i < n; i++) {
      const d13Prev = i >= 2 ? vecDist(pts[i - 2], pts[i]) : null;
      let d13Mid = (i >= 1 && i + 1 < n) ? vecDist(pts[i - 1], pts[i + 1]) : null;
      const d13Next = i + 2 < n ? vecDist(pts[i], pts[i + 2]) : null;
      if (i >= 1 && vecDist(pts[i - 1], pts[i]) > 4.8) d13Mid = null;
      if (i + 1 < n && vecDist(pts[i], pts[i + 1]) > 4.8) d13Mid = null;

      const d14s = [];
      if (i >= 3) d14s.push(vecDist(pts[i - 3], pts[i]));
      if (i >= 2 && i + 1 < n) d14s.push(vecDist(pts[i - 2], pts[i + 1]));
      if (i >= 1 && i + 2 < n) d14s.push(vecDist(pts[i - 1], pts[i + 2]));
      if (i + 3 < n) d14s.push(vecDist(pts[i], pts[i + 3]));

      const d13s = [];
      if (d13Prev !== null) d13s.push(d13Prev);
      if (d13Mid !== null) d13s.push(d13Mid);
      if (d13Next !== null) d13s.push(d13Next);

      const ang = (i >= 1 && i + 1 < n) ? angleDeg(pts[i - 1], pts[i], pts[i + 1]) : null;

      let isH = false;
      if (d13Mid !== null && d14s.length) {
        let min14 = d14s[0], sum14 = 0;
        for (let k = 0; k < d14s.length; k++) {
          if (d14s[k] < min14) min14 = d14s[k];
          sum14 += d14s[k];
        }
        const avg14 = sum14 / d14s.length;
        if (d13Mid >= 4.7 && d13Mid <= 6.0 && min14 <= 6.0 && avg14 <= 6.4 && (ang === null || (ang >= 75 && ang <= 108))) {
          isH = true;
        }
      } else if (d13s.length && d14s.length) {
        const avg13 = d13s.reduce((a, b) => a + b, 0) / d13s.length;
        const min14 = Math.min.apply(null, d14s);
        if (avg13 >= 4.7 && avg13 <= 5.95 && min14 <= 5.8) isH = true;
      }

      let isS = false;
      if (!isH) {
        const max14 = d14s.length ? Math.max.apply(null, d14s) : 99;
        const max13 = d13s.length ? Math.max.apply(null, d13s) : 0;
        if (d13Mid !== null && d13Mid >= 6.15 && (ang === null || ang >= 106) && (!d14s.length || max14 >= 8.2)) {
          isS = true;
        } else if (d13s.length && max13 >= 6.2 && d14s.length && max14 >= 8.5 && (ang === null || ang >= 105)) {
          isS = true;
        }
      }
      raw[i] = isH ? "H" : (isS ? "S" : "L");
    }

    // Bridge 1-residue loop gaps inside identical H/S and prune runs < 3
    const res = raw.slice();
    for (let i = 1; i < n - 1; i++) {
      if (res[i] === "L" && res[i - 1] === res[i + 1] && (res[i - 1] === "H" || res[i - 1] === "S")) {
        res[i] = res[i - 1];
      }
    }
    let i = 0;
    while (i < n) {
      let j = i;
      while (j < n && res[j] === res[i]) j++;
      if ((res[i] === "H" || res[i] === "S") && (j - i) < 3) {
        for (let k = i; k < j; k++) res[k] = "L";
      }
      i = j;
    }
    return res;
  }

  // -------------------- SNFG 6-Membered Pyranose Ring Detection --------------------
  const SNFG_COLORS = {
    NAG: "#2e6fd9",
    NDG: "#2e6fd9",
    MAN: "#2aa85b",
    BMA: "#2aa85b",
    FUC: "#e03e3e",
    FUL: "#e03e3e",
    GAL: "#f0b429",
    GLA: "#f0b429",
    SIA: "#a855f7",
    NEU: "#a855f7",
    HEX: "#d97706",
  };

  function detectPyranoseRings(glycanAtoms, glycanBonds) {
    const n = glycanAtoms ? glycanAtoms.length : 0;
    if (n < 6 || !glycanBonds || !glycanBonds.length) return [];
    const adj = Array.from({ length: n }, () => []);
    for (let b = 0; b < glycanBonds.length; b++) {
      const i = glycanBonds[b][0], j = glycanBonds[b][1];
      if (i >= 0 && i < n && j >= 0 && j < n && i !== j) {
        if (adj[i].indexOf(j) === -1) adj[i].push(j);
        if (adj[j].indexOf(i) === -1) adj[j].push(i);
      }
    }

    const seen = new Set();
    const rawRings = [];
    for (let start = 0; start < n; start++) {
      const path = [start];
      function dfs(curr) {
        if (path.length === 6) {
          if (adj[curr].indexOf(start) !== -1) {
            const key = path.slice().sort((a, b) => a - b).join(",");
            if (!seen.has(key)) {
              seen.add(key);
              rawRings.push(path.slice()); // Already in cyclic bond order!
            }
          }
          return;
        }
        const nbs = adj[curr];
        for (let k = 0; k < nbs.length; k++) {
          const nxt = nbs[k];
          if (nxt > start && path.indexOf(nxt) === -1) {
            path.push(nxt);
            dfs(nxt);
            path.pop();
          }
        }
      }
      dfs(start);
    }

    // Keep true pyranoses (5 C + 1 O)
    const pyranoses = [];
    for (let r = 0; r < rawRings.length; r++) {
      const cyc = rawRings[r];
      let cCnt = 0, oCnt = 0;
      for (let k = 0; k < 6; k++) {
        const el = String(glycanAtoms[cyc[k]][3] || "").toUpperCase();
        if (el === "C") cCnt++;
        else if (el === "O") oCnt++;
      }
      if (cCnt === 5 && oCnt === 1) pyranoses.push(cyc);
    }
    if (!pyranoses.length) return [];

    // Ring adjacency graph (depth <= 3 via glycosidic oxygen/C6 bridges)
    const atomToRing = new Map();
    for (let ri = 0; ri < pyranoses.length; ri++) {
      for (let k = 0; k < 6; k++) atomToRing.set(pyranoses[ri][k], ri);
    }
    const ringAdj = Array.from({ length: pyranoses.length }, () => new Set());
    for (let ri = 0; ri < pyranoses.length; ri++) {
      const cyc = pyranoses[ri];
      const vis = new Set(cyc);
      const queue = cyc.map(a => [a, 0]);
      let head = 0;
      while (head < queue.length) {
        const [u, d] = queue[head++];
        if (d >= 3) continue;
        const nbs = adj[u];
        for (let k = 0; k < nbs.length; k++) {
          const v = nbs[k];
          if (atomToRing.has(v) && atomToRing.get(v) !== ri) {
            ringAdj[ri].add(atomToRing.get(v));
          } else if (!vis.has(v)) {
            vis.add(v);
            queue.push([v, d + 1]);
          }
        }
      }
    }

    const prelim = pyranoses.map(cyc => {
      for (let k = 0; k < 6; k++) {
        const atom = glycanAtoms[cyc[k]];
        if (atom.length >= 6 && atom[5]) {
          const cand = String(atom[5]).toUpperCase();
          if (SNFG_COLORS[cand]) return cand;
        }
      }
      const cycSet = new Set(cyc);
      let hasN = false;
      const cExos = [];
      for (let k = 0; k < 6; k++) {
        const nbs = adj[cyc[k]];
        for (let m = 0; m < nbs.length; m++) {
          const nb = nbs[m];
          if (cycSet.has(nb)) continue;
          const el = String(glycanAtoms[nb][3] || "").toUpperCase();
          if (el === "N") hasN = true;
          else if (el === "C") cExos.push(nb);
        }
      }
      if (hasN) return "NAG";
      let c6HasO = false;
      for (let c = 0; c < cExos.length; c++) {
        const nbs = adj[cExos[c]];
        for (let m = 0; m < nbs.length; m++) {
          const nb = nbs[m];
          if (!cycSet.has(nb) && String(glycanAtoms[nb][3] || "").toUpperCase() === "O") {
            c6HasO = true;
          }
        }
      }
      if (cExos.length && !c6HasO) return "FUC";
      return "HEX";
    });

    return pyranoses.map((cyc, ri) => {
      let ccd = prelim[ri];
      if (ccd === "HEX") {
        const nbs = Array.from(ringAdj[ri]);
        if (nbs.length === 1 && prelim[nbs[0]] === "NAG") {
          const nagAtom = glycanAtoms[pyranoses[nbs[0]][0]];
          const nagRes = (nagAtom.length >= 5 && nagAtom[4] !== undefined) ? Number(nagAtom[4]) : nbs[0];
          ccd = nagRes >= 2 ? "GAL" : "BMA";
        } else {
          ccd = "MAN";
        }
      }
      const firstAtom = glycanAtoms[cyc[0]];
      const resIdx = (firstAtom.length >= 5 && firstAtom[4] !== undefined) ? firstAtom[4] : ri;
      return {
        indices: cyc,
        ccd: ccd,
        color: SNFG_COLORS[ccd] || SNFG_COLORS.HEX,
        res_idx: resIdx,
      };
    });
  }

  // -------------------- Catmull-Rom Spline & Ribbon Geometry --------------------
  function catmullRomPoint(p0, p1, p2, p3, t) {
    const t2 = t * t, t3 = t2 * t;
    return [
      0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3),
      0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3),
      0.5 * ((2 * p1[2]) + (-p0[2] + p2[2]) * t + (2 * p0[2] - 5 * p1[2] + 4 * p2[2] - p3[2]) * t2 + (-p0[2] + 3 * p1[2] - 3 * p2[2] + p3[2]) * t3),
    ];
  }

  function catmullRomTangent(p0, p1, p2, p3, t) {
    const t2 = t * t;
    return [
      0.5 * ((-p0[0] + p2[0]) + 2 * (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t + 3 * (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t2),
      0.5 * ((-p0[1] + p2[1]) + 2 * (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t + 3 * (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t2),
      0.5 * ((-p0[2] + p2[2]) + 2 * (2 * p0[2] - 5 * p1[2] + 4 * p2[2] - p3[2]) * t + 3 * (-p0[2] + 3 * p1[2] - 3 * p2[2] + p3[2]) * t2),
    ];
  }

  function sampleSpline(ctrlPts, subdiv, startIdx, endIdx, smoothStrand) {
    const m = ctrlPts.length;
    if (m < 2) return [];
    const pts = ctrlPts.map(p => [p[0], p[1], p[2]]);
    if (smoothStrand && m >= 3) {
      const smoothed = pts.map(p => p.slice());
      for (let i = Math.max(1, startIdx); i <= Math.min(m - 2, endIdx); i++) {
        smoothed[i] = [
          0.22 * pts[i - 1][0] + 0.56 * pts[i][0] + 0.22 * pts[i + 1][0],
          0.22 * pts[i - 1][1] + 0.56 * pts[i][1] + 0.22 * pts[i + 1][1],
          0.22 * pts[i - 1][2] + 0.56 * pts[i][2] + 0.22 * pts[i + 1][2],
        ];
      }
      for (let i = 0; i < m; i++) pts[i] = smoothed[i];
    }

    const out = [];
    for (let i = startIdx; i < endIdx; i++) {
      const p0 = pts[Math.max(0, i - 1)];
      const p1 = pts[i];
      const p2 = pts[Math.min(m - 1, i + 1)];
      const p3 = pts[Math.min(m - 1, i + 2)];
      const steps = (i === endIdx - 1) ? subdiv : subdiv;
      const limit = (i === endIdx - 1) ? subdiv + 1 : subdiv;
      for (let s = 0; s < limit; s++) {
        const t = s / steps;
        const pos = catmullRomPoint(p0, p1, p2, p3, t);
        const tan = safeNorm(catmullRomTangent(p0, p1, p2, p3, t), safeNorm(vecSub(p2, p1), [1, 0, 0]));
        out.push({ pos: pos, tan: tan, idxFloat: i + t });
      }
    }
    return out;
  }

  // -------------------- KryptonCartoonViewer Class --------------------
  function KryptonCartoonViewer(canvasIdOrEl, opts) {
    opts = opts || {};
    if (typeof canvasIdOrEl === "string" && typeof document !== "undefined") {
      this.canvas = document.getElementById(canvasIdOrEl);
    } else {
      this.canvas = canvasIdOrEl || null;
    }
    this.ctx = (this.canvas && typeof this.canvas.getContext === "function") ? this.canvas.getContext("2d") : null;
    this.slideIndex = opts.slideIndex;
    this._explicitHasGlycan = opts.hasGlycan;
    this.hasGlycan = opts.hasGlycan !== undefined ? Boolean(opts.hasGlycan) : false;
    this.focusMode = opts.focusMode || "global";
    this.renderMode = opts.renderMode === "tube" ? "tube" : "cartoon";
    this.glycanStyle = opts.glycanStyle === "amber" ? "amber" : "snfg";
    this.showCtld = opts.showCtld !== undefined ? Boolean(opts.showCtld) : true;
    this.showGlycan = opts.showGlycan !== undefined ? Boolean(opts.showGlycan) : true;
    this.showSticks = opts.showSticks !== undefined ? Boolean(opts.showSticks) : true;
    const hbOpt = opts.showHbonds !== undefined ? opts.showHbonds : opts.showGlyHb;
    this.showHbonds = hbOpt !== undefined ? Boolean(hbOpt) : true;
    this.showGlyHb = this.showHbonds;
    this.showClash = opts.showClash !== undefined ? Boolean(opts.showClash) : true;
    this.autoSpin = opts.autoSpin !== undefined ? Boolean(opts.autoSpin) : false;
    this.bgFill = opts.bgFill !== undefined ? opts.bgFill : null;
    this.isVisible = typeof opts.isVisible === "function" ? opts.isVisible : null;
    this.structKey = opts.structKey || "";
    this.isDecoy767 = Boolean(opts.isDecoy767);
    this.isCHis = Boolean(opts.isCHis);

    this.struct = null;
    this._cache = null;
    this.zoom = this.focusMode === "pocket" ? 1.42 : 1.0;
    this.rot = matMul(rotX(-0.2), rotY(0.45));
    this.center = [0, 0, 0];
    this.baseRadius = 26;
    this.w = (this.canvas && this.canvas.width) ? this.canvas.width : 0;
    this.h = (this.canvas && this.canvas.height) ? this.canvas.height : 0;
    this.dragging = false;
    this.lx = 0;
    this.ly = 0;
    this.rafId = null;

    if (this.canvas && typeof this.canvas.addEventListener === "function") {
      this._bind();
    }
  }

  KryptonCartoonViewer.prototype._bind = function () {
    const self = this, c = this.canvas;
    const win = typeof window !== "undefined" ? window : null;
    const onDown = function (e) {
      self.dragging = true;
      self.lx = e.clientX;
      self.ly = e.clientY;
    };
    const onMove = function (e) {
      if (!self.dragging) return;
      const dx = e.clientX - self.lx, dy = e.clientY - self.ly;
      self.lx = e.clientX;
      self.ly = e.clientY;
      self.rot = matMul(rotY(dx * 0.009), matMul(rotX(dy * 0.009), self.rot));
      self.render();
    };
    const onUp = function () { self.dragging = false; };
    c.addEventListener("mousedown", onDown);
    if (win) {
      win.addEventListener("mousemove", onMove);
      win.addEventListener("mouseup", onUp);
    }
    c.addEventListener("wheel", function (e) {
      if (e.preventDefault) e.preventDefault();
      self.zoom = Math.max(0.45, Math.min(4.8, self.zoom * (e.deltaY < 0 ? 1.11 : 0.90)));
      self.render();
    }, { passive: false });
  };

  KryptonCartoonViewer.prototype._prepareCache = function () {
    const s = this.struct;
    if (!s) { this._cache = null; return; }
    const caA = s.ca_a || [];
    const caB = s.ca_b || [];

    // Resolve Chain A residues (auto-infer SS if items only carry domain labels)
    let hasExplicitSsA = false;
    for (let i = 0; i < caA.length; i++) {
      const a = caA[i];
      if (a.length >= 7 && (a[6] === "H" || a[6] === "S" || a[6] === "E" || a[6] === "L")) {
        hasExplicitSsA = true;
        break;
      }
      if (a.length === 5 && (a[4] === "H" || a[4] === "S" || a[4] === "E")) {
        hasExplicitSsA = true;
        break;
      }
    }
    const inferredA = hasExplicitSsA ? null : inferSecondaryStructure(caA);
    const resA = caA.map((a, idx) => {
      let dom = "S4";
      let ss = inferredA ? inferredA[idx] : "L";
      if (a.length >= 7) {
        dom = String(a[5] || "S4").toUpperCase();
        ss = String(a[6] || ss).toUpperCase();
      } else if (a.length === 6) {
        const tag = String(a[5] || "S4").toUpperCase();
        if (tag === "H" || tag === "S" || tag === "E" || tag === "L") ss = tag;
        else dom = tag;
      } else if (a.length === 5) {
        const tag = String(a[4] || "S4").toUpperCase();
        if (tag === "H" || tag === "S" || tag === "E" || tag === "L") ss = tag;
        else dom = tag;
      }
      if (ss === "E") ss = "S";
      return { x: a[0], y: a[1], z: a[2], resnum: a[3], dom: dom, ss: ss };
    });

    // Resolve Chain B residues
    const rawSsB = caB.map(b => {
      const tag = String(b.length >= 6 ? b[5] : (b[4] || "L")).toUpperCase();
      return tag === "E" ? "S" : ((tag === "H" || tag === "S" || tag === "L") ? tag : "L");
    });
    const hasNonLoopB = rawSsB.some(x => x === "H" || x === "S");
    const inferredB = hasNonLoopB ? rawSsB : inferSecondaryStructure(caB);
    const resB = caB.map((b, idx) => ({
      x: b[0],
      y: b[1],
      z: b[2],
      resnum: b[3],
      dom: "BINDER",
      ss: inferredB[idx] || "L",
    }));

    // SNFG pyranose rings
    let rings = [];
    if (s.glycan_rings && s.glycan_rings.length) {
      rings = s.glycan_rings.map(r => ({
        indices: r.indices || [],
        ccd: String(r.ccd || "HEX").toUpperCase(),
        color: r.color || SNFG_COLORS[String(r.ccd || "HEX").toUpperCase()] || SNFG_COLORS.HEX,
        res_idx: r.res_idx,
      }));
    } else if (s.glycan_atoms && s.glycan_atoms.length && s.glycan_bonds && s.glycan_bonds.length) {
      rings = detectPyranoseRings(s.glycan_atoms, s.glycan_bonds);
    }

    this._cache = { resA: resA, resB: resB, rings: rings };
  };

  KryptonCartoonViewer.prototype.load = function (s, opts) {
    opts = opts || {};
    this.struct = s || null;
    if (opts.focusMode !== undefined) this.focusMode = opts.focusMode;
    if (opts.renderMode !== undefined) this.renderMode = opts.renderMode === "tube" ? "tube" : "cartoon";
    if (opts.glycanStyle !== undefined) this.glycanStyle = opts.glycanStyle === "amber" ? "amber" : "snfg";
    if (opts.structKey !== undefined) this.structKey = opts.structKey;
    if (opts.isDecoy767 !== undefined) this.isDecoy767 = Boolean(opts.isDecoy767);
    if (opts.isCHis !== undefined) this.isCHis = Boolean(opts.isCHis);
    if (this._explicitHasGlycan === undefined) {
      this.hasGlycan = Boolean(s && s.glycan_atoms && s.glycan_atoms.length > 0);
    }
    if (!this.struct) { this._cache = null; return; }
    this._prepareCache();
    this.computeFraming();
    if (!opts.keepRot) {
      this.rot = matMul(rotX(-0.18), rotY(0.42));
    }
    if (this.canvas && this.canvas.parentElement) {
      this.resizeAndRender();
    } else {
      if ((!this.w || !this.h) && this.canvas) {
        this.w = this.canvas.clientWidth || this.canvas.width || 620;
        this.h = this.canvas.clientHeight || this.canvas.height || 480;
      }
      this.render();
    }
    this.ensureLoop();
  };

  KryptonCartoonViewer.prototype.loadStruct = function (s, opts) {
    return this.load(s, opts);
  };

  KryptonCartoonViewer.prototype.setFocus = function (mode) {
    this.focusMode = mode === "pocket" ? "pocket" : "global";
    this.computeFraming();
    this.render();
  };

  KryptonCartoonViewer.prototype.toggle = function (prop, value) {
    if (prop === "renderMode") {
      this.renderMode = value !== undefined ? (value === "tube" ? "tube" : "cartoon") : (this.renderMode === "cartoon" ? "tube" : "cartoon");
    } else if (prop === "glycanStyle") {
      this.glycanStyle = value !== undefined ? (value === "amber" ? "amber" : "snfg") : (this.glycanStyle === "snfg" ? "amber" : "snfg");
    } else if (prop === "focusMode") {
      this.focusMode = value !== undefined ? value : (this.focusMode === "pocket" ? "global" : "pocket");
    } else {
      const next = value !== undefined ? Boolean(value) : !this[prop];
      this[prop] = next;
      if (prop === "showGlyHb") this.showHbonds = next;
      if (prop === "showHbonds") this.showGlyHb = next;
    }
    if (prop === "showCtld" || prop === "showGlycan" || prop === "focusMode") {
      this.computeFraming();
    }
    if (prop === "autoSpin") this.ensureLoop();
    this.render();
    return this[prop];
  };

  KryptonCartoonViewer.prototype.reset = function (opts) {
    opts = opts || {};
    if (opts.focusMode !== undefined) this.focusMode = opts.focusMode;
    this.rot = matMul(rotX(-0.18), rotY(0.42));
    this.computeFraming();
    this.render();
  };

  KryptonCartoonViewer.prototype.computeFraming = function () {
    const s = this.struct;
    if (!s) return;
    let pts = [];
    const caA = s.ca_a || [], caB = s.ca_b || [], n624 = s.n624 || [], gly = s.glycan_atoms || [];
    if (this.hasGlycan && this.focusMode === "pocket") {
      pts = n624.concat(gly);
      const gc = centroidOf(pts);
      for (let i = 0; i < caB.length; i++) {
        const dx = caB[i][0] - gc[0], dy = caB[i][1] - gc[1], dz = caB[i][2] - gc[2];
        if (dx * dx + dy * dy + dz * dz < 280) pts.push(caB[i]);
      }
      for (let i = 0; i < caA.length; i++) {
        const dom = String(caA[i].length >= 6 ? caA[i][5] : (caA[i][4] || "S4")).toUpperCase();
        if (dom === "S4") pts.push(caA[i]);
      }
      this.zoom = 1.42;
    } else {
      for (let i = 0; i < caA.length; i++) {
        const dom = String(caA[i].length >= 6 ? caA[i][5] : (caA[i][4] || "S4")).toUpperCase();
        if (!this.hasGlycan || this.showCtld || dom === "S4") pts.push(caA[i]);
      }
      pts = pts.concat(caB);
      if (this.hasGlycan && this.showGlycan) pts = pts.concat(gly);
      this.zoom = 1.0;
    }
    if (!pts.length) pts = caB.concat(caA);
    if (!pts.length) pts = [[0, 0, 0]];
    this.center = centroidOf(pts);
    let maxR = 14;
    for (let i = 0; i < pts.length; i++) {
      const dx = pts[i][0] - this.center[0];
      const dy = pts[i][1] - this.center[1];
      const dz = pts[i][2] - this.center[2];
      const r = Math.sqrt(dx * dx + dy * dy + dz * dz);
      if (r > maxR) maxR = r;
    }
    this.baseRadius = maxR * 1.08;
  };

  KryptonCartoonViewer.prototype.projectCam = function (x, y, z) {
    const rx = x - this.center[0], ry = y - this.center[1], rz = z - this.center[2];
    const R = this.rot;
    return [
      R[0][0] * rx + R[0][1] * ry + R[0][2] * rz,
      R[1][0] * rx + R[1][1] * ry + R[1][2] * rz,
      R[2][0] * rx + R[2][1] * ry + R[2][2] * rz,
    ];
  };

  KryptonCartoonViewer.prototype.projectScreen = function (camPt, w, h, scale) {
    const vx = camPt[0], vy = camPt[1], vz = camPt[2];
    const fov = Math.max(this.baseRadius * 4.4, 20);
    const persp = fov / Math.max(fov - vz * 0.52, this.baseRadius * 1.2, 8);
    return [w * 0.5 + vx * scale * persp, h * 0.5 - vy * scale * persp, vz, persp];
  };

  KryptonCartoonViewer.prototype.project = function (x, y, z, w, h, scale) {
    const cam = this.projectCam(x, y, z);
    return this.projectScreen(cam, w, h, scale);
  };

  KryptonCartoonViewer.prototype.resizeAndRender = function () {
    if (!this.canvas || !this.ctx) return;
    let rw = 0, rh = 0;
    if (this.canvas.parentElement && typeof this.canvas.parentElement.getBoundingClientRect === "function") {
      const rect = this.canvas.parentElement.getBoundingClientRect();
      rw = rect.width;
      rh = rect.height;
    }
    if (rw < 20 || rh < 20) {
      rw = this.canvas.clientWidth || this.w || 620;
      rh = this.canvas.clientHeight || this.h || 480;
    }
    if (rw < 20 || rh < 20) return;
    const dpr = Math.min((typeof window !== "undefined" && window.devicePixelRatio) || 1, 2);
    this.canvas.width = Math.round(rw * dpr);
    this.canvas.height = Math.round(rh * dpr);
    if (typeof this.ctx.setTransform === "function") {
      this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }
    this.w = rw;
    this.h = rh;
    this.render();
  };

  // -------------------- Cartoon Chain Primitive Builder --------------------
  KryptonCartoonViewer.prototype._chainColorHex = function (res, isChainB, dark) {
    if (isChainB) {
      if (this.isCHis && res.resnum > 99) return "#8b5cf6";
      if (res.ss === "H") return dark ? "#4da3ff" : "#1e5aa8";
      if (res.ss === "S") return dark ? "#60a5fa" : "#2563eb";
      return dark ? "#7cb8ff" : "#4b83c9";
    }
    if (this.isDecoy767 || this.structKey === "prob_decoy_n767") {
      return dark ? "#2dd4bf" : "#0d9488";
    }
    if (res.dom === "S4") return dark ? "#48bb78" : "#2d7a47";
    if (res.dom === "LINK" || res.dom === "NECK") return dark ? "#94a3b8" : "#8093a8";
    return dark ? "#7f95b0" : "#5c7c8a";
  };

  KryptonCartoonViewer.prototype._buildChainCartoon = function (residues, isChainB, dark, w, h, scale, prims) {
    if (!residues || residues.length < 2) return;
    const self = this;
    const subdiv = 5;

    // Split into contiguous backbone segments (CA-CA <= 5.0 A and |dRes| <= 2)
    const segments = [];
    let cur = [residues[0]];
    for (let i = 1; i < residues.length; i++) {
      const a = residues[i - 1], b = residues[i];
      const dx = a.x - b.x, dy = a.y - b.y, dz = a.z - b.z;
      const d2 = dx * dx + dy * dy + dz * dz;
      const dRes = (typeof a.resnum === "number" && typeof b.resnum === "number") ? Math.abs(b.resnum - a.resnum) : 1;
      if (d2 > 25.0 || dRes > 3) {
        if (cur.length >= 2) segments.push(cur);
        cur = [b];
      } else {
        cur.push(b);
      }
    }
    if (cur.length >= 2) segments.push(cur);

    for (let si = 0; si < segments.length; si++) {
      const seg = segments[si];
      const m = seg.length;

      // Partition segment into contiguous SS runs
      const runs = [];
      let rStart = 0;
      while (rStart < m) {
        let rEnd = rStart;
        while (rEnd + 1 < m && seg[rEnd + 1].ss === seg[rStart].ss) rEnd++;
        runs.push({ ss: seg[rStart].ss, start: rStart, end: rEnd });
        rStart = rEnd + 1;
      }

      const rawPts = seg.map(r => [r.x, r.y, r.z]);

      // Build seamless midpoint-anchored control points for each run
      for (let ri = 0; ri < runs.length; ri++) {
        const run = runs[ri];
        const ss = run.ss;
        const colorHex = self._chainColorHex(seg[Math.floor((run.start + run.end) * 0.5)], isChainB, dark);
        const baseRgb = hexToRgb(colorHex);

        // Include midpoint anchors to adjacent runs so junctions have 0 gaps
        const ctrl = [];
        let sIdx = 0;
        if (run.start > 0) {
          if (run.start >= 2) ctrl.push(rawPts[run.start - 2]);
          const midStart = vecScale(vecAdd(rawPts[run.start - 1], rawPts[run.start]), 0.5);
          ctrl.push(midStart);
          sIdx = ctrl.length - 1;
        }
        for (let i = run.start; i <= run.end; i++) ctrl.push(rawPts[i]);
        let eIdx = ctrl.length - 1;
        if (run.end < m - 1) {
          const midEnd = vecScale(vecAdd(rawPts[run.end], rawPts[run.end + 1]), 0.5);
          ctrl.push(midEnd);
          eIdx = ctrl.length - 1;
          if (run.end + 1 < m) ctrl.push(rawPts[run.end + 1]);
        }
        if (ctrl.length < 2) continue;

        const samples = sampleSpline(ctrl, subdiv, sIdx, eIdx, ss === "S");
        if (samples.length < 2) continue;

        if (ss === "L" || this.renderMode === "tube") {
          const radiusA = this.renderMode === "tube"
            ? (isChainB ? (ss === "L" ? 0.42 : 0.56) : (seg[run.start].dom === "S4" ? 0.52 : 0.36))
            : 0.42;
          for (let k = 0; k < samples.length - 1; k++) {
            const p1 = self.project(samples[k].pos[0], samples[k].pos[1], samples[k].pos[2], w, h, scale);
            const p2 = self.project(samples[k + 1].pos[0], samples[k + 1].pos[1], samples[k + 1].pos[2], w, h, scale);
            if (!Number.isFinite(p1[0]) || !Number.isFinite(p2[0])) continue;
            const perspMid = (p1[3] + p2[3]) * 0.5;
            const pxW = Math.max(1.4, radiusA * 2.0 * scale * perspMid);
            // Compute local shaded cylinder color
            const tCam = safeNorm(rotVec(self.rot, vecSub(samples[k + 1].pos, samples[k].pos)), [1, 0, 0]);
            const nFake = safeNorm([ -tCam[1] * 0.3, tCam[0] * 0.3, 0.9 ], [0, 0, 1]);
            const litRgb = shadeSurface(baseRgb, nFake, false, dark);
            prims.push({
              kind: "tube",
              z: (p1[2] + p2[2]) * 0.5,
              x1: p1[0], y1: p1[1],
              x2: p2[0], y2: p2[1],
              col: rgbStr(litRgb),
              hiCol: rgbStr(mixRgb(litRgb, [255, 255, 255], 0.38)),
              width: pxW,
            });
          }
          continue;
        }

        // Compute smooth orthonormal ribbon width vectors B_k and outward normals N_k
        const K = samples.length;
        const normals = new Array(K);
        const binorms = new Array(K);

        if (ss === "H") {
          // Outward radial normal from local helix axis M_i = 0.5*(P_{i-1}+P_{i+1})
          const ctrlRadial = ctrl.map((p, idx) => {
            const prev = ctrl[Math.max(0, idx - 1)];
            const next = ctrl[Math.min(ctrl.length - 1, idx + 1)];
            const mid = vecScale(vecAdd(prev, next), 0.5);
            return safeNorm(vecSub(p, mid), [0, 1, 0]);
          });
          for (let k = 0; k < K; k++) {
            const f = Math.max(0, Math.min(ctrl.length - 1.0001, samples[k].idxFloat));
            const i0 = Math.floor(f), frac = f - i0;
            const rInterp = vecAdd(vecScale(ctrlRadial[i0], 1 - frac), vecScale(ctrlRadial[Math.min(ctrl.length - 1, i0 + 1)], frac));
            const tan = samples[k].tan;
            const rOrtho = vecSub(rInterp, vecScale(tan, vecDot(rInterp, tan)));
            const nVec = safeNorm(rOrtho, k > 0 ? normals[k - 1] : anyPerp(tan));
            normals[k] = nVec;
            let bVec = safeNorm(vecCross(tan, nVec), anyPerp(tan));
            if (k > 0 && vecDot(bVec, binorms[k - 1]) < 0) {
              // Preserve continuity only if radial normal degenerated
              if (vecLen(rOrtho) < 0.15) bVec = vecScale(binorms[k - 1], -1);
            }
            binorms[k] = bVec;
          }
        } else {
          // Beta-sheet ("S"): estimate consistent strand sheet normal from alternating Ca pleat
          let sheetN = [0, 0, 0];
          for (let i = 1; i < ctrl.length - 1; i++) {
            const pleat = vecSub(vecScale(vecAdd(ctrl[i - 1], ctrl[i + 1]), 0.5), ctrl[i]);
            const sign = (i % 2 === 0) ? 1 : -1;
            sheetN = vecAdd(sheetN, vecScale(pleat, sign));
          }
          if (vecLen(sheetN) < 1e-3) {
            sheetN = anyPerp(samples[0].tan);
          } else {
            sheetN = safeNorm(sheetN, [0, 1, 0]);
          }
          let prevB = safeNorm(vecCross(samples[0].tan, sheetN), anyPerp(samples[0].tan));
          for (let k = 0; k < K; k++) {
            const tan = samples[k].tan;
            let bVec = vecSub(prevB, vecScale(tan, vecDot(prevB, tan)));
            bVec = safeNorm(bVec, anyPerp(tan));
            if (k > 0 && vecDot(bVec, binorms[k - 1]) < 0) bVec = vecScale(bVec, -1);
            binorms[k] = bVec;
            normals[k] = safeNorm(vecCross(bVec, tan), sheetN);
            prevB = bVec;
          }
        }

        // Width profile along ribbon (A)
        const halfWs = new Array(K);
        if (ss === "H") {
          for (let k = 0; k < K; k++) halfWs[k] = 1.05; // ~2.1 A wide helical ribbon
        } else {
          const headSteps = Math.min(Math.max(3, Math.round(subdiv * 1.3)), Math.max(2, K - 2));
          const barbStart = K - 1 - headSteps;
          for (let k = 0; k < K; k++) {
            if (k < barbStart) {
              halfWs[k] = 0.95; // ~1.9 A beta strand
            } else {
              const u = (k - barbStart) / Math.max(1, headSteps);
              halfWs[k] = 1.48 * (1 - u) + 0.075 * u; // Flares out at barb, tapers to 0.15 A tip
            }
          }
        }

        // Emit 3D ribbon quads (and arrowhead shoulder transition)
        const headStepsS = ss === "S" ? Math.min(Math.max(3, Math.round(subdiv * 1.3)), Math.max(2, K - 2)) : 0;
        const barbIdx = K - 1 - headStepsS;

        const leftCam = new Array(K);
        const rightCam = new Array(K);
        const leftScr = new Array(K);
        const rightScr = new Array(K);

        for (let k = 0; k < K; k++) {
          const hw = halfWs[k];
          const pL = vecSub(samples[k].pos, vecScale(binorms[k], hw));
          const pR = vecAdd(samples[k].pos, vecScale(binorms[k], hw));
          leftCam[k] = self.projectCam(pL[0], pL[1], pL[2]);
          rightCam[k] = self.projectCam(pR[0], pR[1], pR[2]);
          leftScr[k] = self.projectScreen(leftCam[k], w, h, scale);
          rightScr[k] = self.projectScreen(rightCam[k], w, h, scale);
        }

        for (let k = 0; k < K - 1; k++) {
          const l0c = leftCam[k], r0c = rightCam[k], l0s = leftScr[k], r0s = rightScr[k];
          let l1c = leftCam[k + 1], r1c = rightCam[k + 1], l1s = leftScr[k + 1], r1s = rightScr[k + 1];

          // At the barb junction (k === barbIdx - 1), end the strand body at 0.95 A so the arrowhead shoulder flares cleanly
          if (ss === "S" && k === barbIdx - 1 && barbIdx > 0) {
            const pBarbL = vecSub(samples[k + 1].pos, vecScale(binorms[k + 1], 0.95));
            const pBarbR = vecAdd(samples[k + 1].pos, vecScale(binorms[k + 1], 0.95));
            l1c = self.projectCam(pBarbL[0], pBarbL[1], pBarbL[2]);
            r1c = self.projectCam(pBarbR[0], pBarbR[1], pBarbR[2]);
            l1s = self.projectScreen(l1c, w, h, scale);
            r1s = self.projectScreen(r1c, w, h, scale);
          }

          if (!Number.isFinite(l0s[0]) || !Number.isFinite(r0s[0]) || !Number.isFinite(l1s[0]) || !Number.isFinite(r1s[0])) {
            continue;
          }

          // Camera-space outward face normal
          let faceN = safeNorm(vecCross(vecSub(r0c, l0c), vecSub(l1c, l0c)), [0, 0, 1]);
          const outRef = safeNorm(rotVec(self.rot, vecAdd(normals[k], normals[k + 1])), [0, 0, 1]);
          if (vecDot(faceN, outRef) < 0) faceN = vecScale(faceN, -1);

          const isInnerHelix = (ss === "H") && (faceN[2] < 0);
          const lit = shadeSurface(baseRgb, faceN, isInnerHelix, dark);
          const zMid = (l0c[2] + r0c[2] + l1c[2] + r1c[2]) * 0.25;
          const isArrowTip = (ss === "S" && k === K - 2);

          if (isArrowTip) {
            const tipX = (l1s[0] + r1s[0]) * 0.5;
            const tipY = (l1s[1] + r1s[1]) * 0.5;
            prims.push({
              kind: "tri",
              z: zMid,
              pts: [[l0s[0], l0s[1]], [r0s[0], r0s[1]], [tipX, tipY]],
              col: rgbStr(lit),
              edgeCol: dark ? "rgba(15,23,42,0.58)" : "rgba(15,23,42,0.45)",
              edgeW: 0.55,
            });
          } else {
            prims.push({
              kind: "quad",
              z: zMid,
              pts: [[l0s[0], l0s[1]], [r0s[0], r0s[1]], [r1s[0], r1s[1]], [l1s[0], l1s[1]]],
              col: rgbStr(lit),
              edgeCol: dark ? "rgba(15,23,42,0.50)" : "rgba(15,23,42,0.38)",
              edgeW: 0.55,
              outlineRails: true,
              outlineBarb: (ss === "S" && k === barbIdx),
            });
          }
        }
      }
    }
  };

  // -------------------- Main Render Loop (Full Painter's Depth Sort) --------------------
  KryptonCartoonViewer.prototype.render = function () {
    if (!this.ctx || !this.struct || !this.w || !this.h) return;
    const ctx = this.ctx, w = this.w, h = this.h, s = this.struct;
    let dark = false;
    if (typeof document !== "undefined" && document.documentElement) {
      const rootTheme = document.documentElement.getAttribute("data-theme");
      const sysDark = typeof window !== "undefined" && window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
      dark = rootTheme === "dark" || (!rootTheme && sysDark);
    }

    if (this.bgFill) {
      ctx.fillStyle = typeof this.bgFill === "string" ? this.bgFill : (dark ? "#131922" : "#f4f6fa");
      ctx.fillRect(0, 0, w, h);
    } else {
      ctx.clearRect(0, 0, w, h);
    }

    if (!this._cache) this._prepareCache();
    const cache = this._cache;
    const scale = (Math.min(w, h) * 0.42 * this.zoom) / Math.max(this.baseRadius, 1);
    const prims = [];

    // 1. Target Chain A (cartoon or tube, respecting showCtld filter)
    const visResA = [];
    for (let i = 0; i < cache.resA.length; i++) {
      const r = cache.resA[i];
      if (this.hasGlycan && !this.showCtld && r.dom !== "S4") continue;
      visResA.push(r);
    }
    this._buildChainCartoon(visResA, false, dark, w, h, scale, prims);

    // 2. Binder Chain B
    this._buildChainCartoon(cache.resB, true, dark, w, h, scale, prims);

    // Optional C-His6 tip badge (Stage-2 chis variant)
    if (this.isCHis && cache.resB.length) {
      const lastB = cache.resB[cache.resB.length - 1];
      const tip = this.project(lastB.x, lastB.y, lastB.z, w, h, scale);
      if (Number.isFinite(tip[0])) {
        prims.push({
          kind: "label", z: tip[2] + 3.5, x: tip[0] - 24, y: tip[1] - 17, w: 48, h: 15,
          bg: "rgba(139,92,246,0.92)", text: "C-His6", tx: tip[0], ty: tip[1] - 6, align: "center",
        });
      }
    }

    // 3. Stage-1 Interface Sticks
    if (this.showSticks && s.if_sticks) {
      for (let i = 0; i < s.if_sticks.length; i++) {
        const st = s.if_sticks[i];
        const p1 = this.project(st[0], st[1], st[2], w, h, scale);
        const p2 = this.project(st[3], st[4], st[5], w, h, scale);
        if (!Number.isFinite(p1[0]) || !Number.isFinite(p2[0])) continue;
        const ch = String(st[6] || "B").toUpperCase(), el2 = String(st[8] || "C").toUpperCase();
        let col = ch === "A" ? (dark ? "#52b788" : "#3a8f56") : (dark ? "#74b9ff" : "#3b76c4");
        if (el2 === "O") col = "#e05656";
        else if (el2 === "N") col = "#4c8bf5";
        prims.push({ kind: "stick", z: (p1[2] + p2[2]) * 0.5, x1: p1[0], y1: p1[1], x2: p2[0], y2: p2[1], col: col, width: 1.6 });
      }
    }

    // 4. Glycan Sticks + SNFG Pyranose Ring Shading
    let qG = [];
    if (this.hasGlycan && this.showGlycan && s.glycan_atoms && s.glycan_atoms.length) {
      const isSnfg = this.glycanStyle === "snfg";
      for (let i = 0; i < (s.glycan_link || []).length; i++) {
        const seg = s.glycan_link[i];
        const a = this.project(seg[0], seg[1], seg[2], w, h, scale);
        const b = this.project(seg[3], seg[4], seg[5], w, h, scale);
        if (!Number.isFinite(a[0]) || !Number.isFinite(b[0])) continue;
        prims.push({ kind: "stick", z: (a[2] + b[2]) * 0.5 + 1.0, x1: a[0], y1: a[1], x2: b[0], y2: b[1], col: isSnfg ? "#94a3b8" : "#b45309", width: 2.8 * a[3] });
      }

      const camG = s.glycan_atoms.map(pt => this.projectCam(pt[0], pt[1], pt[2]));
      qG = s.glycan_atoms.map((pt, idx) => [pt, this.projectScreen(camG[idx], w, h, scale), camG[idx]]);

      // Map atom index -> SNFG ring color for ring-tinted bonds
      const atomRingCol = new Map();
      for (let ri = 0; ri < cache.rings.length; ri++) {
        const r = cache.rings[ri];
        for (let k = 0; k < r.indices.length; k++) atomRingCol.set(r.indices[k], r.color);
      }

      // SNFG 6-membered shaded sugar ring hexagons
      if (isSnfg && cache.rings.length) {
        for (let ri = 0; ri < cache.rings.length; ri++) {
          const ring = cache.rings[ri];
          const idxs = ring.indices;
          if (idxs.length < 5) continue;
          const scrPts = [];
          let zSum = 0, valid = true;
          for (let k = 0; k < idxs.length; k++) {
            const entry = qG[idxs[k]];
            if (!entry || !Number.isFinite(entry[1][0])) { valid = false; break; }
            scrPts.push([entry[1][0], entry[1][1]]);
            zSum += entry[1][2];
          }
          if (!valid) continue;
          const c0 = camG[idxs[0]], c2 = camG[idxs[2]], c4 = camG[idxs[4]], c1 = camG[idxs[1]];
          const rNorm = safeNorm(vecCross(vecSub(c2, c0), vecSub(c4, c1)), [0, 0, 1]);
          const baseRgb = hexToRgb(ring.color);
          const litRgb = shadeSurface(baseRgb, rNorm, false, dark);
          const tiltAlpha = 0.52 + 0.16 * Math.abs(rNorm[2]);
          prims.push({
            kind: "ring",
            z: (zSum / idxs.length) + 0.95,
            pts: scrPts,
            col: rgbStr(litRgb, tiltAlpha),
            edgeCol: ring.color,
          });
        }
      }

      // Glycan covalent stick bonds
      for (let b = 0; b < (s.glycan_bonds || []).length; b++) {
        const pair = s.glycan_bonds[b];
        const e1 = qG[pair[0]], e2 = qG[pair[1]];
        if (!e1 || !e2) continue;
        const p1 = e1[1], p2 = e2[1];
        if (!Number.isFinite(p1[0]) || !Number.isFinite(p2[0])) continue;
        const rc = isSnfg ? (atomRingCol.get(pair[0]) || atomRingCol.get(pair[1]) || "#cbd5e1") : "#d97706";
        prims.push({
          kind: "stick",
          z: (p1[2] + p2[2]) * 0.5 + 1.05,
          x1: p1[0], y1: p1[1], x2: p2[0], y2: p2[1],
          col: isSnfg ? rgbStr(mixRgb(hexToRgb(rc), dark ? [226, 232, 240] : [51, 65, 85], 0.35)) : "#d97706",
          width: 2.3 * p1[3],
        });
      }

      // Glycan O/N heteroatom spheres
      for (let i = 0; i < qG.length; i++) {
        const pt = qG[i][0], q = qG[i][1];
        if (!Number.isFinite(q[0])) continue;
        if (pt[3] === "O" || pt[3] === "N") {
          prims.push({ kind: "atom", z: q[2] + 1.25, x: q[0], y: q[1], r: 3.1 * q[3], col: pt[3] === "O" ? "#dc2626" : "#2563eb" });
        }
      }

      if (qG.length) {
        const mid = qG[Math.floor(qG.length * 0.55)][1];
        const gLbl = (s.meta && s.meta.glycoform) ? s.meta.glycoform : "A3G0F";
        if (Number.isFinite(mid[0])) {
          prims.push({
            kind: "label", z: mid[2] + 4.0, x: mid[0] - 24, y: mid[1] - 17, w: 48, h: 16,
            bg: isSnfg ? "rgba(46,111,217,0.92)" : "#d97706", text: gLbl, tx: mid[0], ty: mid[1] - 5, align: "center",
          });
        }
      }
    }

    // 5. Hydrogen Bonds
    if ((this.showHbonds || this.showGlyHb) && s.hbonds) {
      for (let i = 0; i < s.hbonds.length; i++) {
        const hb = s.hbonds[i];
        if (hb.length >= 7 && hb[6] > 3.55) continue;
        const p1 = this.project(hb[0], hb[1], hb[2], w, h, scale);
        const p2 = this.project(hb[3], hb[4], hb[5], w, h, scale);
        if (!Number.isFinite(p1[0]) || !Number.isFinite(p2[0])) continue;
        const isGly = hb.length >= 8 && hb[7] === "gly";
        const col = this.hasGlycan ? (isGly ? "#16a34a" : "#06b6d4") : "#eab308";
        prims.push({ kind: "dash", z: (p1[2] + p2[2]) * 0.5 + 1.6, x1: p1[0], y1: p1[1], x2: p2[0], y2: p2[1], col: col, width: isGly ? 2.3 : 1.9 });
      }
    }

    // 6. Clashes (dashed red + contact halo)
    if (this.showClash && s.clashes) {
      for (let i = 0; i < s.clashes.length; i++) {
        const cl = s.clashes[i];
        const a = this.project(cl[0], cl[1], cl[2], w, h, scale);
        const b = this.project(cl[3], cl[4], cl[5], w, h, scale);
        if (!Number.isFinite(a[0]) || !Number.isFinite(b[0])) continue;
        prims.push({ kind: "clash", z: (a[2] + b[2]) * 0.5 + 2.8, x1: a[0], y1: a[1], x2: b[0], y2: b[1] });
      }
    }

    // 7. Anchor Asn624 / Asn767 sidechain sticks & spheres
    const projN = (s.n624 || []).map(pt => [pt, this.project(pt[0], pt[1], pt[2], w, h, scale)]);
    for (let i = 0; i < (s.n624_bonds || []).length; i++) {
      const pair = s.n624_bonds[i];
      if (!projN[pair[0]] || !projN[pair[1]]) continue;
      const p1 = projN[pair[0]][1], p2 = projN[pair[1]][1];
      if (!Number.isFinite(p1[0]) || !Number.isFinite(p2[0])) continue;
      prims.push({ kind: "stick", z: (p1[2] + p2[2]) * 0.5 + 0.85, x1: p1[0], y1: p1[1], x2: p2[0], y2: p2[1], col: "#d63031", width: 3.2 });
    }
    for (let i = 0; i < projN.length; i++) {
      const pt = projN[i][0], p = projN[i][1];
      if (!Number.isFinite(p[0])) continue;
      const el = String(pt[3] || "");
      const col = el === "N" ? "#2563eb" : (el === "O" ? "#ef4444" : "#d63031");
      prims.push({ kind: "atom", z: p[2] + 1.05, x: p[0], y: p[1], r: 4.1 * p[3], col: col });
    }
    if (projN.length) {
      const nScr = projN.map(x => x[1]);
      const c = centroidOf(nScr);
      const nLbl = (this.isDecoy767 || this.structKey === "prob_decoy_n767") ? "N767" : "N624";
      if (Number.isFinite(c[0])) {
        prims.push({
          kind: "label", z: c[2] + 3.8, x: c[0] + 10, y: c[1] - 26, w: 42, h: 17,
          bg: "#d63031", text: nLbl, tx: c[0] + 31, ty: c[1] - 13, align: "center",
        });
      }
    }

    // 8. Full Painter's Back-to-Front Depth Sort & Draw
    prims.sort((a, b) => a.z - b.z);
    const zSpan = Math.max(this.baseRadius * 2.0, 1);

    for (let i = 0; i < prims.length; i++) {
      const pr = prims[i];
      const depthAlpha = Math.max(0.42, Math.min(1.0, 0.78 + (pr.z / zSpan) * 0.42));
      ctx.globalAlpha = depthAlpha;

      if (pr.kind === "quad" || pr.kind === "tri") {
        const pts = pr.pts;
        ctx.fillStyle = pr.col;
        ctx.beginPath();
        ctx.moveTo(pts[0][0], pts[0][1]);
        for (let k = 1; k < pts.length; k++) ctx.lineTo(pts[k][0], pts[k][1]);
        ctx.closePath();
        ctx.fill();
        if (pr.edgeCol) {
          ctx.strokeStyle = pr.edgeCol;
          ctx.lineWidth = pr.edgeW || 0.55;
          if (pr.outlineRails && pts.length === 4) {
            ctx.beginPath();
            ctx.moveTo(pts[1][0], pts[1][1]); ctx.lineTo(pts[2][0], pts[2][1]);
            ctx.moveTo(pts[3][0], pts[3][1]); ctx.lineTo(pts[0][0], pts[0][1]);
            if (pr.outlineBarb) {
              ctx.moveTo(pts[0][0], pts[0][1]); ctx.lineTo(pts[1][0], pts[1][1]);
            }
            ctx.stroke();
          } else {
            ctx.stroke();
          }
        }
      } else if (pr.kind === "ring") {
        const pts = pr.pts;
        ctx.save();
        ctx.globalAlpha = Math.min(1.0, depthAlpha * 0.96);
        ctx.fillStyle = pr.col;
        ctx.beginPath();
        ctx.moveTo(pts[0][0], pts[0][1]);
        for (let k = 1; k < pts.length; k++) ctx.lineTo(pts[k][0], pts[k][1]);
        ctx.closePath();
        ctx.fill();
        ctx.strokeStyle = pr.edgeCol;
        ctx.lineWidth = 1.25;
        ctx.stroke();
        ctx.restore();
      } else if (pr.kind === "tube") {
        ctx.lineCap = "round";
        ctx.strokeStyle = dark ? "rgba(0,0,0,0.42)" : "rgba(15,23,42,0.22)";
        ctx.lineWidth = pr.width + 1.1;
        ctx.beginPath(); ctx.moveTo(pr.x1, pr.y1); ctx.lineTo(pr.x2, pr.y2); ctx.stroke();
        ctx.strokeStyle = pr.col;
        ctx.lineWidth = pr.width;
        ctx.beginPath(); ctx.moveTo(pr.x1, pr.y1); ctx.lineTo(pr.x2, pr.y2); ctx.stroke();
        if (pr.hiCol && pr.width > 2.4) {
          ctx.strokeStyle = pr.hiCol;
          ctx.lineWidth = Math.max(0.7, pr.width * 0.28);
          ctx.beginPath(); ctx.moveTo(pr.x1, pr.y1); ctx.lineTo(pr.x2, pr.y2); ctx.stroke();
        }
      } else if (pr.kind === "stick") {
        ctx.lineCap = "round";
        ctx.strokeStyle = pr.col;
        ctx.lineWidth = pr.width;
        ctx.beginPath(); ctx.moveTo(pr.x1, pr.y1); ctx.lineTo(pr.x2, pr.y2); ctx.stroke();
      } else if (pr.kind === "atom") {
        ctx.fillStyle = pr.col;
        ctx.beginPath();
        ctx.arc(pr.x, pr.y, Math.max(2.0, pr.r), 0, Math.PI * 2);
        ctx.fill();
      } else if (pr.kind === "dash") {
        ctx.save();
        ctx.globalAlpha = 0.96;
        ctx.strokeStyle = pr.col;
        ctx.lineWidth = pr.width;
        ctx.setLineDash([4, 3]);
        ctx.beginPath(); ctx.moveTo(pr.x1, pr.y1); ctx.lineTo(pr.x2, pr.y2); ctx.stroke();
        ctx.restore();
      } else if (pr.kind === "clash") {
        ctx.save();
        ctx.globalAlpha = 0.96;
        ctx.strokeStyle = "#dc2626";
        ctx.lineWidth = 2.6;
        ctx.setLineDash([4, 3]);
        ctx.beginPath(); ctx.moveTo(pr.x1, pr.y1); ctx.lineTo(pr.x2, pr.y2); ctx.stroke();
        ctx.restore();
        ctx.fillStyle = "rgba(220,38,38,0.28)";
        ctx.beginPath();
        ctx.arc((pr.x1 + pr.x2) * 0.5, (pr.y1 + pr.y2) * 0.5, 5.0, 0, Math.PI * 2);
        ctx.fill();
      } else if (pr.kind === "label") {
        ctx.save();
        ctx.globalAlpha = 1.0;
        ctx.fillStyle = pr.bg;
        ctx.fillRect(pr.x, pr.y, pr.w, pr.h);
        ctx.fillStyle = "#ffffff";
        ctx.font = "700 10.5px SF Mono, Menlo, monospace";
        ctx.textAlign = pr.align || "center";
        ctx.fillText(pr.text, pr.tx, pr.ty);
        ctx.restore();
      }
    }
    ctx.globalAlpha = 1.0;
  };

  KryptonCartoonViewer.prototype.ensureLoop = function () {
    if (this.rafId || typeof requestAnimationFrame !== "function") return;
    const self = this;
    function tick() {
      const visible = self.isVisible ? self.isVisible() : true;
      if (self.autoSpin && !self.dragging && self.struct && visible) {
        self.rot = matMul(rotY(0.006), self.rot);
        self.render();
      }
      if (!self.autoSpin) { self.rafId = null; return; }
      self.rafId = requestAnimationFrame(tick);
    }
    this.rafId = requestAnimationFrame(tick);
  };

  KryptonCartoonViewer.prototype.destroy = function () {
    if (this.rafId && typeof cancelAnimationFrame === "function") {
      cancelAnimationFrame(this.rafId);
    }
    this.rafId = null;
  };

  if (typeof window !== "undefined") {
    window.KryptonCartoonViewer = KryptonCartoonViewer;
    window.ProteinViewer3D = KryptonCartoonViewer;
  }
  if (typeof module !== "undefined" && module.exports) {
    module.exports = {
      KryptonCartoonViewer: KryptonCartoonViewer,
      ProteinViewer3D: KryptonCartoonViewer,
      inferSecondaryStructure: inferSecondaryStructure,
      detectPyranoseRings: detectPyranoseRings,
      SNFG_COLORS: SNFG_COLORS,
    };
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
