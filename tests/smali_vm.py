"""A small interpreter for the game's smali: enough to run the methods our patches change (used by smali_test.py).

Runs methods of the .smali files of a tree. Calls that leave the loaded classes go to a model, a dict from
'Class;->name' (short: the last part of the class, 'File;->exists') to a Python function (vm, arguments) that returns the
value or raises Throw. A call in neither place is an AssertionError: nothing is guessed. Stdlib only.

  vm = VM(root, model); vm.run('Lcom/x/Y;', 'name(I)V', this, 3); vm.calls: every call into the model, in order
  Obj(cls)             an object: .cls, .f (its fields by name)
  Throw(cls)           a Java exception raised by the model
Checked while it runs: registers are declared (.locals), a long or double takes two registers in a row, each lock taken is
released, a cast fits the object's class (only for classes of the tree and by name).
"""
import os, re

PARAM = re.compile(r'\[*(?:[ZBSCIJFD]|L[^;]+;)')


class Throw(Exception):
    def __init__(self, cls='Ljava/lang/Exception;'):
        super().__init__(cls)
        self.obj = Obj(cls)


class Obj:
    def __init__(self, cls, **f):
        self.cls, self.f = cls, f

    def __repr__(self):
        return '<%s>' % self.cls


def params(sig):
    """The parameter types of 'name(types)return'."""
    return PARAM.findall(sig[sig.index('(') + 1:sig.index(')')])


def wide(t):
    return t in ('J', 'D')


def number(s):
    s = s.rstrip('Lts')
    return int(s, 16) if 'x' in s else int(s)


class Method:
    def __init__(self, head, body):
        self.static, self.native = ' static ' in head, ' native ' in head or ' abstract ' in head
        self.locals, self.code, self.labels, self.catches, self.data = 0, [], {}, [], {}
        it = iter([re.sub(r'^((?:[^"#]|"(?:[^"\\]|\\.)*")*)#.*', r'\1', l).strip() for l in body.split('\n')])
        for l in it:
            if l.startswith('.locals'):
                self.locals = int(l.split()[1])
            elif l.startswith('.catch'):
                m = re.match(r'\.catch(?:all)?\s*(L[^;]+;)?\s*\{(:\w+) \.\. (:\w+)\} (:\w+)', l)
                self.catches.append(m.groups())
            elif l.startswith('.array-data'):
                values = []
                for d in it:
                    if d.startswith('.end'):
                        break
                    if d:
                        values.append(number(d))
                self.data[label] = values       # by its label: two tables can follow each other
            elif l and l[0] == ':':
                label, self.labels[l] = l, len(self.code)
            elif l and l[0] != '.':
                self.code.append(l)


