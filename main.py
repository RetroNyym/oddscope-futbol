"""Oddscope desktop entry point."""
from football_app import App


def main():
    import os
    import sys
    # pythonw (konsolsuz) modda stdout/stderr yok — hataları dosyaya yaz
    if getattr(sys, "stdout", None) is None or \
            getattr(sys, "stderr", None) is None:
        logdir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
        os.makedirs(logdir, exist_ok=True)
        if getattr(sys, "stdout", None) is None:
            sys.stdout = open(os.path.join(logdir, "ui_stdout.log"), "a",
                              encoding="utf-8", errors="replace")
        if getattr(sys, "stderr", None) is None:
            sys.stderr = open(os.path.join(logdir, "ui_hata.log"), "a",
                              encoding="utf-8", errors="replace")
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
