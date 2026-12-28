const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const vm = require('node:vm');
const source = readFileSync(require('node:path').join(__dirname, '../static/app.js'), 'utf8');

function harness(fetchDraft, fetchSample, fetchTranscript) {
  let focused;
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
        upload(file) { this.files = [file]; listeners.get('change')({target: this}); },
        textContent: id === 'record' ? '● Record Hindi' : '', value: '', disabled: false,
        classList: {add: (value) => classes.add(value), remove: (value) => classes.delete(value),
          toggle: (value, on) => on ? classes.add(value) : classes.delete(value), contains: (value) => classes.has(value)},
        addEventListener: (event, task) => listeners.set(event, task),
        click: (event) => listeners.get('click')(event), pointerDown: () => listeners.get('pointerdown')(), focus() { focused = id; },
        input(value) { this.value = value; listeners.get('input')(); },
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
    async decodeAudioData() { return {duration: byId('audio-file').duration ?? 1}; }
  }
  class OfflineAudioContext {
    createBufferSource() { return {connect() {}, start() {}}; }
    async startRendering() { return {getChannelData: () => new Float32Array(1)}; }
  }
  const window = new EventTarget();
  const document = Object.assign(new EventTarget(), {getElementById: byId, visibilityState: 'visible'});
  Object.defineProperty(document, 'activeElement', {get: () => focused && byId(focused)});
  const context = {
    window,
    document, navigator: {mediaDevices: {getUserMedia: async () => {
      if (nextFailures-- > 0) throw new Error('permission denied');
      return {getTracks: () => [{stop: () => ++stoppedTracks}]};
    }}}, MediaRecorder: Recorder, AudioContext, OfflineAudioContext, Blob,
    setTimeout: (callback) => { timers.set(++timerId, callback); return timerId; },
    clearTimeout: (id) => timers.delete(id), fetch: async (url) => {
      requests.push(url);
      if (url === '/api/draft' && fetchDraft) return fetchDraft();
      if (url === '/api/transcribe' && fetchTranscript) return fetchTranscript();
      if (url === '/sample-hi.wav') return fetchSample();
      return {ok: true, json: async () => ({transcript: 'sample'})};
    }
  };
  vm.runInNewContext(source, context);
  function visibility(state) {
    document.visibilityState = state;
    document.dispatchEvent(new Event('visibilitychange'));
  }
  return {byId, visibility, leave: () => window.dispatchEvent(new Event('pagehide')), focused: () => focused, clear: byId('clear'), record: byId('record'), status: byId('status'), transcript: byId('transcript'), recordings, timers, requests,
    tracksStopped: () => stoppedTracks, failNextPermission: () => {nextFailures = 1;}};
}
const settle = () => new Promise(resolve => setImmediate(resolve));

test('an overlong upload cannot silently submit only the first 30 seconds', async () => {
  const h = harness();
  const file = h.byId('audio-file');
  h.transcript.input('Prior request');
  file.duration = 30.1;
  file.upload(new Blob(['long']));
  await settle();
  assert.deepEqual(h.requests, []);
  assert.match(h.status.textContent, /30 seconds/);
  assert.equal(h.transcript.value, 'Prior request');

  file.duration = 30;
  file.upload(new Blob(['limit']));
  await settle();
  assert.deepEqual(h.requests, ['/api/transcribe']);
  assert.equal(h.transcript.value, 'sample');
});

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

for (const [name, response] of [
  ['server error', {ok: false, json: async () => ({error: 'Unavailable'})}],
  ['no speech', {ok: true, json: async () => ({transcript: ''})}],
  ['whitespace', {ok: true, json: async () => ({transcript: '  '})}],
  ['invalid transcript', {ok: true, json: async () => ({transcript: {}})}],
]) {
  test(`a recording with ${name} preserves the previous draft until a successful retry`, async () => {
    const responses = [response, {ok: true, json: async () => ({transcript: 'New request'})}];
    const h = harness(null, null, () => responses.shift());
    h.transcript.input('Haircut Friday');
    h.byId('day').input('Friday');
    h.byId('save').click();
    const saved = h.byId('saved').textContent;
    await h.record.click();
    h.recordings[0].finish();
    await settle();
    assert.equal(h.transcript.value, 'Haircut Friday');
    assert.equal(h.byId('day').value, 'Friday');
    assert.equal(h.byId('saved').textContent, saved);
    assert.ok(h.status.classList.contains('error'));

    await h.record.click();
    h.recordings[1].finish();
    await settle();
    assert.equal(h.transcript.value, 'New request');
    assert.equal(h.byId('day').value, '');
    assert.equal(h.byId('saved').textContent, '');
  });
}

