"use strict";
const by = (id) => document.getElementById(id);
const transcript = by("transcript");
const fields = ["service", "day", "time"];
const record = by("record");
const sampleText = "बाल कटवाना है, गुरुवार नहीं, शुक्रवार शाम।";
let recording = null;
let recordingTimer = null;
let audioContext = null;
let inputVersion = 0;

function announce(text, error = false) {
  by("status").textContent = text;
  by("status").classList.toggle("error", error);
}

async function request(path, type, payload) {
  const response = await fetch(path, {
    method: "POST", headers: {"Content-Type": type}, body: payload,
  });
  const value = await response.json();
  if (!response.ok) throw new Error(value.error || "Request failed.");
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
  if (!Number.isFinite(decoded.duration) || decoded.duration <= 0 || decoded.duration > 30.2) {
    throw new Error("Choose a recording no longer than 30 seconds.");
  }
  const output = new OfflineAudioContext(1, Math.min(480000, Math.max(1, Math.floor(decoded.duration * 16000))), 16000);
  const source = output.createBufferSource();
  source.buffer = decoded;
  source.connect(output.destination);
  source.start();
  return pcmWav((await output.startRendering()).getChannelData(0));
}

function invalidateReview() {
  ++inputVersion;
  by("saved").textContent = "";
  fields.forEach((name) => { by(name).value = ""; });
  by("warnings").textContent = "Drafts never check availability or confirm appointments.";
  return inputVersion;
}

async function transcribe(blob, fromSample = false) {
  const version = invalidateReview();
  announce("Turning your audio into text on the BolSalon server…");
  try {
    const bytes = fromSample ? await blob.arrayBuffer() : await convert(blob);
    if (version !== inputVersion) return;
    const result = await request("/api/transcribe", "audio/wav", bytes);
    if (version !== inputVersion) return;
    if (!result.transcript) {
      announce("No speech was recognized. Try again in a quieter spot or type below.", true);
      return;
    }
    transcript.value = result.transcript;
    announce((fromSample ? "Synthetic sample transcribed. " : "Recording transcribed. ") +
      "Check the words, then extract the preferred slot.");
    transcript.focus();
  } catch (error) {
    if (version === inputVersion) announce(error.message || "Could not read audio.", true);
  }
}

function finishRecording() {
  if (recording?.state === "recording") recording.stop();
}

record.addEventListener("click", async () => {
  if (recording) {
    finishRecording();
    return;
  }
  if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
    announce("Microphone recording needs a supported browser on localhost or HTTPS. Use an audio file or type.", true);
    return;
  }
  let stream;
  try {
    record.disabled = true;
    stream = await navigator.mediaDevices.getUserMedia({audio: true});
    audioContext ||= new AudioContext();
    const chunks = [];
    const current = new MediaRecorder(stream);
    recording = current;
    // An error can be followed by dataavailable and stop. Release only this
    // recording so a late event cannot reset a retry or send partial audio.
    const release = () => {
      if (recording !== current) return false;
      clearTimeout(recordingTimer);
      recordingTimer = null;
      recording = null;
      stream.getTracks().forEach((track) => track.stop());
      record.classList.remove("active");
      record.textContent = "● Record Hindi";
      return true;
    };
    current.addEventListener("dataavailable", (event) => {
      if (recording === current && event.data.size) chunks.push(event.data);
    });
    current.addEventListener("stop", () => {
      if (!release()) return;
      void transcribe(new Blob(chunks, {type: current.mimeType}));
    }, {once: true});
    current.addEventListener("error", () => {
      if (!release()) return;
      announce("Could not record. Use an audio file or type.", true);
    }, {once: true});
    current.start();
    record.textContent = "■ Stop recording";
    record.classList.add("active");
    announce("Recording now. Stop when you’re done.");
    recordingTimer = setTimeout(finishRecording, 29000);
  } catch {
    stream?.getTracks().forEach((track) => track.stop());
    recording = null;
    announce("Could not use the microphone. Check browser permissions, upload audio, or type.", true);
  } finally {
    record.disabled = false;
  }
});

by("audio-file").addEventListener("change", (event) => {
  const file = event.target.files[0];
  event.target.value = "";
  if (file) void transcribe(file);
});

by("sample-audio").addEventListener("click", async () => {
  const version = ++inputVersion;
  try {
    const result = await fetch("/sample-hi.wav");
    if (!result.ok) throw new Error("Sample audio unavailable. You can record or use sample text.");
    const audio = await result.blob();
    if (inputVersion === version) void transcribe(audio, true);
  } catch (error) {
    if (inputVersion === version) announce(error.message, true);
  }
});

transcript.addEventListener("input", invalidateReview);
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
  const version = invalidateReview();
  try {
    const result = await request("/api/draft", "application/json", JSON.stringify({text}));
    if (version !== inputVersion) return;
    fields.forEach((field) => { by(field).value = result.draft[field] || ""; });
    const blanks = fields.filter((field) => !by(field).value);
    by("warnings").textContent = blanks.length ? "Some details are missing or unclear. Leave them blank or ask the customer." :
      "Check the extracted service and preferred slot. This is not a booking.";
    announce("Draft extracted. Review the fields before you save.");
    by("service").focus();
  } catch (error) {
    if (version === inputVersion) announce(error.message, true);
  }
});

fields.forEach((name) => by(name).addEventListener("input", () => { by("saved").textContent = ""; }));
let savedDraft = null;
by("save").addEventListener("click", () => {
  const values = Object.fromEntries(fields.map((name) => [name, by(name).value.trim()]));
  if (!Object.values(values).some(Boolean)) {
    by("saved").textContent = "Add at least one known detail before saving.";
    return;
  }
  savedDraft = values;
  const summary = fields.map((name) => savedDraft[name]).filter(Boolean).join(" · ");
  by("saved").textContent = "Draft saved in this tab: " + summary + ". Not booked or sent.";
});
by("clear").addEventListener("click", () => {
  savedDraft = null;
  invalidateReview();
  transcript.value = "";
  announce("Cleared. No audio or draft was retained.");
  record.focus();
});
