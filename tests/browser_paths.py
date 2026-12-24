"""Explicit hosted-runner browser configuration with the existing local default."""
import os
from pathlib import Path


def chromium_path():
    return Path(os.environ.get('SELFOS_CHROME', 'C:/Program Files/Google/Chrome/Application/chrome.exe'))
