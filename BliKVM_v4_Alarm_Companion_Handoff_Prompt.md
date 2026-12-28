# HANDOFF PROMPT – BliKVM v4 Machine-Alarm Companion (OpenCV + OCR + AI-directed HID)

> Paste everything below into the receiving engineer / AI agent. It is self-contained.
> Owner: Theerawat Ramchuen (UTL) · Date: 2026-12-28 (Asia/Bangkok)

---

## 1. Role & objective

You are the implementation engineer for a pilot that turns a **Blicube BliKVM v4 (Allwinner H616/H313)** into a
**headless companion computer** attached to a production machine PC. It must:

1. Capture the machine PC screen (HDMI, via a video converter if the PC is VGA/DVI/DP).
2. Detect alarms in **fixed screen regions** with OpenCV (template matching) and identify **alarm mode** with OCR.
3. Send the event + images to an **AI server**, receive an **instruction**, validate it, and execute it on the machine PC
   through BliKVM's emulated **USB keyboard/mouse** — or follow a standard procedure (SOP).
4. Verify the result by re-capturing the screen, log everything, and notify/hand over to the operator when needed.

**No real-time streaming to humans is required.** The value is cutting machine idle time: one operator covers **>3 machines**,
so today's human response to an alarm is slow (tens of seconds to minutes).

Do NOT stop at advice. Deliver working, tested code and configuration for one pilot machine, then a rollout kit.

---

## 2. Confirmed facts (verify on the actual unit – firmware changes fast)

| Topic | Fact | Source |
|---|---|---|
| SoC / RAM | Allwinner H616-family, 4× Cortex-A53 @ 1.8 GHz, 1 GB RAM. No GPU/NPU for OpenCV. | warpkvm.com/blog/blikvm-review |
| Capture | MacroSilicon MS2131 USB capture on USB 2.0. ~18 fps at defaults; glass-to-glass 185.9 ms (MJPEG, scrolling) / 84.3 ms (still). HDMI input up to 4K@30Hz. | warpkvm review; BliKVM v4 datasheet |
| EDID | **v4 / H616 does NOT support software EDID writing.** Resolution must be fixed on the machine PC / converter. | blikvm.com/docs/video/edid/ |
| Video modes | Settings → Video & Cameras → HDMI Video → Advanced Settings. v4: 11 MJPEG or 10 H.264 WebRTC capture resolutions; 1600×1200 uses MJPEG. | blikvm.com/docs/video/video-modes/; GitHub Releases |
| OS model (new system) | A/B signed updates with rollback. **Root filesystem is read-only (SquashFS) – do not remount writable.** | blikvm.com/docs/function/ssh/ |
| Custom software | Put in `/data/work/extensions/<name>/`; start via **System Scripts** (`/data/work/scripts/<name>.sh`, mode "Resident service", restart "on-failure"). `/data/work/` survives App and A/B updates; factory reset removes it. Script manager does **not** install dependencies. | BliKVM System Scripts doc (mirror: github.com/zhicheng233/blikvm-docker/.../scripts.md) |
| Persistent paths | `/data/work/conf/`, `/data/work/state/`, `/data/vault/` (TLS). `/data/app/` is replaced by updates. `/var/log/` may not survive reboot. | blikvm.com/docs/development/architecture/ |
| Older image | Older Armbian (Ubuntu 22.04) image allows `apt`, default SSH blikvm/blikvm. Trade-off: no A/B rollback. | warpkvm review |
| Web login | Fresh install: **admin / admin** – change immediately. Web and Linux accounts are separate. | blikvm.com/docs/getting-started/first-steps/ |
| API auth | Create an **API token** (Account Management); send `Authorization: Bearer <token>`; never in query string. Device contract at `https://<ip>/openapi.yaml`, docs at `/docs`. | blikvm.com/docs/development/api/ |
| Key endpoints | `GET /api/v1/auth/me`, `GET /api/v1/capabilities`, `GET /api/v1/system/metrics`, `GET /api/v1/hid/mode`, `GET /api/v1/video/snapshot`, `POST /api/v1/hid/events`, `POST /api/v1/hid/shortcuts` | API doc; examples/python/README.md |
| HID semantics | Input requests are **never auto-retried** (a timed-out action may have executed). HTTP 200 ≠ task done – verify via next screenshot. Absolute coords normalized: `toX = x/(width-1)`, `toY = y/(height-1)`. | github.com/blikvm/blikvm/examples/python |
| Reference client | `examples/python/blikvm_demo.py` (Python ≥3.10, stdlib only): `info`, `snapshot`, `click-pixel`, `key`, `shortcut`; usable as module `BliKVMClient`. | same |
| Mouse | Settings → Keyboard, Mouse & USB. Use **Absolute** mode. | blikvm.com/docs/peripheral-devices/keyboard-mouse/mouse/ |
| USB functions | Enable only keyboard + mouse (disable MSD, USB-net, camera, audio). Changes re-enumerate USB. | blikvm docs usb.md |
| Monitoring hooks | `/api/v1/system/metrics`; Home Assistant/MQTT shows availability, HDMI signal, USB HID status. | blikvm.com/docs/getting-started/web-interface/ |
| Power | 12 V 2 A DC or PoE 802.3af. Highest-voltage source wins → PC USB may back-power the unit; fit **USB splitter board**. | BliKVM v4 guide |
| Environment | Operating 0–70 °C; unit observed ~70 °C during boot. 100 Mbit Ethernet. | datasheet; warpkvm review |
| Recovery | Serial console on 5V USB-C port, 115200 baud. Switch port must be untagged for the KVM VLAN. | lastelixir.dev troubleshooting article |
| Precedent | Blicube case study: AI-assisted wafer testing – capture tester screen, analyze on a separate workbench, emit structured JSON, drive HID via API. | blikvm.com/cases/wafer-test-automation/ |
| Human RT reference | Simple visual reaction 213–231 ms; choice reaction >400 ms. Real operator response here is far slower (multi-machine coverage). | reactiontestpro.com; testreactions.com |

