// 그래프 분석: 시간축 하나에 8개 요소를 한 줄씩 쌓아 한눈에 본다.
// 요청한 요소 줄이 위, 요청하지 않은 요소 줄은 아래에 흐리게. 판정은 하지 않는다.
(() => {
  const $ = (id) => document.getElementById(id);
  const K = () => window.PopConCore, L = () => window.PopConDetail.lib;
  const esc = (s) => K().esc(s), pct = (v) => K().pct(v), mmss = (s) => K().mmss(s);

  const CK = ["inst_kind", "inst_vol", "tempo", "genre", "harmony", "length", "form", "vocal"];
  const H = { inst_kind: 84, inst_vol: 84, tempo: 72, genre: 60, harmony: 76, length: 32, form: 40, vocal: 60 };
  const NAME_X = 184, PW = 924, U = 4, CW = PW / U;   // 그래프 칸: 이름 칸 옆 924px, 캔버스 한 칸 = 4px
  const INK = "#18221E", CREAM = "#F4F1DE";

  // 시간 구간 칸 (top·h 는 판 px)
  const blk = (span, s, e, top, h, col, label, attrs = "") => {
    const l = Math.max(0, s / span * 100), w = Math.max(0, Math.min(span, e) - Math.max(0, s)) / span * 100;
    return `<div class="blk" data-s="${s}" data-e="${e}" ${attrs} style="left:${l.toFixed(3)}%; width:${w.toFixed(3)}%; --t:${top}; --h:${h}; --c:${col}; --tc:${L().darkTxt(col) ? INK : CREAM}">${label ? esc(label) : ""}</div>`;
  };
  const tIdx = (n, t) => Math.max(0, Math.min(n - 1, Math.floor(t)));

  // ---------- 줄마다 ----------
  const lane = {};

  lane.inst_kind = (c, span) => {
    const ps = c.I.per_second, N = ps.t.length, order = c.cum.map(([s]) => s), C = L().STEM_COL;
    const shareAt = (i) => {
      const tot = c.INST.reduce((a, s) => a + (ps.share[s][i] || 0), 0);
      return Object.fromEntries(c.INST.map((s) => [s, tot > 0.02 ? (ps.share[s][i] || 0) / tot : 0]));
    };
    return {
      canvas: true,
      draw(g, ch) {
        for (let x = 0; x < CW; x++) {
          const t = (x + 0.5) / CW * span;
          if (t > c.dur) break;
          const sh = shareAt(tIdx(N, t));
          let y = ch;
          order.forEach((s) => {
            const h = Math.round(sh[s] * ch);
            if (h > 0) { g.fillStyle = C[s]; g.fillRect(x, y - h, 1, h); y -= h; }
          });
        }
      },
      now(t) {
        const sh = shareAt(tIdx(N, t));
        const [s, v] = order.map((s) => [s, sh[s]]).sort((a, b) => b[1] - a[1])[0] || [];
        return s && v > 0.01 ? `${c.instName(s)} ${pct(v)}` : "악기 소리 없음";
      },
    };
  };

  lane.inst_vol = (c, span) => {
    const ps = c.I.per_second, N = ps.t.length, C = L().STEM_COL;
    const order = [...c.cum.map(([s]) => s), ...c.LANES.filter((s) => !c.INST.includes(s))];
    const tot = ps.t.map((_, i) => order.reduce((a, s) => a + (ps.sone[s][i] || 0), 0));
    const mx = Math.max(1e-6, ...tot);
    return {
      canvas: true,
      draw(g, ch) {
        for (let x = 0; x < CW; x++) {
          const t = (x + 0.5) / CW * span;
          if (t > c.dur) break;
          const i = tIdx(N, t);
          let y = ch;
          order.forEach((s) => {
            const h = Math.round((ps.sone[s][i] || 0) / mx * (ch - 2));
            if (h > 0) { g.fillStyle = C[s]; g.fillRect(x, y - h, 1, h); y -= h; }
          });
        }
      },
      now(t) {
        const i = tIdx(N, t);
        const [s, v] = c.LANES.map((s) => [s, ps.share[s][i] || 0]).sort((a, b) => b[1] - a[1])[0] || [];
        return s && v > 0.01 ? `${c.stemKo(s)} ${pct(v)}` : "소리 없음";
      },
    };
  };

  lane.tempo = (c, span) => {
    const T = c.T, cv = T.curve || { t: [], bpm: [] }, interp = L().interp;
    const req = c.RQ.tempo ? c.R.tempo_bpm : null;
    const vals = cv.bpm.filter((v) => v != null);
    if (!vals.length && T.bpm) vals.push(T.bpm);
    if (req) vals.push(req);
    let lo = Math.min(...vals), hi = Math.max(...vals);
    const mid = (lo + hi) / 2, half = Math.max(10, (hi - lo) / 2 * 1.25);
    lo = mid - half; hi = mid + half;
    const at = (t) => interp(cv.t, cv.bpm, t) ?? T.bpm;
    return {
      canvas: true,
      inner: vals.length ? `<span class="gl-y" style="top:calc(3 * var(--f))">${hi.toFixed(0)}</span><span class="gl-y" style="bottom:calc(3 * var(--f))">${lo.toFixed(0)}</span>`
        + (req ? `<span class="gl-y rq" style="left:calc(6 * var(--f)); right:auto; top:calc(${Math.max(2, Math.min(H.tempo - 18, (hi - req) / (hi - lo) * H.tempo - 17))} * var(--f))">요청 ${req}</span>` : "") : "",
      draw(g, ch) {
        if (!vals.length) return;
        if (req) {
          g.fillStyle = "#9B2226";
          const y = Math.max(0, Math.min(ch - 1, Math.round((hi - req) / (hi - lo) * ch)));
          for (let x = 0; x < CW; x += 4) g.fillRect(x, y, 2, 1);
        }
        g.fillStyle = "#3A5A40";
        let py = null;
        for (let x = 0; x < CW; x++) {
          const t = (x + 0.5) / CW * span;
          if (t > c.dur) break;
          const v = at(t);
          if (v == null) { py = null; continue; }
          const y = Math.max(0, Math.min(ch - 1, Math.round((hi - v) / (hi - lo) * ch)));
          const a = py == null ? y : Math.min(py, y), b = py == null ? y : Math.max(py, y);
          g.fillRect(x, a, 1, b - a + 1);
          py = y;
        }
      },
      now: (t) => { const v = at(t); return v ? `${v.toFixed(1)} bpm` : "없음"; },
    };
  };

  lane.genre = (c, span) => {
    const G = c.G, ts = G.t || [], rows = G.rows.slice(0, 3), HEAT = L().HEAT;
    const mxv = Math.max(1e-6, ...rows.flatMap((r) => r.values.map((v) => v || 0)));
    const lvl = (v) => HEAT[Math.max(0, Math.min(4, Math.ceil((v || 0) / mxv * 4)))];
    const rh = H.genre / Math.max(1, rows.length);
    const inner = rows.map((r, ri) => r.values.map((v, i) =>
      blk(span, Math.max(0, ts[i] - 5), Math.min(c.dur, ts[i] + 5), ri * rh, rh, lvl(v), "", `title="${esc(r.ko)} ${pct(v)} · ${mmss(Math.max(0, ts[i] - 5))}"`)).join("")
      + `<span class="gl-rl" style="top:calc(${ri * rh + rh / 2} * var(--f))">${esc(r.ko)}</span>`).join("");
    return {
      inner,
      now(t) {
        const i = L().nearest(ts, t);
        if (i < 0) return "없음";
        const [k, v] = G.rows.map((r) => [r.ko, r.values[i] || 0]).sort((a, b) => b[1] - a[1])[0];
        return `${k} ${pct(v)}`;
      },
    };
  };

  lane.harmony = (c, span) => {
    const P = c.H.progressions || {}, FN = L().FN_COL, PAT = L().PAT_COL;
    const chords = c.chords.filter((x) => x.label !== "N").map((x) => {
      const f = c.chordFn(x.label) || { fn: "X", roman: "" };
      const w = (x.end - x.start) / span * PW;
      return blk(span, x.start, x.end, 0, 42, FN[f.fn], w > 34 ? x.label : "", `title="${esc(x.label)} ${esc(f.roman)} · ${mmss(x.start)}"`);
    }).join("");
    const units = (P.units || []).map((u, i) => {
      const col = u.id ? PAT[(u.id - 1) % PAT.length] : "#DCD7BE";
      const w = (u.end - u.start) / span * PW, nm = L().unitLabel(u);
      return blk(span, u.start, u.end, 46, 30, col, u.id && w > 64 ? nm : "", `data-unit="${i}" title="${esc(nm)} · ${mmss(u.start)} · 누르면 크게 보기"`);
    }).join("");
    return {
      inner: chords + units,
      now(t) {
        const at = c.chords.find((x) => t >= x.start && t < x.end);
        if (!at || at.label === "N") return "코드 없음";
        const f = c.chordFn(at.label);
        return `${at.label}${f && f.roman ? " · " + f.roman : ""}`;
      },
    };
  };

  lane.length = (c, span) => {
    const req = c.RQ.length && c.R.length_s ? c.R.length_s : null;
    const sil = (c.ST.form || []).filter((f) => f.label === "silence");
    const inner = blk(span, 0, c.dur, 0, H.length, "#DCD7BE", "")
      + sil.map((f) => blk(span, f.start, f.end, 0, H.length, "#EFEBD6", "", `title="조용한 구간 ${mmss(f.start)}–${mmss(f.end)}"`)).join("")
      + `<i class="vmark${c.dur / span > 0.8 ? " left" : ""}" style="left:${(c.dur / span * 100).toFixed(2)}%"><b>곡 끝 ${mmss(c.dur)}</b></i>`
      + (req ? `<i class="vmark rq${req / span > 0.8 && Math.abs(req - c.dur) > span * 0.12 ? " left" : ""}" style="left:${(req / span * 100).toFixed(2)}%"><b>요청 ${mmss(req)}</b></i>` : "");
    return { inner, now: () => `${mmss(c.dur)}${req ? ` · 요청 ${mmss(req)}` : ""}` };
  };

  lane.form = (c, span) => {
    const F = c.FORM || [], FC = L().FORM_COL;
    return {
      inner: F.length ? F.map((f) => blk(span, f.start, f.end, 0, H.form, FC[f.label] || "#DCD7BE", f.ko, `title="${esc(f.ko)} ${mmss(f.start)}–${mmss(f.end)}"`)).join("")
        : `<span class="gl-empty">구간 이름을 얻지 못한 곡</span>`,
      now(t) { const f = F.find((x) => t >= x.start && t < x.end); return f ? f.ko : (F.length ? "구간 밖" : "없음"); },
    };
  };

  lane.vocal = (c, span) => {
    const sh = c.V.share || [];
    return {
      canvas: true,
      inner: c.V.mean_share < 0.02 ? `<span class="gl-empty">보컬이 거의 들리지 않음 (곡 평균 ${pct(c.V.mean_share)})</span>` : "",
      draw(g, ch) {
        g.fillStyle = "#FB8500";
        for (let x = 0; x < CW; x++) {
          const t = (x + 0.5) / CW * span;
          if (t > c.dur) break;
          const h = Math.round((sh[tIdx(sh.length, t)] || 0) * ch);
          if (h > 0) g.fillRect(x, ch - h, 1, h);
        }
      },
      now: (t) => `보컬 ${pct(sh[tIdx(sh.length, t)] || 0)}`,
    };
  };

  // ---------- 그리기 ----------
  let st = null;
  function render(c) {
    const { CNAME } = K();
    const reqLen = c.RQ.length && c.R.length_s ? c.R.length_s : 0;
    const span = Math.max(c.dur, reqLen);
    const keys = [...CK.filter((k) => c.RQ[k]), ...CK.filter((k) => !c.RQ[k])];
    const outs = {};
    keys.forEach((k) => { outs[k] = lane[k](c, span); });

    // 시간 눈금: 8개 이하가 되는 가장 촘촘한 간격
    const step = [5, 10, 15, 20, 30, 60, 120, 300].find((s) => span / s <= 8) || 600;
    const ticks = [];
    for (let s = 0; s <= span + 1e-6; s += step) ticks.push(s);
    const xOf = (s) => (s / span * PW).toFixed(1);

    const id = encodeURIComponent(c.id);
    const C = L().STEM_COL;
    const key = [...c.cum.map(([s]) => s), ...c.LANES.filter((s) => !c.INST.includes(s))]
      .map((s) => `<span><i style="--c:${C[s]}"></i>${esc(s === "vocals" ? "보컬" : c.instName(s))}</span>`).join("");
    const lanes = keys.map((k) => {
      const o = outs[k], h = H[k];
      return `<div class="gl${c.RQ[k] || !c.R.prompt ? "" : " quiet"}${h < 44 ? " thin" : ""}" data-k="${k}" style="--h:${h}">
        <a class="gl-n" href="#/a/${id}/${k === "inst_vol" ? "stems" : "d/" + k}" title="${esc(c.tip[k] || "")}">
          <b>${c.RQ[k] ? '<small class="rq">요청</small>' : ""}${CNAME[k]}</b><span data-v></span></a>
        <div class="gl-p">${o.canvas ? `<canvas width="${CW}" height="${h / U}"></canvas>` : ""}${o.inner || ""}</div>
      </div>`;
    }).join("");
    const root = $("gbody");
    root.innerHTML = `
      <div class="g-top"><span class="g-hint">${c.R.prompt ? "요청한 요소가 위 · 흐린 줄은 요청하지 않은 요소" : "프롬프트 없이 측정만"} · 이름을 누르면 자세히</span>
        <span class="g-key">${key}</span><span class="g-now" data-now></span></div>
      <div class="g-lanes">
        <div class="g-ticks">${ticks.map((s) => `<i style="left:calc(${xOf(s)} * var(--f))"></i>`).join("")}</div>
        ${lanes}
        <i class="g-head"></i>
      </div>
      <div class="g-ruler">${ticks.map((s) => `<span style="left:calc(${xOf(s)} * var(--f))">${mmss(s)}</span>`).join("")}</div>`;

    root.querySelectorAll(".gl").forEach((el) => {
      const o = outs[el.dataset.k], cv = el.querySelector("canvas");
      if (cv && o.draw) {
        const g = cv.getContext("2d");
        g.imageSmoothingEnabled = false;
        o.draw(g, cv.height);
      }
    });
    st = {
      c, span, outs, root,
      head: root.querySelector(".g-head"),
      now: root.querySelector("[data-now]"),
      vals: [...root.querySelectorAll(".gl")].map((el) => [outs[el.dataset.k], el.querySelector("[data-v]")]),
      blks: [...root.querySelectorAll(".gl-p .blk")],
      lastT: -1,
    };
  }

  function tick(c, t) {
    if (!c) return;
    if (!st || st.c !== c) render(c);
    if (Math.abs(t - st.lastT) < 0.03) return;
    st.lastT = t;
    st.head.style.left = `calc(${(NAME_X + Math.min(1, t / st.span) * PW).toFixed(1)} * var(--f))`;
    st.blks.forEach((b) => b.classList.toggle("now", t > 0 && t >= +b.dataset.s && t < +b.dataset.e));
    const s = `지금 ${mmss(t)}`;
    if (st.now.textContent !== s) st.now.textContent = s;
    st.vals.forEach(([o, el]) => {
      const v = o.now ? o.now(t) : "";
      if (el.textContent !== v) el.textContent = v;
    });
  }

  // 진행 칸을 누르면 크게 보기, 그래프의 나머지를 누르면 그 시간으로
  $("gbody").addEventListener("click", (e) => {
    if (!st) return;
    const un = e.target.closest("[data-unit]");
    if (un) return window.PopConDetail.openProg(st.c, +un.dataset.unit);
    const p = e.target.closest(".gl-p");
    if (!p) return;
    const r = p.getBoundingClientRect();
    K().seek(Math.min(st.c.dur, Math.max(0, (e.clientX - r.left) / r.width) * st.span));
  });

  window.PopConGraph = { tick };
})();
