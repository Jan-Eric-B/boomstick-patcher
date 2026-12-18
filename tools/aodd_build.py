#!/usr/bin/env python3
"""The build pipeline of the patcher, once: plan, decode, base patch, offline stubs, mod steps, Mods page registry,
Lua run-time check, assemble, compression checks, sign, content id re-check, build record, atomic put.

Entry points (both thin wrappers that cannot drift from this file):
  boomstick.py           the command line for players
  build-armbat-apk.sh    the same, and --push (adb)
Run directly: python -I -B tools/aodd_build.py --help (the text is HELP below).

API: build(...) runs one build and returns the output path (BuildError on any refusal); main(argv, ...) is the
command line. tools/aodd_mods.py keeps the planner, the content id and the build record; this file calls its
command functions in-process. Diffs are applied by apply_diff (tools/unidiff.py, one place for the applier).
This file and the applier write bytes of the APK, so they are hashed into the content id (aodd_id.py PIPELINE):
also a change of a comment or of HELP gives every build a new id.
"""
import argparse, base64, contextlib, glob, io, os, re, shutil, stat, subprocess, sys, tempfile, zipfile

sys.dont_write_bytecode = True     # never write __pycache__ into the patcher folder
TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)          # python -I leaves the script's folder out
import aodd_mods as MODS  # noqa: E402
import aodd_diff  # noqa: E402
import unidiff  # noqa: E402

PATCHER = os.path.dirname(TOOLS)
PATCHES = os.path.join(PATCHER, 'patches')
EXPECTED = '4800eac5d52807a7c0d0b4f3e41489a1ce68de7baa0d50b8aa79c4207ebf6bf4'   # sha256 of the original 1.1.1 APK
PROTECTED = (   # the historic v1, v2 and v3 APKs: never written, in any case, also with --force
    'AoD Defense 1.1.1 (Armbat patch, starts GameActivity directly).apk',
    'AoD Defense 1.1.1 (Armbat patch v2, GameActivity + no restricted-profile check).apk',
    'AoD Defense 1.1.1 (Armbat patch v3, + intro video fix).apk',
)
EXE = '.exe' if os.name == 'nt' else ''
SWITCH_RE = re.compile(r'^[a-z0-9][a-z0-9-]*=(on|off)$')