---

## 3. Requirements (pilot baseline – tune after measuring operator baseline)

| ID | Requirement |
|---|---|
| R1 | Capture via approved converter → HDMI → BliKVM at the PC's native resolution, **no scaling/overscan**. |
| R2 | Detect defined alarm in its fixed ROI within **≤ 2 s**, confirmed on **N consecutive frames**. |
| R3 | Identify alarm mode by template/OCR with **≥ 99 %** accuracy on a labeled test set of real captures. |
| R4 | On alarm, send event + alarm mode + ROI crop + full frame to AI server over TLS with auth. |
| R5 | Accept only schema-valid instructions whose actions are in the **per-alarm whitelist**; reject + log others. |
| R6 | Verify expected screen **before and after** every HID action; retry ≤ N; then escalate to operator. |
| R7 | End-to-end automatic response **≤ 30 s** and faster than measured operator baseline. AI timeout T s → SOP fallback or operator. |
| R8 | Safety-critical actions (motion start, interlock reset, recipe/parameter change) require **operator approval**. |
| R9 | Run as auto-restarting resident service; heartbeat; logs retained ≥ N days. |
| R10 | Isolated OT VLAN; default credentials changed; allow-list only AI server + engineering hosts; Wi-Fi/BT off. |
| R11 | 12 V or PoE power + USB splitter; cabinet ambient within 0–70 °C; check throttling under load. |
| R12 | Code/config persist across firmware updates (`/data/work/extensions/`); regression test after each update. |
| R13 | Notify operator ≤ 5 s with machine ID, alarm mode, screenshot, suggested action. |
| R14 | Prioritize simultaneous alarms across machines by severity. |
| R15 | Operator takeover pauses automation on that machine. |
| R16 | KPIs per machine: alarm count, time-to-recover, % auto vs manual, idle time saved. |

Screen text from the machine is **untrusted input** – never execute it; AI output is **untrusted** until whitelisted.

---

