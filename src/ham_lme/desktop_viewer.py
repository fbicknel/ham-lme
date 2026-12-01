"""Desktop renderer isolated from examination and figure retrieval."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import sys


class DesktopViewer:
    def __init__(self):
        self.directory = TemporaryDirectory(prefix="ham-lme-figures-")
        self.processes = {}

    def check_available(self):
        result = subprocess.run([sys.executable, "-m", __name__, "--check"],
                                capture_output=True, text=True, timeout=15)
        if result.returncode:
            raise ValueError("Figure display requires a graphical desktop, Tkinter and Pillow. "
                             + result.stderr.strip())

    def show(self, key, label, data):
        from .figure_viewer import image_suffix
        old = self.processes.get(key)
        if old is not None and old.poll() is None:
            return
        target = Path(self.directory.name) / (key + image_suffix(data))
        target.write_bytes(data)
        self.processes[key] = subprocess.Popen(
            [sys.executable, "-m", __name__, str(target), label],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL)

    def close_all(self):
        for process in self.processes.values():
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
        self.processes.clear()

    def close(self):
        try:
            self.close_all()
        finally:
            self.directory.cleanup()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def main():
    import tkinter as tk
    from PIL import Image, ImageTk
    root = tk.Tk()
    if sys.argv[1] == "--check":
        root.destroy()
        return
    root.title("Figure " + sys.argv[2])
    with Image.open(sys.argv[1]) as image:
        image.thumbnail((int(root.winfo_screenwidth() * .85),
                         int(root.winfo_screenheight() * .85)))
        photo = ImageTk.PhotoImage(image)
    tk.Label(root, image=photo).pack()
    root.bind("<Escape>", lambda event: root.destroy())
    root.mainloop()


if __name__ == "__main__":
    main()
