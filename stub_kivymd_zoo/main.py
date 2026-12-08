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
Taps (1080 wide): ripple button (540, 0.80 * height); metaball active button (756, 0.55 * height).
Desktop: KIVY_NO_ARGS=1 ZOO_FIRST=t1 ZOO_AUTOTEST=1 (taps by code, then the app stops).
"""
import sys

PRELOADED = sorted(m for m in sys.modules if m.startswith('kivymd'))
print(f'STUB ZOO preloaded={PRELOADED}', flush=True)


def _tree_marker():
    # Which KivyMD tree is in the APK, WITHOUT importing kivymd (find_spec of a top-level package runs no code):
    # only #1914 defines a module __getattr__ in kivymd/uix/behaviors/__init__.py. Master and the fix share _version.py.
    import importlib.util
    import os
    try:
        spec = importlib.util.find_spec('kivymd')
        base = os.path.join(os.path.dirname(spec.origin), 'uix', 'behaviors', '__init__')
        for path in (base + '.py', base + '.pyc'):  # p4a APKs often ship .pyc only: the name is a constant in it
            if os.path.exists(path):
                with open(path, 'rb') as f:
                    return ('fix1914' if b'__getattr__' in f.read() else 'master_eager') + f' ({path[-3:]})'
        return 'unknown(no source)'
    except Exception as e:
        return f'unknown({type(e).__name__})'


print(f'STUB ZOO tree={_tree_marker()}', flush=True)

import json  # noqa: E402
import os  # noqa: E402
import threading  # noqa: E402
import traceback  # noqa: E402

CYCLE = ('kivymd.uix.floatlayout', 'kivymd.uix.behaviors', 'kivymd.uix.behaviors.ios',
         'kivymd.uix.behaviors.ios.metaball_behavior')
LAZY = ('IOSMetaballBehavior', 'IOSMetaballContainer')
RESULTS = []  # (kind, name, status, reason): the base record; the screen + summary lines are views of it


def load_first():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'app_config.json')
    try:
        with open(path, encoding='utf-8') as f:
            first = json.load(f).get('first', '')
    except (OSError, ValueError):
        first = ''
    return os.environ.get('ZOO_FIRST') or first or 't1'


FIRST = load_first()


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


def loaded_cycle():
    return [m for m in CYCLE if m in sys.modules]


# ---------------------------------------------------------------- triggers -------------------------------------------
def t1():
    from kivymd.uix.floatlayout import MDFloatLayout
    return 'PASS', f'{MDFloatLayout.__module__}.MDFloatLayout'


def t2():
    from kivymd.uix.behaviors.ios.metaball_behavior import IOSMetaballContainer
    return 'PASS', f'{IOSMetaballContainer.__module__}'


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
            from kivymd.uix.behaviors import IOSMetaballBehavior, IOSMetaballContainer  # noqa: F401
            done['b'] = IOSMetaballContainer.__name__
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


def t_startup_only():
    from kivymd.app import MDApp  # noqa: F401
    return 'PASS', 'startup via MDApp; the attack runs after the screen is up'


# key -> (phase, function); "t6:<module>" is generated from t6
TRIGGERS = {
    't1': ('import', t1), 't2': ('import', t2), 't3a': ('import', t3a), 't3b': ('import', t3b),
    't3c': ('build', t3c), 't4a': ('import', t4a), 't4b': ('import', t4b), 't5a': ('import', t5a),
    't5b': ('build', t5b), 't7': ('import', t7), 't8': ('import', t_startup_only), 't9': ('import', t9),
    't10': ('import', t10), 't11': ('import', t_startup_only),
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
def a_identity():
    import kivymd.uix.behaviors as beh
    import kivymd.uix.behaviors.ios as ios
    import kivymd.uix.behaviors.ios.metaball_behavior as mb
    from kivy.factory import Factory
    from kivymd.uix.floatlayout import MDFloatLayout
    bad = []
    for mod in (beh, ios):
        for n in LAZY:
            if getattr(mod, n) is not getattr(mb, n):
                bad.append(f'{mod.__name__}.{n} is not metaball_behavior.{n}')
            if n not in vars(mod):
                bad.append(f'{n} not cached in vars({mod.__name__})')
    if Factory.get('IOSMetaballContainer') is not mb.IOSMetaballContainer:
        bad.append('Factory IOSMetaballContainer is another class')
    if MDFloatLayout not in mb.IOSMetaballContainer.__mro__:
        bad.append('IOSMetaballContainer is not a subclass of the loaded MDFloatLayout (isinstance + <MDFloatLayout> kv rules change)')
    origin = os.path.basename(getattr(mb, '__file__', '') or '?')
    return ('FAIL', '; '.join(bad)) if bad else ('PASS', f'names = metaball_behavior objects, cached, Factory + MRO ok ({origin})')


def a_reload():
    import importlib
    import kivymd.uix.behaviors as beh
    import kivymd.uix.behaviors.ios as ios
    old = beh.IOSMetaballContainer
    importlib.reload(beh)
    importlib.reload(ios)
    if beh.IOSMetaballContainer is not ios.IOSMetaballContainer or beh.IOSMetaballContainer is not old:
        return 'FAIL', 'after reload(behaviors, ios) the names changed or differ'
    return 'PASS', 'reload(behaviors) + reload(behaviors.ios): names still resolve, same objects'


def a_reload_metaball():
    import importlib
    import kivymd.uix.behaviors as beh
    import kivymd.uix.behaviors.ios.metaball_behavior as mb
    old = mb.IOSMetaballContainer
    importlib.reload(mb)
    stale = beh.IOSMetaballContainer is old and mb.IOSMetaballContainer is not old
    return 'KNOWN' if stale else 'PASS', (
        'reload(metaball_behavior): behaviors.IOSMetaballContainer stays the OLD class (from-import copy; '
        'same on master)' if stale else 'reload(metaball_behavior): names follow the new class')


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
                attempt('after', 'identity', a_identity)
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
