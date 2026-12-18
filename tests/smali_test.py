#!/usr/bin/env python3
"""The Java part of a build: base patch, offline stubs and the smali mods, assembled and run without a phone.

Usage: python -I -B smali_test.py   (needs the decode of paths.py; only read)

The build's own steps (tools/aodd_build.py base_patch and Build.smali, tools/stubify.py) write the patched classes into a
copy, then:
  assemble  apktool's own assembler takes every class of com/backflipstudios and the patched library class: a typing error
            ends a build. Needs a JDK and apktool.jar as the build finds them; without them the part is named as skipped
  names     each method and field of a game class that a patched class uses exists (the assembler does not look)
  stubs     what each offline stub answers: no video and no reward, no billing, no connection, no tokens, nothing sent
  mods      skip-logos, touch-first, video-black-bars and msaa do what their README says, with the errors that can happen.
            page-back has its own check (check_page_back.py)
  self      faults written in on purpose (a swapped condition, a wrong flag name, ...): each must be found
Methods run in smali_vm.py. The last line names the number of cases. Exit 1 when one fails.
"""
import contextlib, io, os, re, shutil, subprocess, sys, tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import paths  # noqa: E402
import aodd_build, aodd_mods  # noqa: E402,E401
from smali_vm import VM, Obj, Throw, params  # noqa: E402

PATCHES = paths.PATCHES
GAME = 'smali/com/backflipstudios'
BF = 'Lcom/backflipstudios/'
MODS = ('skip-logos', 'touch-first', 'video-black-bars', 'msaa', 'page-back')
cases, fails = 0, []


def check(ok, what):
    global cases
    cases += 1
    if not ok:
        fails.append(what)
        print('FAIL ' + what)


def quiet(fn, *args):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args)


def patched_tree(dec, tmp):
    """(copy of the classes with base patch, stubs and the smali mods; the classes that changed)"""
    tree = os.path.join(tmp, 'dec')
    base = os.path.join(PATCHES, 'base', 'v4.2.diff')
    shutil.copytree(os.path.join(dec, *GAME.split('/')), os.path.join(tree, *GAME.split('/')))
    for t in aodd_build.diff_targets(base):
        os.makedirs(os.path.dirname(os.path.join(tree, t)), exist_ok=True)
        shutil.copyfile(os.path.join(dec, t), os.path.join(tree, t))
    work = os.path.join(tmp, 'work')
    os.makedirs(work)
    quiet(aodd_build.base_patch, tree, base, work)
    stubs = os.path.join(tmp, 'stubs')
    subprocess.run([sys.executable, '-I', '-B', os.path.join(paths.TOOLS, 'stubify.py'), tree, stubs], check=True,
                   stdout=subprocess.DEVNULL)
    aodd_build.copy_tree(stubs, tree)
    changed = {os.path.relpath(f, stubs).replace(os.sep, '/') for f in aodd_mods.walk_files(stubs)}
    changed |= {t for t in aodd_build.diff_targets(base) if t.endswith('.smali')}
    build = aodd_build.Build(work, tree, None, None)
    for mod in MODS:
        diff = os.path.join(PATCHES, 'smali', mod + '.diff')
        quiet(build.smali, mod, diff)
        changed |= set(aodd_build.diff_targets(diff))
    return tree, sorted(changed)


# ---- assemble

ASSEMBLE = '''
import java.io.*; import java.nio.file.*;
public class Assemble {
    public static void main(String[] a) throws Exception {
        Class<?> ops = Class.forName("com.android.tools.smali.dexlib2.Opcodes");
        Object opcodes = ops.getDeclaredConstructor(int.class).newInstance(19);
        Class<?> dex = Class.forName("com.android.tools.smali.dexlib2.writer.builder.DexBuilder");
        Object builder = dex.getDeclaredConstructor(ops).newInstance(opcodes);
        Class<?> sb = Class.forName("brut.androlib.smali.SmaliBuilder");
        Object smali = sb.getDeclaredConstructor(int.class).newInstance(19);
        var build = sb.getMethod("buildFile", File.class, dex);
        int good = 0;
        for (String f : Files.readAllLines(Path.of(a[0]))) {
            boolean ok;
            try { ok = (Boolean) build.invoke(smali, new File(f), builder); }
            catch (java.lang.reflect.InvocationTargetException e) { ok = false; System.out.println(e.getCause()); }
            if (ok) good++; else System.out.println("NOT ASSEMBLED " + f);
        }
        System.out.println("assembled " + good);
    }
}
'''


