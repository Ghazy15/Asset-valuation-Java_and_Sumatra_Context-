"""
Full-run logging: tees everything printed during the pipeline run to both
the console and a timestamped Markdown log file under output/.

Extracted from the old main.py so the pipeline entry point doesn't have to
carry stdout-redirection plumbing inline.
"""
import sys
from datetime import datetime


class StdoutTee:
    """Duplicates stdout to both the console and a file."""
    def __init__(self, *files):
        self.files = files

    def write(self, obj):
        for f in self.files:
            f.write(obj)
            f.flush()

    def flush(self):
        for f in self.files:
            f.flush()


def setup_logging(output_dir="output"):
    """
    Redirects sys.stdout to a StdoutTee(console, log_file) and returns
    (log_filename, log_file_handle) so the caller can close it later.
    """
    timestamp_log = datetime.now().strftime('%Y%m%d_%H%M%S')
    log_filename = f'{output_dir}/valuation_log_{timestamp_log}.md'

    log_file_handle = open(log_filename, 'w', encoding='utf-8')
    log_file_handle.write("# Valuation Pipeline Full Execution Log\n\n")
    log_file_handle.write(f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
    log_file_handle.write("```text\n")

    sys.stdout = StdoutTee(sys.stdout, log_file_handle)
    return log_filename, log_file_handle


def teardown_logging(log_filename, log_file_handle):
    """Restores real stdout and closes the log file cleanly."""
    sys.stdout = sys.__stdout__
    log_file_handle.write("```\n")
    log_file_handle.close()
    print(f"\n Full log saved to: {log_filename}")