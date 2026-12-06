# BolSalon Finale Readiness Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Prepare the existing shortlisted prototype for repeatable, honest demonstration.

**Architecture:** Keep the local Python/Vosk speech path and static review interface. Repair only preparation defects found during validation; preserve draft-only behavior.

**Tech Stack:** Python, Vosk, vanilla JavaScript, Docker Compose.

**Spec:** ../specs/2026-12-07-finale-readiness.md

## Global Constraints

- No invented attendance, travel evidence, user studies, Wispr usage or booking capability.
- Use synthetic inputs. Preserve loopback-only deployment.
- Record actual validation results and unresolved final-round requirements.

## Tasks

- [x] Review source, organizer emails and RSVP requirements; run baseline unit/API tests and JS syntax check.
- [x] Align scripts/browser_demo.py with port 3000 and create its ignored artifacts directory on a fresh checkout.
- [x] Validate the documented Docker cold start, health, real speech recognition and extraction.
- [x] Exercise desktop voice/review/save/clear and narrow-screen text fallback in a browser.
- [x] Write docs/finale-runbook.md with demo steps, expected results, failure recovery, limitations and evidence.
- [x] Rerun affected checks, review the final diff, push and verify repository CI.

## Execution ledger

Ruling: Add libatomic1 to the Debian runtime image and run CI on x86-64 and ARM64 — real cold-start audio failed with missing libatomic.so.1 on ARM64 although HTTP health passed. Keep the existing read-only, non-root runtime. The dependency adds image size, but speech must work on the contestant laptop as well as CI.

Baseline: 22 unit/API tests passed; JS syntax passed. Real synthetic audio failed with HTTP 503; direct recognizer startup identified the missing shared library.

Final validation: 25 combined unit/API tests passed; JS syntax and real ARM64 Docker speech passed. Desktop and narrow-screen browser flows passed. GitHub Actions run47698137617 passed x86-64 and ARM64. Review found a startup race; the wait command was verified and now explicitly requests detached mode.
