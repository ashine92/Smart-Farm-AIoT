"""Run bundled spreadsheet checks on Windows (fchmod is POSIX-only)."""
import os
import runpy
import sys

if not hasattr(os, 'fchmod'):
    os.fchmod = lambda descriptor, mode: None
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name='__main__')
