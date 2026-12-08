"""DESKTOP-ONLY probe (no APK): does a hot reloader's reload path break the KivyMD PR #1914 lazy metaball names?

Run once per case in a FRESH process, against the KivyMD tree under test (e.g. PYTHONPATH=<a kivymd checkout>):
    KIVY_NO_ARGS=1 python hotreload_probe.py T1|T1b|T2|T3
  T1  KivyMD's own hot reload (kivymd/tools/hotreload/app.py MDApp._reload_py) on the file that DEFINES
      IOSMetaballContainer (metaball_behavior.py; Fix M: floatlayout.py; T1b = metaball_behavior.py when they differ):
      Factory.unregister_from_filename(file), drop every Factory entry of that module
      (_unregister_factory_from_module, copied below), importlib.reload(the module).
      (The realistic case: kivymd vendored inside the project folder; only that file is reloaded.)
  T2  the no-op case: kivymd installed outside the app folder; the reloader maps the file path to a dotted name
      relative to the app root (_filename_to_module), which is not in sys.modules, so nothing is reloaded.
  T3  Kivy Reloader's Android path: every .py under the app root reloaded top-down (package __init__ files
      included), MODULE_RELOAD_PASSES = 2, each with the same Factory unregister:
      kivymd.uix.behaviors, kivymd.uix.behaviors.ios, kivymd.uix.behaviors.ios.metaball_behavior
      (+ kivymd.uix.floatlayout when it defines the container: Fix M; it sorts after behaviors/), twice.
Each case prints `HOTRELOAD <case> <check> PASS|FAIL|KNOWN|INFO <note>`; checks after the reload:
  rebind_<pkg>.<name>  the package name is the NEW metaball_behavior class (stale = the old class kept)
  kv_resolve           Factory.get + kv `IOSMetaballContainer:` build an instance, and of which class (new / old)
"""
import importlib
import os
import sys

from kivy.app import App
from kivy.factory import Factory
from kivy.lang import Builder

MB = 'kivymd.uix.behaviors.ios.metaball_behavior'
PKGS = ('kivymd.uix.behaviors', 'kivymd.uix.behaviors.ios')
LAZY = ('IOSMetaballBehavior', 'IOSMetaballContainer')
CASE = sys.argv[1] if len(sys.argv) > 1 else 'T1'


def out(check, status, note=''):
    print(f'HOTRELOAD {CASE} {check} {status} {" ".join(str(note).split())[:300]}', flush=True)


def unregister_factory_from_module(module):
    # copied from kivymd/tools/hotreload/app.py (KivyMD master 7ae06bb8) MDApp._unregister_factory_from_module
    to_remove = [x for x in Factory.classes if Factory.classes[x]['module'] == module]
    for x in Factory.classes:
        cls = Factory.classes[x]['cls']
        if not cls:
            continue
        if getattr(cls, '__module__', None) == module:
            to_remove.append(x)
    for name in set(to_remove):
        del Factory.classes[name]


GENERATIONS = []  # IOSMetaballContainer class after the first import (gen0) and after each reload of its module
CMOD = MB  # the module that defines IOSMetaballContainer (set in main(); Fix M: kivymd.uix.floatlayout)


def container():
    return vars(sys.modules[CMOD])['IOSMetaballContainer']  # vars(): never a PEP 562 __getattr__ alias


def reload_like_reloader(module):
    """_reload_py's body for one module already in sys.modules."""
    filename = os.path.realpath(sys.modules[module].__file__)
    Factory.unregister_from_filename(filename)
    unregister_factory_from_module(module)
    importlib.reload(sys.modules[module])
    if module == CMOD:
        GENERATIONS.append(container())


def gen(cls):
    for i, c in enumerate(GENERATIONS):
        if c is cls:
            return f'gen{i}'
    return 'unknown'


def running_app():
    from kivymd.app import MDApp
    app = MDApp()
    App._running_app = app  # widgets read theme_cls from the running app; no window loop is needed here
    return app


def use_metaball():
    import kivymd  # noqa: F401
    import kivymd.uix.behaviors as beh
    import kivymd.uix.behaviors.ios as ios
    for mod in (beh, ios):  # every name the package exports (mclean: no IOSMetaballContainer alias)
        for n in LAZY:
            hasattr(mod, n)
    Builder.load_string('IOSMetaballContainer:\n')  # the kv path works before the reload
    GENERATIONS.append(container())
    return container()


