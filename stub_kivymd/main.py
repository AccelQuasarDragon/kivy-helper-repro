"""Entry point (p4a / desktop): one app dir, two generators chosen by config (stubkit.py).

  variant 0 (default)  showcase.py: the KivyMD 3-screen app for inspect.yml (docs/inspect.md)
  variant 1..5         bisect_app.py: the Q-B hardware bisection ladder (docs/bisect.md);
                       variants whose ui is plain Kivy never import kivymd
  k3 / k3app           KivyMD #1900 on Kivy 3 controls: k3modes.py (switch the branch's RenderContexts), k3kivy.py (Kivy only)
"""
from stubkit import load_config

if __name__ == '__main__':
    cfg = load_config()
    if cfg['k3app']:  # Kivy-only control (never imports kivymd)
        from k3kivy import run
        run(cfg)
        raise SystemExit
    if cfg['k3']:  # switch the KivyMD branch's RenderContexts before any widget is built
        import k3modes
        k3modes.apply(cfg['k3'])
    if cfg['variant'] > 0 or cfg['ui'] or cfg['extra']:
        from bisect_app import run
    else:
        from showcase import run
    run(cfg)
