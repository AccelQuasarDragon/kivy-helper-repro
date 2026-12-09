"""KivyMD #1900 on Kivy 3 (branch fix/kivy-3.0-migration): switch the branch's RenderContexts from app code.

app_config key `k3` (stubkit DEFAULTS), applied by main.py BEFORE showcase builds any widget. Covers the two late-shader
RenderContexts the STUB's widgets use (elevation.py ~l.971, ripple_behavior.py ~l.573); the branch has more (ios glass /
dropdown / metaball, tilt) that the stub never builds.
  ''/late   the branch as is: RenderContext(...) then `.shader.vs/.fs = ...`
  create    the same RenderContexts, with vs= / fs= passed AT CREATION; the later `.shader.vs/.fs` re-assignment of the SAME
            source is skipped (Kivy's Shader setters re-link on every set, so only skipping it removes the late link). Note: this
            changes the link count AND the uploaded uniform state (a re-link resets GL uniforms that Kivy's cache then skips).
  noelev    no elevation RenderContext at all (ElevationBehavior._setup_elevation_canvas = no-op)
  noripple  no ripple RenderContext at all (RippleBehavior._set_canvas = no-op)
Join modes with '+' (e.g. `noelev+noripple`). EVIDENCE LINES (printed synchronously, before the first frame can crash):
  `STUB k3 <mode> applied`, then `STUB k3 create first rc <class>`, `STUB k3 create first late set skipped <vs|fs>`,
  `STUB k3 <noelev|noripple> first skip`. A phone result counts only if its logcat has them before any crash.
An unknown mode or a failed patch STOPS the app (SystemExit after `STUB k3 error ...`): never a silent `late` run.
A monkeypatch, not a KivyMD fork: build.yml `patches` cannot reach a pip requirement.
"""
from kivy.graphics import RenderContext

_first = set()


def _once(key: str, line: str) -> None:
    if key not in _first:
        _first.add(key)
        print(line, flush=True)


class _ShaderGuard:
    """Proxy for a RenderContext's shader: drops a vs/fs set whose source equals the one given at creation."""

    def __init__(self, shader, created):
        object.__setattr__(self, '_shader', shader)
        object.__setattr__(self, '_created', created)

    def __getattr__(self, name):
        return getattr(self._shader, name)

    def __setattr__(self, name, value):
        if name in ('vs', 'fs') and self._created.get(name) == value:
            _CreateRC.skipped[name] = _CreateRC.skipped.get(name, 0) + 1
            _once('skip_' + name, f'STUB k3 create first late set skipped {name}')
            return
        setattr(self._shader, name, value)


class _CreateRC(RenderContext):
    """RenderContext with the module's shaders passed at creation (subclass per module sets VS / FS)."""
    VS = FS = None
    made = 0
    skipped = {}

    def __init__(self, **kwargs):
        kwargs.setdefault('vs', self.VS)
        kwargs.setdefault('fs', self.FS)
        super().__init__(**kwargs)
        self._k3_created = {'vs': kwargs['vs'], 'fs': kwargs['fs']}
        _CreateRC.made += 1
        _once('rc_' + type(self).__name__, f'STUB k3 create first rc {type(self).__name__}')

    @property
    def shader(self):
        return _ShaderGuard(RenderContext.shader.__get__(self), self._k3_created)


def _create(mod, vs_name, fs_name):
    if getattr(mod, 'RenderContext', None) is not RenderContext:
        raise RuntimeError(f'{mod.__name__} has no kivy RenderContext global')
    cls = type('K3CreateRC_' + mod.__name__.rsplit('.', 1)[-1], (_CreateRC,),
               {'VS': getattr(mod, vs_name), 'FS': getattr(mod, fs_name)})
    mod.RenderContext = cls  # the module's _setup_* methods look the name up at call time


def _noop(name, mode):
    """A do-nothing method NAMED like the one it replaces: Clock.schedule_once(self.<name>) keeps a WeakMethod that
    looks the method up again BY NAME (kivy/weakmethod.py), so a lambda fails ("no attribute '<lambda>'")."""
    def method(self, *args):
        _once('noop_' + mode, f'STUB k3 {mode} first skip')
    method.__name__ = method.__qualname__ = name
    return method


def apply(spec: str) -> None:
    modes = [m for m in (spec or '').split('+') if m]
    for mode in modes or ['late']:
        try:
            if mode == 'late':
                pass
            elif mode == 'create':
                from kivymd.uix.behaviors import elevation, ripple_behavior
                _create(elevation, 'ELEVATION_VS', 'ELEVATION_FS')
                _create(ripple_behavior, 'RIPPLE_VS', 'RIPPLE_FS')
                from kivy.clock import Clock
                Clock.schedule_once(lambda dt: print(report(), flush=True), 3)
            elif mode == 'noelev':
                from kivymd.uix.behaviors.elevation import ElevationBehavior
                getattr(ElevationBehavior, '_setup_elevation_canvas')  # AttributeError = not the branch
                ElevationBehavior._setup_elevation_canvas = _noop('_setup_elevation_canvas', mode)
            elif mode == 'noripple':
                from kivymd.uix.behaviors.ripple_behavior import RippleBehavior
                getattr(RippleBehavior, '_set_canvas')
                RippleBehavior._set_canvas = _noop('_set_canvas', mode)
            else:
                raise ValueError(f'unknown k3 mode {mode!r}')
        except Exception as e:
            print(f'STUB k3 error mode={mode} {e!r}', flush=True)
            raise SystemExit(f'STUB k3 error mode={mode} {e!r}') from e
        print(f'STUB k3 {mode} applied', flush=True)


def report() -> str:
    """Totals 3 s after start: create-time RenderContexts made, late sets skipped."""
    return f'STUB k3 count create_rc={_CreateRC.made} skipped_late={_CreateRC.skipped}'
