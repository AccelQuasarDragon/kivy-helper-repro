"""KivyMD PR #1914 zoo: ATTACK the import cycle behaviors -> ios -> metaball_behavior -> floatlayout -> behaviors.

ONE app + ONE parameter: app_config.json key "first" (build.yml input `app_config` writes it next to this file;
desktop: env ZOO_FIRST) names the TRIGGER, performed as the very first KivyMD-touching action of the process.
One process has only one "first import", so each trigger is its own build / launch.
Log lines (stdout = logcat tag `python`; the "STUB " prefix makes inspect/devicelab summaries extract them):
    STUB ZOO preloaded=[...]           kivymd* already in sys.modules at the top of main.py (must be [])
    STUB ZOO pre_trigger cycle=[...]   cycle modules loaded right before the trigger (must be [] for a "first" trigger)
    STUB ZOO first=<trigger> PASS|FAIL|KNOWN <exception or note>
    STUB ZOO after <check> PASS|FAIL|KNOWN <note>      only when the trigger survived
    STUB ZOO tap ripple n=<k> / STUB ZOO tap metaball n=<k> ...   each tap on the screen
    STUB ZOO summary first=<trigger> pass=N fail=N known=N
Triggers (phase "import" = at module top, before MDApp is imported; "build" = first touch inside MDApp.build(),
MDApp itself loads none of the cycle modules: the pre_trigger line proves it):
    t1  floatlayout          from kivymd.uix.floatlayout import MDFloatLayout (the reported bug)
    t2  metaball_direct      from kivymd.uix.behaviors.ios.metaball_behavior import IOSMetaballContainer
    t3a kv_class_noimport    kv dynamic classes on MDFloatLayout / IOSMetaballContainer, Factory.get, NO import kivymd
    t3b kv_class             the same after `import kivymd` (factory_registers)
    t3c kv_widget            build: Builder.load_string root `MDFloatLayout:` with an `IOSMetaballContainer:` child
    t4a kv_import_behaviors  kv `#:import X kivymd.uix.behaviors.IOSMetaballBehavior` (parse-time import)
    t4b kv_import_metaball   kv `#:import X kivymd.uix.behaviors.ios.metaball_behavior`
    t5a factory_class        import kivymd; Factory.IOSMetaballContainer (class only)
    t5b factory_instance     build: Factory.IOSMetaballContainer() instance
    t6:<module>              import a KivyMD module first (e.g. t6:kivymd.uix.selectioncontrol)
    t7  mdapp_first          from kivymd.app import MDApp, then the screen (what most apps do)
    t8  reload_packages      startup via MDApp, then importlib.reload(behaviors), reload(behaviors.ios), re-access,
                             rebuild; then reload(metaball_behavior): do the cached names go stale? (synthetic; the
                             REAL hot-reload path, KivyMD's _reload_py, is desktop-only: hotreload_probe.py)
    t9  dir_and_hasattr      import kivymd.uix.behaviors; dir() / star import BEFORE first access, then hasattr
    t10 threads              two threads at once: floatlayout-first vs `from kivymd.uix.behaviors import IOSMetaball*`
    t11 purge_reimport       startup, then drop every kivymd.uix.behaviors* + floatlayout from sys.modules (test runner
                             isolation) and import MDFloatLayout first again
    t12 container_floatlayout from kivymd.uix.floatlayout import IOSMetaballContainer (the new home in fixM / mclean;
                             KNOWN on trees without it, fixD included)
    t13 container_old_path   from kivymd.uix.behaviors import IOSMetaballContainer (the old documented path)
OLD PATHS (behaviors, behaviors.ios, metaball_behavior . IOSMetaballContainer; used by t2 t9 t10 t13 + identity): on
mclean they MUST raise ImportError (removed on purpose, never released) = PASS "by design"; if one imports there = FAIL
(a shim came back). On the other trees (fixD too) they must import. The expectation comes from app_config key "expect"
(or env ZOO_EXPECT; e.g. "mclean", "fixD"): the tree= kind must equal it (check tree FAIL otherwise), so a shim that comes
back and turns the tree line into fixM cannot make the old-path checks expect imports. No expect = the tree= line decides.
After the screen, on every trigger (each before anything reads metaball_behavior's names through its __getattr__,
which would cache the name and hide the bug): toggle_cold = the real toggle_state on a hidden container (its isinstance
needs IOSMetaballContainer inside metaball_behavior); identity = every import path + Factory give one class;
kvrule = a user `<MDFloatLayout>:` rule reaches IOSMetaballContainer (Kivy semantics).
NOT A FLOAT LAYOUT (fixD only): the container is built from MDFloatLayout's own bases, so it is not an MDFloatLayout
subclass. There identity + kvrule report PASS "absent by design" (identity also needs the same bases in the same order);
a container that IS a subclass / a rule that reaches it on fixD = FAIL (not the Fix D class).
Trees (tree= line): master_eager = 7ae06bb8 / 231b76c; fix1914 = 62213ce (lazy behaviors); fixM = container in
floatlayout.py + PEP 562 aliases in the old homes; mclean = container in floatlayout.py, no aliases; fixD = container
defined in metaball_behavior.py, which does not import kivymd.uix.floatlayout at module level, no aliases anywhere.
Taps (1080 wide): ripple button (540, 0.80 * height); metaball active button (756, 0.55 * height).
Desktop: KIVY_NO_ARGS=1 ZOO_FIRST=t1 ZOO_AUTOTEST=1 (taps by code, then the app stops).
"""
import sys

