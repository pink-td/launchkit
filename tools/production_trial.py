"""Compatibility launcher. All new jobs follow the same film workflow."""
import runpy
from pathlib import Path
if __name__=="__main__":runpy.run_path(str(Path(__file__).with_name("film_trial.py")),run_name="__main__")
