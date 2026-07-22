"""
Entry point. Run as: python main.py
(from the project root, so that ./data, ./output, ./.cache resolve correctly)
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

from src.pipeline_runner import run_pipeline  # noqa: E402

if __name__ == "__main__":
    run_pipeline()
