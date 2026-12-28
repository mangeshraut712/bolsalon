"use strict";
const by = (id) => document.getElementById(id);
const transcript = by("transcript");
const fields = ["service", "day", "time"];
const record = by("record");
const sampleText = "बाल कटवाना है, गुरुवार नहीं, शुक्रवार शाम।";
let recording = null;
let audioContext = null;
let inputVersion = 0;
// Manual edits supersede a pending draft without canceling audio transcription.
let reviewEdits = 0;

function announce(text, error = false) {
  by("status").textContent = text;
  by("status").classList.toggle("error", error);
}

async function request(path, type, payload) {
  const response = await fetch(path, {
    method: "POST", headers: {"Content-Type": type}, body: payload,
  });
  // A hosting timeout can return HTML or an empty body instead of API JSON.
  const retry = "Could not read the server response. Please try again.";
  let value;
  try {
    value = await response.json();
  } catch {
    throw new Error(retry);
  }
  if (!response.ok) {
    throw new Error(typeof value?.error === "string" && value.error.trim() ? value.error : retry);
  }
  return value;
}

function pcmWav(samples) {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const bytes = new DataView(buffer);
  const tag = (offset, word) => [...word].forEach((char, i) => bytes.setUint8(offset + i, char.charCodeAt(0)));
  tag(0, "RIFF"); bytes.setUint32(4, buffer.byteLength - 8, true);
  tag(8, "WAVE"); tag(12, "fmt "); bytes.setUint32(16, 16, true);
  bytes.setUint16(20, 1, true); bytes.setUint16(22, 1, true);
  bytes.setUint32(24, 16000, true); bytes.setUint32(28, 32000, true);
  bytes.setUint16(32, 2, true); bytes.setUint16(34, 16, true);
  tag(36, "data"); bytes.setUint32(40, samples.length * 2, true);
  samples.forEach((value, i) => {
    const sample = Math.max(-1, Math.min(1, value));
    bytes.setInt16(44 + i * 2, sample < 0 ? sample * 32768 : sample * 32767, true);
  });
  return buffer;
}

async function convert(blob) {
  if (!blob.size || blob.size > 8_000_000) throw new Error("Choose a small recording under 30 seconds.");
  audioContext ||= new AudioContext();
  const decoded = await audioContext.decodeAudioData(await blob.arrayBuffer());
  if (!Number.isFinite(decoded.duration) || decoded.duration <= 0 || decoded.duration > 30) {
    throw new Error("Choose a recording no longer than 30 seconds.");
  }
  const output = new OfflineAudioContext(1, Math.min(480000, Math.max(1, Math.floor(decoded.duration * 16000))), 16000);
  const source = output.createBufferSource();
  source.buffer = decoded;
  source.connect(output.destination);
  source.start();
  return pcmWav((await output.startRendering()).getChannelData(0));
}

const discardNotice = "Recording discarded. The new input takes priority.";

function discardRecording(notice = discardNotice) {
  if (!recording) return;
  const current = recording.recorder;
  releaseRecording(recording);
  if (current?.state === "recording") current.stop();
  announce(notice);
}

// Navigation can suspend this page with a recording or permission request
// still pending. Discard it before a later stop event can submit partial audio.
window.addEventListener("pagehide", () => discardRecording("Recording discarded when you left the page."));
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "hidden") discardRecording("Recording discarded when the page was hidden.");
});

function invalidateReview() {
  discardRecording();
  ++inputVersion;
  savedDraft = null;
  by("saved").textContent = "";
  fields.forEach((name) => { by(name).value = ""; });
  by("warnings").textContent = "Drafts never check availability or confirm appointments.";
  return inputVersion;
}

function focusResult(source, target) {
  // Pointer activation can leave focus on the body. Respect a move to another control.
  if (document.activeElement === source || document.activeElement === document.body) target.focus();
}

