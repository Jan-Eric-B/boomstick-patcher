"""Maintained source of the optional smali mod msaa (patches/smali/msaa.diff, off by default). Counted substitutions on the plain apktool
decode of 1.1.1 (tools/aodd_gen.py), like the smali mods of tools/mkbacklogdiffs.py. Edit here and regenerate;
do not edit the .diff by hand.

The game never asks EGL for multisampling. The engine view (BFSGL2EngineView, GL ES 2, translucent, depth
buffer) uses BFSEGLConfigChooser with RGBA 4..8, depth 16..24, stencil 0, context level 2. Its chooseConfig
builds the attribute list RED, GREEN, BLUE, ALPHA, DEPTH, STENCIL (the minimums), CONFIG_CAVEAT = EGL_NONE,
RENDERABLE_TYPE = ES2, EGL_NONE (17 ints; the 0x3038 at index 13 is the value of CONFIG_CAVEAT, not an end
mark, so RENDERABLE_TYPE is honoured), calls eglChooseConfig, then picks chooseExactConfig (r,g,b,a == max,
depth >= 24) or else chooseClosestConfig (least r,g,b,a distance). Neither looks at EGL_SAMPLES, and EGL sorts
configs with fewer samples first, so the original path takes a non-multisampled config even when MSAA ones exist.

The mod adds a first pass, aoddChooseMsaa: the same list plus EGL_SAMPLE_BUFFERS 1, EGL_SAMPLES 4; of the
configs offered it keeps only those whose EGL_SAMPLES really is >= 4 (a translating EGL layer may ignore the
request) and runs the original exact / closest pick on those only. When no config is offered, none is kept,
the pick gives null, or anything throws, it returns null and chooseConfig runs its original code unchanged.
One logcat line per config choice (tag "aodd"): "msaa: on, EGL_SAMPLES=N, configs offered: M" or
"msaa: off, original chooser, configs offered: M" (or "..., error: ..."). A build option: the surface config is
chosen once per EGL start, there is no run-time switch.

Usage: mk_msaa.py APKTOOL_DECODE_DIR OUT_DIR WORK_DIR
  APKTOOL_DECODE_DIR  `java -jar apktool.jar d` of the original 1.1.1 APK
  OUT_DIR             patches/smali (writes msaa.diff)
  WORK_DIR            scratch folder (a/ b/ trees, replaced on each run)
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aodd_gen import GenError, Sub, write_diff

CC = 'smali/com/backflipstudios/bf_core/opengl/BFSEGLConfigChooser.smali'
CLS = 'Lcom/backflipstudios/bf_core/opengl/BFSEGLConfigChooser;'
EGL = 'Ljavax/microedition/khronos/egl/EGL10;'
DPY = 'Ljavax/microedition/khronos/egl/EGLDisplay;'
CFG = 'Ljavax/microedition/khronos/egl/EGLConfig;'
CHOOSE = EGL + '->eglChooseConfig(' + DPY + '[I[' + CFG + 'I[I)Z'
FIND_ATTR = CLS + '->findConfigAttrib(' + EGL + DPY + CFG + 'II)I'
HELPER = CLS + '->aoddChooseMsaa(' + EGL + DPY + '[I)' + CFG
SB = 'Ljava/lang/StringBuilder;'


def lines(*body):
    """Smali lines, indented like apktool's output: a blank line after each instruction, none after a label or
    comment (they stick to the line below)."""
    return ''.join('    ' + l + ('\n' if l[0] in ':#' else '\n\n') for l in body)


HELPER_METHOD = (
    '# aodd v4 mod msaa: a 4x multisampled config for the engine view, or null. The base attribute list of\n'
    '# chooseConfig without its final EGL_NONE, plus EGL_SAMPLE_BUFFERS 1, EGL_SAMPLES 4, EGL_NONE. Only configs\n'
    '# whose EGL_SAMPLES is >= 4 are kept (in case the EGL layer ignores the request), then the original exact /\n'
    '# closest pick runs on those. null (no config, nothing kept, no pick, or any Throwable) = original path.\n'
    '# One logcat line, tag "aodd", says which path was taken.\n'
    '.method private aoddChooseMsaa(' + EGL + DPY + '[I)' + CFG + '\n'
    '    .locals 12\n'
    '    .param p1, "egl"    # ' + EGL + '\n'
    '    .param p2, "display"    # ' + DPY + '\n'
    '    .param p3, "base"    # [I\n'
    '\n'
    + lines(
        'const/4 v0, 0x0',
        'const/4 v1, 0x0',
        ':try_start_0',
        '# v8 = attrs: base[0 .. n-2], EGL_SAMPLE_BUFFERS (0x3032) 1, EGL_SAMPLES (0x3031) 4, EGL_NONE',
        'array-length v2, p3',
        'add-int/lit8 v3, v2, 0x4',
        'new-array v8, v3, [I',
        'add-int/lit8 v2, v2, -0x1',
        'const/4 v3, 0x0',
        'invoke-static {p3, v3, v8, v3, v2}, Ljava/lang/System;->arraycopy(Ljava/lang/Object;ILjava/lang/Object;II)V',
        'const/16 v3, 0x3032',
        'aput v3, v8, v2',
        'add-int/lit8 v2, v2, 0x1',
        'const/4 v3, 0x1',
        'aput v3, v8, v2',
        'add-int/lit8 v2, v2, 0x1',
        'const/16 v3, 0x3031',
        'aput v3, v8, v2',
        'add-int/lit8 v2, v2, 0x1',
        'const/4 v3, 0x4',
        'aput v3, v8, v2',
        'add-int/lit8 v2, v2, 0x1',
        'const/16 v3, 0x3038',
        'aput v3, v8, v2',
        '# v1 = number of configs offered: eglChooseConfig(display, attrs, null, 0, num) as in chooseConfig',
        'move-object v6, p1',
        'move-object v7, p2',
        'const/4 v9, 0x0',
        'const/4 v10, 0x0',
        'const/4 v3, 0x1',
        'new-array v11, v3, [I',
        'invoke-interface/range {v6 .. v11}, ' + CHOOSE,
        'const/4 v3, 0x0',
        'aget v1, v11, v3',
        'if-lez v1, :msaa_log',
        'new-array v9, v1, [' + CFG,
        'move v10, v1',
        'invoke-interface/range {v6 .. v11}, ' + CHOOSE,
        '# v5[0 .. v2-1] = the offered configs with EGL_SAMPLES >= 4',
        'new-array v5, v1, [' + CFG,
        'const/4 v2, 0x0',
        'const/4 v3, 0x0',
        ':msaa_loop',
        'if-ge v3, v1, :msaa_kept',
        'aget-object v4, v9, v3',
        'if-eqz v4, :msaa_next',
        'const/16 v6, 0x3031',
        'const/4 v7, 0x0',
        'invoke-static {p1, p2, v4, v6, v7}, ' + FIND_ATTR,
        'move-result v6',
        'const/4 v7, 0x4',
        'if-lt v6, v7, :msaa_next',
        'aput-object v4, v5, v2',
        'add-int/lit8 v2, v2, 0x1',
        ':msaa_next',
        'add-int/lit8 v3, v3, 0x1',
        'goto :msaa_loop',
        ':msaa_kept',
        'if-eqz v2, :msaa_log',
        'invoke-static {v5, v2}, Ljava/util/Arrays;->copyOf([Ljava/lang/Object;I)[Ljava/lang/Object;',
        'move-result-object v5',
        'check-cast v5, [' + CFG,
        '# the original pick, on the multisampled configs only',
        'invoke-direct {p0, p1, p2, v5}, ' + CLS + '->chooseExactConfig(' + EGL + DPY + '[' + CFG + ')' + CFG,
        'move-result-object v0',
        'if-nez v0, :msaa_log',
        'invoke-virtual {p0, p1, p2, v5}, ' + CLS + '->chooseClosestConfig(' + EGL + DPY + '[' + CFG + ')' + CFG,
        'move-result-object v0',
        ':msaa_log',
        'new-instance v4, ' + SB,
        'invoke-direct {v4}, ' + SB + '-><init>()V',
        'if-eqz v0, :msaa_log_off',
        'const-string v5, "msaa: on, EGL_SAMPLES="',
        'invoke-virtual {v4, v5}, ' + SB + '->append(Ljava/lang/String;)' + SB,
        'const/16 v6, 0x3031',
        'const/4 v7, 0x0',
        'invoke-static {p1, p2, v0, v6, v7}, ' + FIND_ATTR,
        'move-result v6',
        'invoke-virtual {v4, v6}, ' + SB + '->append(I)' + SB,
        'const-string v5, ", configs offered: "',
        'goto :msaa_log_write',
        ':msaa_log_off',
        'const-string v5, "msaa: off, original chooser, configs offered: "',
        ':msaa_log_write',
        'invoke-virtual {v4, v5}, ' + SB + '->append(Ljava/lang/String;)' + SB,
        'invoke-virtual {v4, v1}, ' + SB + '->append(I)' + SB,
        'invoke-virtual {v4}, ' + SB + '->toString()Ljava/lang/String;',
        'move-result-object v5',
        'const-string v6, "aodd"',
        'invoke-static {v6, v5}, Landroid/util/Log;->i(Ljava/lang/String;Ljava/lang/String;)I',
        ':try_end_0',
        '.catch Ljava/lang/Throwable; {:try_start_0 .. :try_end_0} :msaa_catch',
        'return-object v0',
        ':msaa_catch',
        'move-exception v4',
        'new-instance v5, ' + SB,
        'invoke-direct {v5}, ' + SB + '-><init>()V',
        'const-string v6, "msaa: off, original chooser, error: "',
        'invoke-virtual {v5, v6}, ' + SB + '->append(Ljava/lang/String;)' + SB,
        'invoke-virtual {v5, v4}, ' + SB + '->append(Ljava/lang/Object;)' + SB,
        'invoke-virtual {v5}, ' + SB + '->toString()Ljava/lang/String;',
        'move-result-object v5',
        'const-string v6, "aodd"',
        'invoke-static {v6, v5}, Landroid/util/Log;->w(Ljava/lang/String;Ljava/lang/String;)I',
        'const/4 v0, 0x0',
    )
    + '    return-object v0\n'
    '.end method\n'
)

MSAA = {
    CC: [
        # the helper, last of the direct methods
        Sub('\n\n# virtual methods\n.method public chooseClosestConfig(',
            '\n\n' + HELPER_METHOD + '\n\n# virtual methods\n.method public chooseClosestConfig('),
        # chooseConfig: try the helper once the attribute list v2 is built; v6 (config) is null before and
        # stays null when the helper gives null, so the original code below runs exactly as before
        Sub('    const/16 v0, 0x10\n\n    aput v9, v2, v0\n\n    .line 85\n',
            '    const/16 v0, 0x10\n\n    aput v9, v2, v0\n\n'
            '    # aodd v4 mod msaa: a 4x multisampled config first; none (or any error) -> the original path below\n'
            '    invoke-direct {p0, p1, p2, v2}, ' + HELPER + '\n\n'
            '    move-result-object v6\n\n'
            '    if-eqz v6, :aodd_msaa_none\n\n'
            '    return-object v6\n\n'
            '    :aodd_msaa_none\n'
            '    .line 85\n'),
    ],
}

MODS = {'msaa': MSAA}


def main(argv):
    if len(argv) != 4:
        sys.exit(__doc__)
    dec, out, work = argv[1:4]
    try:
        for mod, files in MODS.items():
            print('wrote', write_diff(mod, files, dec, out, work))
    except GenError as e:
        sys.exit(str(e))


if __name__ == '__main__':
    main(sys.argv)
