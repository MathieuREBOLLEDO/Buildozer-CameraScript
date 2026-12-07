"""Example script distributed by Update_Buildozer_Python.bat.

Shows where the script is installed and which Python runs it, and
demonstrates the "Update scripts" button of buildozer_updater.py.
It can be deleted from the repository once real scripts are added.
"""

import os
import sys
from datetime import datetime

INFO = [
    ("Installed in", os.path.dirname(os.path.abspath(__file__))),
    ("Python", sys.version.split()[0]),
    ("Run at", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
]


def main():
    try:
        import tkinter as tk
    except ImportError:                           # no Tkinter: console only
        print("Buildozer - example script")
        for label, value in INFO:
            print(f"{label:<13}: {value}")
        return

    root = tk.Tk()
    root.title("Buildozer - example script")
    for row, (label, value) in enumerate(INFO):
        tk.Label(root, text=label).grid(row=row, column=0, sticky="w", padx=(12, 8), pady=2)
        tk.Label(root, text=value, font=("Consolas", 9)).grid(row=row, column=1, sticky="w", padx=(0, 12))

    # The two lines to copy into any Tkinter tool:
    from buildozer_updater import make_update_button
    make_update_button(root).grid(row=len(INFO), column=0, columnspan=2, pady=12)

    root.mainloop()


if __name__ == "__main__":
    main()
