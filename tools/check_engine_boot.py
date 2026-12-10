#!/usr/bin/env python3
"""CI gate: prove the RAG engine actually BOOTS on a real Android WebView.

v0.12.10: bridge.html now falls back to a WasmGC-free JS engine whenever the
committed WasmGC+js-string module cannot instantiate. So the ONLY acceptable
outcome on the AOSP emulator (whose WebView supports neither proposal) is
`ready=true backend=js`. A `ready=false` with a WasmGC error means the fallback
regressed and must fail the build.

Reads the emulator logcat dump and asserts:
  * MS_ENGINE_BOOT was emitted (ensureReady was really exercised),
  * elapsed < BOOT_BUDGET_MS (rejects the old lock-starved 25s fake timeout),
  * the message is NOT a speculative "启动超时",
  * ready=true AND backend in {wasm, js},
  * no "启动超时" / no fake WasmGC fatal.
"""
import re
import sys

BOOT_BUDGET_MS = 8000


def main():
    if len(sys.argv) != 2:
        print("usage: check_engine_boot.py <logcat-file>", file=sys.stderr)
        return 1
    try:
        with open(sys.argv[1], encoding="utf-8", errors="replace") as f:
            log = f.read()
    except OSError as e:
        print("MS_ENGINE_BOOT_FAILED cannot read log: %s" % e)
        return 1

    lines = [l for l in log.splitlines() if "MS_ENGINE_BOOT" in l]
    if not lines:
        print("MS_ENGINE_BOOT_FAILED probe never logged "
              "(ensureReady was not exercised on the device)")
        return 1
    failed = [l for l in lines if "MS_ENGINE_BOOT_FAILED" in l]
    if failed:
        print("MS_ENGINE_BOOT_FAILED probe threw: " + failed[-1].strip()[-200:])
        return 1
    boot = [l for l in lines if re.search(r"MS_ENGINE_BOOT\s+ready=", l)]
    if not boot:
        print("MS_ENGINE_BOOT_FAILED no completed boot line")
        return 1

    line = boot[-1]
    m = re.search(r"ms=(\d+)", line)
    ready = re.search(r"ready=(\w+)", line)
    backend = re.search(r"backend=(\w+)", line)
    if not m or not ready:
        print("MS_ENGINE_BOOT_FAILED malformed boot line: " + line.strip()[-200:])
        return 1
    ms = int(m.group(1))
    is_ready = ready.group(1).lower() == "true"
    be = backend.group(1) if backend else ""
    msg = line.split("msg=", 1)[1] if "msg=" in line else ""

    if ms >= BOOT_BUDGET_MS:
        print("MS_ENGINE_BOOT_FAILED took %dms (>= %dms budget): the fake 25s "
              "lock-starvation timeout is back" % (ms, BOOT_BUDGET_MS))
        return 1
    if "启动超时" in msg:
        print("MS_ENGINE_BOOT_FAILED speculative timeout instead of a real cause: "
              + msg.strip()[:180])
        return 1
    # v0.12.10: the JS fallback MUST have booted. No more "ready=false is fine".
    if not is_ready:
        print("MS_ENGINE_BOOT_FAILED engine did not boot even with the JS fallback: "
              + line.strip()[-220:])
        return 1
    if be not in ("wasm", "js"):
        print("MS_ENGINE_BOOT_FAILED missing/unknown backend: " + repr(be))
        return 1

    print("MS_ENGINE_BOOT_OK ready=True backend=%s ms=%d no-fake-timeout" % (be, ms))
    return 0


if __name__ == "__main__":
    sys.exit(main())
