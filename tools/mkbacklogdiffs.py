"""Maintained source of the mods of the main menu, Options and the web pages, of
legal-capitals, offline-legal, privacy-button and page-back:
patches/lua/{hide-dead-links,legal-capitals,offline-legal,privacy-button,debug-menu,native-backgrounds}.diff and
patches/smali/{skip-logos,touch-first,video-black-bars,page-back}.diff. Same method as mkluadiffs.py: counted
substitutions on pristine sources (tools/aodd_gen.py), then `diff -ru` with a/ b/ labels. Lua diffs use
script basenames; smali diffs use paths relative to the apktool decode root. Edit a mod here and
regenerate; do not edit the .diff files by hand.

Usage: mkbacklogdiffs.py LUA_SRC_DIR APKTOOL_DECODE_DIR PATCHES_DIR WORK_DIR
  LUA_SRC_DIR         the unpatched scripts of 1.1.1 under their short names
  APKTOOL_DECODE_DIR  `java -jar apktool.jar d` of the original 1.1.1 APK (only smali/ is read); `-` (no decode):
                      the smali mods are skipped and the Lua mods are written (tools/regen.py without a decode)
  PATCHES_DIR         patches (writes lua/*.diff and smali/*.diff)
  WORK_DIR            scratch folder (a/ b/ trees per mod, replaced on each run)
The smali diffs are made against the plain decode: the v4.2 base diff (patches/base/v4.2.diff) does not touch
their files.
The decode's smali files have the host's line ends (CRLF from apktool on Windows); the diffs are LF
(aodd_gen.write_diff), and build-armbat-apk.sh turns the target files to LF before applying them.
"""
import os, re, shutil, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aodd_gen import Append, GenError, Sub, write_diff
from aodd_text_window import BACK_IN_MAIN_MENU, BACK_IN_OPTIONS, text_window


# --------------------------------------------------------------------------------------------
# Item 1: hide-dead-links (mainmenuwindow.lua)
HIDE_DEAD_LINKS = {
    'mainmenuwindow.lua': [
        Sub('    local privacy_button\n    do\n',
            '    local privacy_button\n'
            '    if false then -- aodd v4 mod hide-dead-links: the privacy-policy page (backflipstudios.com) is gone (HTTP 404), button hidden\n'),
        Sub('    local sprite = privacy_button:spawn(SpriteActor())\n'
            '    assets.setTexture(sprite, assets.textures.privacy_button_text)\n'
            '    sprite.location = pool.get_v3f(0, 0, 1)\n',
            '    if privacy_button then -- aodd v4 mod hide-dead-links: label only when the button exists\n'
            '        local sprite = privacy_button:spawn(SpriteActor())\n'
            '        assets.setTexture(sprite, assets.textures.privacy_button_text)\n'
            '        sprite.location = pool.get_v3f(0, 0, 1)\n'
            '    end\n'),
        Sub('        else\n            util.snapAboveOther(options_button, privacy_button, -6);\n        end\n',
            '        elseif privacy_button ~= nil then -- aodd v4 mod hide-dead-links: was a plain else\n'
            '            util.snapAboveOther(options_button, privacy_button, -6);\n'
            '        else\n'
            '            util.snapBottom(options_button, world_size, 5) -- aodd v4 mod hide-dead-links: Options takes the privacy button\'s place\n'
            '        end\n'),
    ],
}

# --------------------------------------------------------------------------------------------
# legal-capitals (optionsmenuwindow.lua): the word of the Options "Legal" button
# is always in capitals, like MODS and DEBUG: a default mod without a switch. One insertion inside the Legal block, after
# the line that makes the button. The words are the game's own (key "legal", with the corrections of text-fixes: fr Légal,
# es Legal) in capitals, written here because Lua's string.upper knows ASCII only; É as its UTF-8 bytes. German keeps the
# game's Rechtliches (RECHTLICHES fits only at 57 %). ko, ja and zh have no capitals and keep
# their text. The same mod gives the button its place and plate with polished-look; a
# default mod can be in a build without the mods-menu core, so it asks for aodd_mod_on first.
LEGAL_CAPITALS = {
    'optionsmenuwindow.lua': [
        Sub('        legal_button, legal_label = util.createButtonWithTextAndTexture(window, text, format, assets.textures.legal_button)\n',
            '        legal_button, legal_label = util.createButtonWithTextAndTexture(window, text, format, assets.textures.legal_button)\n'
            '        -- aodd v4 mod legal-capitals: the word in capitals, like MODS and DEBUG (German keeps Rechtliches)\n'
            '        local aodd_legal = ({en = "LEGAL", fr = "L\\195\\137GAL", it = "LEGALE", es = "LEGAL", pt = "LEGAL"})[engine.m_language or ""]\n'
            '        aodd_legal_word = aodd_legal -- also the title of the window of offline-legal\n'
            '        if aodd_legal then\n'
            '            local aodd_word = lstring("stat")\n'
            '            aodd_word:arg(1, aodd_legal)\n'
            '            legal_label.text = aodd_word\n'
            '        end\n'),
    ],
}

# --------------------------------------------------------------------------------------------
# offline-legal (optionsmenuwindow.lua): a Mods page switch that makes Legal open
# the page stored in the game, in a window of the game (aodd_text_window.py), and as a web page when that window fails. One
# line of the Legal block, the one that opens the web address; its context reaches neither legal-capitals above nor the MODS
# plate below. aodd_legal_text and aodd_legal_page are set by the line that tools/offline_pages.py appends to credits.lua
# (gen/offline-legal.gen). Read when Legal is tapped.
OFFLINE_LEGAL = {
    'optionsmenuwindow.lua': [
        Sub('                self.m_platform_handle = ui:showWebView("https://iris-prod.beast-dev.com/query?q=license&game=aodd", "", UIOrientation.Any, callback)\n',
            '                if not (aodd_mod_on("offline-legal") and aoddShowText(window, aodd_legal_word or lstring("legal"), aodd_legal_text)) then self.m_platform_handle = ui:showWebView(aodd_mod_on("offline-legal") and aodd_legal_page or "https://iris-prod.beast-dev.com/query?q=license&game=aodd", "", UIOrientation.Any, callback) end -- aodd v4 mod offline-legal: the page stored in credits.lua\n'),
        Append(text_window('offline-legal', BACK_IN_OPTIONS)),
    ],
}

