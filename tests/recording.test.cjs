const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const vm = require('node:vm');
const source = readFileSync(require('node:path').join(__dirname, '../static/app.js'), 'utf8');

function harness() {
  const elements = new Map();
  const recordings = [];
  const timers = new Map();
  const requests = [];
  let timerId = 0;
  let stoppedTracks = 0;
  let nextFailures = 0;
  const byId = (id) => {
    if (!elements.has(id)) {
      const listeners = new Map();
      const classes = new Set();
      elements.set(id, {
        textContent: id === 'record' ? '● Record Hindi' : '', value: '', disabled: false,
        classList: {add: (value) => classes.add(value), remove: (value) => classes.delete(value),
          toggle: (value, on) => on ? classes.add(value) : classes.delete(value), contains: (value) => classes.has(value)},
        addEventListener: (event, task) => listeners.set(event, task),
        click: () => listeners.get('click')(), focus() {},
      });
    }
    return elements.get(id);
  };
  class Recorder extends EventTarget {
    constructor(stream) {
      super(); this.stream = stream; this.state = 'inactive'; this.mimeType = 'audio/webm';
      recordings.push(this);
    }
    start() { this.state = 'recording'; }
    stop() { this.state = 'inactive'; this.finish(); }
    fail() { this.state = 'inactive'; this.dispatchEvent(new Event('error')); }
    finish() {
      const data = new Event('dataavailable');
      Object.defineProperty(data, 'data', {value: new Blob([new Uint8Array([0])])});
      this.dispatchEvent(data); this.dispatchEvent(new Event('stop'));
    }
  }
  class AudioContext {
    async decodeAudioData() { return {duration: 1}; }
  }
  class OfflineAudioContext {
    createBufferSource() { return {connect() {}, start() {}}; }
    async startRendering() { return {getChannelData: () => new Float32Array(1)}; }
  }
  const context = {
    document: {getElementById: byId}, navigator: {mediaDevices: {getUserMedia: async () => {
      if (nextFailures-- > 0) throw new Error('permission denied');
      return {getTracks: () => [{stop: () => ++stoppedTracks}]};
    }}}, MediaRecorder: Recorder, AudioContext, OfflineAudioContext, Blob,
    setTimeout: (callback) => { timers.set(++timerId, callback); return timerId; },
    clearTimeout: (id) => timers.delete(id), fetch: async (url) => {
      requests.push(url); return {ok: true, json: async () => ({transcript: 'sample'})};
    }
  };
  vm.runInNewContext(source, context);
  return {record: byId('record'), status: byId('status'), transcript: byId('transcript'), recordings, timers, requests,
    tracksStopped: () => stoppedTracks, failNextPermission: () => {nextFailures = 1;}};
}
const settle = () => new Promise(resolve => setImmediate(resolve));

test('recording error resets the control immediately and never submits failed audio', async () => {
  const h = harness(); await h.record.click();
  assert.equal(h.record.classList.contains('active'), true);
  h.recordings[0].fail();
  assert.equal(h.record.textContent, '● Record Hindi');
  assert.equal(h.record.classList.contains('active'), false);
  assert.equal(h.timers.size, 0);
  assert.match(h.status.textContent, /Could not record/);
  h.recordings[0].finish(); await settle();
  assert.deepEqual(h.requests, []);
  assert.equal(h.tracksStopped(), 1);
  assert.match(h.status.textContent, /Could not record/);
});

test('can retry after failure and late stop cannot disturb the new recording', async () => {
  const h = harness(); await h.record.click(); const old = h.recordings[0];
  old.fail(); await h.record.click();
  assert.equal(h.recordings.length, 2);
  assert.equal(h.timers.size, 1);
  old.finish(); await settle();
  assert.equal(h.record.classList.contains('active'), true);
  assert.equal(h.timers.size, 1);
  assert.deepEqual(h.requests, []);
  assert.equal(h.recordings[1].state, 'recording');
  await h.record.click(); await settle();
  assert.deepEqual(h.requests, ['/api/transcribe']);
  assert.equal(h.tracksStopped(), 2);
});

test('ordinary stop still resets control and transcribes once', async () => {
  const h = harness(); await h.record.click(); await h.record.click(); await settle();
  assert.equal(h.record.textContent, '● Record Hindi');
  assert.equal(h.timers.size, 0);
  assert.equal(h.tracksStopped(), 1);
  assert.deepEqual(h.requests, ['/api/transcribe']);
  assert.equal(h.transcript.value, 'sample');
});

test('permission denial leaves control available for retry', async () => {
  const h = harness(); h.failNextPermission(); await h.record.click();
  assert.equal(h.record.disabled, false);
  assert.match(h.status.textContent, /Could not use the microphone/);
  await h.record.click(); assert.equal(h.recordings.length, 1);
});