test('manual saves reject oversized fields without losing the final correction', async () => {
  for (const name of ['service', 'day', 'time']) {
    const h = harness();
    const field = h.byId(name);
    const limit = '🙂'.repeat(63) + ' Sunday';
    field.input(limit + '!');
    await h.byId('save').click();
    assert.match(h.byId('saved').textContent, /70/);
    assert.equal(field.value, limit + '!');
    field.input(limit);
    await h.byId('save').click();
    assert.ok(h.byId('saved').textContent.includes(limit));
  }
});

test('saving existing fields while audio is pending keeps the saved review', async () => {
  const h = harness(null, () => ({ok: true, blob: async () => new Blob(['sample'])}));
  h.byId('day').input('Friday');
  const pending = h.byId('sample-audio').click();
  h.byId('save').click();
  h.byId('save').focus();
  await pending;
  await settle();
  assert.equal(h.transcript.value, 'sample');
  assert.match(h.byId('saved').textContent, /Friday/);
  assert.equal(h.focused(), 'save');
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
  assert.equal(h.record.ariaDisabled, 'false');
  assert.match(h.status.textContent, /Could not use the microphone/);
  await h.record.click(); assert.equal(h.recordings.length, 1);
});

test('a press begun during permission cannot stop recording but the next click can', async () => {
  const h = harness();
  const pending = h.record.click();
  h.record.pointerDown();
  await pending;
  await h.record.click({detail: 1});
  assert.equal(h.recordings[0].state, 'recording');
  assert.equal(h.tracksStopped(), 0);
  h.record.pointerDown();
  await h.record.click({detail: 1});
  await settle();
  assert.equal(h.tracksStopped(), 1);
  assert.deepEqual(h.requests, ['/api/transcribe']);
});

test('pending microphone access keeps Record focusable without starting twice', async () => {
  const h = harness();
  const pending = h.record.click();
  assert.equal(h.record.disabled, false);
  assert.equal(h.record.ariaDisabled, 'true');
  await h.record.click();
  await pending;
  assert.equal(h.recordings.length, 1);
  assert.equal(h.recordings[0].state, 'recording');
  assert.equal(h.record.ariaDisabled, 'false');
  await h.record.click();
  await settle();
  assert.equal(h.tracksStopped(), 1);
  assert.deepEqual(h.requests, ['/api/transcribe']);
});

for (const phase of ['pending', 'active']) {
  test(`leaving the page preserves the draft and discards recording state (${phase})`, async () => {
    const h = harness();
    h.byId('service').input('Haircut');
    h.byId('save').click();
    const start = h.record.click();
    if (phase === 'active') await start;
    h.leave();
    await start;
    assert.equal(h.tracksStopped(), 1);
    assert.equal(h.timers.size, 0);
    assert.equal(h.record.ariaDisabled, 'false');
    assert.match(h.status.textContent, /left the page/);
    assert.equal(h.recordings.length, phase === 'pending' ? 0 : 1);
    h.recordings[0]?.finish();
    await settle();
    assert.deepEqual(h.requests, []);
    assert.match(h.byId('saved').textContent, /Haircut/);
    await h.record.click();
    assert.equal(h.recordings.at(-1).state, 'recording');
    h.clear.click();
  });
}

for (const phase of ['active', 'pending']) {
  test(`hiding the tab discards the ${phase} recording before pagehide`, async () => {
    const h = harness();
    const start = h.record.click();
    if (phase === 'active') await start;
    h.visibility('visible');
    assert.equal(h.tracksStopped(), 0);
    h.visibility('hidden');
    await start;
    assert.equal(h.tracksStopped(), 1);
    assert.equal(h.timers.size, 0);
    h.leave();
    h.visibility('visible');
    h.recordings[0]?.finish();
    await settle();
    assert.equal(h.tracksStopped(), 1);
    assert.deepEqual(h.requests, []);
    assert.equal(h.record.ariaDisabled, 'false');
    assert.match(h.status.textContent, /hidden/);
  });
}