PRELOADED = sorted(m for m in sys.modules if m.startswith('kivymd'))
print(f'STUB ZOO preloaded={PRELOADED}', flush=True)


def _tree_marker():
    # Which KivyMD tree is in the APK, WITHOUT importing kivymd (find_spec of a top-level package runs no code):
    # fixM + mclean import IOSMetaballBehavior in kivymd/uix/floatlayout.py (master / #1914 never name it there);
    # a module __getattr__ in kivymd/uix/behaviors/__init__.py = #1914 or fixM (aliases); none = master, mclean or fixD.
    # master vs fixD = facts of metaball_behavior's MODULE-LEVEL code object (compiled or unmarshalled, never run):
    # both define the IOSMetaballContainer class there; master imports kivymd.uix.floatlayout at module level, fixD
    # does not (and has no module __getattr__). Comments, docstrings and function-local imports cannot fool it.
    # All trees share _version.py.
    import importlib.util
    import marshal
    import os
    import types

    def read(*parts):  # p4a APKs often ship .pyc only: names are constants in it
        base = os.path.join(os.path.dirname(spec.origin), *parts)
        for path in (base + '.py', base + '.pyc'):
            if os.path.exists(path):
                with open(path, 'rb') as f:
                    return f.read(), path[-3:]
        return None, None

    def module_facts(data, ext):
        """(defines the container class, imports kivymd.uix.floatlayout, has __getattr__): module level only.
        The name MDFloatLayout at module level counts as that import too (a relative `from ...floatlayout import`)."""
        if ext == 'pyc':  # read() gives '.py' or 'pyc'
            if data[:4] != importlib.util.MAGIC_NUMBER:
                raise ValueError('pyc of another Python')
            code = marshal.loads(data[16:])
        else:
            code = compile(data, 'metaball_behavior.py', 'exec', dont_inherit=True)
        bodies = {c.co_name for c in code.co_consts if isinstance(c, types.CodeType)}
        return ('IOSMetaballContainer' in bodies and 'IOSMetaballContainer' in code.co_names,
                'kivymd.uix.floatlayout' in code.co_names or 'MDFloatLayout' in code.co_names, '__getattr__' in bodies)

    try:
        spec = importlib.util.find_spec('kivymd')
        flt, ext = read('uix', 'floatlayout')
        beh, ext2 = read('uix', 'behaviors', '__init__')
        if flt is None or beh is None:
            return 'unknown(no source)'
        moved, alias = b'IOSMetaballBehavior' in flt, b'__getattr__' in beh
        kind = {(True, True): 'fixM', (True, False): 'mclean', (False, True): 'fix1914'}.get((moved, alias))
        if kind is None:  # container still in metaball_behavior, no aliases: master or fixD
            mb, ext3 = read('uix', 'behaviors', 'ios', 'metaball_behavior')
            if mb is None:
                return 'unknown(no source)'
            defines, imports_flt, shim = module_facts(mb, ext3)
            if not defines or shim:
                return f'unknown(container={defines} floatlayout_import={imports_flt} shim={shim})'
            kind = 'master_eager' if imports_flt else 'fixD'
        return f'{kind} ({ext})'
    except Exception as e:
        return f'unknown({type(e).__name__})'


TREE = _tree_marker()
print(f'STUB ZOO tree={TREE}', flush=True)

