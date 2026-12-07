"""Example script distributed by Update_Buildozer_Python.bat.

It only shows that the update worked: where the script is installed and
which Python runs it. It can be deleted from the repository once real
scripts are added.
"""

import os
import sys
from datetime import datetime


def main():
    print("Buildozer - example script")
    print("Installed in :", os.path.dirname(os.path.abspath(__file__)))
    print("Python       :", sys.version.split()[0])
    print("Run at       :", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))


if __name__ == "__main__":
    main()
