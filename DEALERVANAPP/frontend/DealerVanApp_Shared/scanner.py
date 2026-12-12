"""Camera barcode scanning shared by the SIM pages.

Uses the browser's BarcodeDetector where it exists (Chrome on Android, desktop
Chrome/Edge). Elsewhere, notably iPhone Safari, it loads the ZXing library and
decodes the camera feed with that. Hardware USB/Bluetooth scanners need none of
this: they type into the focused input like a keyboard.
"""

import json

ZXING_URL = "https://unpkg.com/@zxing/library@0.21.3/umd/index.min.js"


def scan_script(container_id: str, input_id: str) -> str:
    """JavaScript that opens the camera inside `container_id`, reads one barcode,
    writes it into `input_id` and returns JSON {status: ok|cancelled|unsupported|error, value}.
    """
    return f"""
    (async () => {{
        const containerId = {json.dumps(container_id)};
        const inputId = {json.dumps(input_id)};
        if (window.__dvScanner) window.__dvScanner.stop();
        const state = {{ stopped: false, stream: null, reader: null }};
        state.stop = () => {{
            state.stopped = true;
            try {{ if (state.reader) state.reader.reset(); }} catch (error) {{}}
            if (state.stream) state.stream.getTracks().forEach((track) => track.stop());
            const box = document.getElementById(containerId);
            if (box) box.replaceChildren();
        }};
        window.__dvScanner = state;
        const done = (value) => {{
            const clean = String(value || '').replace(/\\s+/g, '');
            const input = document.getElementById(inputId);
            if (input) {{
                const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
                setter.call(input, clean);
                input.dispatchEvent(new Event('input', {{ bubbles: true }}));
            }}
            state.stop();
            if (navigator.vibrate) navigator.vibrate(80);
            return JSON.stringify({{ status: 'ok', value: clean }});
        }};
        try {{
            if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {{
                return JSON.stringify({{ status: 'unsupported' }});
            }}
            const container = document.getElementById(containerId);
            if (!container) return JSON.stringify({{ status: 'error', message: 'Scanner area not found.' }});
            const video = document.createElement('video');
            video.autoplay = true;
            video.muted = true;
            video.playsInline = true;
            video.setAttribute('playsinline', '');
            video.className = 'scanner-video';
            const frame = document.createElement('div');
            frame.className = 'scanner-frame';
            container.replaceChildren(video, frame);

            let detector = null;
            if ('BarcodeDetector' in window) {{
                const supported = await BarcodeDetector.getSupportedFormats();
                const wanted = ['code_128', 'code_39', 'itf', 'ean_13', 'qr_code', 'data_matrix'];
                const formats = wanted.filter((format) => supported.includes(format));
                if (formats.length) detector = new BarcodeDetector({{ formats }});
            }}
            if (detector) {{
                state.stream = await navigator.mediaDevices.getUserMedia({{
                    video: {{ facingMode: {{ ideal: 'environment' }}, width: {{ ideal: 1280 }} }}
                }});
                video.srcObject = state.stream;
                await video.play();
                while (!state.stopped) {{
                    const results = await detector.detect(video);
                    const hit = results.find((item) => item.rawValue && item.rawValue.trim());
                    if (hit) return done(hit.rawValue);
                    await new Promise((resolve) => setTimeout(resolve, 150));
                }}
                return JSON.stringify({{ status: 'cancelled' }});
            }}

            if (!window.ZXing) {{
                await new Promise((resolve, reject) => {{
                    const script = document.createElement('script');
                    script.src = {json.dumps(ZXING_URL)};
                    script.onload = resolve;
                    script.onerror = reject;
                    document.head.appendChild(script);
                }});
            }}
            if (!window.ZXing || !window.ZXing.BrowserMultiFormatReader) {{
                state.stop();
                return JSON.stringify({{ status: 'unsupported' }});
            }}
            state.reader = new window.ZXing.BrowserMultiFormatReader();
            const result = await state.reader.decodeOnceFromConstraints(
                {{ video: {{ facingMode: {{ ideal: 'environment' }} }} }}, video
            );
            if (state.stopped) return JSON.stringify({{ status: 'cancelled' }});
            return done(result.getText());
        }} catch (error) {{
            const cancelled = state.stopped;
            state.stop();
            if (cancelled) return JSON.stringify({{ status: 'cancelled' }});
            const denied = error && (error.name === 'NotAllowedError' || error.name === 'SecurityError');
            return JSON.stringify({{
                status: 'error',
                message: denied
                    ? 'Camera access was blocked. Allow the camera for this site, or type the serial.'
                    : 'The camera could not be started. Type the serial instead.'
            }});
        }}
    }})()
    """


STOP_SCAN_SCRIPT = "if (window.__dvScanner) window.__dvScanner.stop();"


def scan_message(result: str) -> tuple[str, str]:
    """Turn the scan script's JSON into (value, message for the person)."""
    try:
        data = json.loads(result)
    except (TypeError, json.JSONDecodeError):
        return "", "The scan couldn't be read. Type the serial instead."
    status = data.get("status")
    if status == "ok":
        return data.get("value", ""), ""
    if status == "unsupported":
        return "", "This browser can't scan with the camera. Type the serial, or use a barcode scanner."
    if status == "error":
        return "", data.get("message", "The camera could not be started. Type the serial instead.")
    return "", ""


def luhn_ok(value: str) -> bool:
    digits = [int(char) for char in value]
    total = 0
    for index, digit in enumerate(reversed(digits)):
        if index % 2 == 1:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


def serial_range_preview(start: str, end: str) -> tuple[int, str]:
    """Count the SIM cards between two ICCIDs the same way the server does.

    Returns (count, problem); count is 0 when the range can't be used.
    """
    start = "".join(start.split())
    end = "".join(end.split())
    if not start or not end:
        return 0, ""
    for label, value in (("Start", start), ("End", end)):
        if not value.isdigit() or not 18 <= len(value) <= 22:
            return 0, f"{label} serial should be 18–22 digits."
        if not luhn_ok(value):
            return 0, f"{label} serial doesn't look right; check for a mistyped digit."
    if len(start) != len(end):
        return 0, "Start and end serials have different lengths."
    count = int(end[:-1]) - int(start[:-1]) + 1
    if count < 1:
        return 0, "The end serial comes before the start serial."
    if count > 5000:
        return 0, "That range is over 5,000 cards. Check the serials."
    return count, ""