import json  # noqa: E402
import os  # noqa: E402
import threading  # noqa: E402
import traceback  # noqa: E402

CYCLE = ('kivymd.uix.floatlayout', 'kivymd.uix.behaviors', 'kivymd.uix.behaviors.ios',
         'kivymd.uix.behaviors.ios.metaball_behavior')
LAZY = ('IOSMetaballBehavior', 'IOSMetaballContainer')
RESULTS = []  # (kind, name, status, reason): the base record; the screen + summary lines are views of it


def load_config():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'app_config.json')
    try:
        with open(path, encoding='utf-8') as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        cfg = {}
    return cfg if isinstance(cfg, dict) else {}


CONFIG = load_config()
FIRST = os.environ.get('ZOO_FIRST') or CONFIG.get('first', '') or 't1'
EXPECT = os.environ.get('ZOO_EXPECT') or CONFIG.get('expect', '')  # expected tree kind; '' = trust the tree= line
OLD_REMOVED = (EXPECT or TREE).startswith('mclean')  # old container paths must raise ImportError (by design)
NOT_FLOAT = (EXPECT or TREE).startswith('fixD')  # the container must NOT be an MDFloatLayout subclass (by design)


def record(kind, name, status, reason=''):
    reason = ' '.join(str(reason).split())[:400]
    RESULTS.append((kind, name, status, reason))
    print(f'STUB ZOO {kind}{"=" if kind == "first" else " "}{name} {status} {reason}', flush=True)


def attempt(kind, name, fn, *args):
    """fn() -> (status, note); an exception = FAIL with its type + message (+ traceback on stderr)."""
    try:
        status, note = fn(*args)
    except Exception as e:  # noqa: BLE001 - every failure is a result
        status, note = 'FAIL', f'{type(e).__name__}: {e}'
        traceback.print_exc()
    record(kind, name, status, note)
    return status


def check_tree():
    # the tree= kind is the word before ' (' (e.g. 'mclean (py)'); a mismatch = a different KivyMD than the run claims
    if not EXPECT:
        return
    kind = TREE.split(' ', 1)[0]
    record('check', 'tree', 'PASS' if kind == EXPECT else 'FAIL', f'tree={TREE} expect={EXPECT}')


check_tree()


def loaded_cycle():
    return [m for m in CYCLE if m in sys.modules]


OLD_HOMES = ('kivymd.uix.behaviors', 'kivymd.uix.behaviors.ios', 'kivymd.uix.behaviors.ios.metaball_behavior')


def container_via(modname):
    """`from <modname> import IOSMetaballContainer` -> (class or None, note). An old home on mclean must raise
    ImportError: returns (None, 'by design ...'); importing there instead raises AssertionError (= FAIL)."""
    removed = OLD_REMOVED and modname in OLD_HOMES
    ns = {}
    try:
        exec(f'from {modname} import IOSMetaballContainer', ns)
    except ImportError as e:
        if removed and 'IOSMetaballContainer' in str(e):
            return None, f'by design: {modname} has no IOSMetaballContainer on mclean (ImportError)'
        raise
    if removed:
        raise AssertionError(f'{modname}.IOSMetaballContainer imports on mclean (a compat shim came back)')
    cls = ns['IOSMetaballContainer']
    return cls, f'{modname} -> {cls.__module__}.IOSMetaballContainer'


# ---------------------------------------------------------------- triggers -------------------------------------------
def t1():
    from kivymd.uix.floatlayout import MDFloatLayout
    return 'PASS', f'{MDFloatLayout.__module__}.MDFloatLayout'


def t2():
    from kivymd.uix.behaviors.ios.metaball_behavior import IOSMetaballBehavior  # noqa: F401 - the module first
    return 'PASS', container_via('kivymd.uix.behaviors.ios.metaball_behavior')[1]


KV_CLASSES = '''
<ZooFloat@MDFloatLayout>:
<ZooBall@IOSMetaballContainer>:
'''


def kv_classes():
    from kivy.factory import Factory
    from kivy.lang import Builder
    Builder.load_string(KV_CLASSES)
    a, b = Factory.get('ZooFloat'), Factory.get('ZooBall')
    return 'PASS', f'ZooFloat bases {[c.__name__ for c in a.__mro__[1:3]]}, ZooBall bases {[c.__name__ for c in b.__mro__[1:3]]}'


