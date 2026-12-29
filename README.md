# BolSalon

BolSalon is a Hindi-first prototype for an independent salon's front desk. Speak an appointment request, check an editable transcript, and save a draft. It does not check availability, book a slot, send messages, or collect customer contact details.

[Open the website](https://bolsalon.vercel.app)

Review the draft against the original request, especially the service and appointment time, before using it at the desk.

[Intake logic](intake.py) · [Browser demo](scripts/browser_demo.py) · [Demo runbook](docs/finale-runbook.md)

## Run the prototype

    docker compose config -q
    docker compose up

On macOS, start Docker Desktop first. The pinned Vosk 0.3.45 package has a Linux ARM64 wheel but no native Apple Silicon wheel. Install it inside the Compose container. For local checks without Docker, use the test commands below.

Run this from the repository root with Docker Compose running, then open http://localhost:3000. No account, API key, `.env`, or separate build command is needed. On first build Docker downloads Python dependencies and the hash-pinned Vosk Hindi model; runtime speech processing is local. The Docker app is intentionally bound to the host loopback interface and is not a public service.

Click **Record Hindi**, speak, and stop. Switching tabs, minimizing the window or leaving the page discards an active recording or pending microphone request. You can also upload an audio file. If the decoded recording exceeds 30 seconds, trim it and try again. The browser rejects the whole recording so you can choose which part to keep. The **synthetic voice sample** goes through the real recognizer; **sample text** is a clearly separate keyboard fallback. Check the transcript before clicking **Extract preferred slot**. Edit any field, then **Save reviewed draft**. Edits to the draft take priority during recording, sample loading and extraction. Audio can still update the transcript. Typing a transcript, selecting a sample, uploading a file or starting extraction discards an unfinished microphone recording. If you extract again, a failed request leaves your fields and saved summary intact. A successful extraction replaces them unless you edited or saved the draft while waiting. Saving keeps the draft in the current tab and never makes a booking. Clear or refresh to discard it. **Clear** also stops an active recording and discards its audio. If the browser asks for microphone access after you clear, granting access will leave recording off. Clear cannot recall a request already sent to the server. Please do not enter names, phone numbers or addresses.

If an audio file cannot be read, transcription fails, or no speech is recognized, the previous transcript and reviewed draft remain available. A successful transcription clears the old review unless you edited or saved it while waiting.

The hosted competition demo processes submitted audio and text on Vercel. Use synthetic examples there. Its first voice request downloads the same hash-pinned Hindi model into temporary storage.

Each reviewed field allows 70 Unicode code points. If a pasted correction exceeds that limit, Save keeps the full text for editing and focuses the first field that needs shortening.

## Scope

In “Haircut Monday morning instead of Friday evening”, the draft keeps Monday morning. The same correction works for services and individual times. In “हेयरकट सोमवार सुबह, फेशियल शुक्रवार शाम नहीं”, the draft keeps the Monday morning haircut.

- In a correction such as “Haircut Friday 5 pm, not a facial”, the draft keeps the haircut. “No facial” and “not the facial” also reject that service. “Monday morning, not on Friday evening” keeps Monday morning.
- A shared clock suffix in “Friday 5 or 6 pm”, “Friday 5 pm or 6” or “शुक्रवार ५ या ६ बजे” leaves the time blank for clarification. The day stays Friday.
- [Vosk's small Hindi model](https://alphacephei.com/vosk/models) handles local recognition. The deterministic parser supports a small service vocabulary, weekdays, times and common corrections. Dotted minutes need two digits and a time cue. For example, “5.30 pm” is accepted, while “5.3 pm” and “5:30.45 pm” need clarification. For conflicting cues like “Friday morning at 5 pm”, it keeps Friday and leaves the time blank for review. For alternatives joined by “or”, “या” or “ya” in either day-first or time-first order, it leaves conflicting days or times blank. For example, “Friday or Saturday at 5 pm” keeps 5 pm and leaves the day for review. “5 pm Friday or 5 pm Saturday evening” also keeps 5 pm and leaves the day blank. A matching daypart in “at 5 Friday evening” or “Friday at 5 evening” qualifies the time as 5 pm. “17:30 Friday evening” keeps the 24-hour time. When comparing choices or withdrawing a slot, “17:30” and “5:30 pm” refer to the same time. The draft keeps the first format shared by alternatives. The draft uses रात for 12 am and दोपहर for 12 pm. For 1–3 am it accepts “night” before or after the clock. “Night 1 pm” leaves the time blank for confirmation. For 4–6, “night” alone does not establish AM or PM, so “रात ५ बजे” and “17:00” cannot cancel each other. A compatible spoken label such as “evening 9 pm” is kept and still matches “21:00 evening” or “evening 21:00”. Rejecting a time-first choice such as “५ बजे शुक्रवार को नहीं” rejects both the time and the day. A different appointment that shares only one field stays in the draft. It does not claim general code-switch or dialect accuracy.
- The bundled synthetic fixture is not customer speech or evidence of contestant Wispr Flow usage. Recognition in noisy salons has not been measured.
- Audio and transcript are not written to the server filesystem. Docker runs without cloud transcription, permanent browser storage, or analytics. This is not a privacy certification.
- Initial image build requires model and dependency downloads; runtime needs local CPU and browser permission. The user can edit or type if recognition fails. Microphones on non-local web origins generally require HTTPS.

The browser keeps pasted text intact and asks you to shorten an overlong transcript before extraction.
The local `/api/draft` endpoint accepts up to 2,000 Unicode code points in
`text`. The request body is limited to 24,012 bytes to accommodate both UTF-8
and JSON escapes, including surrogate pairs.

In “Haircut or facial Friday evening”, both services are possible. The draft leaves the service blank and keeps Friday evening for review.

## Tests

    python3 -m unittest discover -s tests -v
    node --check static/app.js
    node --test tests/recording.test.cjs

At a 320 CSS pixel viewport with text enlarged to 200%, Tab to **Review draft**. The link should stay fully visible without horizontal scrolling. Press Enter and check that focus moves to the draft heading.

The CI workflow starts a clean checkout with plain `docker compose up`, checks the landing and health endpoints, and posts the bundled WAV through the real recognition engine. The Vosk model is downloaded under its upstream Apache-2.0 license and is not checked into the repository.

## Competition demo notes

1. Try the bundled Hindi audio to see the day and time extracted, then use the separate sample text to try a haircut request with a corrected day.
2. Review the proposed service, day and time. Edit any field that needs correcting before selecting **Save reviewed draft**.
3. **Saving a draft does not book an appointment.** It keeps the reviewed request in the current browser tab only. No slot is reserved and nothing is sent to the salon or customer.

The bundled synthetic Hindi audio says “शुक्रवार शाम” (Friday evening). The local model recognizes the day and time but correctly leaves the service empty. The separate editable example, “बाल कटवाना है, गुरुवार नहीं, शुक्रवार शाम,” confirms the parser handles the last explicit correction. These are synthetic fixtures, not interviews, field accuracy, or evidence of Wispr Flow use.

## Demonstration readiness

See [the finale runbook](docs/finale-runbook.md) for cold-start checks, the synthetic-audio walkthrough, recovery steps and validation limits.

[Repository guide](REPOSITORY_GUIDE.md) · [Contributing](CONTRIBUTING.md) · [Agent instructions](AGENTS.md)
