# Run: uv run --no-project tests/test_devicelab_crash_pat.py
"""Regression guard: devicelab.yml's crash pattern (`pat=` in the summary step, used with grep -cE) must
count real crash lines and must NOT count *_DEBUG tags or a 'DEBUG:' inside another tag's message
(Dec 9 2026: clean Pixel 5 runs showed CRASH from the launcher's GEL_DELAYED_EVENT_DEBUG, a Galaxy A52 run
counted 6 extra hits from Samsung's HeimdAllFS 'DEBUG:'). The pattern is read from the workflow file itself.
Python re stands in for grep -E (the pattern uses only |, literal text and ' +' / ' *', same meaning in both).
Exit 0 = all pass, 1 = a sample is misclassified."""
import pathlib
import re
import sys

WF = pathlib.Path(__file__).resolve().parent.parent / '.github' / 'workflows' / 'devicelab.yml'
m = re.search(r"^\s*pat='([^']*)'", WF.read_text(encoding='utf-8'), re.M)
if not m:
    print('FAIL could not find pat=... in devicelab.yml')
    sys.exit(1)
pat = re.compile(m.group(1))

CRASH = [  # threadtime logcat lines (format of the devicelab artifacts)
    '12-09 00:07:46.867 16159 16422 F libc    : Fatal signal 11 (SIGSEGV), code 1 (SEGV_MAPERR), fault addr 0x40 in tid 16422 (SDLThread), pid 16159 (SDLActivity)',
    '12-09 00:07:47.012 16532 16532 F DEBUG   : Cause: null pointer dereference',
    '12-09 00:07:47.013 16532 16532 F DEBUG   :       #00 pc 0000000000394ee8  /vendor/lib64/egl/libGLESv2_adreno.so',
    '12-09 00:07:47.013 16532 16532 F DEBUG   : backtrace:',
    '12-09 00:07:40.100 16159 16422 I python  : Python for android ended.',
    '12-09 08:20:01.000 12345 12345 E AndroidRuntime: FATAL EXCEPTION: main',
]
CLEAN = [
    '12-09 08:13:02.441  1904  1904 E GEL_DELAYED_EVENT_DEBUG: Failed delayed event dispatch, no PendingIntent found',
    '12-09 00:07:30.500  1292  1400 I HeimdAllFS: DEBUG: TRUE Dry-run: FALSE',
    '12-09 08:13:05.000 12345 12400 I python  : [INFO   ] [Base        ] Start application main loop',
    '12-09 08:10:00.000  5000  5000 I AndroidRuntime: Using default boot image',
    '12-09 08:10:00.100  5000  5000 D AndroidRuntime: >>>>>> START com.android.internal.os.RuntimeInit uid 0 <<<<<<',
]
fails = [('missed', s) for s in CRASH if not pat.search(s)] + [('false hit', s) for s in CLEAN if pat.search(s)]
for kind, s in fails:
    print(f'FAIL {kind}: {s}')
print(f'{"PASS" if not fails else "FAIL"} devicelab crash pattern {m.group(1)!r}: {len(CRASH)} crash + {len(CLEAN)} clean samples')
sys.exit(1 if fails else 0)