HELP = """\
Rebuilds the Armbat-compatible AoD Defense 1.1.1 APK from the original APK.

Usage: python boomstick.py [YOUR.apk] [--preset fixes|full|recommended] [--add NAME]... [--ipa FILE]
                           [--apk110 FILE] [--switch NAME=on|off]... [--out FILE] [--force] [--plan]
       python boomstick.py --list-mods | --version | --help | --help-all
       bash build-armbat-apk.sh ... (the same options, and --push and --push-only for a phone)

  YOUR.apk           your original 1.1.1 APK, also as --apk FILE (checked by sha256; default: apk111 in local.conf)
  --preset NAME      a named mod set of patches/presets.conf, on top of the defaults (the fixes):
                       fixes  the fixes only (default), with a read-only Mods page
                       full   the fixes plus every script extra, each switchable in Options > MODS, all
                              starting as in the original game
                       recommended  the mods of full, with the extras most players want switched on at the start
                     your own presets: a file of the same form, the key presets in local.conf
  --add NAME         a build add-on (repeatable): a mod without a run-time switch, chosen at build time: the
                     file mods ios-intro-video, ios-audio, ios-audio-faded, android110-audio,
                     android110-audio-faded, old-sounds (they need --ipa or --apk110),
                     skip-logos, msaa, free-coins, the Widescreen variants aspect and aspect-16x9. A variant
                     replaces the preset's one. --list-mods lists them
  --ipa FILE         your iPhone IPA, source of the mods whose source role is ipa (default: ipa in local.conf)
  --apk110 FILE      your Android 1.1.0 APK, source role apk110 (default: apk110 in local.conf)
  --switch NAME=on|off  start state of the Mods page switch of the built-in extra NAME on a save that has no
                     choice yet (default: patches/switches.conf, then the preset); all=on|off sets every
                     switch of the build (enemy-catch-up is ON for the original game)
  --list-mods        print the mods, the presets and the Mods page catalogue, then exit
  --version          print the version number of the patcher (the file VERSION), then exit
  --plan             print the resolved mods, the Mods page summary and the output path, then exit (no decode)
  --out FILE         output path (default: see below)
  --apktool JAR      apktool.jar (default: $APKTOOL, $AODD_APKTOOL, apktool.jar beside boomstick.py, apktool in
                     local.conf, apktool on PATH)
  --ffmpeg EXE       ffmpeg for the audio converters (default: $FFMPEG, else PATH)
  --keystore FILE    the signing key (default: keystore in local.conf, else aodd-local.jks in the folder
                     boomstick-patcher of your user's settings, made on first use)
  --force            overwrite an existing output file (never the protected v1/v2/v3/v4 APKs), and build
                     even when an APK with the same content id is already in the output folder
  --push             (build-armbat-apk.sh only) also copy the result to the phone's Armbat folder via adb
                     (Armbat is stopped first) and compare the phone copy's sha256 with the built file

Every v4.2 build has the in-game Mods page (Options > MODS): it lists every mod of the patcher
(patches/switches.conf), switchable, built in, or not in this build with what it needs.
The APK needs Armbat 0.2.1 or newer: Armbat plays the intro video itself (older Armbat cannot).

Default output: OUT/AoDD 1.1.1 Boomstick VERSION LABEL DATE ID.apk (OUT: out in local.conf, else the current folder), e.g.
  "AoDD 1.1.1 Boomstick 1.0.0 full 2026-12-18 e87063.apk", "AoDD 1.1.1 Boomstick 1.0.0 full +ios-audio 2026-12-18 1a2b3c.apk".
  LABEL: --label, else the preset name ("default" without one, "base" for v3) plus " +mod" / " -mod" for each
  difference from it ("custom" past 40 characters). ID: the content id, 6 hex digits of a sha256 over the
  profile, the version, the mods in apply order, every input file and every build tool by content (this file included),
  for an audio mod also which kind of source file it found (tools/aodd_id.py): the same recipe gives the same
  id, any change a new one.
A build whose content id is already in the output folder (by name or build record) is refused
unless --force (or --out). The content id is checked again before the APK is put in place.
Every build writes "<output>.build.txt" next to the APK: profile, preset, mods, version, content id, the
sha256 of every patch file used, apktool and JDK versions (and the ffmpeg build when a converter ran) and
the APK's sha256 (your own files by name only). The record is put in place before the APK: no APK
without its record.
---- --help-all: developer options and details
  --profile v3       the base patch only (patches/base/v3.diff: launcher entry, intro video from the cache,
                     no restricted-profile check): the v3 build (identity check against the v3 reference APKs)
  --profile v4.2     (default; "v4.1" and "v4" are accepted as aliases: v4.2 is the name of the
                     recipe once called v4.1) patches/base/v4.2.diff (v3 without the intro
                     video helper: needs Armbat 0.2.1 or newer, which plays android.resource:// itself)
                     + the offline stubs for the dead online services (tools/stubify.py writes them from
                     your decode, "# aodd v4:" comments) + the selected mods
  --mod NAME         add any mod from patches/mods.conf (repeatable; --add is the checked form). Its kind
                     follows from the patch files named after it, applied in this order: patches/files/NAME.swap
                     (file swap: one file of the decode replaced with a file from the user's own copy of the
                     game, never stored in patches/), patches/gen/NAME.gen (generated set: a converter in
                     tools/ turns the user's own copy, e.g. the iOS IPA, into files that replace existing files
                     of the decode under the same names, or adds the files it lists in its added.txt
                     (old-sounds); needs ffmpeg for ios-audio), patches/bin/NAME.bpatch (fixed bytes at fixed
                     offsets, original bytes checked first), patches/smali/NAME.diff, patches/lua/NAME.diff
  --no-mod NAME      drop a default or preset mod (repeatable; naming a mod that is not on is an error)
  --no-default-mods  start from no mods instead of the defaults
  --mod-src NAME=FILE  source file for the file-swap or generated-set mod NAME, instead of the file of
                     its source role; a file that is not the tested one (sha256 in the .swap, or the
                     per-file table of the .gen) stops the build
  --label TEXT       the label part of the default output name (e.g. test), instead of the preset name
  --push-only APK    (build-armbat-apk.sh only) no build: push an existing APK as --push does
An existing output file is refused unless --force; the v1, v2 and v3 APKs and every
"(Armbat patch v4, ...)" APK (the v4 builds before the notch fix) are always refused (any case),
also under their new names ("AoDD 1.1.1 v1 ...", "v2 ...", "v4 ...", "v3 reference ...").
Names the patcher makes ("AoDD 1.1.1 Boomstick ...", older "v4.2 ..." and "v4.1 ...") are not refused.

Signing: alias aodd. The password comes from the environment variable AODD_STOREPASS or else from the
first line of <keystore name>.storepass next to the keystore (a local file, do not
share it). With no keystore, the build creates one (keytool, PKCS12, RSA 2048) and, with no password
either, a random password in that file. A new key signs APKs that Android will not install over ones
signed with the old key.

Tools and your files (no path of any PC is written here): local.conf next to patches/ (optional, local,
never published or shared) holds KEY=PATH lines, relative to its folder. The keys:
KEYS
The JDK is $JAVA_HOME, else jdk, else the java on PATH. Diffs are applied in-process (tools/unidiff.py): no GNU patch needed.
"""