class VM:
    def __init__(self, root, model=None):
        self.root, self.model, self.classes, self.statics = root, dict(model or {}), {}, {}
        self.calls, self.locks = [], []

    # ---- classes

    def load(self, cls):
        """{'super': ..., 'methods': {signature: Method}} of a class of the tree, or None."""
        if cls not in self.classes:
            path = os.path.join(self.root, *(cls[1:-1] + '.smali').split('/'))
            if not os.path.isfile(path):
                self.classes[cls] = None
            else:
                with open(path, encoding='utf-8') as f:
                    text = f.read()
                methods = {h.split()[-1]: Method(' ' + h, b) for h, b in
                           re.findall(r'^\.method ([^\n]*)\n(.*?)^\.end method', text, re.S | re.M)}
                self.classes[cls] = {'super': re.search(r'^\.super (\S+)', text, re.M).group(1), 'methods': methods}
        return self.classes[cls]

    def is_a(self, cls, want):
        while cls != want:
            c = self.load(cls)
            if not c:
                return False
            cls = c['super']
        return True

    # ---- calls

    def invoke(self, kind, name, args):
        cls, sig = name.split('->')
        if kind in ('virtual', 'interface') and isinstance(args[0], Obj) and self.load(args[0].cls):
            cls = args[0].cls
        key = '%s->%s' % (re.split('[/$]', cls[:-1])[-1], sig.split('(')[0])
        if key in self.model:
            self.calls.append((key, args))
            return self.model[key](self, *args)
        at = cls
        while self.load(at):
            m = self.load(at)['methods'].get(sig)
            if m and not m.native:
                return self.execute(at, sig, m, args)
            at = self.load(at)['super']
        raise AssertionError('call not in the model: %s (%s)' % (name, key))

    def run(self, cls, sig, *args):
        m = self.load(cls)['methods'][sig]
        before = len(self.locks)
        out = self.execute(cls, sig, m, list(args))
        assert len(self.locks) == before, 'a lock is still held after ' + sig
        return out

    def execute(self, cls, sig, m, args):
        reg, i = {}, 0
        for value, t in zip(args, ([] if m.static else ['L']) + params(sig)):
            reg['p%d' % i] = value
            i += 2 if wide(t) else 1
        where, pc, result, caught = '%s->%s' % (cls, sig), 0, None, None

        def ok(r):
            assert r[0] == 'p' or int(r[1:]) < m.locals, 'register %s is not declared in %s' % (r, where)
            return r

        def get(r):
            assert ok(r) in reg, 'register %s is read before it is set in %s' % (r, where)
            return reg[r]

        for _ in range(100000):
            assert pc < len(m.code), 'the end of %s is reached without a return' % where
            line, at = m.code[pc], pc
            op, _, rest = line.partition(' ')
            pc += 1
            try:
                if op == 'nop':
                    continue
                if op.startswith('invoke'):
                    regs, name = re.fullmatch(r'\{([^}]*)\}, (\S+)', rest).groups()
                    if '..' in regs:
                        a, b = regs.split(' .. ')
                        names = ['%s%d' % (a[0], n) for n in range(int(a[1:]), int(b[1:]) + 1)]
                    else:
                        names = [x.strip() for x in regs.split(',') if x.strip()]
                    kind = op.split('/')[0][7:]
                    types, vals, n = ([] if kind == 'static' else ['L']) + params(name), [], 0
                    for t in types:
                        vals.append(get(names[n]))
                        if wide(t):
                            assert names[n + 1] == names[n][0] + str(int(names[n][1:]) + 1), \
                                'a long needs two registers in a row in ' + where
                            n += 1
                        n += 1
                    assert n == len(names), 'wrong number of registers for %s in %s' % (name, where)
                    result = self.invoke(kind, name, vals)
                    continue
                a = [x.strip() for x in rest.split(',', 2 if '"' not in rest else 1)]
                base = op.split('/')[0]
                if op == 'const-string':
                    reg[ok(a[0])] = a[1][1:-1]
                elif op == 'const/high16' or base in ('const', 'const-wide'):
                    reg[ok(a[0])] = number(a[1])
                elif base in ('move', 'move-wide', 'move-object'):
                    reg[ok(a[0])] = get(a[1])
                elif op.startswith('move-result'):
                    reg[ok(a[0])] = result
                elif op == 'move-exception':
                    reg[ok(a[0])] = caught
                elif base == 'goto':
                    pc = m.labels[a[0]]
                elif re.fullmatch('if-(eq|ne|lt|ge|gt|le)z?', op):
                    x, y = self.value(get(a[0])), 0 if op[-1] == 'z' else self.value(get(a[1]))
                    test = op[3:5]
                    if {'eq': lambda: x == y, 'ne': lambda: x != y, 'lt': lambda: x < y, 'ge': lambda: x >= y,
                            'gt': lambda: x > y, 'le': lambda: x <= y}[test]():
                        pc = m.labels[a[-1]]
                elif op == 'return-void':
                    return None
                elif op.startswith('return'):
                    return get(a[0])
                elif op == 'throw':
                    t = Throw()
                    t.obj = get(a[0])
                    raise t
                elif op == 'monitor-enter':
                    self.locks.append(get(a[0]))
                elif op == 'monitor-exit':
                    assert self.locks and self.locks[-1] is get(a[0]), 'locks released in the wrong order in ' + where
                    self.locks.pop()
                elif op == 'new-instance':
                    reg[ok(a[0])] = Obj(a[1])
                elif op == 'check-cast':
                    v = get(a[0])
                    assert not isinstance(v, Obj) or not self.load(a[1]) or self.is_a(v.cls, a[1]), \
                        '%s is cast to %s in %s' % (v, a[1], where)
                elif op == 'new-array':
                    reg[ok(a[0])] = [0 if a[2] in ('[I', '[Z') else None] * get(a[1])
                elif op == 'array-length':
                    reg[ok(a[0])] = len(get(a[1]))
                elif op == 'fill-array-data':
                    get(a[0])[:] = m.data[a[1]]
                elif op.startswith('aget'):
                    reg[ok(a[0])] = get(a[1])[get(a[2])]
                elif op.startswith('aput'):
                    get(a[1])[get(a[2])] = get(a[0])
                elif op == 'add-int/lit8':
                    reg[ok(a[0])] = get(a[1]) + number(a[2])
                elif op.startswith('iget'):
                    reg[ok(a[0])] = get(a[1]).f[a[2].split('->')[1].split(':')[0]]
                elif op.startswith('iput'):
                    get(a[1]).f[a[2].split('->')[1].split(':')[0]] = get(a[0])
                elif op.startswith('sget'):
                    reg[ok(a[0])] = self.statics.get(a[1].split(':')[0], 0)
                elif op.startswith('sput'):
                    self.statics[a[1].split(':')[0]] = get(a[0])
                else:
                    raise AssertionError('instruction not in the interpreter: ' + line)
            except Throw as t:
                for kind, start, end, handler in m.catches:
                    if m.labels[start] <= at < m.labels[end] and kind in (None, t.obj.cls, 'Ljava/lang/Throwable;',
                                                                          'Ljava/lang/Exception;'):
                        pc, caught = m.labels[handler], t.obj
                        break
                else:
                    raise
        raise AssertionError('endless loop in ' + where)

    @staticmethod
    def value(v):
        """What a comparison sees: null is 0, an object is itself."""
        return 0 if v is None or v is False else 1 if v is True else v