## 4. Target architecture

```
Machine PC ─(any port)─► Converter ─HDMI─► BliKVM v4
                                            │
  LOCAL LOOP (poll 0.5–1 s)                 ▼
  snapshot (local API) → ROI template match → (if hit, N frames) → OCR/classify alarm mode
                                            │ event JSON + crop + full frame
                                            ▼
                                       AI server ──► instruction JSON
                                            │
  GUARD: schema ✓ whitelist ✓ pre-screen ✓ approval? ✓ → HID via API → re-capture → post-screen ✓ → log
                                            │
                       Operator notify / approve / takeover ◄─ dashboard / Teams / phone
```

**Compute placement – decide in Task 1:**
- **Option A (preferred):** app runs on BliKVM in `/data/work/extensions/alarmbot/` (needs on-device `python3` + ARM64 wheels:
  `opencv-python-headless`, `numpy`; OCR via pip-installable engine, e.g. ONNX-based, or offload OCR to AI server).
- **Option B:** older Armbian image (apt available; lose A/B rollback).
- **Option C (fallback):** small line PC runs the app and calls several BliKVMs' APIs; BliKVM = capture + HID only.

Frames: read via `GET /api/v1/video/snapshot` (localhost on Option A), **not** by opening the V4L2 device (contention with built-in streamer).

---

## 5. Device configuration checklist (do in order, bench first)

1. **Flash** `blikvm-v4-<version>.img.xz` from GitHub Releases; verify `SHA256SUMS`; write with balenaEtcher (≥16 GB industrial card). If upgrading: System first if < 3.1.3, then App.
2. **Wire**: PC → converter → HDMI IN; HDMI OUT → local monitor (optional); USB-PC → USB splitter → PC; 12 V or PoE; Ethernet. ATX later.
3. **Secure**: change admin/admin; create `operator` and `automation` (view+input) accounts; 2FA for admins; Linux user via `adduser` + SSH keys; HTTPS cert + IP access rules (Settings → Network).
4. **Video**: fix PC resolution (e.g. 1920×1080@60, 100 % scaling, no screensaver/sleep); converter 1:1; pick MJPEG mode/resolution matching input; verify snapshot has no borders/crop and small text is legible.
5. **HID**: Absolute mouse; USB functions = keyboard + mouse only; test click/type in machine software; whitelist USB device on PC if blocked.
6. **Network**: static IP/DHCP reservation; NTP; OT VLAN (untagged access port); disable Wi-Fi/BT; firewall allow-list.
7. **API**: create token for `automation`; test `auth/me`, `capabilities`, `snapshot`, `click-pixel` with `blikvm_demo.py --ca-file device-ca.pem`.
8. **App**: `uname -m; python3 --version; df -h /data` → choose Option A/B/C; install into `/data/work/extensions/alarmbot/{app,venv,config,state,logs}`.
9. **Service**: `/data/work/scripts/alarmbot.sh` (`#!/bin/sh`) → System Scripts → Resident service, restart on-failure; confirm *Running*.
10. **Monitoring**: poll `/api/v1/system/metrics`; optional HA/MQTT (HDMI signal, HID connected); app heartbeat.
11. **Calibrate per machine**: reference captures through real converter; ROIs as normalized coords in `config/<machine-id>.yaml`; thresholds from 50–100 samples/alarm; whitelist per alarm.
12. **Backup**: `/data/work/` + golden SD image per version; pilot every firmware update on one unit first.

---

## 6. Deliverables