# --------------------------------------------------------------------------------------------
# privacy-button (mainmenuwindow.lua): a Mods page switch that brings Backflip's Privacy button
# back and lets it open the page stored in the game (aodd_privacy_page, as above). One insertion between the blocks of
# Privacy and Options, away from every line hide-dead-links edits, so the two apply alone, together and in either order.
# With hide-dead-links there is no button here yet: it is made again with Backflip's own lines, and the next block puts
# Options above it, as hide-dead-links does whenever there is a privacy_button. Without hide-dead-links Backflip's button
# is there and only its page changes. Read when the main menu opens.
# With polished-look OPTIONS stays in the corner, as without Privacy, and Privacy stands left of it: a second
# insertion after the OPTIONS block and before PLAY, which stands on OPTIONS.
PRIVACY_BUTTON = {
    'mainmenuwindow.lua': [
        Sub('     -- More Games Button\n    local more_games_button\n',
            '     -- More Games Button\n    local more_games_button\n'
            '    if aodd_mod_on("privacy-button") then -- aodd v4 mod privacy-button: Backflip\'s button at its own place, with the page stored in credits.lua\n'
            '        aodd_text_back = nil -- a window of an earlier menu died with it\n'
            '        if not privacy_button then -- left out by hide-dead-links\n'
            '            privacy_button = util.createButtonWithTexture(window, assets.textures.privacy_button)\n'
            '            privacy_button.location = pool.get_v3f(0.0, 0.0, 200.0)\n'
            '            util.snapBottom(privacy_button, world_size, 5)\n'
            '            util.snapRight(privacy_button, world_size, 7)\n'
            '            local word = privacy_button:spawn(SpriteActor())\n'
            '            assets.setTexture(word, assets.textures.privacy_button_text)\n'
            '            word.location = pool.get_v3f(0, 0, 1)\n'
            '        end\n'
            '        privacy_button.on_release = function(owner)\n'
            '            local ui = PlatformUIService.get()\n'
            '            if not aoddShowText(window, "PRIVACY", aodd_privacy_text) and ui then -- the web page when the window fails\n'
            '                self.m_platform_handle = ui:showWebView(aodd_privacy_page, "", UIOrientation.Landscape, function()\n'
            '                    self.m_platform_handle = nil\n'
            '                end)\n'
            '            end\n'
            '        end\n'
            '    end\n'),
        Sub('        self.m_options_button = options_button\n',
            '        self.m_options_button = options_button\n'
            '        if aodd_mod_on("privacy-button") and aodd_mod_on("polished-look") then -- aodd v4 mod privacy-button: left of OPTIONS, which keeps the corner\n'
            '            util.snapBottom(options_button, world_size, 5)\n'
            '            privacy_button.location = v3f(0.0, options_button.location.y - 7.05, 200.0) -- the plates one sees end on one line below\n'
            '            util.snapLeftOfOther(privacy_button, options_button, -2)\n'
            '            aoddTouchToEdge(window, privacy_button)\n'
            '        end\n'),
        Append(text_window('privacy-button', BACK_IN_MAIN_MENU)),
    ],
}

# --------------------------------------------------------------------------------------------
# Item 5: Backflip's debug menu (debugoptionsmenu.lua, debugoptionsmenuwindow.lua; entry in optionsmenuwindow.lua): one mod,
# debug-menu, off by default. A DEBUG plate as the entry (DEBUG_ENTRY), the Android Back key (debug_back_key) and the menu in
# one of two looks, chosen when it opens:
#   as Backflip drew it, with its two faults cured: every button inside the art (DEBUG_WINDOW_FIXES)
#   with the switch polished-look: restyled in the game's own art (DEBUG_POLISHED): same buttons, same actions
# Crash and RESET ALL DATA stay exactly as Backflip wrote them in both.


def debug_tag(mod):
    return '-- aodd v4 mod %s' % mod


