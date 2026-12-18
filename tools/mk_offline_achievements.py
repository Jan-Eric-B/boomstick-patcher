"""Generator of patches/lua/offline-achievements.diff (optional mod offline-achievements).

The two large blocks of the mod are files of their own: achievements/tracker.lua (progress, texts, messages) and
achievements/list.lua (the list screen), both put into the game's achievements.lua. The rest are anchored edits below
(aodd_gen). Edit these and regenerate; do not edit the .diff by hand. Signs beyond ASCII may stand in the quoted texts of the
two files, they become escapes.

Usage: mk_offline_achievements.py LUA_SRC_DIR OUT_DIR WORK_DIR
  LUA_SRC_DIR  the unpatched scripts of 1.1.1 under their short names
  OUT_DIR      gets offline-achievements.diff (patches/lua)
Needs `diff` (GNU diffutils, as in Git Bash) on PATH. Stdlib only.
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aodd_gen import Append, GenError, Region, Replace, Sub, lua_ascii, write_diff  # noqa: E402
from aodd_try import SAFE_CALL  # noqa: E402

MOD = 'offline-achievements'
TAG = '-- aodd mod %s:' % MOD


def block(name):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'achievements', name)
    with open(path, encoding='utf-8', newline='') as f:
        return lua_ascii(f.read())


ACHIEVEMENTS = [
    Sub('-- Data -------------------------------\n', SAFE_CALL + '\n-- Data -------------------------------\n'),
    Sub('\n-- Script init -------------------------------\n', block('tracker.lua') + '\n\n-- Script init -------------------------------\n'),
    Region('    local gc = GameCenterService.get()\n    if gc then\n        gc:reportCompletion(', '\n    end\n', [Replace(
        '    ' + TAG + ' was GameCenterService reportCompletion (the service is gone); under pcall\n'
        "    -- because this runs inside the game's callbacks (unitDied, waveEnded, ...), which must always finish\n"
        '    aodd_try("offline-achievements", aodd_report, achievement_id, progress, false)\n')]),
    Sub('    m_wave_data.wave_id = wave_id\nend\n\nfunction waveEnded(wave_id, won)\n',
        '    m_wave_data.wave_id = wave_id\n\n'
        '    aodd_try("offline-achievements", aodd_flush_toasts) ' + TAG + ' toasts from the menus, then a silent catch-up\n'
        '    aodd_try("offline-achievements", aodd_catch_up)\n'
        'end\n\nfunction waveEnded(wave_id, won)\n'
        '    aodd_try("offline-achievements", aodd_battle_over, won) ' + TAG + ' before the reports below, whose toasts then stand right\n'
        '    ' + TAG + ' the waves won in play (aodd_wave_won) drive the wave achievements; an\n'
        '    -- endless wave counts for the streaks only after a real win of the final wave\n'
        '    local won_waves = 0\n'
        '    if won == true then\n'
        '        aodd_try("offline-achievements", aodd_no_jump, wave_id)\n'
        '        local ok, n = aodd_try("offline-achievements", aodd_wave_won, wave_id)\n'
        '        won_waves = ok and n or 0\n'
        '    end\n'
        '    local streak_wave = wave_id\n'
        '    if wave_id > globals.final_wave and won_waves < globals.final_wave then\n'
        '        streak_wave = won_waves\n'
        '    end\n\n'),
    Sub('math.min(100.0, (wave_id / complete_x_waves.num)', 'math.min(100.0, (won_waves / complete_x_waves.num)'),
    Sub('math.min(100.0, (wave_id / globals.final_wave)', 'math.min(100.0, (won_waves / globals.final_wave)'),
    Sub('math.max(0.0, wave_id - last_wave_y_happened)', 'math.max(0.0, streak_wave - last_wave_y_happened)'),
    Sub('    if load.hasNextLevel(category, name) == true then\n',
        '    ' + TAG + ' the 1.1.1 top level, with arsenal on or off (aodd_is_full_upgrade); on an\n'
        "    -- error in it, Backflip's own test\n"
        '    local level = tonumber(UserData.instance():getTypeLevel(name)) or 0\n'
        '    local ok, full = aodd_try("offline-achievements", aodd_is_full_upgrade, category, name, level)\n'
        '    if not ok then\n'
        '        full = load.hasNextLevel(category, name) == false\n'
        '    end\n'
        '    if not full then\n'),
    Region('\n    if num_type_upgrades > 0 then', '\n    end\n', [Replace(
        '    ' + TAG + ' Shop Smart is updated by aodd_report from the distinct full upgrades;\n'
        '    -- the old counter here also counted a type again after a downgrade and a new full upgrade\n')]),
    Append('\n\n\n' + block('list.lua').rstrip('\n')),      # the script has no line end after its last line
]
OFFLINE_ACHIEVEMENTS = {
    'achievements.lua': ACHIEVEMENTS,
    'mainmenu.lua': [Sub('\t\t\t\tchunks.events.onShouldExit()\n',
        '\t\t\t\t' + TAG + ' Back closes the list first (under pcall: if closing fails, Back\n'
        '\t\t\t\t-- still shows the exit prompt as in 1.1.1)\n'
        '\t\t\t\tlocal ok, closed = aodd_try("offline-achievements", function() return chunks.achievements.closeScreen() end)\n'
        '\t\t\t\tif not (ok and closed) then\n'
        '\t\t\t\t\tchunks.events.onShouldExit()\n'
        '\t\t\t\tend\n')],
    'mainmenuwindow.lua': [Region('    -- Achievements Button\n', '\n            end )\n', [
        Sub('    if gc then\n',
            '    ' + TAG + ' was "if gc then" with Game Center / Google Play (gone, gc is nil on\n'
            "    -- Android); the trophy button now always shows, at Backflip's own spot, and opens the local list\n"
            '    do\n'
            '        chunks.achievements.forgetScreen()\n'),
        Sub('        achievements_button.anchor =',
            '        if aodd_mod_on("polished-look") then ' + TAG + ' the lower left corner, a little larger\n'
            '            achievements_button.size = v2f(46.3, 46.3)\n'
            '            achievements_button.location = v3f(-window.size.x / 2 + 25.5, -128.0, 200.0)\n'
            '            aoddTouchToEdge(window, achievements_button)\n'
            '        else\n'
            '            achievements_button.anchor ='),
        Sub('-137.0, 200.0)}\n', '-137.0, 200.0)}\n        end\n'),
        Region('        \n            util.requireGCLogin( function()\n', '\n            end )\n', [
            Replace('            chunks.achievements.showScreen(window)\n')])])],
    'upgradeunitmenu.lua': [Sub('\tResources.get():removeResourceGroup(self.m_asset_group)\n\t\n',
        '\tResources.get():removeResourceGroup(self.m_asset_group)\n'
        '\taodd_try("offline-achievements", function() chunks.achievements.upgradeScreenOpened(self.m_main_window) end) ' + TAG
        + ' the messages nobody saw yet\n\t\n')],
}


def main(argv):
    if len(argv) != 4:
        sys.exit(__doc__)
    src, out, work = argv[1:4]
    try:
        print('wrote', write_diff(MOD, OFFLINE_ACHIEVEMENTS, src, out, work))
    except GenError as e:
        sys.exit(str(e))


if __name__ == '__main__':
    main(sys.argv)
