// 첫 화면: 말풍선 두 개(한 번에 하나만 커짐), 왼쪽 큰 말풍선에 파일을 놓으면 분석 시작
(() => {
  const body = document.body;
  const smallL = document.getElementById("smallL");
  const smallR = document.getElementById("smallR");
  const bigL = document.getElementById("bigL");
  const noteL = document.getElementById("noteL");
  const fileInput = document.getElementById("fileInput");
  const promptIn = document.getElementById("promptIn");
  const stage = document.getElementById("stage");

  const AUDIO_EXT = /\.(mp3|wav|flac|m4a|aac|ogg|oga|aif|aiff)$/i;
  const onHome = () => body.dataset.view === "home";

  // home | left | right
  const bigR = document.getElementById("bigR");
  const pastList = document.getElementById("pastList");
  function setState(next) {
    body.dataset.state = next;
    bigL.tabIndex = next === "left" ? 0 : -1;
    // 닫힌 큰 말풍선 안의 칸·목록은 키보드로도 닿지 않게
    bigL.inert = next !== "left";
    bigR.inert = next !== "right";
    if (next !== "left") clearNote();
    if (next === "right") loadPast();
  }

  // ---------- 지난 분석 목록 (오른쪽 큰 말풍선) ----------
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const mmss = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
  const when = (t) => {
    const d = new Date(t * 1000);
    return `${d.getMonth() + 1}월 ${d.getDate()}일 ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
  };
  let pastTimer = 0;
  async function loadPast() {
    clearTimeout(pastTimer);
    if (!pastList.children.length) pastList.innerHTML = '<p class="pmsg">불러오는 중…</p>';
    try {
      const r = await fetch("/api/list");
      const j = await r.json();
      if (!r.ok) throw new Error(j.error || r.statusText);
      const run = j.running.map((x) => `<a class="pitem run" href="#/job/${encodeURIComponent(x.id)}">
          <b>${esc(x.title)}</b><small>${x.state === "queued" ? "차례 기다리는 중" : esc(x.step) + " 중"} · ${esc(x.prompt) || "프롬프트 없음"}</small></a>`);
      const done = j.boards.map((b) => `<a class="pitem" href="#/a/${encodeURIComponent(b.id)}" title="${esc(b.prompt || "프롬프트 없음")}">
          <b>${esc(b.name)}</b><small>${b.duration ? mmss(b.duration) + " · " : ""}${when(b.time)} · ${esc(b.prompt) || "프롬프트 없음"}</small></a>`);
      pastList.innerHTML = [...run, ...done].join("") || '<p class="pmsg">아직 분석한 곡이 없습니다.<br>왼쪽 말풍선에 노래를 놓아 보세요</p>';
      // 분석 중인 곡이 있으면 단계가 바뀌는 것을 따라 다시 불러온다
      if (run.length && body.dataset.state === "right") pastTimer = setTimeout(loadPast, 3000);
    } catch (e) {
      pastList.innerHTML = `<p class="pmsg">목록을 불러오지 못했습니다<br>${esc(e.message)}</p>`;
    }
  }
  const state = () => body.dataset.state;
  window.PopConHome = { reset: () => setState("home") };

  smallL.addEventListener("click", (e) => { e.stopPropagation(); setState("left"); });
  smallR.addEventListener("click", (e) => { e.stopPropagation(); setState("right"); });

  // 말풍선 밖을 누르면 처음 화면
  stage.addEventListener("click", (e) => {
    if (e.target.closest(".small, .big")) return;
    if (state() === "left" || state() === "right") setState("home");
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && onHome() && state() !== "home") setState("home");
  });

  // 큰 왼쪽 말풍선을 누르면 파일 고르기 (프롬프트 칸은 빼고)
  bigL.addEventListener("click", (e) => {
    if (e.target.closest(".pfield")) return;
    fileInput.click();
  });
  bigL.addEventListener("keydown", (e) => {
    if (e.target !== bigL) return;
    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); fileInput.click(); }
  });
  fileInput.addEventListener("change", () => {
    if (fileInput.files[0]) takeFile(fileInput.files[0]);
    fileInput.value = "";
  });

  // 끌어다 놓기
  const hasFiles = (e) => e.dataTransfer && Array.from(e.dataTransfer.types).includes("Files");
  window.addEventListener("dragenter", (e) => {
    if (!hasFiles(e) || !onHome()) return;
    if (state() === "home" || state() === "right") setState("left");
  });
  window.addEventListener("dragover", (e) => {
    if (!hasFiles(e)) return;
    e.preventDefault();
    const over = onHome() && state() === "left" && e.target.closest && e.target.closest("#bigL");
    e.dataTransfer.dropEffect = over ? "copy" : "none";
    bigL.classList.toggle("drag", !!over);
  });
  window.addEventListener("dragleave", (e) => {
    if (!e.relatedTarget || !bigL.contains(e.relatedTarget)) bigL.classList.remove("drag");
  });
  window.addEventListener("drop", (e) => {
    if (!hasFiles(e)) return;
    e.preventDefault();
    bigL.classList.remove("drag");
    if (!onHome() || state() !== "left" || !e.target.closest("#bigL")) return;
    const f = e.dataTransfer.files[0];
    if (f) takeFile(f);
  });

  function isAudio(f) {
    return (f.type && f.type.startsWith("audio/")) || AUDIO_EXT.test(f.name);
  }

  let noteTimer = 0;
  function showNote(text) {
    clearTimeout(noteTimer);
    noteL.textContent = text;
    noteL.classList.remove("err");
    void noteL.offsetWidth;
    noteL.classList.add("err");
    noteTimer = setTimeout(clearNote, 2400);
  }
  function clearNote() {
    clearTimeout(noteTimer);
    noteL.textContent = "";
    noteL.classList.remove("err");
  }

  function takeFile(f) {
    if (!isAudio(f)) { showNote("오디오 파일만 받을 수 있습니다"); return; }
    window.popconFile = f;
    window.PopConApp.start(f, promptIn.value.trim());
  }

  setState(state());
})();