def lua_tabs(text):
    """The debug menu scripts indent with tabs; the Lua below is written with 4 spaces per level."""
    out = []
    for line in text.split('\n'):
        n = len(line) - len(line.lstrip(' '))
        out.append('\t' * (n // 4) + ' ' * (n % 4) + line[n:])
    return '\n'.join(out)


# Language-safe label styles. The shipped fonts are subsets: each style pre-renders its own glyph list per
# language (its styles file), so a style that draws an English label in one language can miss
# letters in another (Gothic has no G in fr and de, no Latin letters at all in ko, ja, zh). Below: the ASCII glyphs
# of the styles our debug labels use (Gothic_Large has the same set as Gothic in every language). Debug Font
# (Roboto Bold) has the same set in every language and is the fallback; a space is drawn by every style.
# The choice is made here, from the label texts, and written into the Lua as a language set read at run time
# (engine.m_language, which Backflip's own scripts read): no shared run-time helper (the mods stay independent;
# aodd_text_style of the mods-menu core is not used).
# No Chinese: Android says "zh" for every Chinese, and a language without a row gets Debug Font.
DEBUG_LANGS = ('en', 'fr', 'de', 'it', 'es', 'pt', 'ko', 'ja')
DEBUG_GOTHIC_GLYPHS = {
    'en': '!ABCDEGHIKLMNOPQRSTUY', 'fr': '!ABCDEFHIJLMNOPQRSTUX', 'de': '!ABCDEFHIKLMNOPRSTUWZ',
    'it': '!ABCDEFGILMNOPQRSTUVZ', 'es': '!.ABCDEFGHIJLMNOPRSTUV', 'pt': '!ABCDEFGHIJLMNOPRSTUV',
    'ko': '!', 'ja': '',
}
DEBUG_GLYPHS = {
    'Gothic': DEBUG_GOTHIC_GLYPHS,
    'Gothic_Large': DEBUG_GOTHIC_GLYPHS,
    'Georgia Bold': {
        'en': "!$%'*,-.0123456789:?ABCDEFGHIKLMNOPRSTUVWXYabcdefghijklmnopqrstuvwy",
        'fr': "!$%'*,-.0123456789:?ABCDEFGHIJKLMNOPQRSTUVXabcdefghilmnopqrstuvxyz",
        'de': '!$%*,-.0123456789:?ABCDEFGHIJKLMNOPRSTUVWXZabcdefghiklmnoprstuvwyz',
        'it': "!$%'*,-.0123456789:?ABCDEFGHIKLMNOPQRSTUVXZabcdefghilmnopqrstuvyz",
        'es': '!$%*,-.0123456789:?ACDEGHIJLMNOPQRSTUVXabcdefghijlmnopqrstuvxyz',
        'pt': '!$%*,-.0123456789:?ACDEFGHIJKLMNOPRSTUVXabcdefghilmnopqrstuvxyz',
        'ko': '!$%*,-.0123456789:?Llv',
        'ja': '$%*,-.0123456789:KO',
    },
}
# The limit of the engine is the font file, not the list of a style: DroidSerif-Bold, the file
# of both serif styles in the Latin languages, has every letter that one of the lists has. Used for the Options entry,
# which must look like Legal and MODS beside it; the labels of the menu itself still go by the lists.
DEBUG_SERIF_FILE = dict.fromkeys(DEBUG_LANGS[:6], ''.join(sorted(
    {c for style in ('Gothic_Large', 'Georgia Bold') for lang in DEBUG_LANGS[:6] for c in DEBUG_GLYPHS[style][lang]})))
DEBUG_FONT_GLYPHS = '%+,-.0123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'  # every language


def debug_style(style, texts, glyphs=None):
    """Lua expression: `style` in the languages whose set of it (glyphs, else its list) has every character of every
    one of `texts`, else "Debug Font". Every text must be drawable in Debug Font."""
    glyphs = glyphs or DEBUG_GLYPHS[style]
    for t in texts:
        bad = sorted({c for c in t if c != ' ' and c not in DEBUG_FONT_GLYPHS})
        if bad:
            raise GenError('debug label %r: Debug Font has no %s' % (t, ''.join(bad)))
    langs = [lang for lang in DEBUG_LANGS
             if all(c == ' ' or c in glyphs.get(lang, '') for t in texts for c in t)]
    if not langs:
        return '"Debug Font"'
    return '(({%s})[engine.m_language or ""] and "%s" or "Debug Font")' % (
        ', '.join('["%s"] = true' % lang for lang in langs), style)


DEBUG_IF = '        if BFS_DEBUG or DEBUG_RELEASE_ENABLED then\n'
DEBUG_ENTRY_OLD = (
    DEBUG_IF +
    '            local format =  {"Debug Font", 20.0, pool.get_colorf(0.0, 0.0, 1.0, 1.0)}\n'
    '            local debug_options = util.createButtonWithText(window, "**Debug Options**", format)\n'
    '            debug_options.anchor = {Anchor.Anchor_L, Anchor.Anchor_L, pool.get_v3f(0.0, -50.0, 1.0)}\n'
    '\n'
    '            -- Quit the game\n'
    '            debug_options.on_release = function(owner)\n')


DEBUG_LABEL = 'DEBUG'  # the Options entry's label (English in every language)


def debug_entry(mod):
    """Options: the DEBUG plate instead of Backflip's blue text button.
    Plate and text format are those of the Legal button, so DEBUG, Legal and MODS look alike:
    the serif font in every Latin language, Debug Font in ko, ja and zh."""
    tag = debug_tag(mod)
    return Sub(DEBUG_ENTRY_OLD,
        '        if aodd_mod_on("%s") then %s: was BFS_DEBUG or DEBUG_RELEASE_ENABLED (Backflip\'s debug menu);\n' % (mod, tag) +
        '            %s: aodd_mod_on: its switch on the Mods page (mods-menu), read when Options opens\n' % tag +
        '            %s: BUTTON GRAPHIC: the empty plate of the Legal button.\n' % tag +
        '            -- Another entry of assets.textures (menu/assets.lua) changes it\n'
        '            local aodd_debug_texture = assets.textures.legal_button\n'
        '            local aodd_debug_label = "%s" -- set to nil for a graphic with its own lettering\n' % DEBUG_LABEL +
        '            local debug_options\n'
        '            if aodd_debug_label then\n'
        '                local label_text = lstring("stat")\n'
        '                label_text:arg(1, aodd_debug_label)\n'
        '                -- the text format of the Legal button; its font file has no Latin letters in ko, ja and zh: Debug Font\n'
        '                local format = {%s, 18.0, colorf(1.0, 1.0, 1.0, 1.0), 75.0, TextAlign.Center, 0.0, 5.0}\n'
        % debug_style('Gothic_Large', [DEBUG_LABEL], DEBUG_SERIF_FILE) +
        '                debug_options = util.createButtonWithTextAndTexture(window, label_text, format, aodd_debug_texture)\n'
        '            else\n'
        '                debug_options = util.createButtonWithTexture(window, aodd_debug_texture)\n'
        '            end\n'
        '            -- under Legal, the gap between the two as wide as the gap between Legal and MODS (mods-menu)\n'
        '            debug_options.anchor = {Anchor.Anchor_L, Anchor.Anchor_L, pool.get_v3f(0.0, -53.5, 1.0)}\n'
        '            if aodd_mod_on("polished-look") then -- the last of the column LEGAL, MODS, DEBUG below MUSIC (mods-menu)\n'
        '                debug_options.anchor = {Anchor.Anchor_L, Anchor.Anchor_L, pool.get_v3f(1.65, -66.0, 1.0)}\n'
        '            end\n'
        '\n'
        '            -- Quit the game\n'
        '            debug_options.on_release = function(owner)\n'
        '                assets.playSound(assets.sounds.button_click_wav) %s\n' % tag)


def debug_back_key(mod):
    """debugoptionsmenu.lua: the Android Back key leaves the menu (Backflip's menu ignores it)."""
    return Sub('function LuaDebugOptionsMenuGame:unloadAssets()\n\tResources.get():unload(self.m_asset_group)\nend',
        'function LuaDebugOptionsMenuGame:unloadAssets()\n\tResources.get():unload(self.m_asset_group)\nend\n'
        '\n'
        '%s: the Android Back key leaves the debug menu (same handler as optionsmenu.lua;\n' % debug_tag(mod) +
        '-- the menu has its own BACK button, which does the same)\n'
        'function LuaDebugOptionsMenuGame:onInputEvents(game, events)\n'
        '\tif engine.platform.device == "android" then\n'
        '\t\tfor event in events:all() do\n'
        '\t\t\tlocal e = AndroidEvent.fast_cast( event )\n'
        '\t\t\tif e and e.type == AndroidEvent.AndroidEvent_BackButton then\n'
        '\t\t\t\tchunks.assets.playSound(chunks.assets.sounds.button_click_wav) -- not the alias: unused in 1.1.1 here\n'
        '\t\t\t\tengine:goToPreviousGame()\n'
        '\t\t\tend\n'
        '\t\tend\n'
        '\tend\n'
        'end')


DEBUG_SPAWNER = 'spawn = chunks.class.spawner( Window, LuaDebugOptionsMenuWindow )\n'
DEBUG_WINDOW_SIZE = '\twindow.size = constants.main_menu_camera.window.world_size\n'


def debug_frame(mod):
    """debugoptionsmenuwindow.lua: the menu's window (every button is anchored to it) is the menu world,
    but at most as wide as the castle art behind it (568 x 320), centred. Only plain `aspect` makes the
    menu world wider than the art (display aspect); without an aspect mod it is 480 x 320."""
    tag = debug_tag(mod)
    return [
        Sub(DEBUG_SPAWNER, DEBUG_SPAWNER + '\n' + lua_tabs(
            '%s: the layout area. The menu world is 480 x 320 without an aspect mod, 568.9 x 320\n' % tag +
            '-- with aspect-16x9 / aspect-hybrid and as wide as the display with aspect; the castle art behind the\n'
            '-- menu is 568 x 320 (assets.lua), centred. The window keeps every button on the art.\n'
            'local function aodd_debug_frame(world_size)\n'
            '    return v2f(math.min(world_size.x, assets.textures.castle_front_background.size.x), world_size.y)\n'
            'end\n')),
        Sub(DEBUG_WINDOW_SIZE,
            '\twindow.size = aodd_debug_frame(constants.main_menu_camera.window.world_size) '
            '%s: was the whole menu world\n' % tag),
    ]


# The Debug Font has no "*": Backflip's "**Debug Options**" and "***RESET ALL DATA***" drew without their stars, so
# debug-menu writes the texts without them; without the mod the scripts stay 1.1.1.
RESET_ALL_OLD = '\t\tlocal button = util.createButtonWithText(window, "***RESET ALL DATA***", format)\n'


def reset_all_text(mod):
    return Sub(RESET_ALL_OLD, '\t\tlocal button = util.createButtonWithText(window, "RESET ALL DATA", format) '
               '%s: was "***RESET ALL DATA***" (the Debug Font has no *)\n' % debug_tag(mod))


DEBUG_WINDOW_FIXES = debug_frame('debug-menu') + [
    # Endless Wave: its top was 300 below the top of a 320 high menu, so most of it was off screen
    # on every display. 250 is the free slot of Backflip's commented-out "Resources" button.
    Sub('        button.anchor = {Anchor.Anchor_TR, Anchor.Anchor_TR, pool.get_v3f(-20.0, -300.0, 1.0)}\n',
        '        button.anchor = {Anchor.Anchor_TR, Anchor.Anchor_TR, pool.get_v3f(-20.0, -250.0, 1.0)} '
        '%s: was -300.0 (the button ran off the bottom of the menu)\n' % debug_tag('debug-menu')),
    # Wave stepper: the "-" button hangs left of the "Wave N" label, which sat 30 from the left edge,
    # less than the button is wide (about 52), so the button was cut by the left edge.
    Sub('\t\tdec_wave_button.anchor = {Anchor.Anchor_TR, Anchor.Anchor_TL, pool.get_v3f(-5.0, 0.0, 2.0)}\n',
        '\t\tdec_wave_button.anchor = {Anchor.Anchor_TR, Anchor.Anchor_TL, pool.get_v3f(-5.0, 0.0, 2.0)}\n'
        '\t\t%s: the label moves right so that the "-" button left of it stays on screen (was 30)\n' % debug_tag('debug-menu') +
        '\t\tself.m_current_wave_label.anchor = {Anchor.Anchor_L, Anchor.Anchor_L, pool.get_v3f(dec_wave_button.size.x + 10.0, 0.0, 2.0)}\n'),
    reset_all_text('debug-menu'),
]

# The look with polished-look: two functions at the end of the file, called in place of Backflip's created() and updateUI().
# The actions (on_release bodies) are Backflip's, unchanged; every option also plays the button click.
# Text styles: the shipped fonts are subsets with a pre-rendered glyph list per style
# (the styles file). "Georgia Bold" is the same Droid Serif Bold as "Gothic" and lists
# every character these labels need in English (Gothic has no F, V, W, digits or ":"); "Gothic_Large" has all
# letters of DEBUG OPTIONS in English. Droid Serif has no "+", so the stepper signs use "Debug Font" (Roboto Bold).
# Other languages (debug_style): the option and WAVE labels are one group, all Georgia Bold or all Debug Font, so
# the plates look alike: Georgia Bold has every letter of every option only in en (fr, it, pt have no W or Y,
# de no Y, es no F, K, W, Y; ko, ja, zh hardly any Latin). The title is Gothic_Large in en, it, es, pt (fr and de
# have no G). Everything else is Debug Font. STYLED_SERIF_TEXTS: every text drawn in that group.
STYLED_SERIF_TEXTS = ['UPGRADE UNITS', 'PLAY NOW', 'GOD MODE', 'ENDLESS WAVE', 'IRON FIST', 'CHAINSAW',
                      'WAVE 0123456789', 'CRASH', 'RESET ALL DATA']
STYLED_TITLE = 'DEBUG OPTIONS'
DEBUG_POLISHED = lua_tabs(
    '\n%s the look with polished-look: the same buttons and actions with the game\'s\n' % (debug_tag('debug-menu') + ':') +
    '-- own art: each option on the plate of MUSIC and SOUND, labels in Droid Serif Bold (the Gothic look) white\n'
    '-- with a black shadow, three columns centred on the castle art (window: aodd_debug_frame). A check mark as\n'
    '-- in Options shows what is on or unlocked.\n'
    'function LuaDebugOptionsMenuWindow:aoddCreatePolished(window)\n'
    '    window.hidden = true\n'
    '    window.size = aodd_debug_frame(constants.main_menu_camera.window.world_size)\n'
    '\n'
    '    -- PLATE GRAPHICS: the plate of every option, and the one of "-" and "+". Each is drawn at the size given\n'
    '    -- here whatever its pixel size.\n'
    '    local aodd_plate, aodd_plate_w, aodd_plate_h = assets.textures.music_button_locale, 144.0, 52.5\n'
    '    local aodd_step_plate, aodd_step_w, aodd_step_h = assets.textures.blank_button_locale, 71.7, 38.7\n'
    '    -- Text styles: Droid Serif where the language\'s pre-rendered set of the style has every letter of these\n'
    '    -- English labels, else Debug Font (Roboto Bold, A-Z in every language); the option and WAVE labels all alike.\n'
    '    local aodd_label_style = %s\n' % debug_style('Georgia Bold', STYLED_SERIF_TEXTS) +
    '    local aodd_title_style = %s\n' % debug_style('Gothic_Large', [STYLED_TITLE]) +
    '\n'
    '    -- Grid: three columns and four rows (offsets from the centre of the window, y up). The outer plates end 219\n'
    '    -- units from the centre, so they fit the menu of 480 units. The last row is apart: it does harm.\n'
    '    local col = 147.0\n'
    '    local row1, row2, row3, row4 = 84.0, 31.0, -24.0, -120.0\n'
    '\n'
    '    local function aodd_text(parent, text, style, height, max_width, align)\n'
    '        local label = parent:spawn(Text())\n'
    '        local label_text = lstring("stat")\n'
    '        label_text:arg(1, text)\n'
    '        label.text = label_text\n'
    '        label.style = style\n'
    '        label.options = {height = height, font_color = pool.get_colorf(1.0, 1.0, 1.0, 1.0), max_width = max_width, align = align}\n'
    '        label.fx = {drop_shadow = true, shadow_color = colorf( 0, 0, 0, 1.0 ), shadow_offset = v3f( 2, -2, 0), shadow_blur_amount = 100000}\n'
    '        return label\n'
    '    end\n'
    '\n'
    '    local function aodd_button(texture, w, h, x, y, text, style, height, max_width, on_release)\n'
    '        local button = util.createButtonWithTexture(window, texture)\n'
    '        button.size = v2f(w, h)\n'
    '        button.anchor = {Anchor.Anchor_C, Anchor.Anchor_C, pool.get_v3f(x, y, 1.0)}\n'
    '        local label = aodd_text(button, text, style, height, max_width, TextAlign.Center)\n'
    '        label.anchor = {Anchor.Anchor_C, Anchor.Anchor_C, pool.get_v3f(0.0, 2.4, 0.1)}\n'
    '        button.on_release = function(owner)\n'
    '            assets.playSound(assets.sounds.button_click_wav)\n'
    '            on_release()\n'
    '        end\n'
    '        return button, label\n'
    '    end\n'
    '\n'
    '    local function aodd_option(text, x, y, on_release)\n'
    '        return aodd_button(aodd_plate, aodd_plate_w, aodd_plate_h, x, y, text, aodd_label_style, 17.0, 110.0, on_release)\n'
    '    end\n'
    '\n'
    '    -- An option with a state: the check mark of MUSIC and SOUND, which aoddUpdatePolished shows and hides.\n'
    '    local function aodd_switch(text, x, y, on_release)\n'
    '        local button, label = aodd_button(aodd_plate, aodd_plate_w, aodd_plate_h, x, y, text, aodd_label_style, 17.0, 86.0, on_release)\n'
    '        label.anchor = {Anchor.Anchor_C, Anchor.Anchor_C, pool.get_v3f(-15.0, 2.4, 0.1)}\n'
    '        local check_mark = util.createWindowWithTexture(button, assets.textures.check_mark)\n'
    '        check_mark.anchor = {Anchor.Anchor_R, Anchor.Anchor_R, pool.get_v3f(-2.0, 0.0, 1.0)}\n'
    '        return check_mark\n'
    '    end\n'
    '\n'
    '    -- Background\n'
    '    local background = window:spawn(SpriteActor())\n'
    '    assets.setTexture(background , assets.textures.castle_front_background)\n'
    '\n'
    '    -- Title\n'
    '    do\n'
    '        local title = aodd_text(window, "DEBUG OPTIONS", aodd_title_style, 30.0, window.size.x - 100.0, TextAlign.Left)\n'
    '        title.anchor = {Anchor.Anchor_TL, Anchor.Anchor_TL, pool.get_v3f(12.0, -8.0, 2.0)}\n'
    '    end\n'
    '\n'
    '    -- Menu Button (Backflip\'s BACK graphic)\n'
    '    do\n'
    '        local back_button = util.createButtonWithTexture(window, assets.textures.back_button)\n'
    '        back_button.anchor = {Anchor.Anchor_TR, Anchor.Anchor_TR, pool.get_v3f(0.0, 0.0, 1.0)}\n'
    '        back_button.on_release = function(owner)\n'
    '            assets.playSound(assets.sounds.button_click_wav)\n'
    '            engine:goToPreviousGame()\n'
    '        end\n'
    '    end\n'
    '\n'
    '    aodd_option("PLAY NOW", -col, row1, function() engine:spawnMainGame() end)\n'
    '\n'
    '    aodd_option("UPGRADE UNITS", 0.0, row1, function()\n'
    '        engine:spawnUpgradeMenu()\n'
    '    end)\n'
    '\n'
    '    aodd_option("ENDLESS WAVE", col, row1, function()\n'
    '        util.setEndlessModeUnlocked()\n'
    '        UserData.instance():setCurrentWave(51)\n'
    '        engine:spawnUpgradeUnitMenu()\n'
    '    end)\n'
    '\n'
    '    -- Wave stepper: [-] WAVE N [+]\n'
    '    do\n'
    '        self.m_current_wave_label = aodd_text(window, "WAVE", aodd_label_style, 20.0, 76.0, TextAlign.Center)\n'
    '        self.m_current_wave_label.anchor = {Anchor.Anchor_C, Anchor.Anchor_C, pool.get_v3f(0.0, row2 + 3.0, 2.0)}\n'
    '\n'
    '        aodd_button(aodd_step_plate, aodd_step_w, aodd_step_h, -75.0, row2, "-", "Debug Font", 28.0, 40.0, function()\n'
    '            local current_wave = UserData.instance():getCurrentWave()\n'
    '            if current_wave > 1 then\n'
    '                UserData.instance():setCurrentWave(current_wave - 1)\n'
    '                self:updateUI()\n'
    '            end\n'
    '        end)\n'
    '\n'
    '        aodd_button(aodd_step_plate, aodd_step_w, aodd_step_h, 75.0, row2, "+", "Debug Font", 28.0, 40.0, function()\n'
    '            local current_wave = UserData.instance():getCurrentWave()\n'
    '            UserData.instance():setCurrentWave(current_wave + 1)\n'
    '            self:updateUI()\n'
    '        end)\n'
    '    end\n'
    '\n'
    '    self.m_aodd_god_mode_check = aodd_switch("GOD MODE", -col, row3, function()\n'
    '        engine.g_god_mode = not engine.g_god_mode\n'
    '        UserData.instance():setGold( UserData.instance():getGold() + 25000)\n'
    '        self:updateUI()\n'
    '    end)\n'
    '\n'
    '    self.m_aodd_iron_fist_check = aodd_switch("IRON FIST", 0.0, row3, function() UserData.instance():setLocked("iron_fist", not UserData.instance():getLocked("iron_fist")); self:updateUI() end)\n'
    '\n'
    '    self.m_aodd_chainsaw_check = aodd_switch("CHAINSAW", col, row3, function() UserData.instance():setLocked("chainsaw", not UserData.instance():getLocked("chainsaw")); self:updateUI() end)\n'
    '\n'
    '    -- Crash and RESET ALL DATA: Backflip\'s actions, unchanged (no confirmation)\n'
    '    aodd_option("CRASH", -col, row4, function() GameService.get():throwException() end)\n'
    '\n'
    '    aodd_option("RESET ALL DATA", col, row4, function()\n'
    '        engine:resetData()\n'
    '    end)\n'
    '\n'
    '    self:updateUI()\n'
    'end\n'
    '\n'
    'function LuaDebugOptionsMenuWindow:aoddUpdatePolished()\n'
    '    stat_string:arg(1, "WAVE " .. UserData.instance():getCurrentWave())\n'
    '    self.m_current_wave_label.text = stat_string\n'
    '    self.m_aodd_god_mode_check.hidden = not engine.g_god_mode\n'
    '    self.m_aodd_iron_fist_check.hidden = UserData.instance():getLocked("iron_fist")\n'
    '    self.m_aodd_chainsaw_check.hidden = UserData.instance():getLocked("chainsaw")\n'
    'end\n')

for _t in re.findall(r'aodd_(?:option|switch)\("([^"]*)"', DEBUG_POLISHED) + \
        re.findall(r'aodd_text\(window, "([^"]*)"', DEBUG_POLISHED):
    if _t not in STYLED_SERIF_TEXTS + [STYLED_TITLE, 'WAVE']:
        raise GenError('debug-menu: label %r is not in STYLED_SERIF_TEXTS (its style choice)' % _t)

DEBUG_MENU = {
    'optionsmenuwindow.lua': [debug_entry('debug-menu')],
    'debugoptionsmenu.lua': [debug_back_key('debug-menu')],
    'debugoptionsmenuwindow.lua': DEBUG_WINDOW_FIXES + [
        Sub('function LuaDebugOptionsMenuWindow:created(window)\t\t\t\n',
            'function LuaDebugOptionsMenuWindow:created(window)\t\t\t\n'
            '\tself.m_aodd_polished = aodd_mod_on("polished-look") %s: the look, for as long as the menu is open\n'
            '\tif self.m_aodd_polished then\n'
            '\t\tself:aoddCreatePolished(window)\n'
            '\t\treturn\n'
            '\tend\n' % debug_tag('debug-menu')),
        Sub('function LuaDebugOptionsMenuWindow:updateUI()\n',
            'function LuaDebugOptionsMenuWindow:updateUI()\n'
            '\tif self.m_aodd_polished then %s\n'
            '\t\tself:aoddUpdatePolished()\n'
            '\t\treturn\n'
            '\tend\n' % debug_tag('debug-menu')),
        Append(DEBUG_POLISHED),
    ],
}

# --------------------------------------------------------------------------------------------
# Item 8: native-backgrounds (optionsmenuwindow.lua, upgradeunitmenuwindow.lua)
# Why: at first only the background was 3:2 and the window kept the menu width, so the buttons
# anchored to its edges sat on the black strips beside the art.
BG_FIT = (
    '-- aodd v4 mod native-backgrounds: the screen\'s window (its layout area: every button is anchored to it) is\n'
    '-- the 480 x 320 background at its 3:2 shape, centred in the menu world, and the background fills it unstretched.\n'
    '-- The menu world (main_menu_camera) is 480 x 320 up to 3:2 displays, 568.9 x 320 at 16:9 or with\n'
    '-- aspect-16x9 / aspect-hybrid, up to the display aspect with aspect; beside the window it stays black.\n'
    'local function aodd_bg_size(window_size)\n'
    '    local kx = window_size.x / 480.0\n'
    '    local ky = window_size.y / 320.0\n'
    '    local k = math.min(kx, ky)\n'
    '    return v2f(480.0 * k, 320.0 * k)\n'
    'end\n'
    '\n'
)
BG_WINDOW_OLD = '    window.size = constants.main_menu_camera.window.world_size\n'
BG_WINDOW_NEW = ('    window.size = aodd_bg_size(constants.main_menu_camera.window.world_size) '
                 '-- aodd v4 mod native-backgrounds: was the whole menu world (the background is stretched to window.size)\n')
NATIVE_BACKGROUNDS = {
    'optionsmenuwindow.lua': [
        Sub('local DEBUG_RELEASE_ENABLED = false\n',
            'local DEBUG_RELEASE_ENABLED = false\n\n' + BG_FIT.rstrip('\n') + '\n'),
        Sub(BG_WINDOW_OLD, BG_WINDOW_NEW),
    ],
    'upgradeunitmenuwindow.lua': [
        Sub('-- The spawner.\nspawn = chunks.class.spawner( Window, LuaUpgradeUnitMenuWindow )\n',
            '-- The spawner.\nspawn = chunks.class.spawner( Window, LuaUpgradeUnitMenuWindow )\n\n' + BG_FIT.rstrip('\n') + '\n'),
        # constants.widescreen (set by the aspect mods for a menu world >= 16:10) selects the iPhone 5 layout,
        # which needs the 568.9-wide window. aodd_bg_size always gives a 3:2 window, so this screen always takes
        # the original 480 layout: aodd_widescreen is false (not a test of the window's
        # aspect against 16:10 that could never be true), and the mod no longer reads the aspect mods' global.
        Sub(BG_WINDOW_OLD,
            BG_WINDOW_NEW +
            '    local aodd_widescreen = false -- aodd v4 mod native-backgrounds: the window is always 3:2 (aodd_bg_size), '
            'so the original 480 layout, never the iPhone 5 one (constants.widescreen)\n'),
        Sub('pool.get_v3f(constants.widescreen and -100 or -75, 147, 0.5)}\n',
            'pool.get_v3f(aodd_widescreen and -100 or -75, 147, 0.5)} -- aodd v4 mod native-backgrounds: was constants.widescreen\n'),
        Sub('        if constants.widescreen then\n',
            '        if aodd_widescreen then -- aodd v4 mod native-backgrounds: was constants.widescreen\n'),
    ],
}

# --------------------------------------------------------------------------------------------
# Item 2: skip-logos (smali, GameActivity)
GA = 'smali/com/backflipstudios/android/aodd/GameActivity.smali'
GA_CLS = 'Lcom/backflipstudios/android/aodd/GameActivity;'
SKIP_LOGOS = {
    GA: [
        Sub('# direct methods\n.method public constructor <init>()V\n',
            '# static fields\n'
            '# aodd v4 mod skip-logos: 0 = not decided yet, 1 = show the logos (first launch), 2 = skip them\n'
            '.field private static aoddLogoState:I\n'
            '\n\n'
            '# direct methods\n'
            '# aodd v4 mod skip-logos: the MGM and Backflip splash logos (3 s each, before the engine even starts)\n'
            '# show on the first launch only (flag file aodd_skip_logos in getFilesDir(): Armbat keeps SharedPreferences\n'
            '# in its private storage, a file in the guest files folder can be reset by deleting it). Later launches get\n'
            '# a one-entry black splash with a 1 ms delay: the splash path still runs (so onApplicationLaunch is still\n'
            '# sent, as in the original), but there is no image-change runnable that could race the 1 ms timer.\n'
            '.method private aoddSkipLogos()Z\n'
            '    .locals 4\n'
            '\n'
            '    sget v0, ' + GA_CLS + '->aoddLogoState:I\n'
            '\n'
            '    if-nez v0, :cond_decided\n'
            '\n'
            '    invoke-virtual {p0}, ' + GA_CLS + '->getFilesDir()Ljava/io/File;\n'
            '\n'
            '    move-result-object v1\n'
            '\n'
            '    new-instance v2, Ljava/io/File;\n'
            '\n'
            '    const-string v3, "aodd_skip_logos"\n'
            '\n'
            '    invoke-direct {v2, v1, v3}, Ljava/io/File;-><init>(Ljava/io/File;Ljava/lang/String;)V\n'
            '\n'
            '    invoke-virtual {v2}, Ljava/io/File;->exists()Z\n'
            '\n'
            '    move-result v3\n'
            '\n'
            '    if-eqz v3, :cond_first\n'
            '\n'
            '    const/4 v0, 0x2\n'
            '\n'
            '    goto :goto_store\n'
            '\n'
            '    :cond_first\n'
            '    const/4 v0, 0x1\n'
            '\n'
            '    :try_start_0\n'
            '    invoke-virtual {v2}, Ljava/io/File;->createNewFile()Z\n'
            '    :try_end_0\n'
            '    .catch Ljava/lang/Exception; {:try_start_0 .. :try_end_0} :catch_0\n'
            '\n'
            '    :goto_store\n'
            '    sput v0, ' + GA_CLS + '->aoddLogoState:I\n'
            '\n'
            '    :cond_decided\n'
            '    const/4 v1, 0x2\n'
            '\n'
            '    if-ne v0, v1, :cond_show\n'
            '\n'
            '    const/4 v0, 0x1\n'
            '\n'
            '    return v0\n'
            '\n'
            '    :cond_show\n'
            '    const/4 v0, 0x0\n'
            '\n'
            '    return v0\n'
            '\n'
            '    # no flag file: the logos will show at every start, so say why in the log\n'
            '    :catch_0\n'
            '    move-exception v1\n'
            '\n'
            '    const-string v2, "aodd"\n'
            '\n'
            '    const-string v3, "skip-logos: the flag file could not be written, the logos stay"\n'
            '\n'
            '    invoke-static {v2, v3, v1}, Landroid/util/Log;->w(Ljava/lang/String;Ljava/lang/String;Ljava/lang/Throwable;)I\n'
            '\n'
            '    goto :goto_store\n'
            '.end method\n'
            '\n'
            '.method public constructor <init>()V\n'),
        Sub('    .line 34\n    const/16 v0, 0xbb8\n\n    return v0\n',
            '    .line 34\n'
            '    invoke-direct {p0}, ' + GA_CLS + '->aoddSkipLogos()Z\n'
            '\n'
            '    move-result v0\n'
            '\n'
            '    if-eqz v0, :cond_0\n'
            '\n'
            '    const/4 v0, 0x1\n'
            '\n'
            '    return v0\n'
            '\n'
            '    :cond_0\n'
            '    const/16 v0, 0xbb8\n'
            '\n'
            '    return v0\n'),
        Sub('    .line 28\n    const/4 v0, 0x2\n\n    new-array v0, v0, [I\n',
            '    .line 28\n'
            '    invoke-direct {p0}, ' + GA_CLS + '->aoddSkipLogos()Z\n'
            '\n'
            '    move-result v0\n'
            '\n'
            '    if-eqz v0, :cond_0\n'
            '\n'
            '    const/4 v0, 0x1\n'
            '\n'
            '    new-array v0, v0, [I\n'
            '\n'
            '    fill-array-data v0, :array_1\n'
            '\n'
            '    return-object v0\n'
            '\n'
            '    :cond_0\n'
            '    const/4 v0, 0x2\n\n    new-array v0, v0, [I\n'),
        Sub('        0x7f02004c\n    .end array-data\n',
            '        0x7f02004c\n    .end array-data\n'
            '\n'
            '    # aodd v4 mod skip-logos: android.R.color.black (one black splash entry instead of the two logos)\n'
            '    :array_1\n'
            '    .array-data 4\n'
            '        0x0106000c\n'
            '    .end array-data\n'),
    ],
}

# --------------------------------------------------------------------------------------------
# Item 3: touch-first (smali, BFSEngine.onDrawFrame)
EN = 'smali/com/backflipstudios/bf_core/application/BFSEngine.smali'
EN_CLS = 'Lcom/backflipstudios/bf_core/application/BFSEngine;'


def drain_method():
    c = EN_CLS
    ev = 'Lcom/backflipstudios/bf_core/application/BFSEngine$Event;'
    te = 'Lcom/backflipstudios/bf_core/application/BFSEngine$TouchEvent;'
    ke = 'Lcom/backflipstudios/bf_core/application/BFSEngine$KeyEvent;'
    we = 'Lcom/backflipstudios/bf_core/application/BFSEngine$WindowEvent;'
    nb = 'Lcom/backflipstudios/bf_core/jni/NativeBridge;'
    return (
        '# aodd v4 mod touch-first: the same event loop as the end of onDrawFrame, called just before\n'
        '# nativeUpdate, so a touch reaches the engine in the frame it arrives instead of the next one.\n'
        '# The original loop after nativeUpdate stays (it delivers events that arrive during the update).\n'
        '# Lock order m_lifeLock then m_eventLock already exists (onDrawFrame -> clearInputEvents).\n'
        '.method private aoddDrainEvents()V\n'
        '    .locals 15\n'
        '\n'
        '    const/4 v14, 0x1\n'
        '\n'
        '    iget-object v12, p0, ' + c + '->m_eventLock:Ljava/lang/Object;\n'
        '\n'
        '    monitor-enter v12\n'
        '\n'
        '    :try_start_0\n'
        '    iget-object v2, p0, ' + c + '->m_events:Ljava/util/ArrayList;\n'
        '\n'
        '    invoke-virtual {v2}, Ljava/util/ArrayList;->iterator()Ljava/util/Iterator;\n'
        '\n'
        '    move-result-object v13\n'
        '\n'
        '    :goto_0\n'
        '    invoke-interface {v13}, Ljava/util/Iterator;->hasNext()Z\n'
        '\n'
        '    move-result v2\n'
        '\n'
        '    if-eqz v2, :cond_done\n'
        '\n'
        '    invoke-interface {v13}, Ljava/util/Iterator;->next()Ljava/lang/Object;\n'
        '\n'
        '    move-result-object v8\n'
        '\n'
        '    check-cast v8, ' + ev + '\n'
        '\n'
        '    iget v2, v8, ' + ev + '->m_eventType:I\n'
        '\n'
        '    if-nez v2, :cond_not_touch\n'
        '\n'
        '    move-object v10, v8\n'
        '\n'
        '    check-cast v10, ' + te + '\n'
        '\n'
        '    iget v2, v10, ' + te + '->m_touchType:I\n'
        '\n'
        '    iget v3, v10, ' + te + '->m_touchID:I\n'
        '\n'
        '    iget v4, v10, ' + te + '->m_touchX:F\n'
        '\n'
        '    iget v5, v10, ' + te + '->m_touchY:F\n'
        '\n'
        '    iget-wide v6, v10, ' + te + '->m_dt:J\n'
        '\n'
        '    invoke-static/range {v2 .. v7}, ' + nb + '->nativeOnTouchEvent(IIFFJ)V\n'
        '\n'
        '    goto :goto_0\n'
        '\n'
        '    :cond_not_touch\n'
        '    if-ne v2, v14, :cond_not_key\n'
        '\n'
        '    move-object v9, v8\n'
        '\n'
        '    check-cast v9, ' + ke + '\n'
        '\n'
        '    iget v2, v9, ' + ke + '->m_keyType:I\n'
        '\n'
        '    iget v3, v9, ' + ke + '->m_keyCode:I\n'
        '\n'
        '    iget-wide v4, v9, ' + ke + '->m_dt:J\n'
        '\n'
        '    invoke-static {v2, v3, v4, v5}, ' + nb + '->nativeOnKeyEvent(IIJ)V\n'
        '\n'
        '    goto :goto_0\n'
        '\n'
        '    :cond_not_key\n'
        '    const/4 v3, 0x2\n'
        '\n'
        '    if-ne v2, v3, :goto_0\n'
        '\n'
        '    move-object v11, v8\n'
        '\n'
        '    check-cast v11, ' + we + '\n'
        '\n'
        '    iget-boolean v2, v11, ' + we + '->m_hasFocus:Z\n'
        '\n'
        '    invoke-static {v2}, ' + nb + '->nativeOnWindowEvent(Z)V\n'
        '\n'
        '    goto :goto_0\n'
        '\n'
        '    :cond_done\n'
        '    iget-object v2, p0, ' + c + '->m_events:Ljava/util/ArrayList;\n'
        '\n'
        '    invoke-virtual {v2}, Ljava/util/ArrayList;->clear()V\n'
        '\n'
        '    monitor-exit v12\n'
        '    :try_end_0\n'
        '    .catchall {:try_start_0 .. :try_end_0} :catchall_0\n'
        '\n'
        '    return-void\n'
        '\n'
        '    :catchall_0\n'
        '    move-exception v2\n'
        '\n'
        '    :try_start_1\n'
        '    monitor-exit v12\n'
        '    :try_end_1\n'
        '    .catchall {:try_start_1 .. :try_end_1} :catchall_0\n'
        '\n'
        '    throw v2\n'
        '.end method\n'
        '\n')


TOUCH_FIRST = {
    EN: [
        Sub('\n# virtual methods\n.method public detachGameView()V\n',
            '\n' + drain_method() + '\n# virtual methods\n.method public detachGameView()V\n'),
        Sub('    .line 233\n    :cond_2\n    invoke-static {}, Lcom/backflipstudios/bf_core/jni/NativeBridge;->nativeUpdate()V\n',
            '    .line 233\n    :cond_2\n'
            '    invoke-direct {p0}, ' + EN_CLS + '->aoddDrainEvents()V\n'
            '\n'
            '    invoke-static {}, Lcom/backflipstudios/bf_core/jni/NativeBridge;->nativeUpdate()V\n'),
    ],
}

# --------------------------------------------------------------------------------------------
# Item 9: ios-intro-video is a file swap only (patches/files/ios-intro-video.swap). Its smali
# part gave the cached copy of patch v3's aoddResolveVideo its own name; profile v4.2 no longer has that helper
# (patches/base/v4.2.diff: Armbat 0.2.1 and newer play the android.resource:// URI, so the swapped raw resource
# plays directly and there is no cache to keep apart).
VA = 'smali/com/backflipstudios/bf_ui/VideoActivity.smali'

# --------------------------------------------------------------------------------------------
# video-black-bars (VideoActivity, default on). Under Armbat the guest's activity theme
# (Theme.NoTitleBar.Fullscreen, black window) is not applied: the guest's views are drawn into
# Armbat's GuestActivity window, whose theme Theme.Armbat.Guest has windowBackground #0a0b0c. The
# intro VideoView keeps the video's 3:2 shape and the RelativeLayout around it is transparent, so
# that dark grey shows as the side bars. The mod paints the layout opaque black (0xff000000). A view
# call, not getWindow().setBackgroundDrawable: under Armbat the window belongs to the host.
VIDEO_BLACK_BARS = {
    VA: [
        Sub('    invoke-direct {v1, p0}, Landroid/widget/RelativeLayout;-><init>(Landroid/content/Context;)V\n',
            '    invoke-direct {v1, p0}, Landroid/widget/RelativeLayout;-><init>(Landroid/content/Context;)V\n'
            '\n'
            '    # aodd v4 mod video-black-bars: opaque black behind the video (Armbat\'s window is #0a0b0c)\n'
            '    const/high16 v6, -0x1000000\n'
            '\n'
            '    invoke-virtual {v1, v6}, Landroid/widget/RelativeLayout;->setBackgroundColor(I)V\n'),
    ],
}

# --------------------------------------------------------------------------------------------
# page-back (WebViewActivity, the Legal and Privacy pages; default on). The class has no Back handling of its own:
# it relied on Activity.onKeyUp calling onBackPressed. Android 16 no longer does that for an app that targets 36,
# and under Armbat the game's activities carry Armbat's target, so the page never closed. The mod closes it itself.
# Armbat can deliver one press of Back twice, up to 0.4 s apart (key down and key up); the second one must still
# find the page, or it goes to the game and closes Options. So the page ends 450 ms after the last Back.
# finish() is the normal end: the game gets its onActivityResult and the Lua callback of showWebView runs.
WV = 'smali/com/backflipstudios/bf_ui/WebViewActivity.smali'
PAGE_BACK = {
    WV: [
        Sub('.source "WebViewActivity.java"\n',
            '.source "WebViewActivity.java"\n'
            '\n'
            '# interfaces\n'
            '.implements Ljava/lang/Runnable;\n'),
        Sub('\n# virtual methods\n.method protected onCreate(Landroid/os/Bundle;)V\n',
            '\n# virtual methods\n'
            '''# aodd v4 mod page-back: Back closes the page, also where Android does not do it by itself
.method public dispatchKeyEvent(Landroid/view/KeyEvent;)Z
    .locals 2
    invoke-virtual {p1}, Landroid/view/KeyEvent;->getKeyCode()I
    move-result v0
    const/4 v1, 0x4
    if-eq v0, v1, :cond_back
    invoke-super {p0, p1}, Landroid/app/Activity;->dispatchKeyEvent(Landroid/view/KeyEvent;)Z
    move-result v0
    return v0
    :cond_back
    invoke-virtual {p1}, Landroid/view/KeyEvent;->getAction()I
    move-result v0
    const/4 v1, 0x1
    if-ne v0, v1, :cond_done
    invoke-virtual {p1}, Landroid/view/KeyEvent;->isCanceled()Z
    move-result v0
    if-nez v0, :cond_done
    invoke-virtual {p0}, Lcom/backflipstudios/bf_ui/WebViewActivity;->onBackPressed()V
    :cond_done
    const/4 v0, 0x1
    return v0
.end method

# 450 ms after the last Back: one press can arrive twice, and the second must not reach the game
.method public onBackPressed()V
    .locals 3
    invoke-virtual {p0}, Lcom/backflipstudios/bf_ui/WebViewActivity;->getWindow()Landroid/view/Window;
    move-result-object v0
    invoke-virtual {v0}, Landroid/view/Window;->getDecorView()Landroid/view/View;
    move-result-object v0
    invoke-virtual {v0, p0}, Landroid/view/View;->removeCallbacks(Ljava/lang/Runnable;)Z
    const-wide/16 v1, 0x1c2
    invoke-virtual {v0, p0, v1, v2}, Landroid/view/View;->postDelayed(Ljava/lang/Runnable;J)Z
    return-void
.end method

.method public run()V
    .locals 0
    invoke-virtual {p0}, Lcom/backflipstudios/bf_ui/WebViewActivity;->finish()V
    return-void
.end method

# not while another app is in front: the end of the page starts the game again, with its sound
.method protected onPause()V
    .locals 1
    invoke-virtual {p0}, Lcom/backflipstudios/bf_ui/WebViewActivity;->getWindow()Landroid/view/Window;
    move-result-object v0
    invoke-virtual {v0}, Landroid/view/Window;->getDecorView()Landroid/view/View;
    move-result-object v0
    invoke-virtual {v0, p0}, Landroid/view/View;->removeCallbacks(Ljava/lang/Runnable;)Z
    invoke-super {p0}, Landroid/app/Activity;->onPause()V
    return-void
.end method
'''
            '\n.method protected onCreate(Landroid/os/Bundle;)V\n'),
    ],
}

LUA_MODS = {'hide-dead-links': HIDE_DEAD_LINKS, 'legal-capitals': LEGAL_CAPITALS,
            'offline-legal': OFFLINE_LEGAL, 'privacy-button': PRIVACY_BUTTON,
            'debug-menu': DEBUG_MENU, 'native-backgrounds': NATIVE_BACKGROUNDS}
# all against the plain decode: the v4.2 base diff leaves VideoActivity as the original has it
SMALI_MODS = {'skip-logos': SKIP_LOGOS, 'touch-first': TOUCH_FIRST, 'video-black-bars': VIDEO_BLACK_BARS,
              'page-back': PAGE_BACK}


def main(argv):
    if len(argv) != 5:
        sys.exit(__doc__)
    lua, dec, patches, work = argv[1:5]
    try:
        jobs = [(LUA_MODS, lua, 'lua')] + ([] if dec == '-' else [(SMALI_MODS, dec, 'smali')])
        for mods, src_root, kind in jobs:
            for mod, files in mods.items():
                print('wrote', write_diff(mod, files, src_root, os.path.join(patches, kind), work))
    except GenError as e:
        sys.exit(str(e))


if __name__ == '__main__':
    main(sys.argv)
