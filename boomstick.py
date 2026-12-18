#!/usr/bin/env python3
"""Boomstick Patcher: makes the APK for Armbat from your own original APK of Army of Darkness Defense 1.1.1 (Windows, macOS, Linux).

Usage: python boomstick.py YOUR.apk      (all options: python boomstick.py --help)
The work is done by tools/aodd_build.py, the same code that build-armbat-apk.sh runs.
"""
import os, sys

sys.dont_write_bytecode = True     # never write __pycache__ into the patcher folder
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tools'))
import aodd_build  # noqa: E402

if __name__ == '__main__':
    aodd_build.cli(sys.argv[1:], prog='boomstick')
