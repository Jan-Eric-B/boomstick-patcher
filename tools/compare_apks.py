#!/usr/bin/env python3
"""Compare two APKs entry by entry: name, order, compression method and the full uncompressed bytes
(sha256 of each entry). The signature files (META-INF/MANIFEST.MF, *.SF, *.RSA, *.DSA, *.EC) are left
out. Exit 0 when identical, 1 otherwise.  Usage: python -I compare_apks.py A.apk B.apk"""
import hashlib, re, sys, zipfile

SIG_RE = re.compile(r'^META-INF/([^/]+\.(SF|RSA|DSA|EC)|MANIFEST\.MF)$', re.I)


def entries(path):
    with zipfile.ZipFile(path) as z:
        out = []
        for i in z.infolist():
            if SIG_RE.match(i.filename):
                continue
            out.append((i.filename, i.compress_type, hashlib.sha256(z.read(i)).hexdigest()))
        return out


def main(a, b):
    ea, eb = entries(a), entries(b)
    da, db = {n: (m, h) for n, m, h in ea}, {n: (m, h) for n, m, h in eb}
    diffs = ['only in A: ' + n for n in da if n not in db] + ['only in B: ' + n for n in db if n not in da]
    for n in da:
        if n in db and da[n] != db[n]:
            what = [w for w, x, y in (('method', da[n][0], db[n][0]), ('bytes', da[n][1], db[n][1])) if x != y]
            diffs.append('differs (%s): %s' % (','.join(what), n))
    if not diffs and [e[0] for e in ea] != [e[0] for e in eb]:
        diffs.append('same entries in a different order')
    print('entries compared: %d vs %d (signature files left out); differences: %d' % (len(ea), len(eb), len(diffs)))
    for d in diffs[:50]:
        print('  ' + d)
    return 1 if diffs else 0


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:3]) if len(sys.argv) == 3 else __doc__)
