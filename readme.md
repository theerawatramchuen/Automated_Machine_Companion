# Automated Machine Companion (BliKVM v4 pilot guide)
<img width="695" height="395" alt="image" src="https://github.com/user-attachments/assets/5b2d6173-1243-483f-a73b-13e6148101eb" />
<img width="579" height="375" alt="image" src="https://github.com/user-attachments/assets/3bd91a66-d949-4abe-a40d-f6881864de7f" />



## What is included and what is NOT
This is a **monitor-only starter pilot**, not production-ready autonomous machine recovery. It captures snapshots, detects one fixed-region alarm template, confirms across frames, posts event and images to an AI endpoint, checks response identity and allowlist, and logs events. It does **not** implement OCR, Teams notification, operator approval UX, takeover, real HID, pre/post-screen assertions, or multi-machine prioritization. All HID is hard-blocked in code, even if `mode: execute`. Do not claim the 2-second / 30-second / 99% targets until measured on the actual hardware.

## 1. Bench preparation
1. Use a **test PC or offline machine clone**, never live production for initial setup. Obtain authorization from machine owner and IT/OT.
2. Connect machine video to HDMI IN (use a verified active converter for VGA/DVI/DP), optional HDMI OUT to monitor, USB HID only after approval, Ethernet to isolated OT network, and correct independent 12 V / PoE supply. Check USB back-power and splitter as required by hardware.
3. Set a fixed native PC resolution and 100% scaling. Verify no crop, borders, overscan, or screen sleep.
4. Install approved BliKVM firmware following the vendor's release-specific instructions. Record version, backup configuration, change default passwords, configure HTTPS and API token, and restrict network access. Never remount the new read-only root filesystem writable.
5. Verify the actual device OpenAPI contract at `https://DEVICE_IP/openapi.yaml` and `/docs`; the snapshot response must be a decodable JPEG/PNG. Firmware endpoints and response shapes may differ.

## 2. Choose runtime
SSH to BliKVM and run `uname -m`, `python3 --version`, `df -h /data`, `free -m`, `cat /etc/os-release`. Prefer on-device only if Python >=3.10, compatible ARM64 OpenCV/Numpy wheels, enough persistent space, and stable memory/temperature. Otherwise run this same package on a separate Linux line PC and access the BliKVM API over HTTPS. Do not install packages into read-only system partitions.

## 3. Install
Copy package folder to `/data/work/extensions/alarmbot` on BliKVM, or a dedicated directory on line PC. From that directory:

```sh
python3 -m venv venv
./venv/bin/python -m pip install -r requirements.txt
chmod 700 scripts/alarmbot.sh
```

If venv or pip is unavailable on the new firmware, use the line-PC fallback; do not modify the system image. For line PC, adjust service script paths.

## 4. Configure
Edit `config/pilot.yaml`:
- `machine_id`: unique machine name.
- `blikvm_url`: actual HTTPS address.
- `ca_bundle`: PEM CA certificate that validates both BliKVM and AI server (use separate verified trust configuration in a future version if CAs differ).
- `roi`: normalized `[left, top, width, height]`, values 0..1.
- `template`: PNG cropped from the alarm region at the exact capture resolution. Place at `config/templates/alarm.png`.
- `match_threshold`: initial 0.88, tune on real labeled frames; avoid constant-color templates.
- `confirm_frames`: 3 consecutive snapshots.
- `mode`: keep `monitor`.
- `allowed_actions`: keep `[]`.
- `ai_url`: your approved HTTPS AI endpoint. It must accept multipart form fields `event` (JSON string), `full_frame`, and `roi_crop`, and return JSON with `event_id`, `machine_id`, `alarm_mode`, `decision`, `requires_approval`, `actions`. Response is logged and never executed.

Export secrets in the process environment using a root-readable-only service environment file (never commit secrets):
```sh
export BLIKVM_TOKEN='YOUR_DEVICE_API_TOKEN'
export AI_SERVER_TOKEN='YOUR_AI_SERVER_TOKEN'
```
Use an approved secret manager or protected file for persistent service operation. Avoid placing secrets in shell history.

## 5. Offline replay before hardware
Prepare a real alarm screenshot and exact template cropped from its configured ROI. From package root:
```sh
./venv/bin/python -m alarmbot.main --config config/pilot.yaml --replay /path/to/alarm-screenshot.jpg --once
```
This checks decode and matching but one frame cannot reach the 3-frame confirmation threshold. To exercise confirmation, omit `--once` and stop after at least 3 polls with Ctrl+C. Replay never contacts the AI server or sends HID.

## 6. Online monitor-only test
```sh
./venv/bin/python -m alarmbot.main --config config/pilot.yaml
```
Observe `state/events.jsonl` for `alarm_confirmed`, `ai_decision`, `escalate`, and `capture_error`. Stage alarms on a test machine. If image decode fails, inspect API response and firmware documentation; do not assume snapshot endpoint behavior. `ai_decision` is an audit record, not an executed action. AI failure creates an escalation log entry but **no active operator notification** yet.

## 7. Service setup
On supported new BliKVM firmware, register `/data/work/scripts/alarmbot.sh` in System Scripts as Resident service, restart on-failure. Copy the included script there, set executable, and arrange secrets through a protected environment file. On a line PC, use systemd instead. Verify start, reboot persistence, restart, and log retention. Keep `/data/work` backed up.

## 8. Test and acceptance plan
- Collect at least 50 to 100 captures for each alarm and normal screens; split into calibration and held-out test sets.
- Measure per-snapshot time, detection delay, CPU, memory, temperature, false alarms during 8 hours normal operation, and stability over 24 hours.
- Inject HDMI/network/AI outages; confirm errors are logged and no HID is sent.
- Test TLS certificate rejection, invalid API token, malformed AI responses, replayed event IDs, and whitelist violations.
- Only after a separately reviewed HID adapter, operator approval flow, screen verification, emergency stop, and hardware-in-loop tests are built should anyone consider enabling actions on a real machine.

## Known limitations / engineering backlog
1. OCR and per-alarm classifiers are not implemented: `alarm_mode` is fixed in YAML.
2. Snapshot API response format and authentication must be checked against the unit's installed firmware.
3. No active notification channel, dashboard, approval, or takeover.
4. AI request currently uses original snapshot bytes labeled JPEG; validate actual content type before deployment.
5. No automatic HID retries, because HID is entirely disabled.
6. Event log may contain AI error strings; restrict access and implement retention/redaction before production.
7. Need real firmware version, alarm screenshots, AI endpoint contract, and approved action list to complete the production pilot.

Visuals: none generated for this text/code package.
