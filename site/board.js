// 분석 화면: 분석 중 → 항목별 분석(8개 칸) → 악기 스템별
// 주소: #/job/<작업 id> 분석 중, #/a/<id> 항목별 분석, #/a/<id>/stems 악기 스템별
// 8개 요소의 요청·측정 문구는 popcon_eval/board_template_dev.html 의 규칙을 그대로 따른다
(() => {
  const body = document.body;
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const pct = (v) => v == null ? "없음" : Math.round(v * 100) + "%";
  const mmss = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

  let cur = null;          // 지금 연 곡: { id, D, ... }
  let tab = "items";       // items | graph
  const audio = new Audio();
  audio.preload = "metadata";

  function setView(v) {
    if (body.dataset.view !== v) window.scrollTo(0, 0);
    body.dataset.view = v;
    $("tabImg").src = tab === "graph" ? "assets/tab-graph.svg" : "assets/tab-items.svg";
  }

  // ---------------- 주소 ----------------
  let pollTimer = 0;
  function route() {
    clearInterval(pollTimer);
    const h = decodeURIComponent(location.hash || "");
    let m;
    if ((m = /^#\/a\/([^/]+)(?:\/(stems)|\/d\/(\w+))?$/.exec(h))) return openBoard(m[1], m[2] ? "stems" : m[3] ? "d:" + m[3] : "");
    if ((m = /^#\/job\/([^/]+)$/.exec(h))) return openJob(m[1]);
    audio.pause();
    setView("home");
    if (window.PopConHome) window.PopConHome.reset();
  }
  window.addEventListener("hashchange", route);

  // ---------------- 올리기와 분석 중 ----------------
  function waitScreen(name, meta, err) {
    $("wTitle").textContent = err ? "분석하지 못했습니다" : "분석 중";
    $("wName").textContent = name || "";
    $("wMeta").textContent = meta || "";
    $("wErr").textContent = err || "";
    $("wHome").hidden = !err;
    if (err) $("wSteps").innerHTML = "";
    setView("wait");
  }

  async function start(file, prompt) {
    $("wSteps").innerHTML = "";
    waitScreen(file.name, "올리는 중…");
    try {
      const r = await fetch("/api/analyze", {
        method: "POST", body: file,
        headers: { "X-Filename": encodeURIComponent(file.name), "X-Prompt": encodeURIComponent(prompt || "") },
      });
      const j = await r.json();
      if (!r.ok) throw new Error(j.error || r.statusText);
      location.hash = `#/job/${encodeURIComponent(j.id)}`;
    } catch (e) {
      waitScreen(file.name, "", "올리지 못했습니다: " + e.message);
    }
  }

  function openJob(jid) {
    audio.pause();
    setView("wait");
    const tick = async () => {
      let job;
      try {
        const r = await fetch(`/api/job/${encodeURIComponent(jid)}`);
        job = await r.json();
        if (!r.ok) throw new Error(job.error || r.statusText);
      } catch (e) {
        clearInterval(pollTimer);
        return waitScreen("", "", "진행 상황을 받지 못했습니다: " + e.message);
      }
      const all = [...job.steps, "결과 정리"];
      $("wSteps").innerHTML = all.map((s, i) => {
        const cls = job.state === "done" || i < job.step_index ? "done" : i === job.step_index ? "now" : "";
        return `<li class="${cls}">${esc(s)}</li>`;
      }).join("");
      if (job.state === "queued") waitScreen(job.title, `차례를 기다리는 중 · 앞에 ${job.ahead}곡`);
      else if (job.state === "running") waitScreen(job.title, `${mmss(job.elapsed)} 지남 · 한 곡에 보통 2~4분 (서버를 켠 뒤 첫 곡은 모델을 불러오느라 더 걸림)`);
      else if (job.state === "done") { clearInterval(pollTimer); location.replace(`#/a/${encodeURIComponent(jid)}`); }
      else if (job.state === "error") { clearInterval(pollTimer); waitScreen(job.title, "", "분석 중 오류: " + job.error); }
    };
    tick();
    pollTimer = setInterval(tick, 1500);
  }

  // ---------------- 결과 열기 ----------------
  async function openBoard(id, sub) {
    if (!cur || cur.id !== id) {
      waitScreen("", "결과를 불러오는 중…");
      $("wSteps").innerHTML = "";
      let ext = ".mp3";
      try {
        const r = await fetch(`/board/${encodeURIComponent(id)}/board.json`);
        if (!r.ok) throw new Error(r.status === 404 ? "결과 파일이 없습니다" : r.statusText);
        const D = await r.json();
        cur = build(id, D);
        // 음원은 올린 파일의 확장자 그대로 audio.<확장자>로 저장된다 (popcon_eval/board.py render)
        const m = /\.[^.\\/]+$/.exec((D.meta && D.meta.file) || "");
        if (m) ext = m[0].toLowerCase();
      } catch (e) {
        return waitScreen("", "", "결과를 열지 못했습니다: " + e.message);
      }
      audio.src = `/board/${encodeURIComponent(id)}/audio${ext}`;
      heard = false;
    }
    $("stemsBack").href = $("detailBack").href = `#/a/${encodeURIComponent(id)}`;
    if (sub.startsWith("d:")) {
      const k = sub.slice(2);
      if (!CK.includes(k)) { location.replace(`#/a/${encodeURIComponent(id)}`); return; }
      window.PopConDetail.render(cur, k);
      setView("detail");
    } else setView(sub === "stems" ? "stems" : tab === "graph" ? "graph" : "board");
    paint(true);
  }

  // 탭
  document.querySelectorAll(".tab").forEach((b) => b.addEventListener("click", () => {
    if (!cur) return;
    tab = b.dataset.tab;
    const want = `#/a/${encodeURIComponent(cur.id)}`;
    if (location.hash !== want) location.hash = want;
    else setView(tab === "graph" ? "graph" : "board");
  }));

  // ---------------- 8개 요소 ----------------
  const CK = ["inst_kind", "inst_vol", "tempo", "genre", "harmony", "length", "form", "vocal"];
  const CNAME = { inst_kind: "악기 종류", inst_vol: "악기 음량", tempo: "템포", genre: "장르", harmony: "화성", length: "길이", form: "구조", vocal: "보컬" };
  const TECH = new Set(["Strum", "Pizzicato", "Steel guitar, slide guitar"]);
  const PCN = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 };
  const pcOf = (n) => { let p = PCN[n[0]]; for (const c of n.slice(1)) p += c === "#" ? 1 : c === "b" ? -1 : 0; return (p + 12) % 12; };
  const FN_MAJ = { "0M": ["I", "T"], "2m": ["ii", "S"], "4m": ["iii", "T"], "5M": ["IV", "S"], "5m": ["iv", "S"], "7M": ["V", "D"], "9m": ["vi", "T"] };
  const FN_MIN = { "0m": ["i", "T"], "3M": ["III", "T"], "5m": ["iv", "S"], "5M": ["IV", "S"], "7m": ["v", "D"], "7M": ["V", "D"], "8M": ["VI", "S"], "10M": ["VII", "D"] };
  const ROMAN = ["I", "♭II", "II", "♭III", "III", "IV", "♯IV", "V", "♭VI", "VI", "♭VII", "VII"];
  const FN_MAIN = { T: "으뜸화음", S: "버금딸림화음", D: "딸림화음" };
  const FN_FAMILY = { T: "으뜸 계열", S: "버금딸림 계열", D: "딸림 계열", X: "조 밖" };

  function build(id, D) {
    D.instruments.ast.groups.forEach((g) => { g.rows = g.rows.filter((r) => !TECH.has(r.label)); });
    const R = D.requirements, M = D.req_match, dur = D.meta.duration;
    const I = D.instruments, T = D.tempo, H = D.harmony, G = D.genre, V = D.vocals, ST = D.structure;
    const LANES = I.lanes, LKO = I.lanes_ko;
    const stemKo = (s) => LKO[LANES.indexOf(s)];
    const INST = LANES.filter((s) => s !== "vocals");
    const instNorm = (sh) => {
      const tot = INST.reduce((p, s) => p + (sh[s] || 0), 0), d = Math.max(0.25, tot);
      return Object.fromEntries(INST.map((s) => [s, (sh[s] || 0) / d]));
    };
    const IMEAN = instNorm(I.mean_share);

    // 프롬프트를 8개 요소로 나눈 단어 (요청)
    const REQW = {
      inst_kind: R.instruments.map((i) => i.word).join(", "),
      inst_vol: R.volume.map((v) => `${v.word} ${v.kind === "lead" ? "앞으로" : "뒤로"}`).join(", "),
      tempo: R.tempo_bpm ? `${R.tempo_bpm} bpm` : "",
      genre: R.genre.join(", "),
      harmony: [R.harmony.key, R.harmony.chords.join("-")].filter(Boolean).join(", "),
      length: R.length_s ? mmss(R.length_s) : "",
      form: R.structure.join(", "),
      vocal: R.vocals.words.join(", "),
    };
    const RQ = Object.fromEntries(CK.map((k) => [k, !!(R.prompt && REQW[k])]));

    // 악기 이름: 그 스템이 들리는 10초 조각(비율 5% 이상)만 보고 AudioSet 1위가 10% 이상이면 그 이름, 아니면 스템 이름
    const chunkOn = (s) => I.ast.t.map((c) => {
      const a = I.per_second.share[s], lo = Math.max(0, Math.floor(c - 5)), hi = Math.min(a.length, Math.ceil(c + 5));
      let sum = 0; for (let k = lo; k < hi; k++) sum += a[k] || 0;
      return hi > lo && sum / (hi - lo) >= 0.05;
    });
    const astName = Object.fromEntries(I.ast.groups.map((g) => {
      const on = chunkOn(g.stem), nOn = on.filter(Boolean).length;
      const scored = g.rows.map((r) => ({ ...r, aud: nOn ? r.values.reduce((p, v, i) => p + (on[i] ? v || 0 : 0), 0) / nOn : 0 })).sort((a, b) => b.aud - a.aud);
      return [g.stem, { top: scored[0] || null, used: !!(scored[0] && scored[0].aud >= 0.10) }];
    }));
    const instName = (s) => { const a = astName[s]; return a && a.used ? a.top.ko : (s === "other" ? "그 외 악기" : stemKo(s)); };
    const cum = INST.map((s) => [s, I.per_second.sone[s].reduce((a, b) => a + (b || 0), 0)]).sort((a, b) => b[1] - a[1]);
    const cumTotal = cum.reduce((a, [, v]) => a + v, 0) || 1;
    const shown = cum.filter(([, v]) => v / cumTotal >= 0.01).slice(0, 3);
    const nameCount = {};
    shown.forEach(([s]) => { nameCount[instName(s)] = (nameCount[instName(s)] || 0) + 1; });
    const shownName = (s) => nameCount[instName(s)] > 1 && instName(s) !== stemKo(s) ? `${instName(s)}(${stemKo(s)} 스템)` : instName(s);

    // 측정값 (짧게) + 마우스를 올리면 보이는 설명
    const meas = {}, tip = {};
    meas.inst_kind = shown.map(([s]) => shownName(s)).join(", ") || "없음";
    tip.inst_kind = "누적 음량 순: " + cum.map(([s, v]) => `${instName(s)} ${pct(v / cumTotal)}`).join(", ");
    const topShares = INST.map((s) => [stemKo(s), IMEAN[s]]).sort((a, b) => b[1] - a[1]);
    meas.inst_vol = topShares.slice(0, 3).map(([k, v]) => `${k} ${pct(v)}`).join(", ");
    tip.inst_vol = "악기끼리 비율(보컬 뺌, 곡 평균). 누르면 악기 스템별로";
    meas.tempo = T.bpm ? `${T.bpm.toFixed(1)} bpm` : "없음";
    tip.tempo = T.bpm ? `절반 ${(T.bpm / 2).toFixed(1)}, 2배 ${(T.bpm * 2).toFixed(1)}, 곡 안 변동 폭 ${T.spread_bpm} bpm` : "";
    meas.genre = G.rows.slice(0, 2).map((g) => `${g.ko} ${pct(g.mean)}`).join(", ") || "없음";
    tip.genre = G.source === "discogs400" ? "스타일마다 확률(곡 평균). 여러 개가 함께 높을 수 있어 합이 100%가 아님" : "장르 비율(곡 평균)";
    meas.harmony = H.key || "없음";
    tip.harmony = H.top_chords ? "많이 나온 코드: " + H.top_chords.slice(0, 6).map((c) => c[0]).join(", ") : "";
    meas.length = mmss(dur);
    tip.length = `${dur.toFixed(1)}초`;
    const FORM = ST.form && ST.form.length ? ST.form.filter((f) => f.label !== "silence") : null;
    if (FORM) {
      const cnt = {};
      FORM.forEach((f) => { cnt[f.ko] = (cnt[f.ko] || 0) + 1; });
      const order = ["코러스", "벌스", "프리코러스", "브리지", "간주", "인트로", "아웃트로"];
      meas.form = order.filter((k) => cnt[k]).slice(0, 3).map((k) => `${k} ${cnt[k]}번`).join(", ") || `${FORM.length}개 구간`;
      tip.form = "순서: " + FORM.map((f) => f.ko).join(" → ");
    } else {
      meas.form = "구간 이름 없음";
      tip.form = "";
    }
    const VG = V.gender;
    meas.vocal = VG ? `여성 ${pct(VG.female)}, 남성 ${pct(VG.male)}` : (V.mean_share < 0.02 ? "보컬 거의 없음" : `보컬 비율 ${pct(V.mean_share)}`);
    tip.vocal = `보컬 비율 ${pct(V.mean_share)}` + (VG ? `, 성별 비는 보컬이 들리는 10초 조각 ${VG.n_chunks}개에서 계산` : "");

    // 코드 기능 (검출한 조성 기준)
    const keyM = /^([A-G][#b]?)\s*(장조|단조)/.exec(H.key || "");
    const KEY = keyM ? { pc: pcOf(keyM[1]), minor: keyM[2] === "단조" } : null;
    const chordFn = (lbl) => {
      const m = /^([A-G][#b]?)(m?)$/.exec(lbl || "");
      if (!m) return null;
      if (!KEY) return { fn: "X", roman: "" };
      const iv = (pcOf(m[1]) - KEY.pc + 12) % 12, minor = m[2] === "m";
      const hit = (KEY.minor ? FN_MIN : FN_MAJ)[`${iv}${minor ? "m" : "M"}`];
      return { fn: hit ? hit[1] : "X", roman: hit ? hit[0] : (minor ? ROMAN[iv].toLowerCase() : ROMAN[iv]) };
    };

    return { id, D, R, M, dur, RQ, REQW, meas, tip, I, H, T, G, V, ST, FORM, KEY, LANES, INST, IMEAN, cum, cumTotal,
             chordFn, chords: H.chords || [], astName, instName, stemKo };
  }

  // ---------------- 그리기 ----------------
  const COLS = [56, 360, 664, 968], ROWS = [540, 728];
  function paintBoard(c) {
    const { D, R, RQ, REQW } = c;
    $("songName").textContent = D.meta.name ? `곡 ${D.meta.name} · ${mmss(c.dur)}` : "";
    $("songName").title = D.meta.name || "";
    const keys = CK.filter((k) => RQ[k]);
    const rw = $("reqWords");
    if (!R.prompt) rw.innerHTML = '<span class="none">프롬프트 없이 올린 곡이라 8개 요소를 측정만 합니다</span>';
    else if (!keys.length) rw.innerHTML = '<span class="none">프롬프트에서 뽑은 요구사항이 없습니다</span>';
    else rw.innerHTML = keys.map((k) => `<mark>${esc(REQW[k])}</mark>`).join(", ");
    rw.title = R.prompt ? `프롬프트: ${R.prompt}` : "";

    // 요청한 요소(밝은 칸)가 앞, 요청하지 않은 요소(어두운 칸)가 뒤
    const order = [...keys, ...CK.filter((k) => !RQ[k])];
    $("cards").innerHTML = order.map((k, i) => {
      const req = RQ[k], go = k === "inst_vol" ? "stems" : `d/${k}`;
      const rows = req
        ? `<div class="c-row" style="top:calc(49 * var(--f))"><b class="rq">요청</b><span><mark>${esc(REQW[k])}</mark></span></div>
           <div class="c-row" style="top:calc(98 * var(--f))"><b>측정</b><span>${esc(c.meas[k])}</span></div>`
        : `<div class="c-row" style="top:calc(49 * var(--f))"><b>측정</b><span>${esc(c.meas[k])}</span></div>`;
      return `<div class="card link${req ? "" : " quiet"}" style="--x:${COLS[i % 4]}; --y:${ROWS[Math.floor(i / 4)]}"
        title="${esc(c.tip[k])}" role="link" tabindex="0" data-go="${go}">
        <p class="c-t">${CNAME[k]}</p>${rows}<span class="c-go">${k === "inst_vol" ? "스템별 보기" : "자세히"} ▶</span></div>`;
    }).join("");
  }
  $("cards").addEventListener("click", (e) => {
    const card = e.target.closest("[data-go]");
    if (card && cur) location.hash = `#/a/${encodeURIComponent(cur.id)}/${card.dataset.go}`;
  });
  $("cards").addEventListener("keydown", (e) => {
    if ((e.key === "Enter" || e.key === " ") && e.target.matches("[data-go]")) { e.preventDefault(); e.target.click(); }
  });

  // ---------------- 재생기 (두 화면이 같은 소리를 씀) ----------------
  let volLevel = 4, muted = false, heard = false;
  audio.volume = volLevel / 5;
  const players = [];
  function makePlayer(root) {
    root.innerHTML = `
      <button type="button" class="pl-btn" aria-label="재생"><img src="assets/play.svg" alt="" draggable="false"></button>
      <span class="pl-time">0:00 / 0:00</span>
      <div class="pl-track" role="slider" tabindex="0" aria-label="재생 위치" aria-valuemin="0">
        <img class="pl-trackimg" src="assets/track.svg" alt="" draggable="false">
        <img class="pl-fill" src="assets/fill.svg" alt="" draggable="false">
        <img class="pl-handle" src="assets/handle.svg" alt="" draggable="false">
      </div>
      <button type="button" class="pl-vol" aria-label="소리 끄기"><img src="assets/vol.svg" alt="" draggable="false"></button>
      <div class="pl-bars" role="slider" tabindex="0" aria-label="음량" aria-valuemin="0" aria-valuemax="5">${[0, 1, 2, 3, 4].map((i) => `<i style="left:calc(${i * 12 + 2} * var(--f)); height:calc(${8 + i * 4} * var(--f))"></i>`).join("")}</div>`;
    const P = {
      btn: root.querySelector(".pl-btn"), img: root.querySelector(".pl-btn img"), time: root.querySelector(".pl-time"),
      track: root.querySelector(".pl-track"), fill: root.querySelector(".pl-fill"), handle: root.querySelector(".pl-handle"),
      vol: root.querySelector(".pl-vol"), bars: root.querySelector(".pl-bars"), last: "",
    };
    P.btn.addEventListener("click", toggle);
    const seekTo = (e) => {
      const r = P.track.getBoundingClientRect(), inner = r.width * 412 / 420, x0 = r.left + r.width * 4 / 420;
      const p = Math.max(0, Math.min(1, (e.clientX - x0) / inner));
      if (isFinite(audio.duration)) { audio.currentTime = p * audio.duration; heard = true; paint(); }
    };
    P.track.addEventListener("pointerdown", (e) => { P.track.setPointerCapture(e.pointerId); seekTo(e); });
    P.track.addEventListener("pointermove", (e) => { if (P.track.hasPointerCapture(e.pointerId)) seekTo(e); });
    P.track.addEventListener("keydown", (e) => {
      const d = e.key === "ArrowRight" ? 5 : e.key === "ArrowLeft" ? -5 : 0;
      if (d && isFinite(audio.duration)) { e.preventDefault(); audio.currentTime = Math.max(0, Math.min(audio.duration, audio.currentTime + d)); heard = true; paint(); }
    });
    P.vol.addEventListener("click", () => { muted = !muted; applyVol(); });
    const setBars = (e) => {
      const r = P.bars.getBoundingClientRect();
      const lv = Math.max(0, Math.min(5, Math.ceil((e.clientX - r.left) / (r.width / 5))));
      volLevel = lv; muted = false; applyVol();
    };
    P.bars.addEventListener("pointerdown", (e) => { P.bars.setPointerCapture(e.pointerId); setBars(e); });
    P.bars.addEventListener("pointermove", (e) => { if (P.bars.hasPointerCapture(e.pointerId)) setBars(e); });
    P.bars.addEventListener("keydown", (e) => {
      const d = e.key === "ArrowRight" || e.key === "ArrowUp" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowDown" ? -1 : 0;
      if (d) { e.preventDefault(); volLevel = Math.max(0, Math.min(5, volLevel + d)); muted = false; applyVol(); }
    });
    players.push(P);
  }
  function toggle() {
    if (!audio.src) return;
    if (audio.paused) { audio.play().catch(() => {}); heard = true; } else audio.pause();
  }
  function applyVol() {
    audio.volume = volLevel / 5;
    audio.muted = muted;
    players.forEach((P) => {
      P.bars.querySelectorAll("i").forEach((b, i) => b.classList.toggle("on", i < volLevel));
      P.bars.classList.toggle("muted", muted);
      P.vol.classList.toggle("muted", muted);
      P.vol.setAttribute("aria-label", muted ? "소리 켜기" : "소리 끄기");
      P.bars.setAttribute("aria-valuenow", volLevel);
    });
  }
  makePlayer($("playerMain"));
  makePlayer($("playerStems"));
  makePlayer($("playerDetail"));
  makePlayer($("playerGraph"));
  applyVol();
  ["play", "pause", "ended"].forEach((ev) => audio.addEventListener(ev, () => {
    players.forEach((P) => {
      P.img.src = audio.paused ? "assets/play.svg" : "assets/pause.svg";
      P.btn.setAttribute("aria-label", audio.paused ? "재생" : "일시정지");
    });
  }));
  document.addEventListener("keydown", (e) => {
    const v = body.dataset.view;
    if (e.key !== " " || !(v === "board" || v === "stems" || v === "graph" || v === "detail")) return;
    if (e.target.closest("input, textarea, button, [role=slider], [role=link]")) return;
    e.preventDefault(); toggle();
  });

  function paintPlayers(t) {
    const d = isFinite(audio.duration) && audio.duration > 0 ? audio.duration : (cur ? cur.dur : 0);
    const p = d ? Math.max(0, Math.min(1, t / d)) : 0;
    const txt = `${mmss(t)} / ${mmss(d)}`;
    players.forEach((P) => {
      if (P.last !== txt) { P.time.textContent = txt; P.last = txt; }
      P.fill.style.width = `calc(${(p * 412).toFixed(2)} * var(--f))`;
      P.handle.style.left = `calc(${(4 + p * 412 - 10).toFixed(2)} * var(--f))`;
      P.track.setAttribute("aria-valuenow", Math.round(t));
      P.track.setAttribute("aria-valuemax", Math.round(d));
    });
  }

  // ---------------- 현재 코드 ----------------
  let lastChord = null;
  function paintChord(c, t) {
    const list = c.chords;
    let lo = 0, hi = list.length - 1, at = null;
    while (lo <= hi) { const m = (lo + hi) >> 1; if (list[m].start <= t) { at = list[m]; lo = m + 1; } else hi = m - 1; }
    if (at && t >= at.end) at = null;
    const lbl = at ? at.label : "N";
    if (lbl === lastChord) return;
    lastChord = lbl;
    const f = c.chordFn(lbl);
    $("chordLabel").textContent = c.H.key ? `현재 코드 · ${c.H.key} 기준` : "현재 코드";
    const box = document.querySelector(".c-box");
    if (!f) {
      $("chordImg").src = "assets/chord-X.svg"; box.className = "c-box X";
      $("chordRoman").textContent = "-";
      $("chordName").innerHTML = "코드 없음";
      return;
    }
    $("chordImg").src = `assets/chord-${f.fn}.svg`; box.className = `c-box ${f.fn}`;
    $("chordRoman").textContent = f.roman || "?";
    const main = /^(i|iv|v)$/i.test(f.roman) && FN_MAIN[f.fn];
    $("chordName").innerHTML = `${esc(lbl)} (${main || FN_FAMILY[f.fn]})`;
  }

  // ---------------- 악기 스템별 ----------------
  // 디자인의 크기를 음량 100%로 보고, 0%는 그 40% 크기. 새와 악기는 한 묶음이고 둘 사이 간격(10px)은 그대로
  const PAIRS = {
    piano:  { cx: 638.5, base: 533, inst: 160, bw: 120 },
    drums:  { cx: 310,   base: 638, inst: 160, bw: 120 },
    bass:   { cx: 980,   base: 639, inst: 160, bw: 120 },
    guitar: { cx: 239.5, base: 873, inst: 160, bw: 120 },
    vocals: { cx: 638,   base: 904, inst: 160, bw: 130 },
    other:  { cx: 1037.5, base: 873, inst: 160, bw: 120 },
  };
  const NAME = { drums: "드럼", piano: "피아노", bass: "베이스", guitar: "기타", vocals: "보컬", other: "그 외" };
  const MIN_SCALE = 0.4;
  let pairEls = {}, shown = {};
  function buildPairs(c) {
    pairEls = {}; shown = {};
    $("pairs").innerHTML = c.LANES.filter((s) => PAIRS[s]).map((s) => {
      const p = PAIRS[s];
      const extra = s === "other" && c.astName.other && c.astName.other.used ? ` title="들리는 소리: ${esc(c.astName.other.top.ko)}"` : "";
      return `<div class="pair" data-stem="${s}" style="--cx:${p.cx}; --base:${p.base}"${extra}>
        <div class="art"><img class="i" src="assets/inst-${s}.svg" alt="" draggable="false"><img class="b" src="assets/bird-${s}.svg" alt="" draggable="false"></div>
        <p class="lbl">${NAME[s]}<small></small></p></div>`;
    }).join("");
    $("pairs").querySelectorAll(".pair").forEach((el) => {
      const s = el.dataset.stem;
      pairEls[s] = { el, i: el.querySelector(".i"), b: el.querySelector(".b"), pct: el.querySelector("small"), last: "" };
    });
  }
  function shareAt(c, s, t) {
    const ps = c.I.per_second, a = ps.share[s];
    if (!a || !a.length) return 0;
    const k = Math.max(0, Math.min(a.length - 1, t - 0.5)), k0 = Math.floor(k), k1 = Math.min(a.length - 1, k0 + 1);
    return (a[k0] || 0) + ((a[k1] || 0) - (a[k0] || 0)) * (k - k0);
  }
  // 박마다 새가 통 하고 잠깐 커졌다 돌아옴 (마디 첫 박은 조금 더 크게). 거의 안 들리는 악기의 새는 가만히
  let lastBeat = -1;
  function beatAt(list, t) {
    let lo = 0, hi = list.length - 1, at = -1;
    while (lo <= hi) { const m = (lo + hi) >> 1; if (list[m] <= t) { at = m; lo = m + 1; } else hi = m - 1; }
    return at;
  }
  function bounce(c, t, jump) {
    const beats = c.T.beats || [];
    const bi = beatAt(beats, t);
    if (bi === lastBeat) return;
    const fresh = !jump && !audio.paused && bi === lastBeat + 1 && bi >= 0 && t - beats[bi] < 0.12;
    lastBeat = bi;
    if (!fresh) return;
    const downs = (c.H.progressions && c.H.progressions.downbeats) || [];
    const di = beatAt(downs, t + 0.04);
    const down = di >= 0 && Math.abs(downs[di] - beats[bi]) < 0.08;
    Object.values(pairEls).forEach((P) => {
      if (P.el.classList.contains("quiet")) return;
      P.b.classList.remove("bump", "bump2");
      void P.b.offsetWidth;
      P.b.classList.add(down ? "bump2" : "bump");
    });
  }
  function paintStems(c, t, jump) {
    bounce(c, t, jump);
    const useMean = !heard;
    $("stemsCap").textContent = useMean ? "곡 평균 음량 비율 · 재생하면 지금 소리로 바뀝니다" : `${mmss(t)} 지점 음량 비율`;
    Object.entries(pairEls).forEach(([s, P]) => {
      const target = useMean ? (c.I.mean_share[s] || 0) : shareAt(c, s, t);
      const prev = shown[s] == null || jump ? target : shown[s];
      const v = prev + (target - prev) * 0.15;
      shown[s] = v;
      const k = MIN_SCALE + (1 - MIN_SCALE) * Math.sqrt(Math.max(0, Math.min(1, v)));
      const p = PAIRS[s];
      // 4px 단위로 맞춰 픽셀 그림이 덜 뭉개지게
      const iw = Math.round(p.inst * k / 4) * 4, bw = Math.round(p.bw * k / 4) * 4, bh = Math.round(150 * k / 4) * 4;
      P.i.style.width = P.i.style.height = `calc(${iw} * var(--f))`;
      P.b.style.width = `calc(${bw} * var(--f))`; P.b.style.height = `calc(${bh} * var(--f))`;
      const txt = pct(target);
      if (txt !== P.last) { P.pct.textContent = txt; P.last = txt; }
      P.el.classList.toggle("quiet", target < 0.02);
    });
  }

  // ---------------- 매 프레임 ----------------
  let built = null;
  function paint(jump) {
    if (!cur) return;
    if (built !== cur) {
      built = cur;
      lastChord = null;
      paintBoard(cur);
      buildPairs(cur);
      jump = true;
    }
    const t = audio.currentTime || 0;
    paintPlayers(t);
    const v = body.dataset.view;
    if (v === "board") paintChord(cur, t);
    if (v === "stems") paintStems(cur, t, jump);
    if (v === "detail") window.PopConDetail.tick(cur, t);
    if (v === "graph") window.PopConGraph.tick(cur, t);
  }
  audio.addEventListener("seeked", () => paint(true));
  audio.addEventListener("loadedmetadata", () => paint());
  (function loop() { if (body.dataset.view !== "home") paint(); requestAnimationFrame(loop); })();

  window.PopConApp = { start };
  window.PopConCore = {
    audio, esc, pct, mmss, CNAME, FN_MAIN, FN_FAMILY,
    seek(t) { if (!audio.src) return; audio.currentTime = Math.max(0, t); heard = true; paint(true); },
  };
  route();
})();
