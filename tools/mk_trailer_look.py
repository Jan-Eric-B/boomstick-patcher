"""Maintained source of patches/lua/trailer-look.diff. Edit here and
regenerate with tools/regen.py; do not edit the .diff by hand. The pictures come from tools/trailer_look.py at build time.

  trailer-look  (switch, off)  the look of the official trailer of April 2011, recorded from a build before 1.0.1:
                torch_sword_boy.lua   red "+N" over a unit a flute or drummer skeleton makes stronger, no small sword
                selectunitwindow.lua  padlocks in the empty places of the chosen troops
                maingamewindow.lua    plain purple wave bar; banner INCOMING UNDEAD HORDE where the painted one shows
                load.lua, util.lua    the red flying book is golden, in the battle and in the preview of the coming enemies

Off: every line runs as in 1.1.1. The mod stands alone; the switch is read with aodd_mod_on of the mods-menu core.

Usage: mk_trailer_look.py LUA_SRC_DIR OUT_DIR WORK_DIR   (as the other generators, see mk_restorations_2.py)
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aodd_gen import GenError, Sub, write_diff
from aodd_try import SAFE_CALL

MOD = 'trailer-look'
TAG = '-- aodd v4 mod %s:' % MOD
ON = 'aodd_mod_on("%s")' % MOD

NUMBER = '''
%(T)s the red "+N" of the trailer of 2011, N = the damage the unit gains. Backflip's
-- call of util.showBubbleText above is commented out since 1.0.1; its numbers (height 20, 100 units up, twice the size,
-- 1.3 s) are kept, its Label and TextFormat are gone in 1.1.1, so this is a Text of its own. It hangs on the unit like
-- the sword, so it walks with it and is larger over a large one.
function LuaTorchSwordboy:aoddBuffNumber(target, weapon_name, factor)
	local damage = self:getWeaponDamage(weapon_name, target:getLevel()) or 0
	local gain = math.floor(math.abs(damage) * (factor - 1) + 0.501) -- a factor is a little less than it reads: 1.15
	if gain < 1 then -- a shield, or the weakest book: nothing to show
		return
	end
	local label = PartRenderIndex(target:getObjectIndex()):get().render_actor:spawn(Text())
	label.style = "Debug Font" -- the bold font of the game's numbers, with a + in every language
	label.options = {height = 20.0, font_color = colorf(1.0, 0.0, 0.0, 1.0), align = TextAlign.Center}
	local text = lstring("stat")
	text:arg(1, "+" .. gain)
	label.text = text
	label.location = pool.get_v3f(0, 0, -10)

	local length = 1.3
	label:addAction(MoveOffsetAction(length*0.5, InterpAction.Fall, pool.get_v3f(0, 100, 0)))
	local split = SplitAction()
	split:addAction(AlphaAction(length*0.5, InterpAction.Lerp, 0))
	local sequence = SequenceAction()
	sequence:addAction(ScaleAction(length*0.25, InterpAction.Smooth, pool.get_v3f(2, 2, 1)))
	sequence:addAction(ScaleAction(length*0.25, InterpAction.Smooth, pool.get_v3f(1, 1, 1)))
	split:addAction(sequence)
	label:addAction(split)
	label:addAction(DestroyAction(0))
end
''' % {'T': TAG}

BOOK = '''
%(T)s the picture a unit is drawn with. The golden book is built into an unused picture,
-- which has the cells of the red book under its own name (tools/trailer_look.py)
function aoddBookTexture(texture)
	if texture == "texture/objects/units/evil_book_01" and %(ON)s then
		return "texture/UI/menu/upgrade/done_button"
	end
	return texture
end
''' % {'T': TAG, 'ON': ON}

TRAILER_LOOK = {
    'torch_sword_boy.lua': [
        Sub('\t--util.showBubbleText(target, "+"..math.floor(new_damage-old_damage+0.5))\n',
            '\t--util.showBubbleText(target, "+"..math.floor(new_damage-old_damage+0.5))\n'
            '\t%s the number instead of the sword; after an error the sword comes as always\n'
            '\tif %s and aodd_try("trailer-look", self.aoddBuffNumber, self, target, item:getObjectIndex():get().label, damage_buff_factor) then\n'
            '\t\treturn\n'
            '\tend\n' % (TAG, ON)),
        Sub('function LuaTorchSwordboy:destroy(owner)\n', SAFE_CALL + NUMBER + '\nfunction LuaTorchSwordboy:destroy(owner)\n'),
    ],
    'selectunitwindow.lua': [
        Sub('\tfor i=1,globals.max_selected_units do\n'
            '\t\tlocal button = util.createButtonWithTexture(self.m_container_window, assets.textures.icon_blank)\n',
            '\t%s padlocks in the empty places\n'
            '\tlocal aodd_empty = %s and assets.textures.icon_locked or assets.textures.icon_blank\n'
            '\tfor i=1,globals.max_selected_units do\n'
            '\t\tlocal button = util.createButtonWithTexture(self.m_container_window, aodd_empty)\n' % (TAG, ON)),
    ],
    'maingamewindow.lua': [
        Sub('\t\tassets.setTexture(self.m_enemy_progress_bar, assets.textures.enemy_progress_bar_mid)\n',
            '\t\tassets.setTexture(self.m_enemy_progress_bar, assets.textures.enemy_progress_bar_mid)\n'
            '\t\tif %s then %s one plain purple, measured in the trailer, no bones\n'
            '\t\t\tself.m_enemy_progress_bar.texture = "builtin://white"\n'
            '\t\t\tself.m_enemy_progress_bar.color = colorf(0.835, 0.427, 1.0, 1.0)\n'
            '\t\tend\n' % (ON, TAG)),
        Sub('\t\tutil.setLocaleTexture(self.m_danger_popup, assets.textures.danger_popup_locale, assets.textures.danger_popup)\n',
            '\t\t%s INCOMING UNDEAD HORDE, built into the unused picture paused_locale; it\n'
            '\t\t-- shows only where the painted banner does\n'
            '\t\tlocal aodd_banner = %s and {path = "texture/UI/game/paused_locale", size = v2f(592, 176)*(480/1024)}\n'
            '\t\tutil.setLocaleTexture(self.m_danger_popup, assets.textures.danger_popup_locale, aodd_banner or assets.textures.danger_popup)\n'
            % (TAG, ON)),
    ],
    'load.lua': [
        Sub('-- Local part loading functions\n', BOOK.lstrip('\n') + '\n-- Local part loading functions\n'),
        Sub('\tlocal render_part = object:get():addPart(PartManager.PART_RENDER)\n',
            '\ttexture = aoddBookTexture(texture) %s a golden book\n\n'
            '\tlocal render_part = object:get():addPart(PartManager.PART_RENDER)\n' % TAG),
    ],
    'util.lua': [
        Sub('\ttexture = chunks.load.getRandomItemFromString(texture)\n',
            '\ttexture = chunks.load.getRandomItemFromString(texture)\n'
            '\ttexture = chunks.load.aoddBookTexture(texture) %s a golden book in the preview\n' % TAG),
    ],
}


def main(argv):
    if len(argv) != 4:
        sys.exit(__doc__)
    src, out, work = argv[1:4]
    try:
        print('wrote', write_diff(MOD, TRAILER_LOOK, src, out, work))
    except GenError as e:
        sys.exit(str(e))


if __name__ == '__main__':
    main(sys.argv)