def check_after(old_container):
    new = container()
    newest = {'IOSMetaballContainer': new, 'IOSMetaballBehavior': vars(sys.modules[MB])['IOSMetaballBehavior']}
    out('reloaded', 'INFO', f'{CMOD} container class replaced: {new is not old_container}; newest = gen{len(GENERATIONS) - 1}'
        f'; container inherits the newest IOSMetaballBehavior: {newest["IOSMetaballBehavior"] in new.__mro__}')
    if newest['IOSMetaballBehavior'] not in new.__mro__:
        out('container_behavior', 'KNOWN', f'IOSMetaballContainer ({CMOD}) still inherits the OLD IOSMetaballBehavior: '
            'an edit of metaball_behavior.py does not reach the container until its own module reloads')
    for pkg in PKGS:
        mod = sys.modules[pkg]
        for n in LAZY:
            if not hasattr(mod, n):
                out(f'rebind_{pkg}.{n}', 'INFO', 'no such name in this tree (mclean: removed by design)')
                continue
            cur = getattr(mod, n)
            if n == 'IOSMetaballContainer':
                out(f'generation_{pkg}.{n}', 'INFO', f'points to {gen(cur)}')
            if cur is newest[n]:
                out(f'rebind_{pkg}.{n}', 'PASS', 'is the new class')
            else:
                known = {'T1': ' (T1: expected, the package is not reloaded)',
                         'T1b': ' (T1b: expected, the package is not reloaded)',
                         'T3': ' (T3: KNOWN on every tree incl. master: top-down reload rebinds the package before'
                               ' its submodule)'}
                out(f'rebind_{pkg}.{n}', 'KNOWN' if CASE in known else 'FAIL',
                    'STALE: keeps the old class' + known.get(CASE, ''))
    entry = Factory.classes.get('IOSMetaballContainer')
    out('factory_entry', 'INFO', 'missing' if entry is None else
        f"module={entry['module']!r} cls={'new' if entry['cls'] is new else ('old' if entry['cls'] is old_container else entry['cls'])}")
    try:
        w = Builder.load_string('IOSMetaballContainer:\n')
        which = 'new' if type(w) is new else ('OLD' if type(w) is old_container else type(w).__module__)
        out('kv_resolve', 'PASS' if which == 'new' else 'FAIL', f'kv built the {which} class')
    except Exception as e:  # noqa: BLE001
        out('kv_resolve', 'FAIL', f'{type(e).__name__}: {e}')


def main():
    global CMOD
    import kivymd.uix.behaviors as beh
    lazy = '__getattr__' in vars(beh)
    import kivymd.uix.floatlayout as flt
    CMOD = flt.__name__ if 'IOSMetaballContainer' in vars(flt) else MB  # fixM / mclean vs master / #1914
    out('tree', 'INFO', f'behaviors lazy (#1914 style __getattr__): {lazy}; container defined in {CMOD}')
    running_app()
    old = use_metaball()
    if CASE == 'T1':
        reload_like_reloader(CMOD)
        check_after(old)
    elif CASE == 'T1b':
        if CMOD == MB:
            out('skip', 'INFO', 'container defined in metaball_behavior: T1b = T1')
        reload_like_reloader(MB)
        check_after(old)
    elif CASE == 'T2':
        # the reloader's _filename_to_module with the app folder (cwd) as root
        root = os.path.realpath(os.getcwd()).replace('\\', '/')
        filename = os.path.realpath(sys.modules[MB].__file__).replace('\\', '/')
        rel = filename[len(root):] if filename.startswith(root) else filename
        module = rel.lstrip('/')[:-3].replace('/', '.')
        hit = module in sys.modules
        out('noop', 'PASS' if not hit else 'FAIL',
            f'file under app root: {filename.startswith(root)}; derived name in sys.modules: {hit} (nothing reloaded)')
        if hit:
            reload_like_reloader(module)
        check_after(old)
    elif CASE == 'T3':
        for _ in range(2):  # MODULE_RELOAD_PASSES = 2, top-down order
            for module in dict.fromkeys((*PKGS, MB, CMOD)):
                reload_like_reloader(module)
        check_after(old)
    else:
        raise SystemExit(f'unknown case {CASE}')


if __name__ == '__main__':
    try:
        main()
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        out('crash', 'FAIL', f'{type(e).__name__}: {e}')