test('clear releases the active track and discards audio even after a late stop', async () => {
  const h = harness();
  await h.record.click();
  const old = h.recordings[0];
  h.clear.click();
  assert.equal(h.tracksStopped(), 1);
  assert.equal(h.timers.size, 0);
  assert.equal(h.record.classList.contains('active'), false);
  assert.equal(h.record.textContent, '● Record Hindi');
  old.finish();
  await settle();
  assert.deepEqual(h.requests, []);
  assert.equal(h.transcript.value, '');
  assert.match(h.status.textContent, /Cleared/);
});

test('clear before permission resolves discards the stream without starting a recorder', async () => {
  const h = harness();
  const pending = h.record.click();
  h.clear.click();
  await pending;
  assert.equal(h.recordings.length, 0);
  assert.equal(h.tracksStopped(), 1);
  assert.equal(h.record.disabled, false);
  assert.match(h.status.textContent, /Cleared/);
});

test('clear before permission denial keeps the cleared status', async () => {
  const h = harness();
  h.failNextPermission();
  const pending = h.record.click();
  h.clear.click();
  await pending;
  assert.match(h.status.textContent, /Cleared/);
});

test('late events from a cleared recording cannot replace a retry', async () => {
  const h = harness();
  await h.record.click();
  const old = h.recordings[0];
  const oldTimeout = h.timers.values().next().value;
  h.clear.click();
  await h.record.click();
  oldTimeout();
  old.fail();
  old.finish();
  await settle();
  assert.equal(h.recordings.length, 2);
  assert.equal(h.recordings[1].state, 'recording');
  assert.deepEqual(h.requests, []);
  await h.record.click();
  await settle();
  assert.deepEqual(h.requests, ['/api/transcribe']);
  assert.equal(h.tracksStopped(), 2);
});

test('retry while a cleared permission request is pending records only the retry', async () => {
  const h = harness();
  const first = h.record.click();
  h.clear.click();
  assert.equal(h.record.disabled, false);
  const retry = h.record.click();
  await Promise.all([first, retry]);
  assert.equal(h.tracksStopped(), 1);
  assert.equal(h.recordings.length, 1);
  assert.equal(h.timers.size, 1);
  await h.record.click();
  await settle();
  assert.deepEqual(h.requests, ['/api/transcribe']);
  assert.equal(h.tracksStopped(), 2);
});

const draftResponse = {ok: true, json: async () => ({draft: {service: 'Trim', day: 'Friday', time: '5 pm'}})};

test('completing an extracted draft removes the missing detail warning', async () => {
  const h = harness(() => ({ok: true, json: async () => ({draft: {service: '', day: 'Friday', time: '5 pm'}})}));
  h.transcript.input('Friday at five');
  await h.byId('extract').click();
  assert.match(h.byId('warnings').textContent, /missing or unclear/);
  h.byId('service').input('Trim');
  assert.match(h.byId('warnings').textContent, /not a booking/);
  assert.deepEqual(h.requests, ['/api/draft']);
});

test('review guidance lists each remaining gap as staff correct the draft', async () => {
  const h = harness(() => draftResponse);
  h.transcript.input('Trim Friday at five');
  await h.byId('extract').click();
  const guidance = h.byId('warnings');
  h.byId('time').input('');
  h.byId('service').input('  ');
  assert.match(guidance.textContent, /^Still missing: service, time\./);
  h.byId('time').input('6 pm');
  assert.match(guidance.textContent, /^Still missing: service\./);
  h.byId('service').input('Cut');
  assert.doesNotMatch(guidance.textContent, /Still missing:/);
  assert.match(guidance.textContent, /not a booking/);
  assert.deepEqual(h.requests, ['/api/draft']);
});

for (const field of ['service', 'day', 'time']) {
  test(`review guidance tracks corrections to ${field} and treats whitespace as missing`, async () => {
    const h = harness(() => draftResponse);
    h.transcript.input('Trim Friday at five');
    await h.byId('extract').click();
    const guidance = h.byId('warnings');
    const complete = guidance.textContent;
    assert.match(complete, /not a booking/);
    h.byId(field).input('   ');
    assert.ok(guidance.textContent.includes(`Still missing: ${field}.`));
    h.byId('save').click();
    assert.match(h.byId('saved').textContent, /Not booked or sent/);
    h.byId(field).input('Correction');
    assert.match(guidance.textContent, /not a booking/);
    assert.doesNotMatch(guidance.textContent, /Still missing:/);
    assert.equal(h.byId('saved').textContent, '');
    h.clear.click();
    assert.match(guidance.textContent, /never check availability/);
  });

  test(`late extraction cannot replace a reviewed ${field} or take focus`, async () => {
    let finish;
    const h = harness(() => new Promise(resolve => { finish = resolve; }));
    h.transcript.input('Trim Friday at five');
    const pending = h.byId('extract').click();
    h.byId(field).input('Manual edit');
    h.byId('save').click();
    h.byId('save').focus();
    finish(draftResponse);
    await pending;
    assert.equal(h.byId(field).value, 'Manual edit');
    assert.match(h.byId('saved').textContent, /Manual edit/);
    assert.equal(h.focused(), 'save');
    assert.equal(h.status.textContent, '');
  });
}

