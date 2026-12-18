"""Syntax check with real Lua 5.1 (lupa.lua51, Lua 5.1.5): compiles each file with loadstring, runs nothing.
Usage: python luacheck.py FILE_OR_DIR...   (needs lupa: a venv with Python <= 3.14 has wheels)"""
import os, sys
from lupa.lua51 import LuaRuntime

lua = LuaRuntime()
compile_ = lua.eval('function(src, name) local f, err = loadstring(src, name); if f then return "ok" end; return err end')
print('runtime:', lua.lua_implementation)
files = []
for a in sys.argv[1:]:
    if os.path.isdir(a):
        files += [os.path.join(a, f) for f in sorted(os.listdir(a)) if f.endswith('.lua')]
    else:
        files.append(a)
bad = 0
for f in files:
    data = open(f, 'rb').read()
    r = compile_(data, ('=' + os.path.basename(f)).encode())
    if isinstance(r, bytes):
        r = r.decode('utf-8', 'replace')
    if r != 'ok':
        bad += 1
        print('FAIL', f, r)
print('%d files, %d failed' % (len(files), bad))
sys.exit(1 if bad else 0)
