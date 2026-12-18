"""The safe call of the mods, one template for every generator. SAFE_CALL is Lua that each mod with a safe call carries
itself, so it works alone and without the Mods page (the contract of the Mods page, "Errors"). The first copy that runs
defines the function, the others find it there. It may stand at the top level of a script or inside a function, before the
first call. Checked by tests/safe_call_test.py.

    aodd_try("fast-forward", self.aoddApplySpeed, self, 1)      -- as pcall(...), and the error leaves a note
"""

SAFE_CALL = r'''-- aodd_try(mod, fn, ...): pcall that keeps the first error of each mod, in AODD_ERRORS and in the save (aodd_err_<mod>:
-- the build id, a space, the text), where the Mods page finds it. Every mod carries this copy (tools/aodd_try.py).
if aodd_try == nil then
    _G.AODD_ERRORS = {}
    local function keep_error(mod, ok, ...)
        if not ok and AODD_ERRORS[mod] == nil then
            local text = tostring((...))
            AODD_ERRORS[mod] = text
            pcall(function()
                local data, key = UserData.instance(), "aodd_err_" .. string.gsub(mod, "-", "_")
                local build = (AODD_MODS and AODD_MODS.build or "") .. " "
                if string.sub(data:getValue(key) or "", 1, #build) ~= build then
                    data:setValue(key, string.sub(build .. text, 1, 240))
                end
            end)
        end
        return ok, ...
    end
    _G.aodd_try = function(mod, fn, ...)
        return keep_error(mod, pcall(fn, ...))
    end
end
'''
