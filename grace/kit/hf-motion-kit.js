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

  window.HFKit = {
    editorialClipReveal,
    comboBarTrendChart,
    branchingTreeReveal,
    cursorCorrectionBeat,
    spatialReflowStage,
    seamBlurExit,
    bindCaptions,
  };
})();
