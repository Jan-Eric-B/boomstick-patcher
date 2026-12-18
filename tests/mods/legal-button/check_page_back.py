#!/usr/bin/env python3
"""Test of the mod page-back (patches/smali/page-back.diff): Back closes the Legal and Privacy pages.

Usage: python -I -B check_page_back.py   (needs the decode of tools/paths.py; stdlib only)
Exit code 1 if any case fails. The decode is only read.

The patched methods of WebViewActivity are run by a small smali interpreter against a model of the activity: a clock,
View.postDelayed and removeCallbacks, finish(), and a base class that does nothing with Back, as Android 16 does under
Armbat. The key sequences are those measured on a phone: Armbat hands
the activity a whole key press (down and up) for the key down and again for the key up of one press, 3 to 410 ms apart;
a swipe gives one. Each Back that arrives after finish() would go to the game and close Options, so it counts as a fault.
"""
import os, pathlib, re, sys

sys.path.insert(0, next(str(d / 'tools') for d in pathlib.Path(__file__).resolve().parents if (d / 'tools' / 'paths.py').is_file()))
import paths  # noqa: E402
import aodd_mods, unidiff  # noqa: E402,E401

DIFF = os.path.join(paths.PATCHES, 'smali', 'page-back.diff')
TARGET = 'smali/com/backflipstudios/bf_ui/WebViewActivity.smali'
CLS = 'Lcom/backflipstudios/bf_ui/WebViewActivity;'

BACK, VOLUME_UP, DOWN, UP = 4, 24, 0, 1
LONGEST = 1000   # ms: a page that closes later than this after a swipe feels broken


def methods(text):
    """{name + signature: (number of locals, [instruction])} of the class."""
    out = {}
    for head, body in re.findall(r'^\.method ([^\n]*)\n(.*?)^\.end method', text, re.S | re.M):
        lines = [l.strip() for l in body.split('\n')]
        lines = [l for l in lines if l and l[0] != '#']
        n = next(int(l.split()[1]) for l in lines if l.startswith('.locals'))
        out[head.split()[-1]] = (n, [l for l in lines if l[0] != '.'])
    return out


class Phone:
    """The activity, its view and the main thread's clock."""

    def __init__(self, text):
        self.methods, self.now, self.queue = methods(text), 0, []
        self.finished, self.to_super, self.late = [], [], 0

    def key(self, code, action, canceled=False):
        if self.finished:
            self.late += code == BACK and action == UP   # the game's own activity is in front again: it gets this Back
            return True
        return self.call('dispatchKeyEvent(Landroid/view/KeyEvent;)Z', {'key': code, 'action': action, 'canceled': canceled})

    def press_back(self):   # GuestLauncher.pressBack of Armbat
        down, up = self.key(BACK, DOWN), self.key(BACK, UP)
        return down and up

    def run_until(self, t):
        while True:
            due = sorted((e for e in self.queue if e[0] <= t), key=lambda e: e[0])
            if not due:
                break
            self.queue.remove(due[0])
            self.now = due[0][0]
            self.call('run()V')
        self.now = t

    def framework(self, name, a):
        """The calls that leave the class."""
        if name == 'Landroid/view/KeyEvent;->getKeyCode()I': return a[0]['key']
        if name == 'Landroid/view/KeyEvent;->getAction()I': return a[0]['action']
        if name == 'Landroid/view/KeyEvent;->isCanceled()Z': return int(a[0]['canceled'])
        if name == 'Landroid/view/Window;->getDecorView()Landroid/view/View;': return 'decor'
        if name == 'Landroid/view/View;->removeCallbacks(Ljava/lang/Runnable;)Z':
            self.queue = [e for e in self.queue if e[1] is not a[1]]
            return 1
        if name == 'Landroid/view/View;->postDelayed(Ljava/lang/Runnable;J)Z':
            self.queue.append((self.now + a[2], a[1]))
            return 1
        raise AssertionError('call not in the model: ' + name)

    def inherited(self, sig, a):
        if sig == 'getWindow()Landroid/view/Window;': return 'window'
        if sig == 'onPause()V': return self.to_super.append('onPause')
        if sig == 'finish()V': return self.finished.append(self.now)
        if sig == 'dispatchKeyEvent(Landroid/view/KeyEvent;)Z':
            self.to_super.append(a[1])
            return 1 if a[1]['key'] == VOLUME_UP else 0
        raise AssertionError('inherited call not in the model: ' + sig)

    def call(self, sig, *args):
        if sig not in self.methods:
            return self.inherited(sig, (self,) + args)
        n, code = self.methods[sig]
        reg = {'p%d' % i: v for i, v in enumerate((self,) + args)}
        labels = {l: i for i, l in enumerate(code) if l[0] == ':'}
        pc, result = 0, None
        for _ in range(1000):
            op, _, rest = code[pc].partition(' ')
            pc += 1
            if op[0] == ':': continue
            a = [x.strip() for x in rest.split(',')]
            if op.startswith('const'): reg[a[0]] = int(a[1], 16)
            elif op.startswith('move-result'): reg[a[0]] = result
            elif op == 'goto': pc = labels[a[0]]
            elif op in ('if-eq', 'if-ne'):
                if (reg[a[0]] == reg[a[1]]) == (op == 'if-eq'): pc = labels[a[2]]
            elif op in ('if-eqz', 'if-nez'):
                if (reg[a[0]] == 0) == (op == 'if-eqz'): pc = labels[a[1]]
            elif op == 'return-void': return None
            elif op == 'return': return reg[a[0]]
            elif op in ('invoke-virtual', 'invoke-super'):
                regs, name = re.fullmatch(r'\{([^}]*)\}, (\S+)', rest).groups()
                names = [x.strip() for x in regs.split(',')]
                if name.endswith('J)Z'):
                    assert int(names[3][1:]) == int(names[2][1:]) + 1, 'a long needs two registers in a row'
                    names.pop()
                for r in names:
                    assert r[0] == 'p' or int(r[1:]) < n, 'register %s is not declared' % r
                vals = [reg[r] for r in names]
                cls, sig2 = name.split('->')
                if op == 'invoke-super': result = self.inherited(sig2, vals)
                elif cls == CLS: result = self.call(sig2, *vals[1:])
                else: result = self.framework(name, vals)
            else: raise AssertionError('instruction not in the model: ' + op)
        raise AssertionError('endless loop in ' + sig)