def assembler(tmp):
    """A function (files) -> (number assembled, the names of those that are not), or the reason why there is none."""
    conf = paths.CONF
    try:
        jbin = aodd_build.find_java_bin(conf)
        java = os.path.join(jbin, 'java' + aodd_build.EXE)
        jar = aodd_build.find_apktool(None, java, conf)[-1]
    except aodd_build.BuildError as e:
        return str(e)
    if not jar.endswith('.jar') or not os.path.isfile(os.path.join(jbin, 'javac' + aodd_build.EXE)):
        return 'needs a JDK with javac and apktool as a jar'
    source = os.path.join(tmp, 'Assemble.java')
    with open(source, 'w') as f:
        f.write(ASSEMBLE)

    def run(files):
        names = os.path.join(tmp, 'files.txt')
        with open(names, 'w', encoding='utf-8') as f:
            f.write('\n'.join(files))
        r = subprocess.run([java, '-cp', jar, source, names], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        out = r.stdout.decode('utf-8', 'replace')
        m = re.search(r'^assembled (\d+)', out, re.M)
        bad = re.findall(r'NOT ASSEMBLED (\S+)', out)
        return (int(m.group(1)) if m else out[-600:]), [os.path.basename(b) for b in bad]
    return run


def check_assemble(tree, changed, tmp):
    run = assembler(tmp)
    if isinstance(run, str):
        return paths.left_out('assemble', run)
    files = sorted({f for f in aodd_mods.walk_files(os.path.join(tree, *GAME.split('/'))) if f.endswith('.smali')}
                   | {os.path.join(tree, *c.split('/')) for c in changed})
    n, bad = run(files)
    check(n == len(files) > 300 and not bad, 'every class is assembled: %s of %d, %s' % (n, len(files), bad))
    broken = os.path.join(tmp, 'broken.smali')
    with open(os.path.join(tree, changed[0]), encoding='utf-8') as f:
        text = f.read()
    with open(broken, 'w', encoding='utf-8') as f:
        f.write(text.replace('    return-void', '    goto :cond_nowhere\n    return-void', 1))
    n, bad = run([broken])
    check(n == 0 and bad == ['broken.smali'], 'self: a jump to a label that is not there is refused: %s %s' % (n, bad))
    print('assemble: %d classes' % len(files))
    return []


# ---- names

OBJECT = ('<init>', 'equals', 'getClass', 'hashCode', 'notify', 'notifyAll', 'toString', 'wait')


def missing_names(tree, text):
    """The uses of a game class's members in a smali text that no class of the tree has."""
    vm, out = VM(tree), []
    fields = {}
    for cls, member in sorted(set(re.findall(r'(L[\w/$]+;)->([\w$<>]+(?:\([^)]*\)\[*(?:L[^;\s]+;|[A-Z])|:\S+))', text))):
        at, known = cls, False
        if not vm.load(cls):
            continue
        while at and not known:
            c = vm.load(at)
            if not c:       # a class of Android or of a library is not looked into
                known = at != 'Ljava/lang/Object;' or member.split('(')[0] in OBJECT
                break
            if '(' not in member:
                if at not in fields:
                    path = os.path.join(tree, *(at[1:-1] + '.smali').split('/'))
                    with open(path, encoding='utf-8') as f:
                        fields[at] = set(re.findall(r'^\.field .*?([\w$]+:[^\s=]+)', f.read(), re.M))
                known = member in fields[at]
            else:
                known = member in c['methods']
            at = c['super']
        if not known:
            out.append('%s->%s' % (cls, member))
    return out


def check_names(tree, changed):
    for c in changed:
        with open(os.path.join(tree, c), encoding='utf-8') as f:
            missing = missing_names(os.path.join(tree, 'smali'), f.read())
        check(not missing, '%s uses names that do not exist: %s' % (c.split('/')[-1], missing))
    bad = missing_names(os.path.join(tree, 'smali'), BF + 'bf_core/jni/NativeHandle;->swop()V ' + BF + 'bf_core/application/BFSEngine;->m_evnts:I')
    check(len(bad) == 2, 'self: a wrong method and a wrong field are found: %s' % bad)


# ---- stubs

def error(vm, *a):
    """A PlatformError made by one of the create functions: (code, text)."""
    return Obj(BF + 'bf_core/error/PlatformError;', code=a[-2], text=a[-1])


def check_stubs(tree):
    root = os.path.join(tree, 'smali')
    VIDEO, HANDLE = BF + 'bf_google_video_ads/GoogleVideoAds', 1234567890123

    def ads(part, cancelled=False):
        owner = Obj(VIDEO + ';', handle=HANDLE)
        sent = []
        handle = Obj(BF + 'bf_core/jni/NativeHandle;')
        model = {'GoogleVideoAdsResponse->createPlatformError': error,
                 'NativeHandle->swap': lambda vm, h: h, 'NativeHandle->get': lambda vm, h: HANDLE,
                 'GoogleVideoAds->access$100': lambda vm, o: handle, 'GoogleVideoAds->access$900': lambda vm, o: cancelled,
                 'GoogleVideoAds->access$302': lambda vm, o, s: s,
                 'GoogleVideoAds->handleCancelledPreloadCallback': lambda vm, o: sent.append('cancelled'),
                 'GoogleVideoAds->access$700': lambda vm, *a: sent.append(('preload',) + a),
                 'GoogleVideoAds->access$200': lambda vm, *a: sent.append(('show',) + a),
                 'GoogleVideoAds->access$800': lambda vm, *a: sent.append(('ready',) + a)}
        vm = VM(root, model)
        vm.run('%s$%d;' % (VIDEO, part), 'run()V', Obj('%s$%d;' % (VIDEO, part), **{'this$0': owner, 'val$handle': HANDLE}))
        return sent
    sent = ads(1)
    check(len(sent) == 1 and sent[0][:4] == ('show', HANDLE, 0, 0) and sent[0][4].f['code'] == 2, 'a video: no reward, "not available": %s' % sent)
    sent = ads(2)
    check(len(sent) == 1 and sent[0][:2] == ('preload', HANDLE) and sent[0][2].f['code'] == 2, 'preload of a video: "not available": %s' % sent)
    check(ads(2, cancelled=True) == ['cancelled'], 'a cancelled preload is cleaned up')
    check(ads(3) == [('ready', HANDLE, 0, 0)], 'a video is never ready')

    posted = []
    vm = VM(root, {'InterstitialAd->releaseInterstitial': lambda vm, o: None, 'ApplicationContext->getMainHandlerInstance': lambda vm: 'main',
                   'Handler->post': lambda vm, h, r: posted.append((h, r.cls)), '1-><init>': lambda vm, *a: None})
    AD = BF + 'bf_ads/google_mobile_ads/InterstitialAd;'
    vm.run(AD, 'createInterstitial([Ljava/lang/String;[Ljava/lang/String;Ljava/lang/String;Z)V', Obj(AD), [], [], 'unit', 1)
    check(posted == [('main', AD[:-1] + '$1;')], 'an advertisement: only the answer is posted: %s' % posted)

    answers = []
    IAP = BF + 'bf_iap/google/IAP;'
    vm = VM(root, {'IAP->createPlatformError': error, 'IAP->nativeBillingServiceAvailable': lambda vm, *a: answers.append(a)})
    vm.run(IAP, 'init(J)V', Obj(IAP), HANDLE)
    check(len(answers) == 1 and answers[0][0].f['code'] == 3 and answers[0][1] == HANDLE, 'billing: "unavailable": %s' % answers)

    HTTP = BF + 'bf_http/HttpConnection;'
    vm = VM(root, {'PlatformError-><init>': lambda vm, o, domain, text, code: o.f.update(domain=domain, code=code)})
    e = vm.run(HTTP, 'execute(Ljava/lang/String;Ljava/lang/String;III)%sbf_core/error/PlatformError;' % BF, Obj(HTTP), 'POST', 'http', -5, 10, 20)
    check((e.f['domain'], e.f['code']) == ('http', -5) and len(vm.calls) == 1, "a request: the caller's own no-connection error, nothing sent")

    import stubify
    silent = []
    for path, edits in stubify.STUBS.items():
        cls = 'L' + path[len('smali/'):-len('.smali')] + ';'
        for edit in edits:
            sig = edit.header.split()[-1]
            if 'declared-synchronized' in edit.header or 'HockeyApp' in path or 'ConversionTracking' in path or 'AppLovin' in path:
                vm = VM(root)
                static = [] if ' static ' in edit.header else [Obj(cls)]
                vm.run(cls, sig, *(static + [None] * len(params(sig))))
                silent.append(not vm.calls)
    check(len(silent) == 13 and all(silent), 'ads, statistics and crash reports: %d silent functions' % len(silent))

    PUSH = BF + 'bf_notification_google/'
    check(VM(root).run(PUSH + 'PushNotifications;', 'areRemoteNotificationsAvailable()Z') == 0, 'push messages are not available')
    check(VM(root).run(PUSH + 'PushNotificationRegistrationIntentService;', 'acquireInstanceIDToken()Ljava/lang/String;') == 0, 'no push token')
    INFO, told = BF + 'bf_core/information/Information;', []
    vm = VM(root, {'InformationResponse->createError': error, 'Information->nativeAdvertisingInfoCallback': lambda vm, *a: told.append(a)})
    vm.run(INFO, 'getAdvertisingInfo(J)V', Obj(INFO), HANDLE)
    check(len(told) == 1 and told[0][:2] == ('', 0) and told[0][2].f['code'] == 1 and told[0][3] == HANDLE, 'advertising id: empty: %s' % told)
    zze = 'Lcom/google/android/gms/common/zze;'
    check(VM(root).run(zze, 'zzan(Landroid/content/Context;)Z', None) == 0, 'base patch: no restricted profile, and Android is not asked')


# ---- mods

LOGOS, BLACK = [0x7f020077, 0x7f02004c], [0x0106000c]       # the two pictures of the game, android.R.color.black
ACTIVITY = BF + 'android/aodd/GameActivity;'


def check_logos(root, say=check):
    def start(files, fail=False):
        """One start of the game: what the splash screen gets, asked twice as Android may."""
        def create(vm, f):
            if fail:
                raise Throw('Ljava/io/IOException;')
            files.add(f.f['path'])
            return 1
        vm = VM(root, {'GameActivity->getFilesDir': lambda vm, o: 'files', 'Log->w': lambda vm, *a: 0,
                       'File-><init>': lambda vm, o, d, n: o.f.update(path=d + '/' + n),
                       'File->exists': lambda vm, f: f.f['path'] in files, 'File->createNewFile': create})
        out = [(vm.run(ACTIVITY, 'getSplashScreenResources()[I', Obj(ACTIVITY)), vm.run(ACTIVITY, 'getSplashScreenDelayInMillis()I', Obj(ACTIVITY)))
               for _ in range(2)]
        return out, sum(k == 'Log->w' for k, _ in vm.calls)
    files = set()
    say(start(files) == ([(LOGOS, 3000)] * 2, 0) and files == {'files/aodd_skip_logos'}, 'skip-logos: the first start shows both logos and leaves its file')
    say(start(files) == ([(BLACK, 1)] * 2, 0), 'skip-logos: the next start is one black picture for 1 ms')
    say(start(set(), fail=True) == ([(LOGOS, 3000)] * 2, 1), 'skip-logos: the file cannot be written: the logos stay, one line in the log')


ENGINE = BF + 'bf_core/application/BFSEngine'


def check_touch(root, say=check):
    def frame(events, mod=True):
        order, waiting = [], []

        def event(kind, **f):
            return Obj(ENGINE + '$%s;' % {0: 'TouchEvent', 1: 'KeyEvent', 2: 'WindowEvent'}.get(kind, 'Event'), m_eventType=kind, **f)
        made = {'down': event(0, m_touchType=0, m_touchID=7, m_touchX=1.5, m_touchY=2.5, m_dt=2**40), 'up': event(0, m_touchType=2, m_touchID=7, m_touchX=3.5, m_touchY=4.5, m_dt=2**40 + 1),
                'key': event(1, m_keyType=1, m_keyCode=0, m_dt=5), 'focus': event(2, m_hasFocus=1), 'other': event(9)}
        waiting += [made[e] for e in events]
        engine = Obj(ENGINE + ';', m_lifeLock=Obj('life'), m_eventLock=Obj('events'), m_events=waiting, m_resuming=0, m_suspending=0, m_suspended=0, m_fps=None)
        model = {'NativeBridge->native' + n: (lambda n: lambda vm, *a: order.append((n,) + a))(n)
                 for n in ('Update', 'Resume', 'Suspend', 'OnTouchEvent', 'OnKeyEvent', 'OnWindowEvent')}
        model.update({'ArrayList->iterator': lambda vm, l: list(l), 'Iterator->hasNext': lambda vm, l: len(l) > 0,
                      'Iterator->next': lambda vm, l: l.pop(0), 'ArrayList->clear': lambda vm, l: l.clear()})
        VM(root, model).run(ENGINE + ';', 'onDrawFrame(Ljavax/microedition/khronos/opengles/GL10;)V', engine, None)
        return order, waiting
    order, left = frame(['down', 'key', 'other', 'focus', 'up'])
    want = [('OnTouchEvent', 0, 7, 1.5, 2.5, 2**40), ('OnKeyEvent', 1, 0, 5), ('OnWindowEvent', 1), ('OnTouchEvent', 2, 7, 3.5, 4.5, 2**40 + 1), ('Update',)]
    say(order == want and not left, 'touch-first: every event once, in order, before the frame is worked out: %s' % order)
    say(frame([])[0] == [('Update',)], 'touch-first: a frame without events')


def check_video(root, say=check):
    log = []
    VIDEO, names = BF + 'bf_ui/VideoActivity;', ('RelativeLayout-><init>', 'VideoView-><init>', 'LayoutParams-><init>', 'LayoutParams->addRule',
        'RelativeLayout->addView', 'RelativeLayout->setBackgroundColor', 'View-><init>', 'View->setOnClickListener', 'VideoActivity->setContentView',
        'Activity->setRequestedOrientation', 'VideoView->setVideoURI', 'VideoView->setOnCompletionListener', 'VideoView->start', 'Activity->onCreate')
    model = {n: (lambda n: lambda vm, *a: log.append((n, a)))(n) for n in names}
    model.update({'VideoActivity->getIntent': lambda vm, o: 'intent', 'Intent->getIntExtra': lambda vm, *a: 0,
                  'Intent->getStringExtra': lambda vm, *a: 'android.resource://x/raw/intro', 'Uri->parse': lambda vm, s: s})
    VM(root, model).run(VIDEO, 'onCreate(Landroid/os/Bundle;)V', Obj(VIDEO), None)
    order = [n for n, _ in log]
    colour = [a for n, a in log if n == 'RelativeLayout->setBackgroundColor']
    shown = next(a for n, a in log if n == 'VideoActivity->setContentView')
    say(len(colour) == 1 and colour[0][1] & 0xffffffff == 0xff000000 and colour[0][0] is shown[1] and order[-1] == 'VideoView->start',
        'video-black-bars: the window behind the video is opaque black, and the video starts: %s' % colour)


CHOOSER = BF + 'bf_core/opengl/BFSEGLConfigChooser;'


def check_msaa(root, say=check):
    def choose(samples, fail=False, exact=True):
        """The config the engine view gets from a phone that offers these sample counts; the attribute lists it was asked for."""
        offered = [Obj('config', samples=s) for s in samples]
        asked = []

        def ask(vm, egl, display, attributes, out, size, count):
            if fail and 0x3031 in attributes:
                raise Throw('Ljava/lang/IllegalArgumentException;')
            asked.append(list(attributes))
            count[0] = len(offered)
            if isinstance(out, list):      # null is a 0 in a register
                out[:size] = offered[:size]
            return 1

        def attribute(vm, egl, display, config, what, out):
            out[0] = config.f['samples'] if what == 0x3031 else 8
            return 1
        model = {'EGL10->eglChooseConfig': ask, 'EGL10->eglGetConfigAttrib': attribute, 'BFSDebug->e': lambda vm, s: None,
                 'BFSEGLConfigChooser->chooseExactConfig': lambda vm, o, e, d, l: l[0] if exact else None,
                 'BFSEGLConfigChooser->chooseClosestConfig': lambda vm, o, e, d, l: l[-1],
                 'System->arraycopy': lambda vm, a, i, b, j, n: b.__setitem__(slice(j, j + n), a[i:i + n]),
                 'Arrays->copyOf': lambda vm, l, n: l[:n], 'Log->i': lambda vm, *a: 0, 'Log->w': lambda vm, *a: 0,
                 'StringBuilder-><init>': lambda vm, o: None, 'StringBuilder->append': lambda vm, o, x: o, 'StringBuilder->toString': lambda vm, o: 'text'}
        sizes = {n: [8] for n in ('mRedSize', 'mGreenSize', 'mBlueSize', 'mAlphaSize', 'mDepthSize', 'mStencilSize')}
        got = VM(root, model).run(CHOOSER, 'chooseConfig(Ljavax/microedition/khronos/egl/EGL10;Ljavax/microedition/khronos/egl/EGLDisplay;)'
                                  'Ljavax/microedition/khronos/egl/EGLConfig;', Obj(CHOOSER, mContextLevel=2, **sizes), 'egl', 'display')
        return got and got.f['samples'], asked
    got, asked = choose([0, 4, 8])
    say(got == 4, 'msaa: the first config with 4 samples or more: %s' % got)
    say(asked[0][-5:] == [0x3032, 1, 0x3031, 4, 0x3038] and asked[0].count(0x3038) == 2, 'msaa: asks for 4 samples and ends the list: %s' % asked[0])
    say(choose([0, 4, 8], exact=False)[0] == 8, 'msaa: no exact config: the closest of those with samples')
    say(choose([0, 2])[0] == 0, 'msaa: a phone without 4 samples gets the original choice')
    say(choose([0, 4], fail=True)[0] == 0, 'msaa: an error in the question leads to the original choice')
    say(not choose([])[0], 'msaa: no config at all: none, as in the original')


# ---- faults on purpose

FAULTS = (  # class, text, replacement, the check that must see it
    (ACTIVITY, 'if-eqz v3, :cond_first', 'if-nez v3, :cond_first', check_logos),
    (ACTIVITY, '"aodd_skip_logos"', '"aodd_logos"', check_logos),
    (ACTIVITY, '0x0106000c', '0x0106000d', check_logos),
    (ENGINE + ';', 'if-nez v2, :cond_not_touch', 'if-eqz v2, :cond_not_touch', check_touch),
    (ENGINE + ';', 'invoke-direct {p0}, %s;->aoddDrainEvents()V' % ENGINE, 'nop', check_touch),
    (BF + 'bf_ui/VideoActivity;', 'const/high16 v6, -0x1000000', 'const/high16 v6, 0x0', check_video),
    (CHOOSER, 'if-eqz v6, :aodd_msaa_none', 'if-nez v6, :aodd_msaa_none', check_msaa),
    (CHOOSER, 'if-lt v6, v7, :msaa_next', 'if-ge v6, v7, :msaa_next', check_msaa),
)


def check_self(root):
    for cls, old, new, run in FAULTS:
        path = os.path.join(root, *(cls[1:-1] + '.smali').split('/'))
        with open(path, encoding='utf-8') as f:
            text = f.read()
        found = []
        if old not in text:
            check(False, 'self: "%s" is not in %s any more' % (old, cls))
            continue
        try:
            with open(path, 'w', encoding='utf-8', newline='\n') as f:
                f.write(text.replace(old, new, 1))
            run(root, lambda ok, what: ok or found.append(what))
        except (AssertionError, KeyError, AttributeError, TypeError, IndexError, Throw) as e:
            found.append(repr(e))
        finally:
            with open(path, 'w', encoding='utf-8', newline='\n') as f:
                f.write(text)
        check(found, 'self: nobody sees "%s" instead of "%s"' % (new, old))


def main(argv):
    if argv:
        sys.exit(__doc__)
    paths.need('decode')
    with tempfile.TemporaryDirectory(prefix='smali-test-') as tmp:
        tree, changed = patched_tree(paths.DECODE, tmp)
        root = os.path.join(tree, 'smali')
        check_assemble(tree, changed, tmp)
        check_names(tree, changed)
        check_stubs(tree)
        for part in (check_logos, check_touch, check_video, check_msaa):
            part(root)
        check_self(root)
    print('%d cases in %d patched classes, %d failed' % (cases, len(changed), len(fails)))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