BuildError = MODS.Fail      # a refusal or a failed step, with a message for the user


def log(msg):
    print(msg, flush=True)


def p(path):
    return path.replace('\\', '/')


# ---- tools/aodd_mods.py commands, in-process

def captured(fn, args):
    """Run an aodd_mods command function and return its stdout (SystemExit becomes BuildError)."""
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            fn(args)
    except SystemExit as e:
        if e.code:
            raise BuildError(buf.getvalue() + str(e.code))
    return buf.getvalue()


def call_mods(fn, args):
    """Run an aodd_mods command with its output shown."""
    out = captured(fn, args)
    if out:
        sys.stdout.write(out)
        sys.stdout.flush()


# ---- external tools

def find_java_bin(conf, environ=None, which=shutil.which):
    """The JDK's bin folder: $JAVA_HOME, then the jdk key of local.conf, then the java on PATH (explicit
    configuration before ambient); the first that holds java."""
    environ = os.environ if environ is None else environ
    cands = []
    if environ.get('JAVA_HOME'):
        cands.append(os.path.join(environ['JAVA_HOME'], 'bin'))
    if conf.get('jdk'):
        cands.append(os.path.join(conf['jdk'], 'bin'))
    j = which('java')
    if j:
        cands.append(os.path.dirname(os.path.realpath(j)))
    for d in cands:
        if os.path.isfile(os.path.join(d, 'java' + EXE)):
            return d
    raise BuildError('Java not found: install a JDK (17 or later, e.g. Temurin) and set JAVA_HOME, jdk in '
                     'local.conf, or put java on PATH')


def jdk_tool(jbin, name):
    path = os.path.join(jbin, name + EXE)
    if not os.path.isfile(path):
        path = shutil.which(name)
        if not path:
            raise BuildError('%s not found in %s or on PATH: install a full JDK (a JRE has no jarsigner)'
                             % (name, jbin))
    return path


def find_apktool(given, java, conf):
    """The apktool command prefix: [java, -jar, JAR] or [apktool] (a wrapper on PATH, e.g. Homebrew).
    Order: --apktool, $APKTOOL, $AODD_APKTOOL (each must exist when set), apktool.jar beside boomstick.py, apktool in
    local.conf, an apktool command on PATH."""
    for what, jar in (('--apktool', given), ('APKTOOL', os.environ.get('APKTOOL')),
                      ('AODD_APKTOOL', os.environ.get('AODD_APKTOOL'))):
        if jar:
            if not os.path.isfile(jar):
                raise BuildError('apktool.jar not found (%s): %s' % (what, jar))
            return [java, '-jar', jar]
    for jar in (os.path.join(PATCHER, 'apktool.jar'), conf.get('apktool')):
        if jar and os.path.isfile(jar):
            return [java, '-jar', jar]
    w = shutil.which('apktool')
    if w:
        return [w]
    raise BuildError('apktool not found: download apktool.jar (https://apktool.org) and pass --apktool FILE, '
                     'set APKTOOL, or apktool in local.conf')


def run(cmd, what, capture=False, **kw):
    try:
        r = subprocess.run(cmd, check=False, stdout=subprocess.PIPE if capture else None, **kw)
    except OSError as e:
        raise BuildError('%s: %s' % (what, e))
    if r.returncode:
        raise BuildError('%s failed (exit %d)' % (what, r.returncode))
    return r.stdout.decode('utf-8', 'replace') if capture else None