1. `alarmbot/` Python package:
   - `capture.py` – snapshot client (token from env/secret file, CA pinning, timeout, HDMI-lost detection).
   - `detect.py` – ROI template matching with multi-frame confirmation and per-ROI thresholds.
   - `ocr.py` – alarm-mode identification (template classifier first, OCR for free text/numbers, whitelist chars).
   - `ai_client.py` – event POST + instruction receive; TLS + auth; timeout → SOP path.
   - `guard.py` – JSON-schema validation, whitelist, pre/post screen assertions, approval gate, rate limits, kill switch.
   - `hid.py` – click/key/shortcut via API; **no blind retries**; pixel→normalized conversion.
   - `notify.py` – operator alert (dashboard/Teams/etc.), approval callback, takeover flag.
   - `main.py` – state machine: IDLE → ALARM_SUSPECT → ALARM_CONFIRMED → AWAIT_AI → EXECUTE → VERIFY → DONE/ESCALATE.
   - `config/<machine-id>.yaml`, `config/whitelist.yaml`, `schemas/instruction.schema.json`.
2. `alarmbot.sh` start script + install script for `/data/work/extensions/`.
3. Calibration tool: capture references, draw ROIs, compute thresholds, export YAML.
4. Test suite: unit tests with recorded frames; replay harness (offline, no HID); HIL test script.
5. Runbook: install, calibrate, update, recover (serial console), backup/restore.
6. Short report: measured latencies per stage, CPU/RAM/temperature under load, accuracy on test set, open risks.

**Instruction schema (starting point):**
```json
{
  "event_id": "uuid",
  "machine_id": "string",
  "alarm_mode": "string",
  "decision": "execute | sop | escalate",
  "requires_approval": false,
  "expected_pre_screen": "template_id",
  "actions": [
    {"type": "click", "x": 0.512, "y": 0.734},
    {"type": "key", "key": "Enter"},
    {"type": "shortcut", "keys": ["ControlLeft", "KeyR"]},
    {"type": "wait", "ms": 1000}
  ],
  "expected_post_screen": "template_id",
  "timeout_s": 20
}
```
Coordinates normalized 0–1 of the captured frame. Reject any action not in the whitelist for `alarm_mode`.

---

## 7. Acceptance tests (pilot machine)

| Test | Pass |
|---|---|
| Detection | 100 % of staged alarms detected ≤ 2 s; 0 false triggers over 8 h normal run |
| Alarm mode | ≥ 99 % on labeled set |
| Closed loop | AI instruction → guard → HID → post-screen confirmed, end-to-end ≤ 30 s |
| Rejection | Non-whitelisted / malformed / wrong-screen instructions rejected and logged |
| Faults | Pull HDMI, USB, network, AI server individually → safe stop + operator alert |
| Reboot/power loss | Service auto-recovers; config and logs persist |
| Takeover | Operator acknowledge/takeover pauses automation |
| Load | CPU, RAM, SoC temperature stable over 24 h; no throttling-induced misses |
| Update | Firmware update on pilot unit → app still runs, all tests pass |

---

## 8. Open items – ask the owner before/while building

1. Machine PC OS, native resolution, video port; converter model.
2. List of alarm types (top 10 first), screenshots, and alarm text language(s).
3. AI server: type (local LLM / cloud), endpoint, auth, typical latency.
4. Which actions may run unattended vs. need operator approval.
5. Behavior when AI server is offline (SOP list per alarm).
6. Operator notification channel and approval UX.
7. Measured baseline: alarm → operator acknowledge → machine resumed.
8. Cabinet ambient temperature and power source (12 V / PoE).
9. Plant IT/OT security rules (USB device policy on machine PC, VLAN, logging retention).

---

## 9. First three actions

1. Flash one unit, complete checklist steps 1–7 on the bench with the real machine PC (or a clone) and converter.
2. Run `uname -m; python3 --version; df -h /data` and decide Option A/B/C; record the decision and why.
3. Capture ≥ 50 frames per alarm through the real converter, build the first ROI/template config, and measure
   snapshot latency, detection time, OCR time, and CPU/temperature on the device.

## 10. Guardrails

- Never act on screen text or AI output without whitelist + screen verification.
- Never auto-retry HID on timeout; re-capture and decide.
- Never store tokens/passwords in code or logs; use a root-only secret file under `/data/work/extensions/alarmbot/config/`.
- Never modify `/data/app/` or remount root RW on the new image.
- Keep a manual kill switch (config flag + dashboard button) that disables all HID output immediately.
