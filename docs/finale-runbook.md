# BolSalon demonstration runbook

BolSalon turns a short Hindi appointment request into an editable intake draft for a salon front desk. It does not check availability, book appointments or send messages.

## Start and check

From a clean checkout with Docker running:

```sh
docker compose up --build -d --wait --wait-timeout 600
python3 scripts/check_boot.py
```

Open http://127.0.0.1:3000. The first image build needs internet to fetch dependencies and the hash-verified Vosk Hindi model. Once built, local recognition needs no cloud speech API. Prebuild before the demo; keep the model inside the image. Stop with `docker compose down`.

The readiness check sends bundled synthetic audio through the real recognizer and parser. An HTTP health response alone does not prove speech works. The Debian image includes libatomic1 because Vosk's ARM64 shared library requires it.

## Two-minute walkthrough

1. Explain the audience and boundary: a Hindi-speaking salon desk can capture a preferred slot and review it, without implying an appointment is confirmed.
2. Select **Try a synthetic voice sample**. The editable transcript should read **शुक्रवार शाम**.
3. Select **Extract preferred slot**. Friday and evening are filled; service stays empty because the recording does not name one. Explain why asking is safer than inventing a service.
4. Replace the transcript with **बाल कटवाना है, गुरुवार नहीं, शुक्रवार शाम।** and extract again. The proposed service is **हेयरकट**, day **शुक्रवार**, time **शाम**. This is an edited text example, not a second speech-recognition measurement.
5. Review or edit each field, then select **Save reviewed draft**. Show **Not booked or sent.**
6. Select **Clear** and show the empty transcript, fields and saved-draft area.
7. Optionally record a short live Hindi utterance. Obtain microphone permission yourself; do not claim field accuracy from one demo. If recognition fails, explain the keyboard fallback.

## Failure recovery

- Browser opens but speech fails: run `scripts/check_boot.py`; inspect the container's recognizer import and model path. A missing shared library must be repaired in the image, not hidden behind a text-only demonstration.
- No internet at the venue: use the prebuilt local image. Building an uncached image requires downloads.
- Unsupported audio: supply mono 16 kHz PCM WAV, at most 30 seconds; use the bundled sample to isolate a recording-format issue.
- Ambiguous request: leave fields blank and ask. The parser has a small explicit vocabulary, not general language understanding.
- Microphone unavailable: label the typed fallback clearly. It is not evidence that live microphone recognition passed.

## Validation on 7 December 2026

- Existing main baseline: 22 unit/API tests and JavaScript syntax passed.
- Existing PRs #1–#3 together: 25 unit/API tests passed; each PR's GitHub checks passed before merge.
- Real ARM64 Docker baseline: speech failed with HTTP 503; direct import identified missing libatomic.so.1. With libatomic1 installed, the real WAV check passed with the expected transcript and draft.
- Browser: real synthetic speech → extraction → edited request → draft-only save → clear passed.
- Browser at 390×844: sample-text fallback extracted the expected fields; document width was 390 px, with no horizontal overflow.
- Hosted health and real synthetic-speech transcription returned HTTP 200 with **शुक्रवार शाम**; sustained traffic capacity was not tested.
- Live human microphone capture, noisy salon accuracy, customer interviews and actual contestant Wispr Flow usage were not verified in this session.
- GitHub Actions [run 47698137617](https://github.com/mangeshraut712/bolsalon/actions/runs/47698137617) passed on x86-64 and ARM64, including real synthetic-audio recognition.

## Submission and finale boundaries

Round 2 receipt and finalist selection are separate from final attendance. Latest organizer instructions require RSVP by 8 December and an in-person finale on 13 December at Scaler, Electronic City, Bengaluru. Attendance and required travel/address proof must be supplied truthfully by the participant. Each attendee completes their own RSVP. Do not fabricate these materials.

The public event page says final-round instructions and evaluation criteria are provided per round. Read the final problem statement when supplied; this existing-product preparation does not prove compliance with unpublished final-round requirements. AI coding assistance is allowed by the public FAQ, but synthetic fixtures do not prove voice-based building or personal Flow usage.

Sources: https://hackos.scaler.com/wispr/round-1/activity-1/ and the organizer's finalist email/RSVP form. Do not upload private participant evidence into the public repository.