def signing(keystore, keytool):
    """jarsigner/keytool password options; creates the keystore (and a random password) if missing."""
    pw_file = os.path.splitext(keystore)[0] + '.storepass'
    if os.environ.get('AODD_STOREPASS'):
        opt = ['-storepass:env', 'AODD_STOREPASS']
    elif os.path.isfile(pw_file):
        opt = ['-storepass:file', pw_file]
    elif not os.path.isfile(keystore):
        os.makedirs(os.path.dirname(os.path.abspath(pw_file)), exist_ok=True)
        fd = os.open(pw_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', newline='\n') as f:
            f.write(base64.b64encode(os.urandom(18)).decode('ascii') + '\n')
        log('New random keystore password in %s (keep it local)' % p(pw_file))
        opt = ['-storepass:file', pw_file]
    else:
        raise BuildError('the keystore password is not set: set AODD_STOREPASS or write it to %s' % p(pw_file))
    if not os.path.isfile(keystore):
        log('No keystore, creating %s (a new key: APKs signed with it do not update ones signed with '
            'another key)' % p(keystore))
        run([keytool, '-genkeypair', '-keystore', keystore, '-storetype', 'PKCS12'] + opt +
            ['-alias', 'aodd', '-keyalg', 'RSA', '-keysize', '2048', '-validity', '10000',
             '-dname', 'CN=Boomstick Patcher local build'], 'keytool')
    return opt


# ---- output names

def check_out_name(out):
    """Refuse the historic names: the v1, v2, v3 APKs exactly (any case), the v4 builds before the notch fix and
    the historic names in the new form."""
    lc = os.path.basename(out).lower()
    for n in PROTECTED:
        if lc == n.lower():
            raise BuildError("refusing to overwrite '%s'" % n)
    if lc.startswith('aod defense 1.1.1 (armbat patch v4, ') or lc.startswith('aodd 1.1.1 v4 '):
        raise BuildError("refusing to write a v4 file name, those are the builds before the notch fix (v4.1, now "
                         "v4.2): '%s'" % os.path.basename(out))
    if re.match(r'aodd 1\.1\.1 (v1|v2|v3 reference) ', lc):
        raise BuildError("refusing to write a protected historic name: '%s'" % os.path.basename(out))


# ---- diffs

def diff_targets(diff):
    """The -p1 target paths of a diff ("+++ b/PATH" lines), also of a compact one."""
    with open(diff, 'rb') as f:
        return [aodd_diff.target(l) for l in f.read().split(b'\n') if l.startswith(b'+++ ')]


def expanded(diff, work, root=None, archondb=None):
    """The diff with its elided original lines filled in from the unpatched files (tools/aodd_diff.py)."""
    try:
        data = aodd_diff.expand_file(diff, root=root, archondb=archondb)
    except (aodd_diff.DiffError, OSError) as e:
        raise BuildError('cannot expand %s: %s' % (os.path.basename(diff), e))
    out = os.path.join(work, 'expanded.diff')
    with open(out, 'wb') as f:
        f.write(data)
    return out


def apply_diff(diff, tree, what):
    """Apply the plain diff DIFF to TREE in place: tools/unidiff.py, in-process, as GNU patch -p1 --fuzz=0 --binary
    does (bytes as they are, exact context, GNU's offset search; a file is written only when all its hunks
    apply). The one applier of the build (tests/test_unidiff.py compares it with GNU patch on
    every shipped diff). what: the step, for the error."""
    try:
        unidiff.apply_diff(diff, tree)
    except (unidiff.PatchError, OSError) as e:
        raise BuildError('%s: %s' % (what, e))


# ---- build steps

class Build:
    """The mod steps of one build: one method per kind (swap, gen, bin, smali, lua), in the plan's order."""

    def __init__(self, work, dec, plan_file, plan):
        self.work, self.dec, self.plan_file, self.plan = work, dec, plan_file, plan
        self.gen_targets, self.gen_added, self.lua_map = [], [], {}
        self.orig = os.path.join(work, 'orig')   # smali files as the smali mods start from them
        self.lua_dir = os.path.join(work, 'lua')
        self.db = os.path.join(dec, 'assets', 'scripts.archondb')

    def swap(self, mod, _file):
        t, s, member = self.plan['swaps'][mod]
        dst = os.path.join(self.dec, t)
        if not os.path.isfile(dst):
            raise BuildError("mod '%s': '%s' is not in the decode" % (mod, t))
        log('file mod: %s (%s <- %s%s)' % (mod, t, os.path.basename(s), '' if member == '-' else ':' + member))
        call_mods(MODS.cmd_extract_src, [s, member, dst])

    def gen(self, mod, _file):
        """Generated set: the converter writes OUT/<target>/**, each file replaces an existing one, except the new
        files it names in OUT/added.txt (it must also have rewritten the listings that name every file). Added
        files are copied after every other mod, so a later converter sees only the original names."""
        tool, t, src, tested, args = self.plan['gens'][mod]
        out = os.path.join(self.work, 'gen', mod)
        log('generated-set mod: %s (%s <- %s %s%s)' % (mod, t, os.path.basename(tool), os.path.basename(src),
                                                       ' ' + args if args else ''))
        run([sys.executable, '-I', '-B', tool, '--ipa', src, '--assets', os.path.join(self.dec, t),
             '--tested', tested, '--out', out] + args.split(), "generated-set mod '%s': the converter" % mod)
        root = os.path.join(out, t)
        if not os.path.isdir(root):
            raise BuildError("generated-set mod '%s': no %s in the converter output" % (mod, t))
        adds = set()
        if os.path.isfile(os.path.join(out, 'added.txt')):
            adds = {l.strip('\r\n') for l in open(os.path.join(out, 'added.txt'), encoding='utf-8')} - {''}
        n = a = 0
        for f in sorted(MODS.walk_files(root)):
            rel = p(os.path.relpath(f, root))
            dst = os.path.join(self.dec, t, rel)
            if rel in adds:
                staged = os.path.join(self.work, 'gen-added', t, rel)
                if os.path.exists(dst) or os.path.exists(staged):
                    raise BuildError("generated-set mod '%s': added file '%s' is already in %s" % (mod, rel, t))
                if not os.path.isdir(os.path.dirname(dst)):
                    raise BuildError("generated-set mod '%s': no folder for added file '%s'" % (mod, rel))
                os.makedirs(os.path.dirname(staged), exist_ok=True)
                shutil.copyfile(f, staged)
                self.gen_added.append(t + '/' + rel)
                a += 1
            else:
                # same names only, unless listed in added.txt: the signed __asset_manifest.json lists every name
                if not os.path.isfile(dst):
                    raise BuildError("generated-set mod '%s': '%s' is not in %s of the decode" % (mod, rel, t))
                shutil.copyfile(f, dst)
                self.gen_targets.append(t + '/' + rel)
                n += 1
        if a != len(adds):
            raise BuildError("generated-set mod '%s': added.txt names files the converter did not write" % mod)
        log('  %d files replaced%s' % (n, ', %d added' % a if a else ''))
        with open(self.plan_file, 'a', encoding='utf-8', newline='\n') as pf:   # the converter's report
            for r in sorted(glob.glob(os.path.join(out, '*.tsv'))):
                pf.write('genout\t%s\t%s\n' % (mod, p(os.path.abspath(r))))

    def bin(self, mod, file):
        log('binary mod: %s' % mod)
        call_mods(MODS.cmd_bpatch, [self.dec, file])

    def smali(self, mod, file):
        """A smali diff against the decode root; apktool b assembles it. The diffs are LF, apktool writes the
        host's line ends (line ends do not change the dex)."""
        log('smali mod: %s' % mod)
        files = []
        for t in diff_targets(file):
            path = os.path.join(self.dec, t)
            if not os.path.isfile(path):
                raise BuildError("smali mod '%s': '%s' is not in the decode" % (mod, t))
            files.append(path)
            keep = os.path.join(self.orig, t)   # the file as the smali mods start from it, for the expansion
            if not os.path.isfile(keep):
                os.makedirs(os.path.dirname(keep), exist_ok=True)
                shutil.copyfile(path, keep)
        MODS.cmd_to_lf(files)
        apply_diff(expanded(file, self.work, root=self.orig), self.dec, "smali mod '%s' does not apply" % mod)

    def physical(self, base):
        """The hashed file name of the script BASE in scripts.archondb (tools/aodd_lua.py map)."""
        return run([sys.executable, '-I', '-B', os.path.join(TOOLS, 'aodd_lua.py'), 'map',
                    os.path.join(self.db, 'manifest.db'), base], 'cannot map %s' % base, capture=True).strip()

    def lua(self, mod, file):
        """A Lua diff against lua-1.1.1 basenames, applied to copies of the hashed scripts (archondb does not check
        content, and the signed __asset_manifest.json lists the names, so each script is patched in place)."""
        for base in diff_targets(file):
            if base not in self.lua_map:
                phys = self.physical(base)
                shutil.copyfile(os.path.join(self.db, phys), os.path.join(self.lua_dir, base))
                self.lua_map[base] = phys
        log('Lua mod: %s' % mod)
        apply_diff(expanded(file, self.work, archondb=self.db), self.lua_dir,
                   "Lua mod '%s' does not apply (conflicts with an earlier mod?)" % mod)

    def lua_finish(self, patches):
        """After the Lua mods: the Mods page registry, the run-time check, the scripts back into archondb."""
        if self.plan['switchconf']:   # the Mods page (every build with mods-menu): its registry in util.lua
            call_mods(MODS.cmd_mods_registry, [patches, self.plan_file, os.path.join(self.lua_dir, 'util.lua')])
        if os.path.isdir(os.path.join(self.work, 'gen-added')):
            copy_tree(os.path.join(self.work, 'gen-added'), self.dec)
        # run-time traps that compile (a nil module alias, an engine member 1.1.1 does not bind): the patched
        # scripts against the decode's own copies, plus the decode's chunks.lua (the load order the checker reads)
        lua_orig = os.path.join(self.work, 'lua-orig')
        os.makedirs(lua_orig, exist_ok=True)
        for base, phys in self.lua_map.items():
            shutil.copyfile(os.path.join(self.db, phys), os.path.join(lua_orig, base))
        if 'chunks.lua' not in self.lua_map:
            shutil.copyfile(os.path.join(self.db, self.physical('chunks.lua')), os.path.join(lua_orig, 'chunks.lua'))
        run([sys.executable, '-I', '-B', os.path.join(TOOLS, 'check_lua_runtime.py'), lua_orig, self.lua_dir],
            'Lua run-time check (tools/check_lua_runtime.py)')
        for base, phys in self.lua_map.items():
            shutil.copyfile(os.path.join(self.lua_dir, base), os.path.join(self.db, phys))
        run([sys.executable, '-I', '-B', os.path.join(TOOLS, 'aodd_lua.py'), 'check', self.db],
            'scripts.archondb manifest check')


def base_patch(dec, diff, work):
    """The profile's base patch (patches/base/v3.diff, or v4.2.diff = v3 without the intro video helper; compact)
    on the decode: target files to LF, expand from the unpatched copies, apply."""
    orig = os.path.join(work, 'base-orig')
    files = []
    for t in diff_targets(diff):
        src = os.path.join(dec, t)
        if not os.path.isfile(src):
            raise BuildError("base patch: '%s' is not in the decode" % t)
        os.makedirs(os.path.dirname(os.path.join(orig, t)), exist_ok=True)
        shutil.copyfile(src, os.path.join(orig, t))
        files.append(src)
    MODS.cmd_to_lf(files)
    apply_diff(expanded(diff, work, root=orig), dec, 'the base patch does not apply')
    log('base patch: %s' % os.path.basename(diff)[:-len('.diff')])


def copy_tree(src, dst):
    shutil.copytree(src, dst, dirs_exist_ok=True)


def rmtree(path):
    def onerr(func, path_, _exc):
        os.chmod(path_, stat.S_IWRITE)
        func(path_)
    if os.path.isdir(path):
        shutil.rmtree(path, onexc=onerr) if sys.version_info >= (3, 12) else shutil.rmtree(path, onerror=onerr)


# ---- the plan

def plan_tsv(patches, plan_args):
    """The plan file text of tools/aodd_mods.py plan."""
    return captured(MODS.cmd_plan, [patches] + list(plan_args))


def needs_ffmpeg(gens):
    """Does a converter of the plan's generated sets ({mod: (tool, ...)}) run ffmpeg? Those that do name it in their
    own file ("Needs: ... ffmpeg"); an import alone says nothing (trailer_look.py uses only old_sounds.py's manifest code)."""
    return any('ffmpeg' in open(g[0], encoding='utf-8').read() for g in gens.values())


def parse_plan(tsv, work):
    """The plan text as aodd_mods.parse_plan reads it (one parser of the plan protocol), plus the profile's base
    diff (its first .diff base input)."""
    path = os.path.join(work, 'plan-read.tsv')
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(tsv)
    r = MODS.parse_plan(path)
    os.remove(path)
    r['base'] = next((b for b in r['bases'] if b.endswith('.diff')), '')
    return r


def build(patches, orig_apk, out, plan_args, keystore, apktool=None, ffmpeg=None, force=False, plan_only=False,
          argv_for_record=()):
    """Plan, apply, assemble, sign, check and record one APK; returns the output path (None with plan_only).
    out: the output path, or None for the default name in the output folder (out in local.conf, else the current
    folder). keystore: None for the one of this user (aodd_conf.yours). Raises BuildError."""
    conf = MODS.local_conf(os.path.dirname(os.path.abspath(patches)))
    if ffmpeg:
        os.environ['FFMPEG'] = os.path.abspath(ffmpeg)
    work = tempfile.mkdtemp(prefix='aodd-build-')
    part = rec_part = None
    try:
        tsv = plan_tsv(patches, plan_args)
        plan = parse_plan(tsv, work)
        if not plan['base'] or not os.path.isfile(plan['base']):
            raise BuildError('the plan names no base diff (patches/base/)')
        outdir = conf.get('out') or os.getcwd()
        out_default = not out
        out = os.path.abspath(out or os.path.join(outdir, plan['outname']))
        same = captured(MODS.cmd_find_id, [outdir, plan['id']]).splitlines() if os.path.isdir(outdir) else []
        if plan_only:
            text = captured(MODS.cmd_plan, [patches, '--text'] + list(plan_args))
            sys.stdout.write(''.join(l for l in text.splitlines(True) if not l.startswith('Default output name:')))
            log('Output: %s%s' % (p(out), ' (exists)' if os.path.exists(out) else ''))
            if same:
                log('Same content id already built: %s' % ', '.join(same))
            return None
        for n in plan['notes']:
            log('Note: %s' % n)
        check_out_name(out)
        if os.path.exists(out) and not force:
            raise BuildError("output exists, use --out or --force: '%s'" % p(out))
        if same and out_default and not force:
            raise BuildError('the same content (id %s) is already built: %s (--force builds it again)'
                             % (plan['id'], ', '.join(same)))

        # tools, input and signing key: checked before the slow decode
        jbin = find_java_bin(conf)
        java = os.path.join(jbin, 'java' + EXE)
        jarsigner, keytool = jdk_tool(jbin, 'jarsigner'), jdk_tool(jbin, 'keytool')
        apk_tool = find_apktool(apktool, java, conf)
        if needs_ffmpeg(plan['gens']) and not shutil.which(os.environ.get('FFMPEG', 'ffmpeg')):
            log('Warning: ffmpeg not found (PATH, FFMPEG or --ffmpeg); the audio converters of this build need it')
        orig = orig_apk or conf.get('apk111')
        if not orig:
            raise BuildError('no original APK: pass --apk FILE (your own 1.1.1 APK), or set apk111 in local.conf')
        orig = os.path.abspath(orig)
        if not os.path.isfile(orig):
            raise BuildError('original APK not found: %s' % p(orig))
        got = MODS.sha256(orig)
        if got != EXPECTED:
            raise BuildError('original APK hash mismatch: got %s, expected %s (%s)' % (got, EXPECTED, p(orig)))
        keystore = os.path.abspath(keystore or MODS.yours(conf, 'keystore'))
        pw = signing(keystore, keytool)
        apktool_v = run(apk_tool + ['--version'], 'apktool --version', capture=True).strip()
        jv = subprocess.run([java, '-version'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        jdk_v = jv.stdout.decode('utf-8', 'replace').replace('\r', '').split('\n')[0]

        plan_file = os.path.join(work, 'plan.tsv')
        with open(plan_file, 'w', encoding='utf-8', newline='\n') as f:
            f.write(tsv)
        dec = os.path.join(work, 'dec')
        log('Profile: %s%s' % (plan['profile'], ', mods: ' + ' '.join(plan['mods']) if plan['mods'] else ''))
        run(apk_tool + ['d', '-f', '-o', dec, orig], 'apktool d')
        base_patch(dec, plan['base'], work)
        b = Build(work, dec, plan_file, plan)
        if plan['profile'] == 'v4.2':
            # the offline service stubs, written from this decode (nothing of them is stored in the patcher)
            stubs = os.path.join(work, 'stubs')
            run([sys.executable, '-I', '-B', os.path.join(TOOLS, 'stubify.py'), dec, stubs],
                'tools/stubify.py (not the 1.1.1 decode?)', capture=True)
            copy_tree(stubs, dec)
            log('base: offline service stubs (%d files)' % len(MODS.walk_files(stubs)))
            os.makedirs(b.lua_dir, exist_ok=True)
            for mod, kind, file in plan['patches']:
                getattr(b, kind)(mod, file)
            b.lua_finish(patches)

        unsigned = os.path.join(work, 'unsigned.apk')
        run(apk_tool + ['b', dec, '-o', unsigned], 'apktool b')
        # a swapped or generated file must be stored like the original's (apktool.yml doNotCompress)
        for m, (t, _s, _m) in plan['swaps'].items():
            call_mods(MODS.cmd_swap_check, [orig, unsigned, t])
        if b.gen_targets:
            call_mods(MODS.cmd_swap_check, [orig, unsigned] + b.gen_targets)
        if b.gen_added:   # added files: stored, like every sound of the original
            with zipfile.ZipFile(unsigned) as z:
                bad = [n for n in b.gen_added if z.getinfo(n).compress_type]
            if bad:
                raise BuildError('generated-set files: an added file is compressed: %s' % ' '.join(bad))
        signed = os.path.join(work, 'signed.apk')
        shutil.copyfile(unsigned, signed)
        run([jarsigner, '-keystore', keystore] + pw + ['-sigalg', 'SHA256withRSA', '-digestalg', 'SHA-256',
                                                         signed, 'aodd'], 'jarsigner')
        # a generator run by someone else while this build ran would change the content: check the id again
        now = parse_plan(plan_tsv(patches, plan_args), work)['id']
        if now != plan['id']:
            raise BuildError('patch files changed during the build (content id %s, now %s); build again'
                             % (plan['id'], now))
        # the record first, written in the work folder from the APK under its final name; then both go next to
        # the output as .part files and are renamed: the record, then the APK (no APK without its record)
        final = os.path.join(work, 'final', os.path.basename(out))
        os.makedirs(os.path.dirname(final))
        os.replace(signed, final)
        try:
            call_mods(MODS.cmd_record, [final, plan_file, PATCHER, orig, apktool_v, jdk_v, '--']
                      + list(argv_for_record))
        except BuildError as e:
            raise BuildError('no build record: %s; the APK was not put in place' % e)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        rec_part, part = out + '.build.txt.part', out + '.part'
        shutil.copyfile(final + '.build.txt', rec_part)
        shutil.copyfile(final, part)
        os.replace(rec_part, out + '.build.txt')
        rec_part = None
        os.replace(part, out)
        part = None
        log('Built: %s' % p(out))
        log('sha256: %s' % MODS.sha256(out))
        log('Record: %s.build.txt' % p(out))
        return out
    finally:
        rmtree(work)
        for f in (part, rec_part):
            if f and os.path.exists(f):
                os.remove(f)


# ---- command line

class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise BuildError('%s (see --help)' % message)


def plan_arg(convert):
    """An argparse action that appends convert(option, value) to namespace.plan_args, in command-line order
    (the order the planner sees, as the old bash loop passed them)."""
    class Action(argparse.Action):
        def __call__(self, parser, ns, value, option=None):
            ns.plan_args = list(ns.plan_args) + convert(option, value)
    return Action


def as_is(o, v):
    return [o, v] if isinstance(v, str) else [o]   # --no-default-mods: nargs=0, value []


def role_src(o, v):
    if not os.path.isfile(v):
        raise BuildError('%s needs an existing file: %s' % (o, v))
    return ['--src', o[2:], p(os.path.abspath(v))]


def mod_src(o, v):
    name, eq, f = v.partition('=')
    if not name or not eq or not f:
        raise BuildError('--mod-src needs NAME=FILE')
    if not os.path.exists(f):
        raise BuildError('--mod-src %s: not found: %s' % (name, f))
    return ['--mod-src', name, p(os.path.abspath(f))]


def switch(o, v):
    if not SWITCH_RE.match(v):
        raise BuildError('--switch needs NAME=on|off (or all=on|off)')
    name, _, state = v.partition('=')
    return ['--switch', name, state]


def parse_args(argv):
    """The command line as a namespace; plan_args: the planner's arguments in command-line order."""
    ap = Parser(prog='aodd_build', add_help=False, allow_abbrev=False)
    ap.set_defaults(plan_args=[])
    ap.add_argument('apk_pos', nargs='?', metavar='APK')
    ap.add_argument('--apk', help='your original 1.1.1 APK (also the first positional argument)')
    for o in ('--profile', '--preset', '--label', '--mod', '--no-mod', '--add'):
        ap.add_argument(o, action=plan_arg(as_is), dest='plan_args')
    ap.add_argument('--no-default-mods', nargs=0, action=plan_arg(as_is), dest='plan_args')
    ap.add_argument('--ipa', action=plan_arg(role_src), dest='plan_args')
    ap.add_argument('--apk110', action=plan_arg(role_src), dest='plan_args')
    ap.add_argument('--mod-src', action=plan_arg(mod_src), dest='plan_args')
    ap.add_argument('--switch', action=plan_arg(switch), dest='plan_args')
    ap.add_argument('--out')
    ap.add_argument('--force', action='store_true')
    ap.add_argument('--plan', action='store_true')
    ap.add_argument('--list-mods', action='store_true')
    ap.add_argument('--version', action='store_true')
    ap.add_argument('--keystore')
    ap.add_argument('--apktool')
    ap.add_argument('--ffmpeg')
    ap.add_argument('-h', '--help', action='store_true')
    ap.add_argument('--help-all', action='store_true')
    a = ap.parse_args(argv)
    if a.apk_pos and a.apk and a.apk_pos != a.apk:
        raise BuildError('two original APKs given: %s and --apk %s' % (a.apk_pos, a.apk))
    a.apk = a.apk or a.apk_pos
    return a


def main(argv):
    a = parse_args(argv)
    if a.version or a.help or a.help_all:
        log(MODS.title(PATCHES))
    if a.version:
        return
    if a.help or a.help_all:
        text = HELP.replace('KEYS\n', MODS.keys_text() + '\n')
        sys.stdout.write(text if a.help_all else text.split('---- --help-all')[0])
        return
    if a.list_mods:
        sys.stdout.write(captured(MODS.cmd_list, [PATCHES]))
        return
    build(PATCHES, a.apk, a.out, a.plan_args, a.keystore, apktool=a.apktool, ffmpeg=a.ffmpeg,
          force=a.force, plan_only=a.plan, argv_for_record=argv)


def cli(argv, prog='aodd_build'):
    """main() with the errors as 'PROG: ERROR: message' and exit 1."""
    sys.stdout.reconfigure(newline='\n')
    try:
        main(argv)
    except BuildError as e:
        sys.stdout.flush()
        sys.exit('%s: ERROR: %s' % (prog, e))
    except KeyboardInterrupt:
        sys.exit('%s: interrupted' % prog)


if __name__ == '__main__':
    cli(sys.argv[1:])