def t3a():
    from kivy.factory import FactoryException
    try:
        return kv_classes()
    except FactoryException as e:
        if 'MDFloatLayout' in str(e) or 'IOSMetaballContainer' in str(e):
            return 'KNOWN', f'Factory knows KivyMD names only after `import kivymd` ({e})'
        raise


def t3b():
    import kivymd  # noqa: F401 - runs factory_registers
    return kv_classes()


KV_WIDGET = '''
MDFloatLayout:
    IOSMetaballContainer:
        size_hint: 1, None
        height: "80dp"
'''


def t3c():
    from kivy.lang import Builder
    w = Builder.load_string(KV_WIDGET)
    return 'PASS', f'kv built {type(w).__name__} > {[type(c).__name__ for c in w.children]}'


def kv_import(target):
    from kivy.lang import Builder
    Builder.load_string(f'#:import ZooImported {target}\n<ZooProbe@Widget>:\n    zoo: ZooImported\n')
    from kivy.factory import Factory
    probe = Factory.ZooProbe()
    return 'PASS', f'#:import {target} -> {getattr(probe.zoo, "__name__", probe.zoo)}'


def t4a():
    return kv_import('kivymd.uix.behaviors.IOSMetaballBehavior')


def t4b():
    return kv_import('kivymd.uix.behaviors.ios.metaball_behavior')


def t5a():
    import kivymd  # noqa: F401
    from kivy.factory import Factory
    cls = Factory.IOSMetaballContainer
    return 'PASS', f'Factory class {cls.__module__}.{cls.__name__}'


def t5b():
    from kivy.factory import Factory
    w = Factory.IOSMetaballContainer()
    return 'PASS', f'Factory instance {type(w).__module__}.{type(w).__name__}'


def t6(module):
    import importlib
    mod = importlib.import_module(module)
    return 'PASS', f'imported {mod.__name__}'


def t7():
    from kivymd.app import MDApp  # noqa: F401
    return 'PASS', 'MDApp imported (cycle modules loaded after: %s)' % loaded_cycle()


def t9():
    import kivymd.uix.behaviors as beh
    import kivymd.uix.behaviors.ios as ios
    in_dir = {m.__name__: [n for n in LAZY if n in dir(m)] for m in (beh, ios)}
    star = {}
    exec('from kivymd.uix.behaviors import *', star)
    star_has = [n for n in LAZY if n in star]
    has = [hasattr(beh, n) and hasattr(ios, n) for n in LAZY]
    if OLD_REMOVED:
        gone = not has[1] and all('IOSMetaballContainer' not in v for v in in_dir.values()) and \
            'IOSMetaballContainer' not in star_has
        ok = has[0] and gone and all('IOSMetaballBehavior' in v for v in in_dir.values()) and 'IOSMetaballBehavior' in star_has
        return ('PASS' if ok else 'FAIL'), (f'mclean: IOSMetaballBehavior visible, IOSMetaballContainer absent by design: '
                                            f'dir {in_dir}, star {star_has}, hasattr {has}')
    try:
        beh.ZooNoSuchName
        return 'FAIL', 'unknown attribute did not raise AttributeError'
    except AttributeError:
        pass
    star_after = {}
    exec('from kivymd.uix.behaviors import *', star_after)
    note = (f'before first access: dir has {in_dir}, star import has {star_has}; hasattr={has}; '
            f'star import after access has {[n for n in LAZY if n in star_after]}; unknown name raises')
    if not all(has):
        return 'FAIL', note
    if len(star_has) < 2 or any(len(v) < 2 for v in in_dir.values()):
        return 'KNOWN', 'lazy names hidden from dir()/star import until first access: ' + note
    return 'PASS', note


