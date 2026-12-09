// 요소별 세부 분석: #/a/<id>/d/<요소>
// 맨 위에 요청과 측정을 나란히, 그 아래 시간 그래프(격자 그림 위)와 요소별 숫자. 맞다·틀리다 판정은 하지 않는다.
(() => {
  const $ = (id) => document.getElementById(id);
  const K = () => window.PopConCore;
  const esc = (s) => K().esc(s), pct = (v) => K().pct(v), mmss = (s) => K().mmss(s);
  const pct1 = (v) => v == null ? "없음" : (v * 100 < 10 ? (v * 100).toFixed(1) : Math.round(v * 100)) + "%";

  // 그래프 안쪽: 1088 × 172 (판 px). 격자 줄 사이로 네 줄: 0–40, 44–84, 88–128, 132–172
  const PW = 1088, PH = 172, ROW = [[0, 40], [44, 84], [88, 128], [132, 172]];
  const GRID_X = [0, 182, 362, 542, 726, 906, 1088];  // 세로 격자 줄 자리 = 시간 눈금
  const U = 4;                                         // 캔버스 한 칸 = 판 4px (에셋과 같은 굵기)
  const CW = PW / U, CH = PH / U;

  const STEM_COL = { drums: "#E63946", piano: "#FFB703", bass: "#277DA1", guitar: "#43AA8B", other: "#7209B7", vocals: "#FB8500" };
  const FN_COL = { T: "#3A5A40", S: "#FFB703", D: "#E63946", X: "#277DA1" };
  const FN_TXT = { T: "#F4F1DE", S: "#18221E", D: "#F4F1DE", X: "#F4F1DE" };
  const FORM_COL = { intro: "#C8C1A6", outro: "#C8C1A6", verse: "#277DA1", "pre-chorus": "#43AA8B", chorus: "#E63946", bridge: "#FFB703", inst: "#6F4932", instrumental: "#6F4932", silence: "#EFEBD6" };
  const PAT_COL = ["#277DA1", "#43AA8B", "#FFB703", "#E63946", "#7209B7", "#6F4932", "#FB8500"];
  const HEAT = ["#EFEBD6", "#CFE1B9", "#97C27A", "#588157", "#3A5A40"];
  const darkTxt = (c) => ["#FFB703", "#C8C1A6", "#EFEBD6", "#CFE1B9", "#DCD7BE"].includes(c);

  // ---------- 조각 ----------
  const tag = (col, word, label) =>
    `<div class="d-tag"><small>${label}</small><span class="tg ${col}"><img src="assets/tag-${col}.svg" alt="" draggable="false"><b>${word}</b></span></div>`;
  const head = (title, note, now) =>
    `<h3 class="d-h">${title}${note ? `<small>${note}</small>` : ""}${now ? `<span class="d-now" data-now></span>` : ""}</h3>`;
  const hb = (label, v, max, txt, col, small) => {
    const w = max > 0 ? Math.max(0, Math.min(1, v / max)) * 100 : 0;
    return `<div class="hb${v < 0.005 ? " quiet" : ""}"><span title="${esc(String(label).replace(/<[^>]+>/g, ""))}">${label}${small ? `<small>${small}</small>` : ""}</span>
      <span class="bar"><i style="width:${w.toFixed(1)}%; --c:${col || "#3A5A40"}"></i></span><span>${txt}</span></div>`;
  };
  const legend = (items) => `<div class="d-legend">${items.map(([c, t, img]) =>
    `<span>${img ? `<img src="${img}" alt="" draggable="false">` : `<i style="--c:${c}"></i>`}${t}</span>`).join("")}</div>`;
  // 시간 구간 칸: 0–span 초를 그래프 폭에 맞춤
  const blk = (span, s, e, row, col, label, attrs = "") => {
    const [t, b] = Array.isArray(row) ? row : ROW[row];
    const l = Math.max(0, s / span * 100), w = Math.max(0, Math.min(span, e) - Math.max(0, s)) / span * 100;
    return `<div class="blk" data-s="${s}" data-e="${e}" ${attrs} style="left:${l.toFixed(3)}%; width:${w.toFixed(3)}%; --t:${t}; --h:${b - t}; --c:${col}; --tc:${darkTxt(col) ? "#18221E" : "#F4F1DE"}">${label ? esc(label) : ""}</div>`;
  };
  function chart(span, inner, opt = {}) {
    const ticks = GRID_X.map((x) => `<span style="left:calc(${4 + x} * var(--f))">${mmss(span * x / PW)}</span>`).join("");
    return `<div class="d-chart" data-span="${span}">
        <img class="d-grid" src="assets/graph-grid.svg" alt="" draggable="false">
        <div class="d-plot">${opt.canvas ? `<canvas width="${CW}" height="${CH}"></canvas>` : ""}${inner || ""}</div>
        <i class="d-head"></i>
      </div><div class="d-ruler">${ticks}</div>`;
  }
  // 캔버스: 칸(4px) 단위로 채우기
  const ctxOf = (root, i = 0) => {
    const cv = root.querySelectorAll(".d-plot canvas")[i];
    const g = cv.getContext("2d"); g.imageSmoothingEnabled = false; g.clearRect(0, 0, CW, CH);
    return g;
  };
  const interp = (ts, vs, t) => {
    if (!ts.length) return null;
    if (t <= ts[0]) return vs[0];
    if (t >= ts[ts.length - 1]) return vs[vs.length - 1];
    let lo = 0, hi = ts.length - 1;
    while (hi - lo > 1) { const m = (lo + hi) >> 1; if (ts[m] <= t) lo = m; else hi = m; }
    const a = vs[lo], b = vs[hi];
    if (a == null || b == null) return a ?? b;
    return a + (b - a) * (t - ts[lo]) / (ts[hi] - ts[lo]);
  };
  const nearest = (ts, t) => {
    let best = -1, d = Infinity;
    ts.forEach((x, i) => { const dd = Math.abs(x - t); if (dd < d) { d = dd; best = i; } });
    return best;
  };
  const yLabels = (lo, hi, fmt) => [40, 84, 128].map((y) => {
    const v = hi - (y + 2) / PH * (hi - lo);
    return `<span class="yl" style="--t:${y - 15}">${fmt(v)}</span>`;
  }).join("");

  // ---------- 요소별 ----------
  const B = {};

  // 템포
  B.tempo = (c) => {
    const T = c.T, req = c.R.tempo_bpm, P = c.H.progressions || {};
    const cv = T.curve || { t: [], bpm: [] };
    const vals = cv.bpm.filter((v) => v != null);
    if (!vals.length && T.bpm) vals.push(T.bpm);
    if (req && c.RQ.tempo) vals.push(req);
    let lo = Math.min(...vals), hi = Math.max(...vals);
    const mid = (lo + hi) / 2, half = Math.max(12, (hi - lo) / 2 * 1.3);
    lo = mid - half; hi = mid + half;
    const span = c.dur;

    const tags = [];
    if (req && c.RQ.tempo && T.bpm) {
      const r = T.bpm / req;
      // ±5% 안이면 일치, 2배·절반의 ±6% 안이면 배수 (박 검출이 흔히 두 배로 잡음)
      tags.push(Math.abs(r - 1) <= 0.05 ? tag("g", "일치", "요청 bpm과")
        : Math.abs(r / 2 - 1) <= 0.06 || Math.abs(r * 2 - 1) <= 0.06 ? tag("y", "배수", "요청 bpm과")
        : tag("r", "불일치", "요청 bpm과"));
    }
    const sp = T.spread_bpm || 0;
    tags.push(sp <= 2 ? tag("g", "안정", "곡 안 템포") : sp <= 6 ? tag("y", "주의", "곡 안 템포") : tag("r", "급변", "곡 안 템포"));

    const bb = Math.max(1, Math.min(8, P.bar_beats || 4));
    const reqY = req && c.RQ.tempo ? (hi - req) / (hi - lo) * PH : null;
    const html = `
      ${head("템포 흐름", "격자를 누르면 그 자리로 이동", true)}
      ${chart(span, yLabels(lo, hi, (v) => v.toFixed(0)) + (reqY != null ? `<span class="yl rq" style="--t:${Math.max(2, Math.min(PH - 16, reqY - 18))}; right:auto; left:calc(8 * var(--f))">요청 ${req} bpm</span>` : ""), { canvas: true })}
      ${legend([["#3A5A40", "측정한 템포"], ...(reqY != null ? [["#9B2226", "요청한 템포(점선)"]] : [])])}
      ${head("박 세기", `한 마디 ${bb}박 · 검출한 박 ${(T.beats || []).length}개`)}
      <div class="d-beat"><div class="bx">${Array.from({ length: bb }, (_, i) => `<i class="${i === 0 ? "down" : ""}"></i>`).join("")}</div><p data-beat>재생하면 박을 따라 칸이 켜집니다</p></div>
      ${head("숫자")}
      <ul class="d-list">
        <li><small>측정</small>${T.bpm ? T.bpm.toFixed(1) + " bpm" : "없음"}</li>
        <li><small>절반·2배</small>${T.bpm ? `${(T.bpm / 2).toFixed(1)} bpm · ${(T.bpm * 2).toFixed(1)} bpm` : "없음"}<span class="why">박 검출은 절반·2배로 잡히기도 함</span></li>
        <li><small>변동 폭</small>${sp} bpm<span class="why">곡 안에서 템포가 움직인 폭</span></li>
      </ul>`;
    return {
      tags, html,
      meas: T.bpm ? `${T.bpm.toFixed(1)} <small>bpm</small>` : "없음",
      draw(root) {
        const g = ctxOf(root);
        if (reqY != null) {
          g.fillStyle = "#9B2226";
          const y = Math.round(reqY / U);
          for (let x = 0; x < CW; x += 4) g.fillRect(x, Math.max(0, Math.min(CH - 1, y)), 2, 1);
        }
        g.fillStyle = "#3A5A40";
        let py = null;
        for (let x = 0; x < CW; x++) {
          const v = interp(cv.t, cv.bpm, (x + 0.5) / CW * span) ?? T.bpm;
          if (v == null) { py = null; continue; }
          const y = Math.max(0, Math.min(CH - 1, Math.round((hi - v) / (hi - lo) * CH)));
          const a = py == null ? y : Math.min(py, y), b = py == null ? y : Math.max(py, y);
          g.fillRect(x, a, 1, b - a + 1);
          py = y;
        }
      },
      now: (t) => { const v = interp(cv.t, cv.bpm, t) ?? T.bpm; return v ? `${mmss(t)} · ${v.toFixed(1)} bpm` : ""; },
      tick(root, t) {
        const beats = T.beats || [], downs = P.downbeats || [];
        const p = root.querySelector("[data-beat]"), boxes = root.querySelectorAll(".d-beat .bx i");
        if (!beats.length || t <= 0) return;
        let bi = -1; for (let i = 0; i < beats.length && beats[i] <= t; i++) bi = i;
        let di = -1; for (let i = 0; i < downs.length && downs[i] <= t; i++) di = i;
        let k = 0;
        if (di >= 0) { for (let i = bi; i >= 0 && beats[i] >= downs[di] - 0.05; i--) k++; k = Math.max(1, k); }
        else k = bi + 1;
        const on = ((k - 1) % bb + bb) % bb;
        boxes.forEach((b, i) => b.classList.toggle("on", bi >= 0 && i === on));
        const txt = di >= 0 ? `${di + 1}번째 마디 · ${on + 1}박` : `마디 시작 전 · ${Math.max(0, bi + 1)}박`;
        if (p.textContent !== txt) p.textContent = txt;
      },
    };
  };

  // 길이
  B.length = (c) => {
    const req = c.R.length_s && c.RQ.length ? c.R.length_s : null;
    const span = Math.max(c.dur, req || 0);
    const lanes = c.LANES, ps = c.I.per_second;
    const loud = ps.t.map((_, i) => lanes.reduce((a, s) => a + (ps.sone[s][i] || 0), 0));
    const mx = Math.max(...loud, 1e-6);
    const sil = (c.ST.form || []).filter((f) => f.label === "silence");
    const inner = sil.map((f) => blk(span, f.start, f.end, [0, PH], "#EFEBD6", "")).join("")
      + `<i class="vmark${c.dur / span > 0.8 ? " left" : ""}" style="left:${(c.dur / span * 100).toFixed(2)}%"><b>곡 끝 ${mmss(c.dur)}</b></i>`
      + (req ? `<i class="vmark rq${req / span > 0.8 ? " left" : ""}" style="left:${(req / span * 100).toFixed(2)}%; top:calc(28 * var(--f))"><b>요청 ${mmss(req)}</b></i>` : "");
    const html = `
      ${head("곡 길이와 소리 크기", "막대 = 1초마다 모든 스템 소리 크기 합", true)}
      ${chart(span, inner, { canvas: true })}
      ${legend([["#6F7A6E", "소리 크기"], ["#18221E", "곡 끝"], ...(req ? [["#9B2226", "요청한 길이(점선)"]] : []), ...(sil.length ? [["#EFEBD6", "조용한 구간"]] : [])])}
      ${head("숫자")}
      <ul class="d-list">
        <li><small>측정</small>${mmss(c.dur)} (${c.dur.toFixed(1)}초)</li>
        ${req ? `<li><small>요청</small><mark>${mmss(req)}</mark> (${req}초)</li>` : ""}
        <li><small>조용한 구간</small>${sil.length ? sil.map((f) => `${mmss(f.start)}–${mmss(f.end)}`).join(", ") : "없음"}</li>
      </ul>`;
    return {
      html, meas: `${mmss(c.dur)} <small>${c.dur.toFixed(1)}초</small>`,
      draw(root) {
        const g = ctxOf(root);
        g.fillStyle = "#6F7A6E";
        for (let x = 0; x < CW; x++) {
          const t = (x + 0.5) / CW * span;
          if (t > c.dur) break;
          const v = interp(ps.t, loud, t) || 0;
          const h = Math.round(v / mx * (CH - 8));
          if (h > 0) g.fillRect(x, CH - h, 1, h);
        }
      },
      now: (t) => { const i = Math.min(loud.length - 1, Math.floor(t)); return `${mmss(t)} · 소리 크기 ${Math.round((loud[i] || 0) / mx * 100)}%`; },
    };
  };

  // 악기 종류
  B.inst_kind = (c) => {
    const ps = c.I.per_second, N = ps.t.length;
    const order = c.cum.map(([s]) => s);
    const rows = c.cum.map(([s, v]) => {
      const a = c.astName[s], top = a && a.top;
      const why = !a ? "소리 분류를 하지 않는 스템이라 스템 이름 그대로"
        : !top ? "이 스템이 들리는 조각 없음"
        : a.used ? `소리 분류 1위 ${esc(top.ko)} ${pct1(top.aud)}`
        : `소리 분류 1위 ${esc(top.ko)} ${pct1(top.aud)} · 10% 미만이라 스템 이름`;
      return `<li><img class="ic" src="assets/bird-${s}.svg" alt="" draggable="false"><span style="min-width:calc(250 * var(--f))">${esc(c.stemKo(s))} 스템 → <b style="font-weight:normal">${esc(c.instName(s))}</b></span>
        <span class="hb" style="--lw:0; flex:1; gap:calc(10 * var(--f))"><i></i><span class="bar"><i style="width:${(v / c.cumTotal * 100).toFixed(1)}%; --c:${STEM_COL[s]}"></i></span><span>${pct(v / c.cumTotal)}</span></span>
        <span class="why" style="min-width:calc(330 * var(--f))">${why}</span></li>`;
    }).join("");
    const reqRows = (c.M.instruments || []).map((m) =>
      `<li><small>요청</small><mark>${esc(m.word)}</mark><span>→ ${esc(m.stem_ko)} 스템 ${pct(m.stem_share)}</span>
        <span class="why">${m.ast_ko ? `소리 분류 ${esc(m.ast_ko)} 평균 ${pct1(m.ast_mean)} · 최고 ${pct1(m.ast_max)} (${esc(m.ast_src)})` : "소리 분류 이름 없음"}</span></li>`).join("");
    const html = `
      ${head("시간에 따른 악기 비율", "1초마다 보컬을 뺀 악기끼리 비율", true)}
      ${chart(c.dur, "", { canvas: true })}
      ${legend(order.map((s) => [STEM_COL[s], esc(c.instName(s))]))}
      ${c.RQ.inst_kind && reqRows ? `${head("요청한 악기 단어")}<ul class="d-list">${reqRows}</ul>` : ""}
      ${head("스템마다 들리는 악기", "누적 음량 순 · 그 스템이 5% 넘게 들리는 10초 조각만 보고 이름을 정함")}
      <ul class="d-list">${rows}</ul>`;
    const shareAt = (i) => {
      const tot = c.INST.reduce((a, s) => a + (ps.share[s][i] || 0), 0);
      return Object.fromEntries(c.INST.map((s) => [s, tot > 0.02 ? (ps.share[s][i] || 0) / tot : 0]));
    };
    return {
      html,
      draw(root) {
        const g = ctxOf(root);
        for (let x = 0; x < CW; x++) {
          const i = Math.min(N - 1, Math.floor((x + 0.5) / CW * c.dur));
          const sh = shareAt(i);
          let y = CH;
          // 아래부터 누적 음량 큰 악기 순으로 쌓음
          order.forEach((s) => {
            const h = Math.round(sh[s] * CH);
            if (h <= 0) return;
            g.fillStyle = STEM_COL[s]; g.fillRect(x, y - h, 1, h); y -= h;
          });
        }
      },
      now: (t) => {
        const sh = shareAt(Math.min(N - 1, Math.floor(t)));
        const top = order.map((s) => [s, sh[s]]).sort((a, b) => b[1] - a[1]).filter(([, v]) => v > 0.01).slice(0, 2);
        return `${mmss(t)} · ` + (top.map(([s, v]) => `${c.instName(s)} ${pct(v)}`).join(", ") || "악기 소리 없음");
      },
    };
  };

  // 장르
  B.genre = (c) => {
    const G = c.G, top4 = G.rows.slice(0, 4), ts = G.t || [];
    const mxv = Math.max(1e-6, ...top4.flatMap((r) => r.values.map((v) => v || 0)));
    const lvl = (v) => HEAT[Math.max(0, Math.min(4, Math.ceil((v || 0) / mxv * 4)))];
    const cells = top4.map((r, ri) => r.values.map((v, i) =>
      blk(c.dur, Math.max(0, ts[i] - 5), Math.min(c.dur, ts[i] + 5), ri, lvl(v), "", `title="${esc(r.ko)} ${pct(v)} (${mmss(Math.max(0, ts[i] - 5))}–${mmss(Math.min(c.dur, ts[i] + 5))})"`)).join("")
      + `<span class="rl" style="--t:${ROW[ri][0] + 8}">${esc(r.ko)} ${pct(r.mean)}</span>`).join("");
    const maxRow = G.rows.length ? G.rows[0].mean : 1;
    const maxPar = G.parents && G.parents.length ? G.parents[0].mean : 1;
    const reqKo = new Set(c.RQ.genre ? (c.M.genre || []).map((m) => m.ko).filter(Boolean) : []);
    const reqRows = (c.M.genre || []).map((m) =>
      `<li><small>요청</small><mark>${esc(m.word)}</mark><span>→ ${m.ko ? `${esc(m.ko)} ${pct(m.share)}` : "맞는 스타일 이름 없음"}</span><span class="why">${m.rank ? `스타일 ${m.rank}위` : ""}</span></li>`).join("");
    const html = `
      ${head("시간에 따른 스타일 확률", "10초 조각마다 · 진할수록 높음", true)}
      ${chart(c.dur, cells)}
      ${legend([[HEAT[0], "낮음"], [HEAT[2], "중간"], [HEAT[4], `높음 (최고 ${pct(mxv)})`]])}
      ${c.RQ.genre && reqRows ? `${head("요청한 장르 단어")}<ul class="d-list">${reqRows}</ul>` : ""}
      <div class="d-cols">
        <div>${head("스타일", "곡 평균 확률 · 합이 100%가 아님")}${G.rows.slice(0, 8).map((r) => hb(reqKo.has(r.ko) ? `<mark>${esc(r.ko)}</mark>` : esc(r.ko), r.mean, maxRow, pct(r.mean), "#3A5A40", esc(r.parent_ko || ""))).join("")}</div>
        <div>${head("큰 갈래")}${(G.parents || []).slice(0, 6).map((p) => hb(esc(p.ko), p.mean, maxPar, pct(p.mean), "#588157")).join("")}</div>
      </div>
      <p class="d-note">${esc(G.note || "")}</p>`;
    return {
      html,
      now: (t) => {
        const i = nearest(ts, t);
        if (i < 0) return "";
        const top = G.rows.map((r) => [r.ko, r.values[i] || 0]).sort((a, b) => b[1] - a[1]).slice(0, 2);
        return `${mmss(t)} · ` + top.map(([k, v]) => `${k} ${pct(v)}`).join(", ");
      },
    };
  };

  // 화성
  B.harmony = (c) => {
    const H = c.H, P = H.progressions || {};
    const ch = c.chords.filter((x) => x.label !== "N");
    const blocks = ch.map((x) => {
      const f = c.chordFn(x.label) || { fn: "X", roman: "" };
      const w = (x.end - x.start) / c.dur * PW;
      return blk(c.dur, x.start, x.end, [0, 84], FN_COL[f.fn], w > 30 ? x.label : "", `title="${esc(x.label)} ${esc(f.roman)} · ${mmss(x.start)}"`);
    }).join("");
    const units = (P.units || []).map((u, i) => {
      const col = u.id ? PAT_COL[(u.id - 1) % PAT_COL.length] : "#DCD7BE";
      const w = (u.end - u.start) / c.dur * PW;
      return blk(c.dur, u.start, u.end, [88, PH], col, w > 50 ? unitLabel(u) : "", `data-unit="${i}" title="${esc(unitLabel(u))} · ${esc(u.section_ko || "")} ${mmss(u.start)} · 누르면 크게 보기"`);
    }).join("");
    const dedup = (a) => a.filter((x, i) => i === 0 || x !== a[i - 1]);
    const pats = (P.patterns || []).map((p) =>
      `<li><button type="button" class="plink" data-pid="${p.id}" style="--c:${PAT_COL[(p.id - 1) % PAT_COL.length]}" title="눌러서 크게 보기">${esc(p.name)}</button><span>${p.count}번 · ${p.bars}마디</span>
        <span class="chips" style="margin-left:calc(12 * var(--f))">${dedup(p.chords).map((l) => { const f = c.chordFn(l) || { fn: "X" }; return `<span class="chip" style="--c:${FN_COL[f.fn]}">${esc(l)}</span>`; }).join("")}</span></li>`).join("");
    const tops = (H.top_chords || []).map(([l, sec]) => {
      const f = c.chordFn(l) || { fn: "X", roman: "" };
      return `<span class="chip" style="--c:${FN_COL[f.fn]}">${esc(l)}<small>${esc(f.roman)} · ${Math.round(sec)}초</small></span>`;
    }).join("");
    const html = `
      ${head("코드 흐름", "위 = 코드(조성 기준 기능 색) · 아래 = 반복되는 진행, 누르면 크게 보기", true)}
      ${chart(c.dur, blocks + units)}
      ${legend([[0, "으뜸 계열", "assets/chord-T.svg"], [0, "버금딸림 계열", "assets/chord-S.svg"], [0, "딸림 계열", "assets/chord-D.svg"], [0, "조 밖", "assets/chord-X.svg"]])}
      ${head("많이 나온 코드", "나온 시간 합")}
      <div class="chips">${tops || "없음"}</div>
      ${head("반복되는 진행", (P.unit_bars ? `${P.unit_bars}마디 단위로 비교 · ` : "") + "이름을 누르면 크게 보기")}
      ${pats ? `<ul class="d-list">${pats}</ul>` : '<p class="d-note">반복되는 진행을 찾지 못했습니다</p>'}
      ${head("숫자")}
      <ul class="d-list">
        <li><small>조성</small>${esc(H.key || "없음")}${H.key_r != null ? `<span class="why">상관 ${H.key_r}</span>` : ""}</li>
        <li><small>2순위</small>${esc(H.key2 || "없음")}${H.key2_r != null ? `<span class="why">상관 ${H.key2_r}</span>` : ""}</li>
        <li><small>코드 바뀜</small>${H.n_changes ?? ch.length}번</li>
      </ul>`;
    const side = `<div class="d-chordnow"><div class="dc-box X" data-cbox><img src="assets/chord-X.svg" alt="" draggable="false"><span>-</span></div><p data-cname>코드 없음<small>지금 코드</small></p></div>`;
    let last = null;
    return {
      html, side,
      meas: `${esc(H.key || "없음")}${H.key2 ? ` <small>2순위 ${esc(H.key2)}</small>` : ""}`,
      now: (t) => mmss(t),
      tick(root, t) {
        const list = c.chords;
        let lo = 0, hi = list.length - 1, at = null;
        while (lo <= hi) { const m = (lo + hi) >> 1; if (list[m].start <= t) { at = list[m]; lo = m + 1; } else hi = m - 1; }
        if (at && t >= at.end) at = null;
        const lbl = at ? at.label : "N";
        if (lbl === last) return;
        last = lbl;
        const f = c.chordFn(lbl), box = root.querySelector("[data-cbox]"), nm = root.querySelector("[data-cname]");
        if (!box) return;
        const fn = f ? f.fn : "X";
        box.className = `dc-box ${fn}`;
        box.querySelector("img").src = `assets/chord-${fn}.svg`;
        box.querySelector("span").textContent = f ? (f.roman || "?") : "-";
        nm.innerHTML = (f ? `${esc(lbl)} <small>${esc(K().FN_FAMILY[fn])} · 지금 코드</small>` : `코드 없음<small>지금 코드</small>`);
      },
    };
  };

  // 구조: SongFormer가 붙인 구간 이름만 쓴다
  B.form = (c) => {
    const F = c.FORM || [];
    const inner = F.map((f) => blk(c.dur, f.start, f.end, [0, PH], FORM_COL[f.label] || "#DCD7BE", f.ko, `title="${esc(f.ko)} ${mmss(f.start)}–${mmss(f.end)}"`)).join("");
    const cnt = {};
    F.forEach((f) => { cnt[f.ko] = (cnt[f.ko] || 0) + 1; });
    const reqWords = c.RQ.form ? c.R.structure : [];
    const seq = F.map((f) =>
      `<li data-s="${f.start}" data-e="${f.end}"><small>${mmss(f.start)}</small><span>${esc(f.ko)}</span><span class="why">${Math.round(f.end - f.start)}초</span></li>`).join("");
    const usedLabels = [...new Set(F.map((f) => f.label))];
    const html = `
      ${head("곡 구조", "SongFormer가 붙인 구간 이름", true)}
      ${chart(c.dur, inner)}
      ${F.length ? legend(usedLabels.map((l) => [FORM_COL[l] || "#DCD7BE", esc(F.find((f) => f.label === l).ko)])) : '<p class="d-note">이 곡은 구간 이름을 얻지 못했습니다</p>'}
      ${reqWords.length ? `${head("요청한 구조 단어")}<div class="chips">${reqWords.map((w) => `<span class="chip"><mark>${esc(w)}</mark></span>`).join("")}</div>` : ""}
      ${F.length ? `<div class="d-cols">
        <div>${head("순서")}<ul class="d-list">${seq}</ul></div>
        <div>${head("구간마다 횟수")}${Object.entries(cnt).map(([k, v]) => hb(esc(k), v, Math.max(...Object.values(cnt)), `${v}번`, "#277DA1")).join("")}</div>
      </div>` : ""}`;
    return {
      html,
      now: (t) => {
        const f = F.find((x) => t >= x.start && t < x.end);
        return `${mmss(t)}${f ? " · " + f.ko : ""}`;
      },
    };
  };

  // 보컬
  B.vocal = (c) => {
    const V = c.V, VG = V.gender, sh = V.share || [], vt = (V.ast && V.ast.t) || [];
    const fc = VG && VG.female_curve ? VG.female_curve : null;
    const FEM = ["#EFEBD6", "#F9D0A4", "#F6A65A", "#FB8500", "#B85F00"];
    const cells = fc ? fc.map((v, i) => v == null ? "" :
      blk(c.dur, Math.max(0, vt[i] - 5), Math.min(c.dur, vt[i] + 5), 3, FEM[Math.max(0, Math.min(4, Math.round(v * 4)))], "", `title="여성 ${pct(v)} · ${mmss(Math.max(0, vt[i] - 5))}"`)).join("")
      + `<span class="rl" style="--t:${ROW[3][0] + 8}">여성 비율</span>` : "";
    const rows = (V.ast && V.ast.rows) || [];
    const mxr = Math.max(1e-6, ...rows.map((r) => r.mean || 0));
    const html = `
      ${head("시간에 따른 보컬", fc ? "위 = 1초마다 보컬 비율 · 맨 아래 줄 = 10초 조각마다 여성 비율" : "1초마다 보컬 비율", true)}
      ${chart(c.dur, cells, { canvas: true })}
      ${legend([["#FB8500", "보컬 비율"], ...(fc ? [["#EFEBD6", "여성 비율 낮음"], ["#B85F00", "여성 비율 높음"]] : [])])}
      <div class="d-cols">
        <div>${head("성별", VG ? `보컬이 들리는 10초 조각 ${VG.n_chunks}개` : "")}
          ${VG ? `<div class="hb" style="grid-template-columns: calc(110 * var(--f)) 1fr calc(110 * var(--f))"><span>여성 ${pct(VG.female)}</span><span class="bar"><i style="width:${VG.female * 100}%; --c:#FB8500"></i><i style="width:${VG.male * 100}%; --c:#277DA1"></i></span><span>남성 ${pct(VG.male)}</span></div>`
              : `<p class="d-note">${V.mean_share < 0.02 ? "보컬이 거의 없어 성별을 재지 않았습니다" : "성별 정보 없음"}</p>`}
          ${head("숫자")}<ul class="d-list"><li><small>보컬 비율</small>${pct(V.mean_share)}<span class="why">곡 평균, 모든 스템 중</span></li></ul></div>
        <div>${head("소리 분류", "곡 평균 확률")}${rows.map((r) => hb(esc(r.ko), r.mean || 0, mxr, pct1(r.mean), "#FB8500")).join("") || '<p class="d-note">없음</p>'}</div>
      </div>`;
    return {
      html,
      draw(root) {
        const g = ctxOf(root);
        g.fillStyle = "#FB8500";
        const top = fc ? ROW[2][1] / U : CH;   // 여성 비율 줄이 있으면 그 위까지만
        for (let x = 0; x < CW; x++) {
          const i = Math.min(sh.length - 1, Math.floor((x + 0.5) / CW * c.dur));
          const h = Math.round((sh[i] || 0) * top);
          if (h > 0) g.fillRect(x, top - h, 1, h);
        }
      },
      now: (t) => `${mmss(t)} · 보컬 ${pct(sh[Math.min(sh.length - 1, Math.floor(t))] || 0)}`,
    };
  };

  // ---------- 그리기와 매 프레임 ----------
  let st = null;
  function render(c, k) {
    const { CNAME } = K();
    $("detailTitle").textContent = CNAME[k];
    $("detailCap").textContent = !c.R.prompt ? "프롬프트 없이 측정만" : c.RQ[k] ? "요청한 요소" : "요청하지 않은 요소";
    const out = B[k](c);
    const root = $("dbody");
    const req = c.RQ[k] ? `<div class="d-kv"><b class="rq">요청</b><span><mark>${esc(c.REQW[k])}</mark></span></div>` : "";
    const side = (out.tags || []).join("") + (out.side || "");
    root.innerHTML = `<div class="d-sum">${req}<div class="d-kv"><b>측정</b><span>${out.meas || esc(c.meas[k])}</span></div>${side ? `<div class="d-side">${side}</div>` : ""}</div>` + out.html;
    root.scrollTop = 0;
    if (out.draw) out.draw(root);
    st = { c, k, out, root, charts: [...root.querySelectorAll(".d-chart")], blks: [...root.querySelectorAll("[data-s]")], nowEl: root.querySelector("[data-now]"), lastT: -1 };
    tick(c, K().audio.currentTime || 0, true);
  }
  function tick(c, t, force) {
    if (!st || st.c !== c) return;
    if (!force && Math.abs(t - st.lastT) < 0.03) return;
    st.lastT = t;
    st.charts.forEach((ch) => {
      const span = +ch.dataset.span || c.dur;
      ch.querySelector(".d-head").style.left = `calc(${(4 + Math.min(1, t / span) * PW).toFixed(1)} * var(--f))`;
    });
    st.blks.forEach((b) => b.classList.toggle("now", t > 0 && t >= +b.dataset.s && t < +b.dataset.e));
    if (st.nowEl && st.out.now) {
      const s = t > 0 ? "지금 " + st.out.now(t) : "";
      if (st.nowEl.textContent !== s) st.nowEl.textContent = s;
    }
    if (st.out.tick) st.out.tick(st.root, t);
    updateProg(t);
  }
  // ---------- 코드 진행 크게 보기 (popcon_eval/board_template.html의 팝업을 옮김) ----------
  // 마디마다 대표 코드를 큰 칸으로. 재생 중이면 지금 칸에 굵은 테두리. '이어 듣기'면 재생 따라 다음 묶음으로 넘어감
  const FN_SHORT = { T: "으뜸", S: "버금딸림", D: "딸림", X: "조 밖" };
  const unitLabel = (u) => u.pickup ? "못갖춘마디" : (u.name || "한 번만 나온 진행");
  const pv = document.createElement("div");
  pv.className = "pv"; pv.id = "pv"; pv.hidden = true;
  pv.innerHTML = `<div class="pv-box" role="dialog" aria-modal="true" aria-label="코드 진행 크게 보기">
      <div class="pv-top"><b class="pv-name" id="pvTitle"></b><span class="pv-meta" id="pvMeta"></span><button type="button" class="pbtn" id="pvClose">닫기</button></div>
      <p class="pv-note" id="pvNote"></p>
      <div class="pv-bars" id="pvBars"></div>
      <p class="pv-sub">박마다 검출한 코드 (그래프 위 코드 줄과 같은 값)</p>
      <div class="pv-raw" id="pvRaw"></div>
      <p class="pv-sub" id="pvOccHead"></p>
      <div class="pv-occ" id="pvOcc"></div>
      <div class="pv-ctl"><button type="button" class="pbtn" id="pvPrev">◀ 앞 묶음</button><button type="button" class="pbtn pri" id="pvOnce">▶ 이 묶음만 듣기</button><button type="button" class="pbtn" id="pvFollow">여기부터 이어 듣기</button><button type="button" class="pbtn" id="pvLoop" aria-pressed="false">이 묶음 반복</button><button type="button" class="pbtn" id="pvNext">다음 묶음 ▶</button><span class="pv-time" id="pvTime"></span></div>
    </div>`;
  document.body.appendChild(pv);
  let pvC = null, pvIdx = -1, pvStopAt = null, pvFollowing = false, pvLoop = null;
  const PU = () => (pvC && pvC.H.progressions && pvC.H.progressions.units) || [];
  function clipChords(list, a, b) {
    const out = [];
    list.forEach(([s, e, lab]) => {
      const s2 = Math.max(s, a), e2 = Math.min(e, b);
      if (e2 - s2 <= 0.01) return;
      if (out.length && out[out.length - 1][2] === lab) out[out.length - 1][1] = e2; else out.push([s2, e2, lab]);
    });
    return out;
  }
  function unitBarsTimes(u) {
    if (u.bars && u.bars.length) return u.bars.map(([a, b]) => [a, b]);
    const P = pvC.H.progressions, nb = Math.max(1, Math.round((u.beats || P.bar_beats) / (P.bar_beats || 4)));
    return Array.from({ length: nb }, (_, k) => [u.start + (u.end - u.start) * k / nb, u.start + (u.end - u.start) * (k + 1) / nb]);
  }
  function renderProg(i) {
    const units = PU();
    if (!units[i]) return;
    pvIdx = i;
    const c = pvC, u = units[i], bars = unitBarsTimes(u), nb = bars.length;
    const col = u.id ? PAT_COL[(u.id - 1) % PAT_COL.length] : "#DCD7BE";
    const same = u.id ? units.map((x, j) => [x, j]).filter(([x]) => x.id === u.id) : [];
    $("pvTitle").textContent = unitLabel(u);
    $("pvTitle").style.setProperty("--c", col);
    $("pvTitle").classList.toggle("light", darkTxt(col));
    $("pvMeta").textContent = `${mmss(u.start)}–${mmss(u.end)} · ${u.section_ko || "구간 없음"} · ${u.pickup ? `첫 마디 앞 ${u.beats || ""}박` : nb + "마디"}` +
      (u.id ? ` · 이 곡에서 ${same.length}번 나옴` : "") + (u.sim != null ? ` · 처음 나온 것들과의 닮음 ${u.sim.toFixed(2)}` : "");
    $("pvNote").textContent = u.pickup ? "첫 마디 첫 박 앞에 나오는 박들. 진행 묶기에는 넣지 않음"
      : u.id ? "큰 칸 = 같은 진행으로 묶인 자리들의 화음 소리를 평균 내어 맞춘 대표 코드 (칸 너비 = 길이)"
      : "큰 칸 = 이 자리의 화음 소리를 반 마디씩 평균 내어 맞춘 코드 (칸 너비 = 길이)";
    $("pvBars").style.setProperty("--cols", Math.min(nb, 4));
    $("pvBars").innerHTML = bars.map(([bs, be], k) => {
      const cells = clipChords(u.chords || [], bs, be).map(([a, b, lab]) => {
        const frac = (b - a) / Math.max(0.01, be - bs);
        const f = lab === "N" ? null : (c.chordFn(lab) || { fn: "X", roman: "" });
        if (!f) return `<div class="pv-cell" data-a="${a}" data-b="${b}" style="flex:${frac}; --c:#EFEBD6; --tc:#6B6F5E"><span>쉼</span></div>`;
        return `<div class="pv-cell" data-a="${a}" data-b="${b}" style="flex:${frac}; --c:${FN_COL[f.fn]}; --tc:${FN_TXT[f.fn]}" title="${esc(lab)} · ${esc(K().FN_FAMILY[f.fn])}">` +
          `<b>${esc(f.roman || lab)}</b><span>${esc(lab)}</span>${frac >= 0.45 ? `<small>${FN_SHORT[f.fn]}${/m$/.test(lab) ? " · 단3화음" : ""}</small>` : ""}</div>`;
      }).join("");
      return `<div class="pv-bar"><p class="bn">${u.pickup ? "못갖춘마디" : (k + 1) + "마디"}</p><div class="cells">${cells}</div></div>`;
    }).join("");
    const raw = clipChords(c.chords.map((x) => [x.start, x.end, x.label]), u.start, u.end);
    $("pvRaw").innerHTML = raw.map(([a, b, lab]) => {
      const frac = (b - a) / (u.end - u.start), f = lab === "N" ? null : (c.chordFn(lab) || { fn: "X" });
      return `<div style="flex:${frac}; --c:${f ? FN_COL[f.fn] : "#EFEBD6"}; --tc:${f ? FN_TXT[f.fn] : "#6B6F5E"}" title="${esc(lab)}">${frac > 0.05 && lab !== "N" ? esc(lab) : ""}</div>`;
    }).join("");
    $("pvOccHead").textContent = u.id ? "같은 진행이 나온 자리 (누르면 그 자리로)" : "앞뒤 묶음 (누르면 그 자리로)";
    const occ = u.id ? same : [[units[i - 1], i - 1], [u, i], [units[i + 1], i + 1]].filter(([x]) => x);
    $("pvOcc").innerHTML = occ.map(([x, j]) => `<button type="button" class="pbtn${j === i ? " cur" : ""}" data-j="${j}">${mmss(x.start)} ${esc(x.section_ko || "")}${x.id && !u.id ? " · " + esc(x.name) : x.pickup ? " · 못갖춘마디" : ""}</button>`).join("");
    $("pvPrev").disabled = i <= 0; $("pvNext").disabled = i >= units.length - 1;
    if (pvLoop) { pvLoop = { a: u.start, b: u.end }; }
    updateProg(K().audio.currentTime || 0);
  }
  let hooked = false;
  function openProg(c, i) {
    if (i < 0) return;
    // 화면이 가려져 매 프레임 그리기가 멈춰도 반복·멈춤이 되게 재생 시간 이벤트에도 건다
    if (!hooked) { hooked = true; K().audio.addEventListener("timeupdate", () => updateProg(K().audio.currentTime)); }
    pvC = c;
    pv.hidden = false;
    renderProg(i);
    $("pvClose").focus();
  }
  function closeProg() {
    pv.hidden = true; pvStopAt = null; pvFollowing = false; setLoop(null);
  }
  function setLoop(on) {
    const u = PU()[pvIdx];
    pvLoop = on && u ? { a: u.start, b: u.end } : null;
    $("pvLoop").setAttribute("aria-pressed", String(!!pvLoop));
    $("pvLoop").textContent = pvLoop ? "반복 끄기" : "이 묶음 반복";
  }
  function updateProg(t) {
    if (pv.hidden) return;
    const audio = K().audio;
    if (pvStopAt != null && t >= pvStopAt - 0.05) { pvStopAt = null; audio.pause(); }
    if (pvLoop && !audio.paused && (t >= pvLoop.b - 0.03 || t < pvLoop.a - 0.5)) { K().seek(pvLoop.a); return; }
    if (pvFollowing && !audio.paused) {
      const j = PU().findIndex((u) => t >= u.start && t < u.end);
      if (j >= 0 && j !== pvIdx) return renderProg(j);
    }
    pv.querySelectorAll(".pv-cell").forEach((x) => x.classList.toggle("now", t > 0 && t >= +x.dataset.a && t < +x.dataset.b));
    const u = PU()[pvIdx];
    const s = u ? `${mmss(t)} · 이 묶음 ${mmss(u.start)}–${mmss(u.end)}` : "";
    if ($("pvTime").textContent !== s) $("pvTime").textContent = s;
  }
  const play = () => K().audio.play().catch(() => {});
  $("pvClose").onclick = closeProg;
  pv.addEventListener("click", (e) => { if (e.target === pv) closeProg(); });
  $("pvOcc").addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    const j = +b.dataset.j; pvFollowing = false; renderProg(j); K().seek(PU()[j].start);
  });
  $("pvPrev").onclick = () => { pvFollowing = false; renderProg(pvIdx - 1); K().seek(PU()[pvIdx].start); };
  $("pvNext").onclick = () => { pvFollowing = false; renderProg(pvIdx + 1); K().seek(PU()[pvIdx].start); };
  $("pvOnce").onclick = () => { const u = PU()[pvIdx]; pvFollowing = false; setLoop(null); pvStopAt = u.end; K().seek(u.start); play(); };
  $("pvFollow").onclick = () => { const u = PU()[pvIdx]; pvStopAt = null; setLoop(null); pvFollowing = true; K().seek(u.start); play(); };
  $("pvLoop").onclick = () => {
    if (pvLoop) return setLoop(null);
    pvFollowing = false; pvStopAt = null; setLoop(true); K().seek(pvLoop.a); play();
  };
  document.addEventListener("keydown", (e) => {
    if (pv.hidden) return;
    if (e.key === "Escape") { e.preventDefault(); closeProg(); }
    else if (e.key === "ArrowLeft" && !$("pvPrev").disabled) $("pvPrev").click();
    else if (e.key === "ArrowRight" && !$("pvNext").disabled) $("pvNext").click();
  });
  window.addEventListener("hashchange", () => { if (!pv.hidden) closeProg(); });

  // 진행 이름·진행 칸을 누르면 크게 보기, 그래프의 나머지를 누르면 그 시간으로
  $("dbody").addEventListener("click", (e) => {
    const pl = e.target.closest("[data-pid]");
    if (pl && st) { pvC = st.c; return openProg(st.c, PU().findIndex((u) => u.id === +pl.dataset.pid)); }
    const un = e.target.closest("[data-unit]");
    if (un && st) return openProg(st.c, +un.dataset.unit);
    const ch = e.target.closest(".d-chart");
    if (!ch) return;
    const r = ch.querySelector(".d-plot").getBoundingClientRect();
    const p = Math.max(0, Math.min(1, (e.clientX - r.left) / r.width));
    K().seek(Math.min(st ? st.c.dur : 0, p * (+ch.dataset.span || 0)));
  });

  window.PopConDetail = {
    render, tick: (c, t) => tick(c, t), openProg,
    lib: { STEM_COL, FN_COL, FORM_COL, PAT_COL, HEAT, darkTxt, interp, nearest, unitLabel },
  };
})();