test('editing a draft ignores a late error but permits a new extraction', async () => {
  let fail;
  const delayed = new Promise((_, reject) => { fail = reject; });
  const responses = [delayed, draftResponse];
  const h = harness(() => responses.shift());
  h.transcript.input('Trim Friday at five');
  const pending = h.byId('extract').click();
  h.byId('day').input('Saturday');
  fail(new Error('Stale error'));
  await pending;
  assert.equal(h.status.textContent, '');
  assert.equal(h.byId('day').value, 'Saturday');
  await h.byId('extract').click();
  assert.equal(h.byId('day').value, 'Friday');
  assert.equal(h.focused(), 'service');
  assert.match(h.status.textContent, /Draft extracted/);
});

test('a delayed sample updates the transcript without resetting newer edits or moving focus', async () => {
  const audio = {ok: true, blob: async () => new Blob(['sample'])};
  const h = harness(null, () => audio);
  const pending = h.byId('sample-audio').click();
  h.byId('day').input('Friday');
  h.byId('save').click();
  h.byId('save').focus();
  await pending;
  await settle();
  assert.equal(h.transcript.value, 'sample');
  assert.equal(h.byId('day').value, 'Friday');
  assert.match(h.byId('saved').textContent, /Friday/);
  assert.equal(h.focused(), 'save');

  h.byId('sample-audio').focus();
  await h.byId('sample-audio').click();
  await settle();
  assert.equal(h.byId('day').value, '');
  assert.equal(h.byId('saved').textContent, '');
  assert.equal(h.focused(), 'transcript');
});

test('a failed sample download does not interrupt newer edits', async () => {
  const h = harness(null, () => ({ok: false}));
  const pending = h.byId('sample-audio').click();
  h.byId('time').input('5 pm');
  await pending;
  assert.equal(h.status.textContent, '');
  assert.equal(h.byId('time').value, '5 pm');
  assert.deepEqual(h.requests, ['/sample-hi.wav']);
});

for (const when of ['permission', 'recording']) {
  test(`saved corrections made during ${when} survive microphone transcription`, async () => {
    const h = harness();
    const ready = h.record.click();
    if (when === 'recording') await ready;
    h.byId('day').input('Friday');
    h.byId('save').click();
    h.byId('save').focus();
    await ready;
    await h.record.click();
    await settle();
    assert.equal(h.transcript.value, 'sample');
    assert.equal(h.byId('day').value, 'Friday');
    assert.match(h.byId('saved').textContent, /Friday/);
    assert.equal(h.focused(), 'save');
    assert.equal(h.tracksStopped(), 1);
  });
}

test('typing while recorded audio is processing retires the pending status', async () => {
  const h = harness();
  await h.record.click();
  await h.record.click();
  assert.match(h.status.textContent, /Turning your audio/);
  h.transcript.input('Manual correction');
  await settle();
  assert.equal(h.transcript.value, 'Manual correction');
  assert.equal(h.status.textContent, '');
});

test('a superseded audio conversion cannot leave progress stuck after a newer manual edit', async () => {
  for (const action of ['extract', 'sample-audio']) {
    const h = harness(() => ({ok: false, json: async () => ({error: 'old draft'})}), () => ({ok: false}));
    h.transcript.input('Haircut');
    await h.record.click();
    await h.record.click();
    assert.match(h.status.textContent, /Turning your audio/);
    const pending = h.byId(action).click();
    h.byId('day').input('Friday');
    h.byId('save').click();
    await pending;
    await settle();
    assert.equal(h.status.textContent, '', action);
    assert.match(h.byId('saved').textContent, /Friday/);
    assert.equal(h.transcript.value, 'Haircut');
    assert.ok(!h.requests.includes('/api/transcribe'));
  }
});