async function transcribe(blob, {fromSample = false, edits = reviewEdits, source = record} = {}) {
  // A recording or sample download may have started before the user saved a new draft.
  // Supersede older requests immediately, but keep the current review
  // until a usable transcript actually replaces its source.
  discardRecording();
  const version = ++inputVersion;
  announce("Turning your audio into text on the BolSalon server…");
  try {
    const bytes = fromSample ? await blob.arrayBuffer() : await convert(blob);
    if (version !== inputVersion) return;
    const result = await request("/api/transcribe", "audio/wav", bytes);
    if (version !== inputVersion) return;
    if (typeof result?.transcript !== "string" || !result.transcript.trim()) {
      announce("No speech was recognized. Try again in a quieter spot or type below.", true);
      return;
    }
    if (edits === reviewEdits) invalidateReview();
    transcript.value = result.transcript;
    announce((fromSample ? "Synthetic sample transcribed. " : "Recording transcribed. ") +
      "Check the words, then extract the preferred slot.");
    if (edits === reviewEdits) focusResult(fromSample ? by("sample-audio") : source, transcript);
  } catch (error) {
    if (version === inputVersion) announce(error.message || "Could not read audio.", true);
  }
}

function finishRecording(session) {
  if (recording === session && session.recorder?.state === "recording") session.recorder.stop();
}

// Detach before stopping tracks. The browser can still deliver final audio
// and a stop event after Clear, even when a retry has already started.
function releaseRecording(session) {
  if (recording !== session) return false;
  recording = null;
  clearTimeout(session.timer);
  session.stream?.getTracks().forEach((track) => track.stop());
  record.ariaDisabled = "false";
  record.classList.remove("active");
  record.textContent = "● Record Hindi";
  return true;
}

// Keep keyboard focus on the same button as it becomes Stop. A press
// started while permission is pending must not stop the new recording.
record.addEventListener("keydown", (event) => {
  if ((event.key === " " || event.key === "Enter") && (event.repeat || record.ariaDisabled === "true")) {
    event.preventDefault();
  }
});
let pressedWhilePending = false;
record.addEventListener("pointerdown", () => {
  pressedWhilePending = record.ariaDisabled === "true";
});
record.addEventListener("click", async (event) => {
  if (record.ariaDisabled === "true" || (event?.detail > 0 && pressedWhilePending)) return;
  if (recording) {
    finishRecording(recording);
    return;
  }
  if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
    announce("Microphone recording needs a supported browser on localhost or HTTPS. Use an audio file or type.", true);
    return;
  }
  ++inputVersion;
  const session = {edits: reviewEdits};
  recording = session;
  try {
    record.ariaDisabled = "true";
    announce("Requesting microphone access…");
    const stream = await navigator.mediaDevices.getUserMedia({audio: true});
    if (recording !== session) {
      stream.getTracks().forEach((track) => track.stop());
      return;
    }
    session.stream = stream;
    audioContext ||= new AudioContext();
    const chunks = [];
    const current = new MediaRecorder(stream);
    session.recorder = current;
    current.addEventListener("dataavailable", (event) => {
      if (recording === session && event.data.size) chunks.push(event.data);
    });
    current.addEventListener("stop", () => {
      if (!releaseRecording(session)) return;
      void transcribe(new Blob(chunks, {type: current.mimeType}), {edits: session.edits});
    }, {once: true});
    current.addEventListener("error", () => {
      if (!releaseRecording(session)) return;
      announce("Could not record. Use an audio file or type.", true);
    }, {once: true});
    current.start();
    record.ariaDisabled = "false";
    record.textContent = "■ Stop recording";
    record.classList.add("active");
    announce("Recording now. Stop when you’re done.");
    session.timer = setTimeout(() => finishRecording(session), 29000);
  } catch {
    if (!releaseRecording(session)) return;
    announce("Could not use the microphone. Check browser permissions, upload audio, or type.", true);
  }
});

by("audio-file").addEventListener("change", (event) => {
  const file = event.target.files[0];
  event.target.value = "";
  if (file) void transcribe(file, {source: event.target});
});

// A newer action can itself be superseded by a field edit. Retire the
// previous status immediately, even when neither response will announce.
function clearPreviousStatus() {
  const status = by("status").textContent;
  if (status && status !== discardNotice) announce("");
}