def behaviour(text):
    """[(case, ok)] for one version of the class."""
    out = []

    def case(name, run):
        p = Phone(text)
        try:
            ok = run(p)
        except AssertionError as e:
            name, ok = '%s (%s)' % (name, e), False
        out.append((name, bool(ok)))

    def pair(gap):
        def run(p):
            first = p.press_back(); p.run_until(gap)
            second = p.press_back(); p.run_until(gap + 5000)
            return first and second and len(p.finished) == 1 and p.late == 0
        return run

    def one(p):
        p.press_back(); p.run_until(5000)
        return len(p.finished) == 1 and p.finished[0] <= LONGEST

    def direct(p):
        p.call('onBackPressed()V'); p.run_until(5000)
        return len(p.finished) == 1

    def cancelled(p):
        p.key(BACK, DOWN); p.key(BACK, UP, canceled=True); p.run_until(5000)
        return not p.finished

    def held(p):
        p.key(BACK, DOWN); p.run_until(5000)
        return not p.finished

    def other(p):
        got = [p.key(VOLUME_UP, DOWN), p.key(VOLUME_UP, UP), p.key(82, DOWN)]
        p.run_until(5000)
        return got == [1, 1, 0] and len(p.to_super) == 3 and not p.finished

    def left(p):   # Home within the waiting time: closing now would start the game again behind the other app
        p.press_back(); p.run_until(100); p.call('onPause()V'); p.run_until(5000)
        waits = not p.finished and p.to_super == ['onPause']
        p.press_back(); p.run_until(10000)
        return waits and len(p.finished) == 1

    case('one Back (swipe) closes the page within %d ms' % LONGEST, one)
    for gap in (0, 3, 8, 120, 410):
        case('the second Back of one press, %d ms later, stays with the page' % gap, pair(gap))
    case('a host that calls onBackPressed closes the page too', direct)
    case('a cancelled Back does not close it', cancelled)
    case('a key down alone does not close it', held)
    case('leaving the game right after Back: no close in the background, the next Back closes', left)
    case('other keys go to Android unchanged', other)
    return out


def main(dec):
    results = []
    results.append(('the diff touches only WebViewActivity', unidiff.targets(DIFF) == [TARGET]))
    with open(DIFF, encoding='utf-8') as f:
        removed = [l for l in f if l[0] == '-' and not l.startswith('---')]
    results.append(('the diff removes nothing', not removed))
    with open(os.path.join(dec, *TARGET.split('/')), 'rb') as f:
        game = f.read().replace(b'\r\n', b'\n')
    with open(DIFF, 'rb') as f:
        (_, hunks), = unidiff.parse(f.read())
    new = unidiff.apply_hunks(game, hunks, TARGET).decode()
    results += behaviour(new)
    results.append(('the class implements Runnable', '\n.implements Ljava/lang/Runnable;\n' in new))
    old = methods(game.decode())
    results.append(('every method of the game is as it was', all(methods(new).get(k) == v for k, v in old.items())))
    # the cases must be able to fail: the game's own class, and a page that closes at once
    results.append(('self test: the original class fails', not all(ok for _, ok in behaviour(game.decode()))))
    at_once = re.sub(r'(const-wide/16 v\d+, )0x[0-9a-f]+', r'\g<1>0x0', new)
    results.append(('self test: closing at once fails', at_once != new and not all(ok for _, ok in behaviour(at_once))))
    for name, want in (('fixes', 1), ('full', 1), ('recommended', 1), ('v3', 0)):
        plan = aodd_mods.plan(paths.PATCHES, profile='v3') if name == 'v3' else aodd_mods.plan(paths.PATCHES, preset=name)
        results.append(('%s: %s' % (name, 'in the build' if want else 'not in the build'),
                        ('page-back' in [m.name for m in plan.sel]) == bool(want)))
    bad = [n for n, ok in results if not ok]
    for n, ok in results:
        print('%s %s' % ('ok  ' if ok else 'FAIL', n))
    print('%d cases, %d failed' % (len(results), len(bad)))
    return 1 if bad else 0


if __name__ == '__main__':
    paths.need('decode')
    sys.exit(main(paths.DECODE))
