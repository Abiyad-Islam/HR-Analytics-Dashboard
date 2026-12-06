"""People Lens: HR analytics from your own HR exports.

    from people_lens import load_sample, run
    report = run(load_sample())
"""
from .loader import Dataset, Source, build_dataset, load_sample, read_file, read_folder
from .metrics import run
from .model import default_settings

__all__ = ["Dataset", "Source", "build_dataset", "default_settings", "load_sample", "read_file", "read_folder", "run"]
__version__ = "2.0.0"
