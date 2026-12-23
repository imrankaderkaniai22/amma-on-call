const $ = (id) => document.getElementById(id);
const SNOOZE_SECONDS = 10; // the real app waits 5 minutes
const MAX_SNOOZES = 2;
let LINES, ringer, audio, clip, recordings = [], token = 0;
let build = 41, failures = 0, snoozes = 0;

const wait = (ms) => new Promise((done) => setTimeout(done, ms));

function setBuild(kind, text) {
  $("buildNum").textContent = build;
  $("buildStatus").textContent = text;
  document.querySelector(".calendar").className = "calendar " + kind;
}
function phone(state, text) {
  $("screen").dataset.state = state;
  $("state").textContent = text;
}
function showXml(xml) {
  $("xml").textContent = xml.replace(/></g, ">\n<").replace(/\n(<Speak)/g, "\n  $1");
}

function beep() {
  if (!$("sound").checked) return;
  audio = audio || new AudioContext();
  for (const start of [0, 0.4]) {
    const tone = audio.createOscillator(), gain = audio.createGain();
    tone.frequency.value = 440;
    gain.gain.value = 0.08;
    tone.connect(gain).connect(audio.destination);
    tone.start(audio.currentTime + start);
    tone.stop(audio.currentTime + start + 0.28);
  }
}
function stopRinging() { clearInterval(ringer); }

// Shows the line and says it: a recording if audio/recordings.json lists one, otherwise the browser's voice.
async function say(name, text) {
  $("caption").textContent = text;
  if (!$("sound").checked) return wait(1200 + text.length * 55);
  if (recordings.includes(name)) {
    const mine = token;
    const played = await play(`audio/${name}.mp3`);
    if (played || mine !== token) return;
  }
  return speak(text);
}
function play(file) {
  return new Promise((done) => {
    clip = new Audio(file);
    clip.onended = () => done(true);
    clip.onpause = () => done(true);
    clip.onerror = () => done(false);
    clip.play().catch(() => done(false));
  });
}
// Indian English, a woman's voice if the browser has one. Moves on by itself if there is no voice at all.
function speak(text) {
  if (!window.speechSynthesis) return wait(1200 + text.length * 55);
  const speech = new SpeechSynthesisUtterance(text);
  speech.lang = "en-IN";
  const indian = speechSynthesis.getVoices().filter((v) => v.lang.replace("_", "-") === "en-IN");
  const voice = indian.find((v) => /neerja|heera|veena|female/i.test(v.name)) || indian[0];
  if (voice) speech.voice = voice;
  speech.pitch = 1.1;
  speech.rate = 0.95;
  speechSynthesis.speak(speech);
  return Promise.race([new Promise((done) => { speech.onend = done; }), wait(3000 + text.length * 110)]);
}
function hush() { token++; clip?.pause(); window.speechSynthesis?.cancel(); }

function ring() {
  phone("ringing", "is calling you");
  $("caption").textContent = "";
  $("break").disabled = true;
  beep();
  ringer = setInterval(beep, 2000);
  $("accept").focus({ preventScroll: true });
  document.querySelector(".phone").scrollIntoView({ block: "nearest" }); // on a small screen the phone is below the fold
}
function buildFails() {
  failures++;
  setBuild("failed", "Build failed");
  ring();
}
async function answer() {
  stopRinging(); hush();
  const mine = token;
  phone("call", "on the line");
  showXml(AmmaFlow.answerXml(LINES, { publicUrl: "https://your-server.example", id: "INCIDENT_ID", failures, workflow: "CI", branch: "main" }));
  const lines = [
    [`scold_${Math.min(failures, LINES.scold.length)}`, AmmaFlow.scold(LINES, failures)],
    ["details", AmmaFlow.details(LINES, "CI", "main")],
    ["menu", LINES.menu],
  ];
  for (const [name, text] of lines) {
    await say(name, text);
    if (mine !== token) return;
  }
  await wait(10000);
  if (mine === token) noInput();
}
async function hangUpWith(name) {
  hush();
  const mine = token;
  phone("reply", "on the line");
  showXml(AmmaFlow.replyXml(LINES, name));
  await say(name, LINES[name]);
  return mine === token;
}
function endCall(text) {
  phone("ended", text);
  $("caption").textContent = "";
  $("break").disabled = false;
}
async function press(key) {
  if (key === "1") {
    if (!(await hangUpWith("rerun_ok"))) return;
    endCall("Call ended");
    $("break").disabled = true;
    setBuild("running", "Build running");
    await wait(2500);
    // For the story: the re-run fails until Amma has called three times.
    if (failures < 3) return buildFails();
    failures = snoozes = 0;
    setBuild("", "Build passed");
    phone("idle", "Message from Amma");
    $("caption").textContent = LINES.passed;
    $("break").disabled = false;
  } else if (key === "2") {
    const allowed = snoozes < MAX_SNOOZES;
    if (allowed) snoozes++;
    if (!(await hangUpWith(allowed ? "snooze" : "snooze_denied"))) return;
    endCall(allowed ? "Calling back soon" : "Call ended");
    if (!allowed) return;
    $("break").disabled = true;
    for (let s = SNOOZE_SECONDS; s > 0; s--) {
      $("caption").textContent = `5 minutes, sped up: ${s} s left`;
      await wait(1000);
    }
    ring();
  } else {
    hush();
    const mine = token;
    for (const name of ["wrong_key", "menu"]) {
      await say(name, LINES[name]);
      if (mine !== token) return;
    }
    await wait(10000);
    if (mine === token) noInput();
  }
}
async function noInput() { if (await hangUpWith("no_input")) endCall("Call ended"); }

for (const key of "123456789*0#") {
  const button = document.createElement("button");
  button.textContent = key;
  button.onclick = () => press(key);
  $("keypad").append(button);
}
$("break").onclick = () => { build++; buildFails(); };
$("accept").onclick = answer;
$("decline").onclick = () => { stopRinging(); endCall("You declined Amma. Brave."); };
document.addEventListener("keydown", (e) => {
  if ($("screen").dataset.state === "call" && /^[0-9*#]$/.test(e.key)) press(e.key);
});
$("break").disabled = true;
fetch("audio/recordings.json").then((r) => r.json()).then((names) => { recordings = names; }).catch(() => {});
fetch("lines.json").then((r) => r.json()).then((lines) => { LINES = lines; $("break").disabled = false; });