test('editing an extracted transcript clears its obsolete result and saved summary', async () => {
  const h = harness(() => draftResponse);
  h.transcript.input('Trim Friday');
  await h.byId('extract').click();
  h.byId('save').click();
  assert.match(h.status.textContent, /Draft extracted/);
  assert.match(h.byId('saved').textContent, /Friday/);
  h.transcript.input('Trim Saturday');
  assert.equal(h.status.textContent, '');
  assert.equal(h.byId('saved').textContent, '');
  assert.equal(h.byId('day').value, '');
});

test('typing clears the previous error and allows a fresh extraction', async () => {
  const h = harness(() => draftResponse);
  await h.byId('extract').click();
  assert.ok(h.status.classList.contains('error'));
  h.transcript.input('Trim Friday');
  assert.equal(h.status.classList.contains('error'), false);
  assert.equal(h.status.textContent, '');
  await h.byId('extract').click();
  assert.match(h.status.textContent, /Draft extracted/);
});

test('another microphone request separates consecutive discard notices', async () => {
  const h = harness();
  for (const text of ['Friday', 'Friday evening']) {
    const pending = h.record.click();
    assert.match(h.status.textContent, /Requesting microphone access/);
    h.transcript.input(text);
    assert.match(h.status.textContent, /Recording discarded/);
    await pending;
    assert.match(h.status.textContent, /Recording discarded/);
  }
  assert.equal(h.tracksStopped(), 2);
  assert.equal(h.recordings.length, 0);
  assert.deepEqual(h.requests, []);
});

test('typing a transcript discards active audio and allows a fresh recording', async () => {
  const h = harness();
  await h.record.click();
  let typed = '';
  for (const character of 'Manual transcript') {
    typed += character;
    h.transcript.input(typed);
    assert.match(h.status.textContent, /Recording discarded/);
  }
  h.recordings[0].finish();
  await settle();
  assert.equal(h.transcript.value, 'Manual transcript');
  assert.equal(h.tracksStopped(), 1);
  assert.deepEqual(h.requests, []);
  await h.record.click();
  await h.record.click();
  await settle();
  assert.equal(h.transcript.value, 'sample');
  assert.deepEqual(h.requests, ['/api/transcribe']);
});

test('choosing sample text while awaiting permission prevents a late recording', async () => {
  const h = harness();
  const pending = h.record.click();
  h.byId('sample-text').click();
  await pending;
  assert.equal(h.recordings.length, 0);
  assert.equal(h.tracksStopped(), 1);
  assert.match(h.status.textContent, /Synthetic text/);
});

test('an earlier sample cannot interrupt a newer microphone recording', async () => {
  const h = harness(null, () => ({ok: true, blob: async () => new Blob(['sample'])}));
  const pending = h.byId('sample-audio').click();
  await h.record.click();
  await pending;
  await settle();
  assert.deepEqual(h.requests, ['/sample-hi.wav']);
  assert.equal(h.recordings[0].state, 'recording');
  await h.record.click();
  await settle();
  assert.deepEqual(h.requests, ['/sample-hi.wav', '/api/transcribe']);
  assert.equal(h.tracksStopped(), 1);
});

for (const [name, failure] of [
  ['offline', async () => { throw new Error('Offline'); }],
  ['server error', async () => ({ok: false, json: async () => ({error: 'Unavailable'})})],
  ['incomplete response', async () => ({ok: true, json: async () => ({draft: {service: 'Trim'}})})],
]) {
  test(`a failed extraction (${name}) keeps the reviewed draft until a successful retry`, async () => {
    const answers = [failure, async () => draftResponse];
    const h = harness(() => answers.shift()());
    h.transcript.input('Trim this weekend');
    h.byId('day').input('Saturday');
    h.byId('time').input('6 pm');
    h.byId('save').click();
    const saved = h.byId('saved').textContent;
    await h.byId('extract').click();
    assert.equal(h.byId('day').value, 'Saturday');
    assert.equal(h.byId('time').value, '6 pm');
    assert.equal(h.byId('saved').textContent, saved);
    assert.ok(h.status.classList.contains('error'));
    await h.byId('extract').click();
    assert.equal(h.byId('day').value, 'Friday');
    assert.equal(h.byId('time').value, '5 pm');
    assert.equal(h.byId('saved').textContent, '');
    assert.equal(h.focused(), 'service');
  });
}