by("sample-audio").addEventListener("click", async () => {
  clearPreviousStatus();
  discardRecording();
  const version = ++inputVersion;
  const edits = reviewEdits;
  try {
    const result = await fetch("/sample-hi.wav");
    if (!result.ok) throw new Error("Sample audio unavailable. You can record or use sample text.");
    const audio = await result.blob();
    if (inputVersion === version) void transcribe(audio, {fromSample: true, edits});
  } catch (error) {
    if (inputVersion === version && edits === reviewEdits) announce(error.message, true);
  }
});

transcript.addEventListener("input", () => {
  // The discard notice still applies while the user continues typing.
  clearPreviousStatus();
  invalidateReview();
});
by("sample-text").addEventListener("click", () => {
  invalidateReview();
  transcript.value = sampleText;
  transcript.focus();
  announce("Synthetic text loaded. No audio was used.");
});

by("extract").addEventListener("click", async () => {
  const text = transcript.value.trim();
  if (!text) {
    announce("Record, upload, or type a request first.", true);
    return;
  }
  // HTML maxlength counts UTF-16 units and can drop a pasted correction.
  // Match the server's code-point limit without copying unbounded input.
  if (text.length > 4000 || Array.from(text).length > 2000) {
    announce("Keep the transcript to 2,000 characters or fewer. Shorten it and try again.", true);
    return;
  }
  // Re-extracting the same transcript should replace the reviewed fields
  // only after a complete response. A failed retry leaves them editable.
  discardRecording();
  const version = ++inputVersion;
  const edits = reviewEdits;
  clearPreviousStatus();
  const isCurrent = () => version === inputVersion && edits === reviewEdits;
  try {
    const result = await request("/api/draft", "application/json", JSON.stringify({text}));
    if (!isCurrent()) return;
    if (!fields.every((field) => typeof result?.draft?.[field] === "string")) {
      throw new Error("The draft response was incomplete. Please try again.");
    }
    savedDraft = null;
    by("saved").textContent = "";
    fields.forEach((field) => { by(field).value = result.draft[field]; });
    const blanks = fields.filter((field) => !by(field).value);
    by("warnings").textContent = blanks.length ? "Some details are missing or unclear. Leave them blank or ask the customer." :
      "Check the extracted service and preferred slot. This is not a booking.";
    announce("Draft extracted. Review the fields before you save.");
    focusResult(by("extract"), by("service"));
  } catch (error) {
    if (isCurrent()) announce(error.message, true);
  }
});

let savedDraft = null;
fields.forEach((name) => by(name).addEventListener("input", () => {
  ++reviewEdits;
  const missing = fields.filter((field) => !by(field).value.trim());
  by("warnings").textContent = missing.length
    ? `Still missing: ${missing.join(", ")}. Ask the customer or leave those fields blank.`
    : "Check the edited service and preferred slot. This is not a booking.";
  savedDraft = null;
  by("saved").textContent = "";
}));
by("save").addEventListener("click", () => {
  const values = Object.fromEntries(fields.map((name) => [name, by(name).value.trim()]));
  // Native maxlength can silently cut off the last part of a pasted correction.
  const overLimit = fields.find((name) => values[name].length > 140 || Array.from(values[name]).length > 70);
  if (overLimit) {
    // Keep the correction editable even if an earlier extraction finishes now.
    ++reviewEdits;
    by("saved").textContent = `Draft not saved. Shorten the ${overLimit} field to 70 characters or fewer.`;
    by(overLimit).focus();
    return;
  }
  if (!Object.values(values).some(Boolean)) {
    by("saved").textContent = "Add at least one known detail before saving.";
    return;
  }
  ++reviewEdits;
  savedDraft = values;
  const summary = fields.map((name) => savedDraft[name]).filter(Boolean).join(" · ");
  by("saved").textContent = "Draft saved in this tab: " + summary + ". Not booked or sent.";
});
by("clear").addEventListener("click", () => {
  invalidateReview();
  transcript.value = "";
  announce("Cleared. Any active recording was discarded.");
  record.focus();
});
