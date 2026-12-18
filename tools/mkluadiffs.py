"""Maintained source of the store, aspect, tower-top, loading-bars and text-fit Lua mods and of the Lua part of msaa
(patches/lua/*.diff except the backlog mods, which are in mkbacklogdiffs.py). Each mod is a list of counted substitutions on the pristine
lua-1.1.1 sources (tools/aodd_gen.py); the diff is `diff -ru` with a/ b/ labels. Edit a mod here and
regenerate; do not edit the .diff files by hand.

Usage: mkluadiffs.py LUA_SRC_DIR OUT_DIR WORK_DIR
  LUA_SRC_DIR  the unpatched scripts of 1.1.1 under their short names
  OUT_DIR      patches/lua
  WORK_DIR     scratch folder (a/ b/ trees per mod, replaced on each run)
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aodd_gen import Append, GenError, Region, Replace, Sub, write_diff
from aodd_try import SAFE_CALL

TAG = '-- aodd v4 mod %s:'

# --------------------------------------------------------------------------------------------
# free-coins. No log line: the game's Lua print is the stock luaB_print (libgame fputs to stdout), and
# Android discards a native stdout, so it reached neither logcat nor the Armbat log; Lua has no other
# logger (the native log calls are analytics bindings, stubbed offline).
IAP_APPEND = '''
--| aodd v4 mod free-coins |--
-- Offline build: Google billing is never contacted. Each tap on a coin-store tier grants that
-- tier's gold (the amount on the button, coinstore.lua m_iaps) locally, as ordinary gold: the same
-- call as wave rewards (maingame.lua awardGoldForWave) and the debug menu's God Mode, so the native
-- setGold raises total_gold as for earned gold. Not booked as GoldFromIAP: Options "Reset Game"
-- keeps GoldFromIAP (paid gold), and free gold is cleared by a reset like earned gold (the store
-- gives it again). The store's success callback is deferred one action tick on the store window so
-- the original close-store and coin roll-up animation plays.
function offlinePurchase(gold, owner, success_callback)
    local ud = UserData.instance()
    ud:setGold(ud:getGold() + gold)
    owner:addAction(LuaAction(0.1, function(inner) success_callback() end))
end
'''

# --------------------------------------------------------------------------------------------
# aspect, aspect-16x9, aspect-hybrid: one header and one edit list, parametrized by the width cap
# of the battle camera (game_camera) and of the menu camera (main_menu_camera).
CONST = 'constants_yvkcw7pgvacbf5hgc4w2itjprkbqu2h7.lua'
SCREEN = 'local screen_size = DeviceInfo.get():query( "display.size" ) \n'
WORLD = '\t\tworld_size      = v2f( 480.0, 320.0 ),\n'
VPO = '\t\tviewport_offset = v2f( 0.0, 0.0 ),\n'
VPS = '\t\tviewport_size   = v2f( screen_size ),\n'
CAP_16X9 = '16.0 / 9.0'   # 568.9 units wide: the iPhone 5 layout Backflip shipped

ASPECT_INTRO = {
    'aspect': (
        'the world is 320 units high and as wide as the display aspect needs\n'
        '-- (at least the original 480), so nothing is stretched. Wider than 16:9 shows more battlefield;\n'
        '-- maingame.lua clamps the camera so the far right never leaves the background.\n'),
    'aspect-16x9': (
        'the world is 320 units high and as wide as the display, but at most\n'
        '-- 16:9 (568.9 units, the iPhone 5 layout Backflip shipped). A wider display gets black side bars.\n'
        '-- Displays narrower than 3:2 keep the original 480 x 320 full-screen stretch.\n'),
    'aspect-hybrid': (
        'battle (game_camera) is 320 units high and as wide as the display\n'
        '-- (more battlefield, no stretch; maingame.lua clamps the camera at the original right limit). Menus\n'
        '-- (main_menu_camera) are at most 16:9 (568.9 units, the iPhone 5 layout) with black side bars,\n'
        '-- so the 16:9 menu art is shown whole. Displays narrower than 3:2 keep the original 480 x 320.\n'),
}


def world_expr(cap):
    if cap is None:
        return 'math.max( 480.0, 320.0 * aodd_aspect )'
    return 'math.max( 480.0, math.min( 320.0 * aodd_aspect, 320.0 * %s ) )' % cap


def aspect_head(mod, game_cap, menu_cap):
    """Lua inserted after the screen_size line of the constants file: the world of each camera (320
    units high; capped at the given aspect, None = as wide as the display), a centred viewport for a
    capped camera, the widescreen flag and the menu art cover."""
    tag = TAG % mod
    s = SCREEN + '\n' + tag + ' ' + ASPECT_INTRO[mod]
    s += ('local aodd_aspect = screen_size.x / screen_size.y\n'
          'local aodd_game_world = v2f( %s, 320.0 )\n'
          'local aodd_menu_world = v2f( %s, 320.0 )\n') % (world_expr(game_cap), world_expr(menu_cap))
    capped = [cam for cam, cap in (('game', game_cap), ('menu', menu_cap)) if cap is not None]
    if capped:
        s += ('-- a capped world narrower than the display is drawn into a centred viewport, with black side bars\n'
              '-- (touch mapping honours viewport_offset and viewport_size)\n'
              'local function aodd_viewport( world )\n'
              '\tlocal w = math.min( screen_size.x, math.floor( screen_size.y * world.x / 320.0 + 0.5 ) )\n'
              '\treturn v2f( math.floor( ( screen_size.x - w ) / 2.0 ), 0.0 ), v2f( w, screen_size.y )\n'
              'end\n')
        for cam in capped:
            s += 'local aodd_%s_viewport_offset, aodd_%s_viewport_size = aodd_viewport( aodd_%s_world )\n' % (cam, cam, cam)
    s += ('-- only the upgrade screen (a menu) reads widescreen: it centres the scroll region (the iPhone 5\n'
          '-- layout; native-backgrounds ignores it, its 3:2 window keeps the 480 layout). No upper limit: the\n'
          '-- retina file\'s "<= 2:1" would put a wider menu back in the 3:2 layout.\n'
          'widescreen = ( aodd_menu_world.x / 320.0 ) >= ( 16.0 / 10.0 )\n')
    s += ('\n' + SAFE_CALL + '\n' + tag + ' the main menu castle art is 16:9 (568 x 320 units); cover wider worlds\n'
          '-- with it (scaled up, centred vertically, top and bottom cropped) instead of a strip.\n'
          '-- The 16:9 menu world is 568.9 units, so there too: the select screens fix the art to the left edge\n'
          '-- and their window is white, which showed as a white line on the right.\n'
          '-- 1.775 (art width / height) and 0.473 x 0.54 (mask size / art size) are the factors of\n'
          '-- castle_front_background and castle_front_mask in assets.lua:168-169.\n'
          '-- In a safe call: engine.lua spawnMainMenu calls this just before it spawns the main menu, so an error\n'
          '-- here would leave a black screen; on an error the art keeps its 16:9 size.\n'
          'function main_menu_overrides()\n'
          '\taodd_try( "' + mod + '", function()\n'
          '\t\tlocal assets = engine.instance.chunks.assets\n'
          '\t\tlocal k = math.max( 1.0, aodd_menu_world.x / ( 320.0 * 1.775 ) )\n'
          '\t\tassets.textures.castle_front_background.size = v2f( 320.0 * 1.775 * k, 320.0 * k )\n'
          '\t\tassets.textures.castle_front_mask.size = v2f( 320.0 * 1.775 * k * 0.473, 320.0 * k * 0.54 )\n'
          '\tend )\n'
          'end\n')
    return s


def camera_edit(table, cam, cap, tag):
    """The world_size lines of one camera table (scene and window) follow aodd_<cam>_world; a capped
    camera also gets the centred viewport."""
    edits = [Sub(WORLD, '\t\tworld_size      = v2f( aodd_%s_world ), %s was v2f( 480.0, 320.0 )\n' % (cam, tag), 2)]
    if cap is not None:
        edits += [
            Sub(VPO, '\t\tviewport_offset = v2f( aodd_%s_viewport_offset ), %s was v2f( 0.0, 0.0 )\n' % (cam, tag), 2),
            Sub(VPS, '\t\tviewport_size   = v2f( aodd_%s_viewport_size ), %s was v2f( screen_size )\n' % (cam, tag), 2)]
    return Region(table + ' = {\n', '\n}\n', edits)


# Battle right end (v4.1). Map data (mapdata.shocked): bg_part2 is the rect x 959.5..1919.5,
# bg_part3 the rect x 1918.5..2101.5 (183 x 480, the top of the right gate tower), the camera path ends at
# x 1755.85. On the device nothing is drawn right of x 1919.5 above the front gate mask (y > 256): bg_part3
# is not visible on Android. The original 480-wide view already reaches x 1995.85 (1755.85 + 480/2) at the
# far right, so it shows a black rectangle there (patch v3); a wider view shows more of it.
# The tower-top mod (default on, any layout) draws bg_part3. The art right of x 1995.85 is the outside of
# the castle, mostly transparent; every aspect mod widens the battle view (aspect-16x9 up to 568.9), so
# each also clamps the camera at that original right edge (MAXCAM below).
LOADER_OLD = 'background_loader = require("objects.background_sgx")\n'
LOADER_NEW = """%(tag)s draw the last battle background piece, bg_part3 (the top of the right
-- gate tower, x 1918.5 to 2101.5). background_sgx turns only bg_part1 and bg_part2 into sprites; the
-- map data gives bg_part3 to the default spawner as a mesh actor (mesh "objects/world/bg_part2"),
-- which never shows on Android, so the far right of the battle showed a black rectangle above the
-- gate tower (in the original 480-wide view too). Drawn here as a sprite like the other pieces; the
-- texture's alpha gives the outline.
local aodd_background_sgx = require("objects.background_sgx")
background_loader = {
\tspawn = function( engine, chunks, game, spawn_data, default_sprite_spawner )
\t\tif spawn_data.info.texture ~= "?://texture/objects/world/bg_part3" then
\t\t\treturn aodd_background_sgx.spawn( engine, chunks, game, spawn_data, default_sprite_spawner )
\t\tend
\t\tlocal location = spawn_data.info.location
\t\tlocal s = game:getScene():spawn( SpriteActor() )
\t\ts.location = v3f( location.x, location.y, location.z )
\t\ts.texture = spawn_data.info.texture
\t\ts.size = spawn_data.size
\t\ts.texture.filter = TextureResource.Filter_Nearest
\t\treturn s
\tend
}
"""
MAXCAM_OLD = "\t\tmax_camera_x = path[#path].x\n"
MAXCAM_NEW = ("\t\tmax_camera_x = math.max( min_camera_x, path[#path].x - (diff / 2) ) %s mirror of min_camera_x: "
              "the right view edge stops where the original 480-wide view did (camera path end + 240 = x 1995.85); "
              "further right the map art ends (castle outside)\n")

# Tutorial move arrows (wave_01.lua, "Touch the screen to move Ash left or right"). matchAnchorAtoLocalB
# hangs the two go_arrows on the lower corners of the text box, so their centres sit at
# +-(box width + arrow width) / 2 = +-(337.5 + 41.25) / 2 = +-189.4 units from the box centre (assets.lua:
# tutorial_window 720 x 192 and go_arrow 88 x 163, both x 480/1024). In the 480-wide layout that is about
# 10.5% / 89.5% of the screen. With a wider world the box keeps its size, so the arrows moved in (about 24% /
# 77% at 704 units). Scaled by world width / 480 they keep the original screen fraction at any width, and a
# 480-wide world (original layout) keeps the original location.
ARROW_R_OLD = '\t\ttutorial.matchAnchorAtoLocalB(arrow, "TL", self.tutorial_text_window, "BR", pool.get_v3f(0, -32, 0))\n'
ARROW_L_OLD = '\t\ttutorial.matchAnchorAtoLocalB(arrow, "TR", self.tutorial_text_window, "BL", pool.get_v3f(0, -32, 0))\n'
ARROW_NEW = ('\t\tarrow.location = pool.get_v3f( %s( self.tutorial_text_window.size.x + arrow.size.x ) / 2.0 * self.game_window.size.x / 480.0, '
             'arrow.location.y, arrow.location.z ) %s same screen fraction as in the 480-wide layout (about %s of the width)\n')


def aspect_mod(mod, game_cap, menu_cap):
    tag = TAG % mod
    return {
        CONST: [
            Sub(SCREEN, aspect_head(mod, game_cap, menu_cap)),
            camera_edit('game_camera', 'game', game_cap, tag),
            camera_edit('main_menu_camera', 'menu', menu_cap, tag)],
        'maingame.lua': [
            Sub(MAXCAM_OLD, MAXCAM_NEW % tag)],
        'wave_01.lua': [
            Sub(ARROW_R_OLD, ARROW_R_OLD + ARROW_NEW % ('', tag, '89.5%')),
            Sub(ARROW_L_OLD, ARROW_L_OLD + ARROW_NEW % ('-', tag, '10.5%'))],
    }


def disable(mod, old, reason, keep=''):
    """Switch a block off: the last line of `old` (the block's `do` or `if ... then`) becomes `if false then`,
    tagged with the mod and `reason`; the block stays in the file, never reached. `keep`: the original line's
    own comment, kept after `then`."""
    head, _, last = old[:-1].rpartition('\n')
    indent = last[:len(last) - len(last.lstrip())]
    return Sub(old, '%s%sif false then %s%s %s\n' % (head + '\n' if head else '', indent, keep, TAG % mod, reason))


# loading-bars: the loading camera draws into the menu viewport and does not clear (loading_clear_color_on is false
# in every constants file: it is drawn over the menus), so beside a viewport that is narrower than the display
# (aspect-hybrid, aspect-16x9) the frame buffer keeps whatever was in it. The loading screen gets the whole display at
# the menu's scale instead: the same numbers as before when the menu viewport is the whole display.
LOADING_VIEW = '\t\tcamera.%-15s = constants.main_menu_camera.window.%s\n'
LOADING_HEAD = """
%s the loading screen covers the whole display, also beside a
-- menu viewport with side bars (nothing else draws or clears there while no game is on screen: grey noise). The
-- scale is the menu's, so the LOADING picture keeps its size and place.
local aodd_view = constants.main_menu_camera.window
local aodd_world = v2f( aodd_view.world_size.x * aodd_view.screen_size.x / aodd_view.viewport_size.x,
	aodd_view.world_size.y * aodd_view.screen_size.y / aodd_view.viewport_size.y )

LuaLoadingGame = chunks.class.new
""" % (TAG % 'loading-bars')
LOADING_FADE = """function LuaLoadingGame:fadeIn(...)
	if engine.m_root_game:getNumOwned() == 0 then %s the first start has no picture to fade from
		self.m_loading_actor.color = colorf(1.0, 1.0, 1.0, 1.0)
	end
""" % (TAG % 'loading-bars')

# --------------------------------------------------------------------------------------------
# text-fit: three places where Backflip's layout has no room for the translated texts, and their colour after a press.
# The quote of the info window and of the "You unlocked" window: the description hangs from the top, the quote stands
# on the bottom, nobody checks that they meet. A quote that comes closer than 4.5 units is drawn again one unit smaller,
# at most down to 10 (description 18, quote 14). Texts that fit stay as they are.
QUOTE = """			%(tag)s a quote that would touch the text above it is drawn smaller
			local aodd_room = %(window)s.size.y - (icon.size.y + padding_size * 2 + border_height) - %(above)s - (padding_size * 2 + border_width)
			while %(label)s.size.y + 4.5 > aodd_room and flavor_font_size > 10 do
				flavor_font_size = flavor_font_size - 1
				%(label)s:destroy()
				%(label)s = util.createMultiLineLabel(%(window)s, %(quote)s, {flavor_font, flavor_font_size, pool.get_colorf(1, 1, 1, 1)}, 275, 275)
			end
"""
INFO_ANCHOR = '\t\t\tflavor_label.anchor = {Anchor.Anchor_B, Anchor.Anchor_B, pool.get_v3f(0, padding_size * 2 + border_width, 1)}\n'
UNLOCK_BUY = '\t\t\tmust_buy_label.text = lstring("must_buy") --"*Must buy to use"\n'
UNLOCK_IF = "\t\tif load.getStat(unlocked_item.chunk_name, unlocked_item.name, \"unit_type\") == (\"Castle Upgrade\") then\n"
# The UPGRADE bar of the smithy: max_width 62 is not kept, because the engine never scales a text below
# localization_scaling_limit (default 0.5): Italian came out 72 wide, with the P under the button.
SMITHY = '\t\t\t\tlocal upgrade_bar = util.createButtonWithDefaultOrLocale(self.m_smithy_button, text, format, '
# Options: the text of Intro, Credits, Reset Game and Restore Purchases is drawn 15 units above the centre of a
# button as high as the text. The button grows to 40 upwards (its anchor is its bottom edge) and the text keeps its place.
OPTIONS_UNIFY = '    if #text_button_controls > 1 then\n        util.unifyTextHeight(text_button_controls)\n    end\n'
OPTIONS_TOUCH = OPTIONS_UNIFY + """    for _, aodd_text in ipairs(text_button_controls) do %s the touch area covers the text (it lay below)
        local aodd_button = aodd_text:getOwner()
        aodd_text.anchor = { Anchor.Anchor_R, Anchor.Anchor_R, pool.get_v3f(-5.0, aodd_button.size.y * 0.5 + 15.0 - 20.0, 0.1) }
        aodd_button.size = pool.get_v2f(aodd_button.size.x, 40.0)
    end
""" % (TAG % 'text-fit')

# A button that is only a text (Options outside English) dims while it is pressed. The colour to go back to was not
# copied: it was the shared colour of pool.get_colorf, so after a press the word took whatever colour was used last,
# grey after the first reset question and black after the second.
TEXT_COLOUR = ' \tlocal original_color = format[3]\n'

# msaa, the Lua part (the smali part is in mk_msaa.py). The battle background is stacked from full-width tiles
# (bottom, middle, middle_alpha). Their sizes are powers of two, and for those alone the engine sets the wrap mode
# to Repeat (OpenGLTextureInstance constructor, 0x43bfa8). At 4 samples a pixel row cut by a tile edge is shaded at its
# centre, just outside the tile, so it takes the tile's opposite edge: thin lines across the whole battle.
# The walls in front come from sprite_spawner in maingame.lua; one of them (wall_mask_05, 1024 x 128) repeats too.
CLAMP_TILES = [Sub('\t\t\ts.texture = "?://texture/objects/world/%s"\n' % t,
                   '\t\t\ts.texture = "?://texture/objects/world/%s"\n'
                   '\t\t\ts.texture.wrap = TextureResource.Wrap_ClampToEdge %s no line at the tile edge\n'
                   % (t, TAG % 'msaa'))
               for t in ('bg_part%d_%s' % (p, n) for p in (1, 2) for n in ('bottom', 'middle', 'middle_alpha'))]

MODS = {
    'no-free-coins-ad': {
        'upgradeunitmenuwindow.lua': [
            disable('no-free-coins-ad',
                    "    if ( ( not self.m_is_watching_ad ) and game_service:shouldDisplayIncentAd() ) then \n",
                    'no "Free coins" video button, video ads are offline (button teardown kept below)'),
            # Continue stores true in m_incent_ad_button (Backflip's "no ad button" sentinel); with the ad branch
            # off every call ends here (also LuaEngine:resume on each app resume), and the plain truth test
            # indexed that boolean
            Sub("        -- If the button exists, destroy it\n        if( self.m_incent_ad_button ) then\n",
                "        -- If the button exists, destroy it\n"
                "        if( self.m_incent_ad_button and self.m_incent_ad_button ~= true ) then "
                "%s was if( self.m_incent_ad_button ): Continue stores true there\n" % (TAG % 'no-free-coins-ad'))],
        'engine.lua': [
            disable('no-free-coins-ad', "        if( seconds_to_ad > 0 ) then\n",
                    'no "free coins video is ready" reminder notification')],
    },
    'hide-buy-coins': {
        'upgradeunitmenuwindow.lua': [
            disable('hide-buy-coins', "    --the Buy Gold Button\n    do\n",
                    'purchases are offline, hide the "Buy coins" button')],
        # the info window of an upgrade you cannot afford: its own "Buy coins" button ; a plain Sub, the branch becomes `elseif false then` (no cost, no button)
        'infowindow.lua': [
            Sub('\t\t--Unaffordable: show buy coins button\n\t\telse\n',
                '\t\t--Unaffordable: show buy coins button\n'
                '\t\telseif false then %s purchases are offline, hide the "Buy coins" button\n' % (TAG % 'hide-buy-coins'))],
    },
    'hide-restore-purchases': {
        'optionsmenuwindow.lua': [
            disable('hide-restore-purchases', "    do -- Restore Purchases Button\n",
                    'no store account offline, button hidden', keep='-- Restore Purchases Button ')] + [
            # its line is free: with "Our polish" the three above it move down. A default
            # mod can be in a build without the mods-menu core, so it asks for aodd_mod_on first
            Sub('        %s.anchor = { Anchor.Anchor_BR, Anchor.Anchor_R, pool.get_v3f(-10.0, %s, 1.0 ) }\n' % (button, y),
                '        %s.anchor = { Anchor.Anchor_BR, Anchor.Anchor_R, pool.get_v3f(-10.0, aodd_mod_on and '
                'aodd_mod_on("polished-look") and %s or %s, 1.0 ) } %s lower with polished-look\n'
                % (button, lower, y, TAG % 'hide-restore-purchases'))
            for button, y, lower in (('intro_sequence_button', '-18.0', '-60.0'), ('credits_button', '-64.0', '-106.0'),
                                     ('reset_data_button', '-112.0', '-154.0'))],
    },
    'no-iap-warning': {
        'mainmenuwindow.lua': [
            disable('no-iap-warning', "    if not has_seen_iap_warning then\n",
                    'no first-launch "purchases cost real money" dialog, purchases are offline')],
    },
    'free-coins': {
        'iap.lua': [
            Sub("function purchasingAvailable()\n    local iap = InAppPurchaseService.get()\n    return (iap ~=nil and iap:canPurchase())\nend\n",
                "function purchasingAvailable()\n    return true %s the coin store works offline, see offlinePurchase below\nend\n" % (TAG % 'free-coins')),
            Append('\n' + SAFE_CALL + IAP_APPEND)],
        'coinstore.lua': [
            # Backflip's place stays with the switch off; with it on BACK stands in the corner as in the shop's info window, but
            # 6 lower (this window is as high as the screen) and 10 further out (clear of the title, at most 140 wide)
            Sub("\tback_button.anchor = {Anchor.Anchor_B, Anchor.Anchor_B, pool.get_v3f(0, 9, 1)}\n",
                "\tback_button.anchor = {Anchor.Anchor_B, Anchor.Anchor_B, pool.get_v3f(0, 9, 1)}\n"
                "\tif aodd_mod_on(\"polished-look\") then %s BACK in the corner, as in the shop's info window\n"
                "\t\tback_button.anchor = {Anchor.Anchor_TR, Anchor.Anchor_TR, pool.get_v3f(26, 0, 2)}\n"
                "\tend\n" % (TAG % 'free-coins')),
            # lstring.format: Text.text takes an lstring (iap.lua getPriceString returns lstring.format("") itself)
            Sub("\t\tlocal price = chunks.iap.getPriceString(id)\n",
                "\t\tlocal price = lstring.format(\"FREE\") %s offline offer, no store price\n" % (TAG % 'free-coins')),
            Sub("\t\t\tgame_service:purchaseProduct(id, iap_success_callback, iap_failure_callback)\n",
                "\t\t\t%s local grant of this tier's gold, Google billing never called. In a safe call: a failed\n"
                "\t\t\t-- grant closes the store like a failed purchase (m_can_dismiss is false here, so an error would lock it)\n"
                "\t\t\tif not aodd_try(\"free-coins\", chunks.iap.offlinePurchase, gold, self.owner, iap_success_callback) then\n"
                "\t\t\t\tiap_failure_callback()\n"
                "\t\t\t\treturn\n"
                "\t\t\tend\n" % (TAG % 'free-coins'))],
        'upgradeunitmenuwindow.lua': [
            Region("            util.requireNetworkConnection( function()\n", "            end )\n", [Replace(
                "            %s the offline coin store needs no network connection\n"
                "            if chunks.iap.purchasingAvailable() then\n"
                "                self.m_coin_store = window:spawn(chunks.coinstore.spawn())\n"
                "            else\n"
                "                chunks.iap.displayPurchasingUnavailable()\n"
                "            end\n" % (TAG % 'free-coins'))])],
    },
    'aspect': aspect_mod('aspect', None, None),
    'aspect-16x9': aspect_mod('aspect-16x9', CAP_16X9, CAP_16X9),
    'aspect-hybrid': aspect_mod('aspect-hybrid', None, CAP_16X9),
    'tower-top': {
        CONST: [Sub(LOADER_OLD, LOADER_NEW % {'tag': TAG % 'tower-top'})],
    },
    'msaa': {
        'background_sgx.lua': CLAMP_TILES,
        'maingame.lua': [Sub('\t\t\t\tbackground.size = spawn_data.size\n\n\t\t\tend\n',
                             '\t\t\t\tbackground.size = spawn_data.size\n'
                             '\t\t\t\tbackground.texture.wrap = TextureResource.Wrap_ClampToEdge %s no line at the wall edge\n'
                             '\n\t\t\tend\n' % (TAG % 'msaa'))],
    },
    'loading-bars': {
        'loading_game.lua': [
            Sub('\nLuaLoadingGame = chunks.class.new\n', LOADING_HEAD),
            Sub(LOADING_VIEW % ('viewport_offset', 'viewport_offset'), '\t\tcamera.viewport_offset = v2f( 0.0, 0.0 )\n'),
            Sub(LOADING_VIEW % ('viewport_size', 'viewport_size'), '\t\tcamera.viewport_size   = aodd_view.screen_size\n'),
            Sub(LOADING_VIEW % ('world_size', 'world_size'), '\t\tcamera.world_size      = aodd_world\n'),
            Sub('\tgame_window.size = constants.main_menu_camera.window.world_size\n', '\tgame_window.size = aodd_world\n'),
            Sub('\t\tloading_bg.size = constants.main_menu_camera.window.world_size\n', '\t\tloading_bg.size = aodd_world\n'),
            Sub('function LuaLoadingGame:fadeIn(...)\n', LOADING_FADE)],
    },
    'text-fit': {
        'infowindow.lua': [Sub(INFO_ANCHOR, QUOTE % {
            'tag': TAG % 'text-fit', 'window': 'self.m_upgrade_window', 'above': 'description_label.size.y',
            'label': 'flavor_label', 'quote': 'quotations'} + INFO_ANCHOR)],
        'unlockedmenuwindow.lua': [
            Sub(UNLOCK_IF, '\t\tlocal aodd_above = description_label.size.y %s with the must-buy line\n' % (TAG % 'text-fit') + UNLOCK_IF),
            Sub(UNLOCK_BUY, UNLOCK_BUY + '\t\t\taodd_above = aodd_above + must_buy_label.size.y\n'),
            Sub(INFO_ANCHOR, QUOTE % {
                'tag': TAG % 'text-fit', 'window': 'unlocked_window', 'above': 'aodd_above',
                'label': 'flavor_label', 'quote': 'quoted_flavor_text'} + INFO_ANCHOR)],
        'maingamewindow.lua': [
            Sub('1.0), 62.0, TextAlign.Right, -13.0, 2.0, 0.4, false, false}\n' + SMITHY,
                '1.0), 60.0, TextAlign.Right, -13.0, 2.0, 0.4, false, false} %s max_width 62 before\n' % (TAG % 'text-fit') +
                '\t\t\t\tformat.localization_scaling_limit = 0.3 -- the default 0.5 left long words wider than max_width, under the button\n' + SMITHY)],
        'optionsmenuwindow.lua': [Sub(OPTIONS_UNIFY, OPTIONS_TOUCH)],
        'util.lua': [Sub(TEXT_COLOUR, ' \tlocal original_color = colorf(format[3].r, format[3].g, format[3].b, format[3].a) '
                                      '%s a copy, the pool colour changes\n' % (TAG % 'text-fit'))],
    },
}


def main(argv):
    if len(argv) != 4:
        sys.exit(__doc__)
    src, out, work = argv[1:4]
    try:
        for mod, files in MODS.items():
            print('wrote', write_diff(mod, files, src, out, work))
    except GenError as e:
        sys.exit(str(e))


if __name__ == '__main__':
    main(sys.argv)
