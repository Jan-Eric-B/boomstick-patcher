#!/usr/bin/env python3
"""Tests of engine_model.declared_faults: the startup check of the strict harness mocks.

Usage: python -I -B engine_model_test.py   (stdlib only, no lupa; reads lua-bindings.tsv and the game's scripts)
Exit code 1 if any case fails.

Cases:
  1  a known Text property (style, from the tsv) passes
  2  an invented Text member fails, and the fault names class, mode and member
  3  a SCRIPT_MEMBERS entry (Text.options write) passes
  4  a tsv class name works: engine::ParticleSystem explosion (write) passes, an invented one fails
  5  script_member_faults() is empty on the real lua-1.1.1
  6  actor=True adds engine::ActorBase to a tsv class: ParticleSystem texture (write) passes with it, fails without
"""
import os, sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import paths  # noqa: E402
paths.need('bindings', 'scripts')
import engine_model as em  # noqa: E402

CASES = []


def case(fn):
    CASES.append(fn)
    return fn


@case
def known_text_property_passes():
    got = em.declared_faults({'Text': {'read': ['style'], 'write': ['style', 'color']}})
    return got == [], got


@case
def invented_member_fails():
    got = em.declared_faults({'Text': {'read': [], 'write': ['bogus']}})
    return len(got) == 1 and got[0].startswith("Text.write 'bogus': not in lua-bindings.tsv"), got


@case
def script_member_passes():
    got = em.declared_faults({'Text': {'read': ['options'], 'write': ['text', 'options']}})
    return got == [], got


@case
def tsv_class_name_works():
    ok = em.declared_faults({'engine::ParticleSystem': {'read': ['addColorRange'], 'write': ['explosion']}})
    bad = em.declared_faults({'engine::ParticleSystem': {'read': [], 'write': ['createEffect']}})
    return ok == [] and len(bad) == 1 and "'createEffect'" in bad[0], (ok, bad)


@case
def real_scripts_use_every_script_member():
    got = em.script_member_faults()
    return got == [], got


@case
def actor_flag_adds_actorbase():
    decl = {'engine::ParticleSystem': {'read': [], 'write': ['texture']}}
    without, with_actor = em.declared_faults(decl), em.declared_faults(decl, actor=True)
    return len(without) == 1 and with_actor == [], (without, with_actor)


def main():
    failed = 0
    for fn in CASES:
        ok, detail = fn()
        print('%s %s' % ('ok  ' if ok else 'FAIL', fn.__name__))
        if not ok:
            failed += 1
            print('     ' + repr(detail))
    print('%d of %d passed' % (len(CASES) - failed, len(CASES)))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
