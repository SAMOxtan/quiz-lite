#!/usr/bin/env python3
"""CI gate: prove the engine boots (or fails) FAST, with the REAL reason.

Reads the emulator logcat dump and asserts:
  * MS_ENGINE_BOOT was emitted (the probe actually ran),
  * elapsed < BOOT_BUDGET_MS (old code always took the full 25s fake timeout),
  * the message is NOT a speculative "启动超时",
  * either the engine is ready, or the deterministic "WasmGC 实例化失败"
    arrived quickly (both are correct post-fix outcomes).

Exit 0 + prints MS_ENGINE_BOOT_OK on success; exit 1 otherwise.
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

    boot = [l for l in lines if re.search(r"MS_ENGINE_BOOT\s+ready=", l)]
    failed = [l for l in lines if "MS_ENGINE_BOOT_FAILED" in l]
    if failed:
        print("MS_ENGINE_BOOT_FAILED probe threw: " + failed[-1].strip()[-200:])
        return 1
    if not boot:
        print("MS_ENGINE_BOOT_FAILED no completed boot line")
        return 1

    line = boot[-1]
    m = re.search(r"ms=(\d+)", line)
    ready = re.search(r"ready=(\w+)", line)
    if not m or not ready:
        print("MS_ENGINE_BOOT_FAILED malformed boot line: " + line.strip()[-200:])
        return 1

    ms = int(m.group(1))
    is_ready = ready.group(1) == "true"
    msg = line.split("msg=", 1)[1] if "msg=" in line else ""

    if ms >= BOOT_BUDGET_MS:
        print("MS_ENGINE_BOOT_FAILED took %dms (>= %dms budget): the fake 25s "
              "lock-starvation timeout is back" % (ms, BOOT_BUDGET_MS))
        return 1
    if "启动超时" in msg:
        print("MS_ENGINE_BOOT_FAILED still shows a speculative timeout instead "
              "of the real cause: " + msg.strip()[:180])
        return 1
    if not is_ready and "WasmGC 实例化失败" not in msg:
        print("MS_ENGINE_BOOT_FAILED engine is not ready yet the message is not "
              "a deterministic WasmGC error: " + msg.strip()[:180])
        return 1

    print("MS_ENGINE_BOOT_OK ready=%s ms=%d real-cause-first no-fake-timeout"
          % (is_ready, ms))
    return 0


if __name__ == "__main__":
    sys.exit(main())