test('an over-limit save protects the correction from an earlier extraction', async () => {
  const h = harness(() => draftResponse);
  h.transcript.input('Trim on Friday');
  const correction = '🙂'.repeat(71);
  h.byId('day').input(correction);
  const pending = h.byId('extract').click();
  await h.byId('save').click();
  await pending;
  assert.equal(h.byId('day').value, correction);
  assert.match(h.byId('saved').textContent, /Shorten the day/);
  assert.equal(h.focused(), 'day');
  await h.byId('extract').click();
  assert.equal(h.byId('day').value, 'Friday');
});

test('a delayed draft fills the fields without moving focus back from Save', async () => {
  const draft = {service: 'Trim', day: 'Friday', time: '5 pm'};
  const h = harness(() => ({ok: true, json: async () => ({draft})}));
  h.transcript.value = 'Trim on Friday';
  h.byId('extract').focus();
  const pending = h.byId('extract').click();
  h.byId('save').focus();
  await pending;
  assert.equal(h.byId('service').value, 'Trim');
  assert.equal(h.focused(), 'save');
});

test('a delayed sample fills the transcript without taking focus from Extract', async () => {
  const h = harness(null, () => ({ok: true, blob: async () => new Blob(['sample'])}));
  h.byId('sample-audio').focus();
  const pending = h.byId('sample-audio').click();
  h.byId('extract').focus();
  await pending;
  await settle();
  assert.equal(h.transcript.value, 'sample');
  assert.equal(h.focused(), 'extract');
});

test('saving the current fields during extraction supersedes its response', async () => {
  let finish;
  const h = harness(() => new Promise(resolve => { finish = resolve; }));
  h.transcript.input('Trim this weekend');
  h.byId('day').input('Saturday');
  const pending = h.byId('extract').click();
  h.byId('save').click();
  finish(draftResponse);
  await pending;
  assert.equal(h.byId('day').value, 'Saturday');
  assert.match(h.byId('saved').textContent, /Saturday/);
  assert.notEqual(h.focused(), 'service');
});

test('Clear during re-extraction leaves the old draft discarded', async () => {
  let finish;
  const h = harness(() => new Promise(resolve => { finish = resolve; }));
  h.transcript.input('Trim Saturday');
  h.byId('day').input('Saturday');
  h.byId('save').click();
  const pending = h.byId('extract').click();
  h.clear.click();
  finish(draftResponse);
  await pending;
  assert.equal(h.byId('day').value, '');
  assert.equal(h.byId('saved').textContent, '');
  assert.match(h.status.textContent, /Cleared/);
});

test('transcripts count Unicode code points and never submit a shortened correction', async () => {
  const html = readFileSync(require('node:path').join(__dirname, '../static/index.html'), 'utf8');
  // Browser maxlength counts UTF-16 units and silently clips pasted text.
  const transcript = html.match(/<textarea\b[^>]*\bid="transcript"[^>]*>/i);
  assert.ok(transcript);
  assert.doesNotMatch(transcript[0], /\bmaxlength\s*=/i);
  const h = harness(async () => draftResponse);
  const limit = '🙂'.repeat(1994) + 'Monday';
  h.transcript.input(limit + '!');
  await h.byId('extract').click();
  assert.deepEqual(h.requests, []);
  assert.match(h.status.textContent, /2,000/);
  assert.equal(h.transcript.value, limit + '!');

  h.transcript.input(limit);
  await h.byId('extract').click();
  assert.deepEqual(h.requests, ['/api/draft']);
});

for (const [body, ok] of [['<html>Service unavailable</html>', false], ['', true], ['null', false], ['{"error":{}}', false]]) {
  test(`an unreadable server reply (${body || 'empty'}) offers a retry without losing the draft`, async () => {
    const response = {ok, json: async () => JSON.parse(body)};
    const answers = [response, draftResponse];
    const h = harness(() => answers.shift(), null, () => response);
    h.transcript.input('Trim this weekend');
    h.byId('day').input('Saturday');
    h.byId('save').click();
    const saved = h.byId('saved').textContent;
    await h.byId('extract').click();
    assert.match(h.status.textContent, /try again/i);
    await h.record.click();
    h.recordings[0].finish();
    await settle();
    assert.match(h.status.textContent, /try again/i);
    assert.equal(h.byId('saved').textContent, saved);
    await h.byId('extract').click();
    assert.equal(h.byId('day').value, 'Friday');
  });
}

test('a structured server error still explains how to correct the request', async () => {
  const h = harness(() => ({ok: false, json: async () => ({error: 'Send only the transcript text.'})}));
  h.transcript.input('Trim');
  await h.byId('extract').click();
  assert.equal(h.status.textContent, 'Send only the transcript text.');
});
