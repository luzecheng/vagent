/**
 * Stage 2: Distilled Reusable Motion & Visual Module Kit (`window.HFKit`)
 *
 * Extracted from 3 official HyperFrames works (nyt-graph, decision-tree, product-promo),
 * upgraded to be:
 *   1. 100% topic-agnostic (pure config/data driven)
 *   2. 100% seek-safe (uses fromTo + deterministic onUpdate, never non-reversible DOM mutation)
 *   3. 9:16 portrait-safe & collision-free (auto vertical offset between bar/line labels, >=28px type)
 */
(function () {
  const SVG_NS = "http://www.w3.org/2000/svg";

  function svgEl(tag, attrs) {
    const el = document.createElementNS(SVG_NS, tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        el.setAttribute(k, String(attrs[k]));
      });
    }
    return el;
  }

  /**
   * 1. Editorial Clip Reveal (distilled from `nyt-graph`)
   * Left-to-right print-ink reveal without cheap fade-slide-up.
   */
  function editorialClipReveal(tl, selector, startSec, duration) {
    const dur = duration == null ? 0.75 : duration;
    tl.fromTo(
      selector,
      { clipPath: "inset(0 100% 0 0)" },
      { clipPath: "inset(0 0% 0 0)", duration: dur, ease: "power2.inOut" },
      startSec
    );
  }

  /**
   * 2. Combo Bar + Trend Line Chart (distilled from `nyt-graph`, collision-proofed for 9:16)
   * Builds gridlines, overlapping bars, trend polyline, moving head dot, and live numeric count-up.
   * Automatically separates bar vs line value labels when they approach within 44px vertically!
   */
  function comboBarTrendChart(tl, svg, cfg, startSec) {
    const labels = cfg.labels;
    const barsData = cfg.bars;
    const lineData = cfg.line;
    const maxBar = cfg.maxBar;
    const maxLine = cfg.maxLine;
    const barFmt = cfg.barFormat || function (v) { return String(v); };
    const lineFmt = cfg.lineFormat || function (v) { return String(v); };
    const barColor = cfg.barColor || "#475569";
    const lineColor = cfg.lineColor || "#2563eb";
    const barUnit = cfg.barUnit || "";

    const W = cfg.width || 650;
    const H = cfg.height || 460;
    const padL = 44;
    const padR = 34;
    const padT = 56;
    const padB = 64;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;
    const baseY = padT + plotH;

    svg.setAttribute("viewBox", "0 0 " + W + " " + H);
    svg.innerHTML = "";

    const gGrid = svgEl("g", { "data-layout-ignore": "" });
    const gBars = svgEl("g", { "data-layout-ignore": "" });
    const gLine = svgEl("g", { "data-layout-ignore": "" });
    const gText = svgEl("g", {});
    svg.appendChild(gGrid);
    svg.appendChild(gBars);
    svg.appendChild(gLine);
    svg.appendChild(gText);

    // Horizontal hairlines + baseline
    for (let i = 1; i <= 4; i++) {
      const y = baseY - (plotH * i) / 4;
      gGrid.appendChild(
        svgEl("line", {
          x1: padL,
          y1: y.toFixed(1),
          x2: W - padR,
          y2: y.toFixed(1),
          stroke: "#e2e8f0",
          "stroke-width": 2,
          class: "hf-grid-line",
        })
      );
    }
    gGrid.appendChild(
      svgEl("line", {
        x1: padL,
        y1: baseY,
        x2: W - padR,
        y2: baseY,
        stroke: "#111827",
        "stroke-width": 3,
      })
    );

    const n = labels.length;
    const slotW = plotW / n;
    const barW = Math.min(72, slotW * 0.56);
    const getX = function (i) { return padL + slotW * (i + 0.5); };
    const getBarY = function (v) { return baseY - (v / maxBar) * plotH; };
    const getLineY = function (v) { return baseY - (v / maxLine) * plotH; };

    const barEls = [];
    const barLabelEls = [];
    const lineLabelEls = [];
    const linePts = [];

    for (let i = 0; i < n; i++) {
      const cx = getX(i);
      const bY = getBarY(barsData[i]);
      const lY = getLineY(lineData[i]);
      linePts.push([cx, lY]);

      // X-axis tick (>= 28px floor!)
      const xTxt = svgEl("text", {
        x: cx.toFixed(1),
        y: (baseY + 42).toFixed(1),
        fill: "#475569",
        "font-family": "JetBrains Mono, monospace",
        "font-size": 28,
        "font-weight": 600,
        "text-anchor": "middle",
      });
      xTxt.textContent = labels[i];
      gText.appendChild(xTxt);

      // Bar rect
      const rect = svgEl("rect", {
        x: (cx - barW / 2).toFixed(1),
        y: baseY.toFixed(1),
        width: barW.toFixed(1),
        height: "0",
        rx: "6",
        fill: barColor,
      });
      gBars.appendChild(rect);
      barEls.push({ el: rect, targetH: baseY - bY, targetY: bY });

      // Collision-proof placement between bar label and line label
      const closeVertically = Math.abs(bY - lY) < 48;
      let bLblY = bY - 12;
      let lLblY = lY - 18;
      if (closeVertically) {
        if (lY <= bY) {
          lLblY = Math.max(30, lY - 22);
          bLblY = Math.min(baseY - 12, bY + 34); // tuck inside bar top cleanly
        } else {
          bLblY = Math.max(30, bY - 14);
          lLblY = Math.min(baseY - 12, lY + 38);
        }
      }

      const bLbl = svgEl("text", {
        x: cx.toFixed(1),
        y: bLblY.toFixed(1),
        fill: closeVertically && bLblY > bY ? "#ffffff" : "#1e293b",
        "font-family": "JetBrains Mono, monospace",
        "font-size": 28,
        "font-weight": 700,
        "text-anchor": "middle",
        opacity: "0",
      });
      bLbl.textContent = barFmt(barsData[i]) + barUnit;
      gText.appendChild(bLbl);
      barLabelEls.push(bLbl);

      const lLbl = svgEl("text", {
        x: cx.toFixed(1),
        y: lLblY.toFixed(1),
        fill: lLblY > bY ? "#fef08a" : lineColor,
        "font-family": "JetBrains Mono, monospace",
        "font-size": 28,
        "font-weight": 800,
        "text-anchor": "middle",
        opacity: "0",
      });
      lLbl.textContent = lineFmt(0);
      gText.appendChild(lLbl);
      lineLabelEls.push(lLbl);
    }

    // Trend polyline + head dot
    const dStr = linePts
      .map(function (pt, idx) {
        return (idx === 0 ? "M " : "L ") + pt[0].toFixed(1) + " " + pt[1].toFixed(1);
      })
      .join(" ");
    const pathEl = svgEl("path", {
      d: dStr,
      fill: "none",
      stroke: lineColor,
      "stroke-width": 6,
      "stroke-linecap": "round",
      "stroke-linejoin": "round",
    });
    gLine.appendChild(pathEl);
    const totalLen = pathEl.getTotalLength();
    pathEl.setAttribute("stroke-dasharray", totalLen.toFixed(1));
    pathEl.setAttribute("stroke-dashoffset", totalLen.toFixed(1));

    const dotEl = svgEl("circle", {
      cx: linePts[0][0].toFixed(1),
      cy: linePts[0][1].toFixed(1),
      r: "9",
      fill: lineColor,
      stroke: "#ffffff",
      "stroke-width": 4,
      opacity: "0",
    });
    gLine.appendChild(dotEl);

    // Timeline choreography (reading order + 30% bar overlap, distilled from nyt-graph)
    const gridLines = gGrid.querySelectorAll(".hf-grid-line");
    tl.fromTo(gridLines, { opacity: 0 }, { opacity: 1, duration: 0.35, stagger: 0.1, ease: "power2.out" }, startSec);

    const barDur = cfg.barDuration || 0.65;
    const barStep = cfg.barStep || 0.38;
    const barsStart = startSec + 0.35;

    barEls.forEach(function (b, i) {
      const t = barsStart + i * barStep;
      tl.fromTo(
        b.el,
        { attr: { height: 0, y: baseY } },
        { attr: { height: b.targetH, y: b.targetY }, duration: barDur, ease: "power3.out" },
        t
      );
      tl.fromTo(barLabelEls[i], { opacity: 0 }, { opacity: 1, duration: 0.25, ease: "power2.out" }, t + barDur * 0.72);
    });

    const lineStart = barsStart + (n - 1) * barStep + 0.35;
    const lineDur = cfg.lineDuration || 2.4;

    // Seek-safe line + moving head dot + per-point numeric count-up via single progress state
    const lineState = { p: 0 };
    function updateLine() {
      const p = Math.max(0, Math.min(1, lineState.p));
      pathEl.setAttribute("stroke-dashoffset", (totalLen * (1 - p)).toFixed(1));
      dotEl.setAttribute("opacity", p > 0.01 ? "1" : "0");
      if (p > 0.001) {
        const pt = pathEl.getPointAtLength(totalLen * p);
        dotEl.setAttribute("cx", pt.x.toFixed(1));
        dotEl.setAttribute("cy", pt.y.toFixed(1));
      }
      for (let i = 0; i < n; i++) {
        const hitAt = n === 1 ? 0 : i / (n - 1);
        const localP = Math.max(0, Math.min(1, (p - hitAt + 0.08) / 0.22));
        lineLabelEls[i].setAttribute("opacity", localP > 0.02 ? Math.min(1, localP * 2).toFixed(2) : "0");
        lineLabelEls[i].textContent = lineFmt(lineData[i] * localP);
      }
    }
    updateLine();
    tl.to(lineState, { p: 1, duration: lineDur, ease: "none", onUpdate: updateLine }, lineStart);

    return { endTime: lineStart + lineDur + 0.25 };
  }

  /**
   * 3. Orthogonal Branching Tree Reveal (distilled from `decision-tree`)
   * Draws elbow SVG paths -> midpoint labels -> springy child nodes.
   */
  function branchingTreeReveal(tl, cfg, startSec) {
    const rootSel = cfg.root;
    const stages = cfg.stages || [];
    let t = startSec;

    tl.fromTo(rootSel, { opacity: 0, scale: 0.75 }, { opacity: 1, scale: 1, duration: 0.4, ease: "power3.out" }, t);
    t += 0.55;

    stages.forEach(function (st) {
      const paths = (st.paths || []).map(function (sel) { return document.querySelector(sel); }).filter(Boolean);
      paths.forEach(function (p) {
        const len = p.getTotalLength ? p.getTotalLength() : 600;
        tl.fromTo(
          p,
          { strokeDasharray: len, strokeDashoffset: len },
          { strokeDashoffset: 0, duration: st.pathDuration || 0.45, ease: "none" },
          t
        );
      });
      if (st.labels && st.labels.length) {
        tl.fromTo(st.labels, { opacity: 0 }, { opacity: 1, duration: 0.22 }, t + (st.pathDuration || 0.45) * 0.5);
      }
      const nodeStart = t + (st.pathDuration || 0.45) * 0.85;
      (st.nodes || []).forEach(function (sel, i) {
        tl.fromTo(
          sel,
          { opacity: 0, scale: 0.65 },
          { opacity: 1, scale: 1, duration: 0.38, ease: "back.out(1.7)" },
          nodeStart + i * 0.16
        );
      });
      t = nodeStart + (st.nodes || []).length * 0.16 + (st.hold || 0.4);
    });
    return { endTime: t };
  }

  /**
   * 4. Seek-Safe Cursor Correction Beat (distilled from `decision-tree`, seek bug fixed!)
   * Glides cursor in -> clicks target -> highlights wrong copy -> live-retypes right copy -> clears squiggle.
   * Purely deterministic function of progress `p`, 100% scrub-safe!
   */
  function cursorCorrectionBeat(tl, cfg, startSec) {
    const cursor = cfg.cursor;
    const textEl = document.querySelector(cfg.textSelector);
    const squiggleEl = cfg.squiggleSelector ? document.querySelector(cfg.squiggleSelector) : null;
    const borderEl = cfg.borderSelector ? document.querySelector(cfg.borderSelector) : null;
    const badgeEl = cfg.confirmSelector ? document.querySelector(cfg.confirmSelector) : null;

    const wrongText = cfg.wrongText;
    const rightText = cfg.rightText;
    const fromPos = cfg.fromPos;
    const toPos = cfg.toPos;

    // 1. Cursor glides in
    tl.fromTo(
      cursor,
      { opacity: 0, x: fromPos.x, y: fromPos.y, scale: 1 },
      { opacity: 1, x: toPos.x, y: toPos.y, duration: 0.85, ease: "back.out(1.1)" },
      startSec
    );

    // 2. Deterministic state-machine progress for highlight -> delete -> type -> confirm
    const state = { p: 0 };
    function renderEdit() {
      const p = Math.max(0, Math.min(1, state.p));
      if (!textEl) return;
      if (p < 0.12) {
        textEl.textContent = wrongText;
        textEl.style.backgroundColor = "transparent";
        if (squiggleEl) squiggleEl.style.opacity = "1";
        if (borderEl) borderEl.style.opacity = "0";
      } else if (p < 0.32) {
        textEl.textContent = wrongText;
        textEl.style.backgroundColor = "rgba(37, 99, 235, 0.22)";
        if (squiggleEl) squiggleEl.style.opacity = "1";
        if (borderEl) borderEl.style.opacity = "1";
      } else if (p < 0.86) {
        const tp = (p - 0.32) / 0.54;
        const count = Math.max(1, Math.ceil(tp * rightText.length));
        textEl.textContent = rightText.slice(0, count);
        textEl.style.backgroundColor = "rgba(5, 150, 105, 0.18)";
        if (squiggleEl) squiggleEl.style.opacity = "0";
        if (borderEl) borderEl.style.opacity = "1";
      } else {
        textEl.textContent = rightText;
        textEl.style.backgroundColor = "transparent";
        if (squiggleEl) squiggleEl.style.opacity = "0";
        if (borderEl) borderEl.style.opacity = "0";
      }
    }
    renderEdit();

    const editStart = startSec + 0.9;
    const editDur = cfg.editDuration || 1.9;
    tl.to(state, { p: 1, duration: editDur, ease: "none", onUpdate: renderEdit }, editStart);

    if (badgeEl) {
      tl.fromTo(
        badgeEl,
        { opacity: 0, scale: 0.3 },
        { opacity: 1, scale: 1, duration: 0.35, ease: "back.out(1.8)" },
        editStart + editDur * 0.86
      );
    }
    return { endTime: editStart + editDur + 0.4 };
  }

  /**
   * 5. Spatial Reflow Stage (distilled from `product-promo`)
   * Existing hero smoothly compresses upward to open physical space for incoming stamped cards.
   */
  function spatialReflowStage(tl, cfg, startSec) {
    tl.fromTo(
      cfg.heroSelector,
      { y: 0, scale: 1 },
      { y: cfg.shiftY || -128, scale: cfg.shrinkScale || 0.82, duration: 0.7, ease: "power3.inOut", immediateRender: false },
      startSec
    );
    (cfg.cards || []).forEach(function (sel, i) {
      tl.fromTo(
        sel,
        { opacity: 0, y: 46, scale: 0.92 },
        { opacity: 1, y: 0, scale: 1, duration: 0.48, ease: "back.out(1.45)" },
        startSec + 0.45 + i * 0.24
      );
    });
    return { endTime: startSec + 0.45 + (cfg.cards || []).length * 0.24 + 0.55 };
  }

  /**
   * 6. Seam Blur Exit (distilled from `product-promo` root handoff)
   */
  function seamBlurExit(tl, selector, atSec, dur) {
    tl.fromTo(
      selector,
      { opacity: 1, scale: 1, filter: "blur(0px)" },
      { opacity: 0, scale: 0.95, filter: "blur(6px)", duration: dur || 0.3, ease: "power2.in", immediateRender: false },
      atSec
    );
  }

  /**
   * 7. Unified High-Contrast Captions Driver (seek-safe + hard visibility kill)
   */
  function bindCaptions(tl, cues) {
    cues.forEach(function (c) {
      const sel = c[0];
      const s = c[1];
      const e = c[2];
      tl.set(sel, { visibility: "visible", opacity: 0 }, s);
      tl.fromTo(sel, { opacity: 0, y: 10 }, { opacity: 1, y: 0, duration: 0.14, ease: "power3.out" }, s);
      tl.to(sel, { opacity: 0, duration: 0.12, ease: "power2.in" }, e - 0.12);
      tl.set(sel, { opacity: 0, visibility: "hidden" }, e);
    });
  }

  // ==========================================================================
  // Stage 3: Physical Motion Curves (Spring + Anticipation + Follow-Through)
  //          & Modern Editorial Transitions (Match Cut / Whip Pan Blur / Morph)
  // ==========================================================================

  /**
   * Analytical underdamped/critically-damped spring curve for GSAP `ease` (100% seek-safe).
   * @param {number} stiffness - spring constant k (default 220)
   * @param {number} damping   - damping coefficient c (default 18)
   * @param {number} mass      - mass m (default 1)
   */
  function springEase(stiffness, damping, mass) {
    const k = stiffness == null ? 220 : stiffness;
    const c = damping == null ? 18 : damping;
    const m = mass == null ? 1 : mass;
    const wn = Math.sqrt(k / m);
    const zeta = c / (2 * Math.sqrt(k * m));
    const tHorizon = 1.0;
    return function (progress) {
      if (progress <= 0) return 0;
      if (progress >= 1) return 1;
      const t = progress * tHorizon;
      let val;
      if (zeta < 1) {
        const wd = wn * Math.sqrt(1 - zeta * zeta);
        val = 1 - Math.exp(-zeta * wn * t) * (Math.cos(wd * t) + (zeta / Math.sqrt(1 - zeta * zeta)) * Math.sin(wd * t));
      } else {
        val = 1 - Math.exp(-wn * t) * (1 + wn * t);
      }
      // Smoothly clamp endpoint so progress=1 lands cleanly at 1.0
      const endBlend = progress > 0.88 ? (progress - 0.88) / 0.12 : 0;
      return val * (1 - endBlend) + 1.0 * endBlend;
    };
  }

  const PHYSICS = {
    springSnappy: springEase(280, 20, 1),
    springSilky: springEase(165, 19, 1),
    springPop: springEase(240, 14, 1),
    springHeavy: springEase(125, 18, 1),
  };

  /**
   * 8. Anticipation + Spring Launch + Follow-Through Entry
   * Gives UI cards, numbers, and icons tactile weight instead of flat fade-in.
   */
  function enterWithAnticipation(tl, selector, cfg, startSec) {
    const opts = cfg || {};
    const fromY = opts.fromY == null ? 36 : opts.fromY;
    const fromX = opts.fromX == null ? 0 : opts.fromX;
    const dip = opts.anticipation == null ? 10 : opts.anticipation;
    const dur = opts.duration == null ? 0.62 : opts.duration;
    const ease = opts.ease || PHYSICS.springPop;
    const anticDur = Math.min(0.14, dur * 0.22);

    // Phase 1: subtle anticipation coil
    tl.fromTo(
      selector,
      { opacity: 0, x: fromX, y: fromY, scale: 0.90 },
      { opacity: 0.35, x: fromX * 1.08, y: fromY + dip, scale: 0.87, duration: anticDur, ease: "power2.in", immediateRender: false },
      startSec
    );
    // Phase 2: damped spring impulse & follow-through settle
    tl.to(
      selector,
      { opacity: 1, x: 0, y: 0, scale: 1.0, duration: Math.max(0.25, dur - anticDur), ease: ease },
      startSec + anticDur
    );
    return { endTime: startSec + dur };
  }

  /**
   * 9. Follow-Through Stagger Cascade
   * Launches a sequence of child targets with damped spring overshoot & decaying stagger lag.
   */
  function followThroughStagger(tl, selectors, cfg, startSec) {
    const opts = cfg || {};
    const list = Array.isArray(selectors) ? selectors : [selectors];
    const step = opts.stagger == null ? 0.11 : opts.stagger;
    const dur = opts.duration == null ? 0.56 : opts.duration;
    const ease = opts.ease || PHYSICS.springSnappy;
    const fromY = opts.fromY == null ? 28 : opts.fromY;
    const fromX = opts.fromX == null ? 0 : opts.fromX;
    list.forEach(function (sel, i) {
      tl.fromTo(
        sel,
        { opacity: 0, x: fromX, y: fromY, scale: 0.92 },
        { opacity: 1, x: 0, y: 0, scale: 1.0, duration: dur, ease: ease, immediateRender: false },
        startSec + i * step
      );
    });
    return { endTime: startSec + Math.max(0, list.length - 1) * step + dur };
  }

  /**
   * 10. Match Cut Transition
   * Accelerates an outgoing visual anchor along a shared motion vector and catches momentum
   * on the incoming anchor with damped spring physics.
   */
  function matchCutTransition(tl, fromSel, toSel, cfg, atSec) {
    const opts = cfg || {};
    const dur = opts.duration == null ? 0.52 : opts.duration;
    const half = dur * 0.44;
    const scaleKick = opts.scaleKick == null ? 1.16 : opts.scaleKick;

    tl.fromTo(
      fromSel,
      { opacity: 1, scale: 1, filter: "blur(0px)" },
      { opacity: 0, scale: scaleKick, filter: "blur(6px)", duration: half, ease: "power3.in", immediateRender: false },
      atSec
    );
    tl.fromTo(
      toSel,
      { opacity: 0, scale: 1 / scaleKick, filter: "blur(6px)" },
      { opacity: 1, scale: 1, filter: "blur(0px)", duration: dur - half, ease: PHYSICS.springSnappy, immediateRender: false },
      atSec + half * 0.72
    );
    return { endTime: atSec + dur };
  }

  /**
   * 11. Whip Pan Blur Transition
   * High-velocity directional camera whip with motion stretch + blur handoff into spring settle.
   */
  function whipPanBlurTransition(tl, fromSel, toSel, cfg, atSec) {
    const opts = cfg || {};
    const dir = opts.direction || "left";
    const dist = opts.distance == null ? 260 : opts.distance;
    const dur = opts.duration == null ? 0.48 : opts.duration;
    const outDur = dur * 0.42;
    const inDur = dur * 0.68;

    const vec = {
      left:  { ox: -dist, oy: 0, ix: dist, iy: 0, sx: 1.12, sy: 0.96 },
      right: { ox: dist, oy: 0, ix: -dist, iy: 0, sx: 1.12, sy: 0.96 },
      up:    { ox: 0, oy: -dist * 0.7, ix: 0, iy: dist * 0.7, sx: 0.96, sy: 1.10 },
      down:  { ox: 0, oy: dist * 0.7, ix: 0, iy: -dist * 0.7, sx: 0.96, sy: 1.10 },
    }[dir] || { ox: -dist, oy: 0, ix: dist, iy: 0, sx: 1.12, sy: 0.96 };

    tl.fromTo(
      fromSel,
      { opacity: 1, x: 0, y: 0, scaleX: 1, scaleY: 1, filter: "blur(0px)" },
      { opacity: 0, x: vec.ox, y: vec.oy, scaleX: vec.sx, scaleY: vec.sy, filter: "blur(12px)", duration: outDur, ease: "power3.in", immediateRender: false },
      atSec
    );
    tl.fromTo(
      toSel,
      { opacity: 0, x: vec.ix, y: vec.iy, scaleX: vec.sx, scaleY: vec.sy, filter: "blur(12px)" },
      { opacity: 1, x: 0, y: 0, scaleX: 1, scaleY: 1, filter: "blur(0px)", duration: inDur, ease: PHYSICS.springSnappy, immediateRender: false },
      atSec + outDur * 0.58
    );
    return { endTime: atSec + outDur * 0.58 + inDur };
  }

  /**
   * 12. Morphing Container Transition (Keynote Magic Move style)
   * Keeps the glass container continuously alive while morphing its geometry & accent color
   * between acts instead of harshly fading out and rebuilding a new box.
   */
  function morphContainerTransition(tl, cfg, atSec) {
    const opts = cfg || {};
    const dur = opts.duration == null ? 0.62 : opts.duration;
    const targetProps = { duration: dur, ease: PHYSICS.springSilky, immediateRender: false };
    ["width", "height", "x", "y", "borderRadius", "borderColor"].forEach(function (k) {
      if (opts[k] != null) targetProps[k] = opts[k];
    });

    if (opts.fromContent) {
      tl.fromTo(
        opts.fromContent,
        { opacity: 1, scale: 1, filter: "blur(0px)" },
        { opacity: 0, scale: 0.95, filter: "blur(5px)", duration: dur * 0.38, ease: "power2.in", immediateRender: false },
        atSec
      );
    }
    if (opts.container) {
      tl.to(opts.container, targetProps, atSec + dur * 0.08);
    }
    if (opts.toContent) {
      tl.fromTo(
        opts.toContent,
        { opacity: 0, y: 18, scale: 0.96, filter: "blur(4px)" },
        { opacity: 1, y: 0, scale: 1, filter: "blur(0px)", duration: dur * 0.62, ease: PHYSICS.springPop, immediateRender: false },
        atSec + dur * 0.42
      );
    }
    return { endTime: atSec + dur * 1.04 };
  }

  /**
   * 13. Vox-style Highlighter Sweep & SVG Path Draw Helper
   */
  function highlighterSweep(tl, selector, startSec, duration) {
    const dur = duration == null ? 0.55 : duration;
    tl.fromTo(
      selector,
      { scaleX: 0, transformOrigin: "left center" },
      { scaleX: 1, duration: dur, ease: PHYSICS.springSilky, immediateRender: false },
      startSec
    );
    return { endTime: startSec + dur };
  }

  /**
   * 14. Luminous Beam Wipe Transition (matches Manim SkyStageScene.wipe_reveal)
   * Sweeps a glowing vertical energy beam across the glass shell while phasing out the
   * outgoing act ahead of the beam and springing in the incoming act behind it.
   */
  function beamWipeTransition(tl, fromSel, toSel, cfg, atSec) {
    const opts = cfg || {};
    const dur = opts.duration == null ? 0.60 : opts.duration;
    const beamSel = opts.beam || "#hf-beam";
    const dir = opts.direction || "right";
    const xStart = dir === "left" ? 980 : -40;
    const xEnd = dir === "left" ? -40 : 980;
    const shiftOut = dir === "left" ? -46 : 46;
    const shiftIn = dir === "left" ? 34 : -34;

    tl.fromTo(
      beamSel,
      { x: xStart, opacity: 0 },
      {
        x: xEnd,
        keyframes: [
          { opacity: 0.96, duration: dur * 0.16 },
          { opacity: 0.96, duration: dur * 0.68 },
          { opacity: 0, duration: dur * 0.16 },
        ],
        duration: dur,
        ease: "power2.inOut",
        immediateRender: false,
      },
      atSec
    );
    if (fromSel) {
      tl.fromTo(
        fromSel,
        { opacity: 1, x: 0, filter: "blur(0px)" },
        { opacity: 0, x: shiftOut, filter: "blur(5px)", duration: dur * 0.42, ease: "power2.in", immediateRender: false },
        atSec
      );
    }
    if (toSel) {
      tl.fromTo(
        toSel,
        { opacity: 0, x: shiftIn, scale: 0.96, filter: "blur(4px)" },
        { opacity: 1, x: 0, scale: 1, filter: "blur(0px)", duration: dur * 0.66, ease: PHYSICS.springPop, immediateRender: false },
        atSec + dur * 0.34
      );
    }
    return { endTime: atSec + dur };
  }

  /**
   * 15. Deterministic Seek-Safe Numeric Count-Up (for Finance KPIs & Social Counters)
   */
  function animateCountUp(tl, el, cfg, startSec) {
    if (!el) return { endTime: startSec };
    const opts = cfg || {};
    const fromVal = opts.from == null ? 0 : Number(opts.from);
    const toVal = Number(opts.to || 0);
    const dur = opts.duration == null ? 0.9 : Number(opts.duration);
    const decimals = opts.decimals == null ? 0 : Number(opts.decimals);
    const prefix = opts.prefix || "";
    const suffix = opts.suffix || "";
    const comma = opts.comma !== false;
    const state = { v: fromVal };
    const fmt = function (val) {
      const fixed = Number(val).toFixed(decimals);
      if (!comma) return prefix + fixed + suffix;
      const parts = fixed.split(".");
      parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ",");
      return prefix + parts.join(".") + suffix;
    };
    el.textContent = fmt(fromVal);
    tl.fromTo(
      state,
      { v: fromVal },
      {
        v: toVal,
        duration: dur,
        ease: "power2.out",
        immediateRender: false,
        onUpdate: function () {
          el.textContent = fmt(state.v);
        },
      },
      startSec
    );
    return { endTime: startSec + dur };
  }

  /**
   * 16. Deterministic Frame-Exact Lottie Vector Player (inspired by `@remotion/lottie`)
   * Loads a Lottie JSON (inline `animationData` or local `/kit/lottie/<name>.json` `path`)
   * with `autoplay: false, loop: false` and drives EVERY frame via `goToAndStop(frame, true)`
   * so multi-worker Chrome CDP rendering has ZERO drift and ZERO random jitter.
   */
  const _lottieRegistry = [];
  window.__hfLottiePending = window.__hfLottiePending || 0;
  window.__hfSeekLotties = function (sec) {
    const t = Math.max(0, Number(sec) || 0);
    for (let i = 0; i < _lottieRegistry.length; i++) {
      _lottieRegistry[i].seek(t);
    }
  };
  window.__hfLottieFrameSig = function () {
    if (!_lottieRegistry.length) return "";
    const parts = [];
    for (let i = 0; i < _lottieRegistry.length; i++) {
      parts.push(_lottieRegistry[i].lastFrame.toFixed(3));
    }
    return parts.join("|");
  };

  function mountLottie(tl, containerOrSel, cfg, startSec) {
    const container = typeof containerOrSel === "string" ? document.querySelector(containerOrSel) : containerOrSel;
    if (!container || typeof window.lottie === "undefined") {
      return { anim: null, endTime: startSec || 0 };
    }
    const opts = cfg || {};
    const t0 = Number(startSec || 0);
    const loop = opts.loop !== false;
    const playbackRate = Number(opts.playbackRate || 1.0);
    const duration = opts.duration != null ? Number(opts.duration) : null;
    const loadCfg = {
      container: container,
      renderer: "svg",
      loop: false,
      autoplay: false,
      rendererSettings: {
        preserveAspectRatio: opts.preserveAspectRatio || "xMidYMid meet",
        progressiveLoad: false,
      },
    };
    if (opts.animationData) {
      loadCfg.animationData = opts.animationData;
    } else if (opts.path) {
      loadCfg.path = opts.path;
    } else {
      return { anim: null, endTime: t0 };
    }

    const rec = {
      anim: null,
      ready: false,
      lastFrame: 0,
      lastTime: 0,
      seek: function (sec) {
        rec.lastTime = sec;
        if (!rec.ready || !rec.anim) return;
        const fr = Number(rec.anim.frameRate || 30);
        const ip = opts.startFrame != null ? Number(opts.startFrame) : Number(rec.anim.firstFrame || 0);
        const total = Number(rec.anim.totalFrames || 60);
        const op = opts.endFrame != null ? Number(opts.endFrame) : Math.max(ip + 1, ip + total);
        const span = Math.max(1, op - ip);
        const localSec = Math.max(0, sec - t0);
        const clampedSec = duration != null ? Math.min(duration, localSec) : localSec;
        const raw = clampedSec * fr * playbackRate;
        let frame;
        if (loop) {
          frame = ip + (raw % span);
        } else {
          frame = Math.min(op - 0.001, ip + raw);
        }
        rec.lastFrame = frame;
        rec.anim.goToAndStop(frame, true);
      },
    };
    _lottieRegistry.push(rec);

    window.__hfLottiePending += 1;
    let settled = false;
    const markReady = function () {
      if (settled) return;
      settled = true;
      rec.ready = true;
      window.__hfLottiePending = Math.max(0, window.__hfLottiePending - 1);
      rec.seek(rec.lastTime);
    };

    const anim = window.lottie.loadAnimation(loadCfg);
    rec.anim = anim;
    anim.addEventListener("DOMLoaded", markReady);
    anim.addEventListener("data_failed", markReady);
    if (anim.isLoaded) {
      markReady();
    }

    // Also attach a GSAP timeline driver so tl.time(sec) drives Lottie even outside render_hf_sky.mjs
    if (tl) {
      const spanDur = duration != null ? Math.max(0.1, duration) : 12.0;
      const proxy = { t: t0 };
      tl.fromTo(
        proxy,
        { t: t0 },
        {
          t: t0 + spanDur,
          duration: spanDur,
          ease: "none",
          immediateRender: false,
          onUpdate: function () {
            rec.seek(proxy.t);
          },
        },
        t0
      );
    }

    return { anim: anim, endTime: t0 + (duration || 0) };
  }

  window.HFKit = {
    PHYSICS,
    springEase,
    editorialClipReveal,
    comboBarTrendChart,
    branchingTreeReveal,
    cursorCorrectionBeat,
    spatialReflowStage,
    seamBlurExit,
    bindCaptions,
    enterWithAnticipation,
    followThroughStagger,
    matchCutTransition,
    whipPanBlurTransition,
    morphContainerTransition,
    highlighterSweep,
    beamWipeTransition,
    animateCountUp,
    mountLottie,
  };
})();