def t10():
    errors, done = {}, {}
    barrier = threading.Barrier(2)

    def a():
        barrier.wait()
        try:
            from kivymd.uix.floatlayout import MDFloatLayout
            done['a'] = MDFloatLayout.__name__
        except Exception as e:  # noqa: BLE001
            errors['a'] = f'{type(e).__name__}: {e}'

    def b():
        barrier.wait()
        try:
            from kivymd.uix.behaviors import IOSMetaballBehavior  # noqa: F401
            done['b'] = container_via('kivymd.uix.behaviors')[1]
        except Exception as e:  # noqa: BLE001
            errors['b'] = f'{type(e).__name__}: {e}'

    # Kivy's graphics + window load in the MAIN thread first (no kivymd): a module-level graphics object made by a
    # thread import would trip "Cannot create graphics instruction outside the main Kivy thread" later (not #1914)
    import kivy.core.window  # noqa: F401
    import kivy.graphics  # noqa: F401
    ts = [threading.Thread(target=f, daemon=True) for f in (a, b)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(60)
    if any(t.is_alive() for t in ts):
        return 'FAIL', f'deadlock: a thread still importing after 60 s (done={done})'
    if errors:
        return 'FAIL', f'thread errors {errors} (done={done})'
    return 'PASS', f'both threads imported {done}'


def t12():
    try:
        from kivymd.uix.floatlayout import IOSMetaballContainer
    except ImportError as e:
        if 'IOSMetaballContainer' in str(e) and 'partially initialized' not in str(e):
            return 'KNOWN', f'this tree has no kivymd.uix.floatlayout.IOSMetaballContainer (only fixM / mclean): {e}'
        raise
    return 'PASS', f'{IOSMetaballContainer.__module__}.IOSMetaballContainer'


def t13():
    return 'PASS', container_via('kivymd.uix.behaviors')[1]


def t_startup_only():
    from kivymd.app import MDApp  # noqa: F401
    return 'PASS', 'startup via MDApp; the attack runs after the screen is up'


# key -> (phase, function); "t6:<module>" is generated from t6
TRIGGERS = {
    't1': ('import', t1), 't2': ('import', t2), 't3a': ('import', t3a), 't3b': ('import', t3b),
    't3c': ('build', t3c), 't4a': ('import', t4a), 't4b': ('import', t4b), 't5a': ('import', t5a),
    't5b': ('build', t5b), 't7': ('import', t7), 't8': ('import', t_startup_only), 't9': ('import', t9),
    't10': ('import', t10), 't11': ('import', t_startup_only), 't12': ('import', t12), 't13': ('import', t13),
}


def resolve(first):
    if first.startswith('t6:'):
        return 'import', lambda: t6(first[3:])
    key = first.split('_')[0]
    if key not in TRIGGERS:
        raise SystemExit(f'STUB ZOO unknown trigger {first!r}; known: {sorted(TRIGGERS)} + t6:<module>')
    return TRIGGERS[key]


PHASE, TRIGGER = resolve(FIRST)
SURVIVED = None


def run_trigger():
    global SURVIVED
    pre = loaded_cycle()
    print(f'STUB ZOO pre_trigger cycle={pre} kivymd_modules={sum(m.startswith("kivymd") for m in sys.modules)}', flush=True)
    if pre and FIRST.split('_')[0] not in ('t8', 't11'):
        record('first', FIRST, 'FAIL', f'NOT FIRST: cycle modules already loaded {pre} (false-pass guard)')
        SURVIVED = False
        return
    SURVIVED = attempt('first', FIRST, TRIGGER) in ('PASS', 'KNOWN')


if PHASE == 'import':
    run_trigger()

# ---------------------------------------------------------------- app ------------------------------------------------
from kivy.app import App  # noqa: E402
from kivy.base import ExceptionHandler, ExceptionManager  # noqa: E402
from kivy.clock import Clock  # noqa: E402
from kivy.lang import Builder  # noqa: E402
from kivy.uix.label import Label  # noqa: E402

try:
    from kivymd.app import MDApp as BaseApp
except Exception as e:  # noqa: BLE001 - a broken kivymd must still show its results
    record('after', 'mdapp_import', 'FAIL', f'{type(e).__name__}: {e}')
    BaseApp = App

KV_SCREEN = '''
#:import dp kivy.metrics.dp
MDScreenManager:
    MDScreen:
        name: "zoo"
        MDFloatLayout:
            id: float
            md_bg_color: app.theme_cls.surfaceColor
            MDBoxLayout:
                id: bg
                md_bg_color: 0.15, 0.35, 0.75, 1
                size_hint: 1, 0.2
                pos_hint: {"center_x": 0.5, "center_y": 0.45}
            MDLabel:
                id: results
                markup: True
                font_style: "Title"
                role: "medium"
                halign: "left"
                valign: "top"
                padding: dp(16), dp(48)
                size_hint: 1, 0.52
                pos_hint: {"top": 1}
                text_size: self.size
            IOSMetaballContainer:
                id: balls
                size_hint: 1, None
                height: dp(80)
                pos_hint: {"center_x": 0.5, "center_y": 0.45}
                merge_distance: dp(1)
                merge_target: 1
                viscosity: dp(80)
                IOSButton:
                    id: ball0
                    size_hint: None, None
                    size: dp(56), dp(56)
                    adaptive_size: False
                    border_radius: [dp(28)] * 4
                    target_background: bg
                    pos_hint: {"center_x": 0.3, "center_y": 0.5}
                    on_release: app.tap_ball(self)
                    IOSIconButton:
                        icon: "filter-variant"
                IOSButton:
                    id: ball1
                    size_hint: None, None
                    size: dp(56), dp(56)
                    adaptive_size: False
                    border_radius: [dp(28)] * 4
                    target_background: bg
                    pos_hint: {"center_x": 0.7, "center_y": 0.5}
                    on_release: app.tap_ball(self)
                    IOSIconButton:
                        icon: "dots-horizontal"
            MDButton:
                id: ripple
                style: "filled"
                pos_hint: {"center_x": 0.5, "center_y": 0.2}
                on_release: app.tap_ripple()
                MDButtonText:
                    id: ripple_text
                    text: "ripple tap 0"
'''


# ---------------------------------------------------------------- after-startup checks -------------------------------
MB = 'kivymd.uix.behaviors.ios.metaball_behavior'


def defining(name):
    """(class, module name) where `name` is DEFINED, read with vars(): never metaball_behavior's __getattr__ (Fix M),
    which would cache the name in its globals and hide a missing bare global (a_toggle_cold)."""
    import kivymd.uix.floatlayout as flt
    mb = sys.modules[MB]
    for mod in (flt, mb):
        cls = vars(mod).get(name)
        if cls is not None and cls.__module__ == mod.__name__:
            return cls, mod.__name__
    raise LookupError(f'{name} defined in neither {flt.__name__} nor {MB}')


def a_toggle_cold():
    # the REAL toggle_state on a hidden, unparented container whose opacity is 0: it evaluates
    # isinstance(sender.parent, IOSMetaballContainer) inside metaball_behavior, then returns False (no animation).
    # Fix M without a local import there = NameError (PEP 562 __getattr__ never serves a module's own bare globals).
    import types
    from kivy.factory import Factory
    w = Factory.IOSMetaballContainer(opacity=0)
    try:
        res = w.toggle_state(sender=types.SimpleNamespace(opacity=1.0, parent=w))
    finally:
        Clock.unschedule(w._update_shader_uniforms)
        Clock.unschedule(w._setup_metaball_shader_owner)
    return ('PASS', 'toggle_state isinstance check ran (returned False)') if res is False else (
        'FAIL', f'toggle_state returned {res!r}, expected False')


def a_identity():
    import kivymd.uix.behaviors as beh
    import kivymd.uix.behaviors.ios as ios
    import kivymd.uix.floatlayout as flt
    from kivy.factory import Factory
    bad = []
    home = {}
    for n in LAZY:
        cls, where = defining(n)
        home[n] = where
        paths = [beh, ios] + ([flt] if where == flt.__name__ else [])
        if n == 'IOSMetaballContainer' and OLD_REMOVED:
            for mod in (beh, ios, sys.modules[MB]):
                container_via(mod.__name__)  # raises AssertionError if a shim came back
            paths = [flt]
        for mod in paths:
            if getattr(mod, n) is not cls:
                bad.append(f'{mod.__name__}.{n} is not {where}.{n}')
            if n not in vars(mod):
                bad.append(f'{n} not cached in vars({mod.__name__})')
        if n in vars(sys.modules[MB]) and vars(sys.modules[MB])[n] is not cls:
            bad.append(f'metaball_behavior.{n} is another class')
    cont = defining('IOSMetaballContainer')[0]
    if Factory.get('IOSMetaballContainer') is not cont:
        bad.append('Factory IOSMetaballContainer is another class')
    is_float = flt.MDFloatLayout in cont.__mro__
    if NOT_FLOAT:
        if is_float:
            bad.append('IOSMetaballContainer is an MDFloatLayout subclass on fixD (not the Fix D class)')
        elif cont.__mro__[2:] != flt.MDFloatLayout.__mro__[1:]:
            bad.append("IOSMetaballContainer's bases are not MDFloatLayout's bases in the same order")
    elif not is_float:
        bad.append('IOSMetaballContainer is not a subclass of the loaded MDFloatLayout (isinstance + <MDFloatLayout> kv rules change)')
    if defining('IOSMetaballBehavior')[0] not in cont.__mro__:
        bad.append('IOSMetaballContainer does not inherit the loaded IOSMetaballBehavior')
    return ('FAIL', '; '.join(bad)) if bad else ('PASS', f'all paths + Factory = one class each, MRO ok (homes {home})'
                                                 + ('; old container paths raise ImportError by design' if OLD_REMOVED else '')
                                                 + ('; issubclass(IOSMetaballContainer, MDFloatLayout) absent by design on fixD, '
                                                    'same bases in the same order' if NOT_FLOAT else ''))


def a_kvrule(widget):
    # Kivy semantics: a user rule on a base class reaches every subclass instance (selector match walks the MRO)
    Builder.load_string('<MDFloatLayout>:\n    opacity: self.opacity\n', filename='zoo_kvrule.kv')
    try:
        hit = any(getattr(r.ctx, 'filename', None) == 'zoo_kvrule.kv' for r in Builder.match(widget))
    finally:
        Builder.unload_file('zoo_kvrule.kv')
    name = type(widget).__name__
    if NOT_FLOAT:
        return ('FAIL', f'<MDFloatLayout> rule reaches {name} on fixD (not the Fix D class)') if hit else (
            'PASS', f'absent by design: <MDFloatLayout> rule does not reach {name} on fixD (not an MDFloatLayout subclass)')
    return ('PASS', f'<MDFloatLayout> rule matches {name}') if hit else (
        'FAIL', f'<MDFloatLayout> rule does not reach {name}')


def a_reload():
    import importlib
    import kivymd.uix.behaviors as beh
    import kivymd.uix.behaviors.ios as ios
    names = [n for n in LAZY if not (OLD_REMOVED and n == 'IOSMetaballContainer')]
    old = {n: getattr(beh, n) for n in names}
    importlib.reload(beh)
    importlib.reload(ios)
    if any(getattr(beh, n) is not getattr(ios, n) or getattr(beh, n) is not old[n] for n in names):
        return 'FAIL', f'after reload(behaviors, ios) the names {names} changed or differ'
    return 'PASS', f'reload(behaviors) + reload(behaviors.ios): {names} still resolve, same objects'


def a_reload_metaball():
    # reload the module that DEFINES each class (Fix M: the container lives in floatlayout, so reloading
    # metaball_behavior alone redefines only IOSMetaballBehavior), then: do the package names follow?
    import importlib
    import kivymd.uix.behaviors as beh
    notes, stale = [], False
    old = {n: defining(n) for n in LAZY}
    for where in dict.fromkeys(w for _, w in old.values()):  # metaball_behavior first, then floatlayout (Fix M)
        importlib.reload(sys.modules[where])
    for n, (cls, where) in old.items():
        new = defining(n)[0]
        if OLD_REMOVED and n == 'IOSMetaballContainer':
            notes.append(f'{n} ({where}) replaced={new is not cls} (no package alias on mclean)')
            continue
        follows = getattr(beh, n) is new
        stale |= not follows
        notes.append(f'{n} ({where}) replaced={new is not cls} behaviors.{n} follows={follows}')
    cont = defining('IOSMetaballContainer')[0]
    base_new = defining('IOSMetaballBehavior')[0] in cont.__mro__
    notes.append(f'container inherits the new behavior={base_new}')
    return ('KNOWN' if stale or not base_new else 'PASS'), (
        'reload of the defining module(s): ' + '; '.join(notes) + (' (stale package names: from-import copy / '
        'globals() cache; KNOWN on every tree)' if stale else ''))


def a_purge():
    gone = [m for m in list(sys.modules) if m == 'kivymd.uix.floatlayout' or m.startswith('kivymd.uix.behaviors')]
    for m in gone:
        del sys.modules[m]
    from kivymd.uix.floatlayout import MDFloatLayout
    return 'PASS', f'dropped {len(gone)} modules, MDFloatLayout-first import again ok ({MDFloatLayout.__module__})'


class ZooErrors(ExceptionHandler):
    def handle_exception(self, inst):
        record('after', 'event_loop', 'FAIL', f'{type(inst).__name__}: {inst}')
        traceback.print_exc()
        return ExceptionManager.RAISE


class ZooApp(BaseApp):
    taps = 0
    ball_taps = 0
    root_w = None
    zids = None

    def build(self):
        ExceptionManager.add_handler(ZooErrors())
        if PHASE == 'build':
            run_trigger()
        if SURVIVED and BaseApp is not App:
            ok = attempt('after', 'screen', self.make_screen)
            if ok == 'PASS':
                attempt('after', 'toggle_cold', a_toggle_cold)  # FIRST: nothing below reads metaball_behavior's __getattr__
                attempt('after', 'identity', a_identity)
                attempt('after', 'kvrule', a_kvrule, self.zids.balls)
                Clock.schedule_once(self.after_up, 2)
                if os.environ.get('ZOO_AUTOTEST'):
                    Clock.schedule_once(self.autotest, 4)
                self.refresh()
                return self.root_w
        self.summary()
        if os.environ.get('ZOO_AUTOTEST'):
            Clock.schedule_once(lambda dt: self.stop(), 2)
        return Label(text=self.results_text(), markup=True, font_size='20sp', halign='left', valign='top',
                     text_size=(1000, None))

    def make_screen(self):
        self.root_w = Builder.load_string(KV_SCREEN)
        self.zids = self.root_w.ids  # the kv root rule owns every id
        balls = self.zids.balls
        return 'PASS', f'MDScreen > MDFloatLayout > {balls.__class__.__name__} + MDButton built'

    def after_up(self, *_):
        record('after', 'rendered', 'PASS', 'screen alive 2 s after build')
        key = FIRST.split('_')[0]
        if key == 't8':
            if attempt('after', 'hot_reload', a_reload) == 'PASS':
                attempt('after', 'rebuild', self.rebuild)
                attempt('after', 'identity2', a_identity)
            attempt('after', 'reload_metaball', a_reload_metaball)
        elif key == 't11':
            if attempt('after', 'purge_reimport', a_purge) == 'PASS':
                attempt('after', 'rebuild', self.rebuild)
        self.summary()
        self.refresh()

    def rebuild(self):
        sm = self.root_w
        new = Builder.load_string(KV_SCREEN)
        screen = new.screens[0]
        new.remove_widget(screen)
        screen.name = 'zoo2'
        sm.add_widget(screen)
        sm.current = 'zoo2'
        self.zids = new.ids  # taps + the results label now use the rebuilt screen
        return 'PASS', f'rebuilt screen holds {new.ids.balls.__class__.__name__} ({new.ids.balls.__class__.__module__})'

    def summary(self):
        counts = {s: sum(1 for r in RESULTS if r[2] == s) for s in ('PASS', 'FAIL', 'KNOWN')}
        print(f"STUB ZOO summary first={FIRST} pass={counts['PASS']} fail={counts['FAIL']} known={counts['KNOWN']}",
              flush=True)

    def results_text(self):
        color = {'PASS': '2e9e44', 'FAIL': 'd32f2f', 'KNOWN': 'b8860b'}
        lines = [f'[b]PR 1914 zoo  first={FIRST}[/b]', f'taps {self.taps}  metaball {self.ball_taps}']
        for kind, name, status, reason in RESULTS:
            short = reason[:60] if status != 'PASS' else ''
            lines.append(f'[color={color.get(status, "000000")}][b]{status}[/b][/color] {kind} {name} {short}')
        return '\n'.join(lines)

    def refresh(self):
        if self.root_w is not None:
            self.zids.results.text = self.results_text()

    def tap_ripple(self):
        self.taps += 1
        print(f'STUB ZOO tap ripple n={self.taps}', flush=True)
        self.zids.ripple_text.text = f'ripple tap {self.taps}'
        self.refresh()

    def tap_ball(self, btn):
        self.ball_taps += 1
        balls = self.zids.balls
        res = balls.toggle_state(sender=btn)
        print(f'STUB ZOO tap metaball n={self.ball_taps} toggle={res} is_merged={balls.is_merged}', flush=True)
        self.refresh()

    def autotest(self, *_):
        steps = [lambda: self.zids.ripple.dispatch('on_release'), lambda: self.zids.ball1.dispatch('on_release'),
                 lambda: self.zids.ripple.dispatch('on_release'), lambda: self.zids.ball1.dispatch('on_release')]
        for i, step in enumerate(steps):
            Clock.schedule_once(lambda dt, s=step: s(), 1.2 * i)
        Clock.schedule_once(lambda dt: (print('STUB ZOO autotest done', flush=True), self.stop()), 1.2 * len(steps) + 1)


if __name__ == '__main__':
    ZooApp().run()
