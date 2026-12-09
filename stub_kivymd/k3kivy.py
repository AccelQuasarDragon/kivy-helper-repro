"""Kivy-ONLY control for KivyMD #1900 on Kivy 3: never imports kivymd (the APK may still bundle it).

app_config key `k3app` (stubkit DEFAULTS; set = main.py runs this instead of showcase / bisect):
  plain      Label + Button, Kivy's default shader only
  rc_late    2 nested boxes, each with the branch's ELEVATION pattern: RenderContext(use_parent_projection,
             use_parent_modelview, clear_color) THEN `.shader.vs/.fs = ...`, Scale / Rotate / Translate + Rectangle inside,
             inserted at canvas.before[0], the 7 shader uniforms set (elevation.py ~l.890-985 at c3a151f)
  rc_create  the same with vs= / fs= passed to RenderContext(...) at creation
Shader = the branch's own elevation_{vs,fs}.glsl, found with importlib.util.find_spec('kivymd') (does NOT run kivymd);
missing files -> a local fallback shader. Prints `STUB k3app shader=branch|local`. A tap prints `STUB k3app tap n=..`.
"""
import importlib.util
import os

from kivy.app import App
from kivy.clock import Clock
from kivy.graphics import Color, Rectangle, RenderContext, Rotate, Scale, Translate
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.widget import Widget

LOCAL_VS = '''varying vec2 v_pos;
void main(void) {
    v_pos = vPosition.xy;
    gl_Position = projection_mat * modelview_mat * vec4(vPosition.xy, 0.0, 1.0);
}
'''
LOCAL_FS = '''varying vec2 v_pos;
uniform vec2 in_rect_size;
uniform vec4 in_color;
void main(void) {
    vec2 d = abs(v_pos / in_rect_size - vec2(0.5)) * 2.0;
    gl_FragColor = vec4(in_color.rgb, in_color.a * (1.0 - smoothstep(0.7, 1.0, max(d.x, d.y))));
}
'''


def load_shaders():
    """(vs, fs, 'branch'|'local'), each prefixed with "$HEADER$\\n" like elevation.py l.525/528."""
    try:
        spec = importlib.util.find_spec('kivymd')
        base = os.path.join(list(spec.submodule_search_locations)[0], 'data', 'glsl', 'elevation')
        with open(os.path.join(base, 'elevation_vs.glsl'), encoding='utf-8') as f:
            vs = f.read()
        with open(os.path.join(base, 'elevation_fs.glsl'), encoding='utf-8') as f:
            fs = f.read()
        which = 'branch'
    except Exception as e:  # noqa: BLE001 - fallback is reported
        print(f'STUB k3app shader load failed {e!r}', flush=True)
        vs, fs, which = LOCAL_VS, LOCAL_FS, 'local'
    return '$HEADER$\n' + vs, '$HEADER$\n' + fs, which


class ShadowBox(BoxLayout):
    """A box with the branch's elevation RenderContext in canvas.before[0] (late or create-time shader)."""
    VS = FS = None

    def __init__(self, late: bool, **kwargs):
        super().__init__(**kwargs)
        common = dict(use_parent_projection=True, use_parent_modelview=True, clear_color=(0.0, 0.0, 0.0, 0.0))
        if late:
            self.rc = RenderContext(**common)
            self.rc.shader.vs = self.VS
            self.rc.shader.fs = self.FS
        else:
            self.rc = RenderContext(vs=self.VS, fs=self.FS, **common)
        with self.rc:
            self.scale = Scale(1.0, 1.0, 1.0)
            self.rotate = Rotate(0.0, 0.0, 0.0, 1.0)
            self.translate = Translate(0.0, 0.0, 0.0)
            self.rect = Rectangle(pos=(0.0, 0.0), size=self.size)
        self.canvas.before.insert(0, self.rc)
        with self.canvas.before:
            Color(0.95, 0.94, 0.98, 1)
            self.bg = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)

    def _sync(self, *a):
        w, h = max(float(self.width), 1.0), max(float(self.height), 1.0)
        blur, pad = dp(8), dp(36)
        rect_w, rect_h = w + pad * 2.0, h + pad * 2.0
        self.translate.xy = (float(self.x) - pad, float(self.y) - pad)
        self.rect.pos, self.rect.size = (0.0, 0.0), (rect_w, rect_h)
        rc = self.rc
        rc['in_rect_size'] = [rect_w, rect_h]
        rc['in_widget_size'] = [w, h]
        rc['in_offset'] = [0.0, -dp(2)]
        rc['in_blur'] = blur
        rc['in_spread'] = 0.0
        rc['in_radius'] = [dp(16)] * 4
        rc['in_color'] = [0.0, 0.0, 0.0, 0.4]
        self.bg.pos, self.bg.size = self.pos, self.size


class K3KivyApp(App):
    def __init__(self, mode: str, **kwargs):
        super().__init__(**kwargs)
        self.mode = mode
        self.taps = 0

    def build(self):
        root = BoxLayout(orientation='vertical', padding=60, spacing=40)
        root.add_widget(Label(text=f'k3app {self.mode}', color=(0, 0, 0, 1), size_hint_y=0.2))
        if self.mode == 'plain':
            body = BoxLayout(orientation='vertical')
            body.add_widget(Widget())
        elif self.mode in ('rc_late', 'rc_create'):
            ShadowBox.VS, ShadowBox.FS, which = load_shaders()
            print(f'STUB k3app shader={which}', flush=True)
            late = self.mode == 'rc_late'
            body = ShadowBox(late, orientation='vertical', padding=60)  # nested 2 deep, like the stub's cards
            body.add_widget(ShadowBox(late, size_hint_y=0.5))
        else:
            raise ValueError(f'unknown k3app mode {self.mode!r}')
        btn = Button(text='tap', size_hint_y=0.2)
        btn.bind(on_release=self._tap)
        root.add_widget(body)
        root.add_widget(btn)
        Clock.schedule_once(lambda dt: print(f'STUB k3app {self.mode} 0.5s timer', flush=True), 0.5)
        return root

    def _tap(self, *a):
        self.taps += 1
        print(f'STUB k3app tap n={self.taps}', flush=True)


def run(cfg: dict) -> None:
    from kivy.core.window import Window
    Window.clearcolor = (1, 1, 1, 1)
    print('STUB config', cfg, flush=True)
    K3KivyApp(cfg['k3app']).run()
