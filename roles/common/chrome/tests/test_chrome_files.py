# Run: python3 -m unittest discover -s roles/common/chrome/tests
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "module_utils"))
import chrome_files as c  # noqa: E402

PALETTE = {"white": {"hex": "#ececec"}, "black": {"hex": "#2b2b2b"}, "orange": {"hex": "#e0862f"}}
CONTEXTS = [
    {"name": "Personal", "color": "white", "container": None},
    {"name": "Skylinegale", "color": "orange", "container": "Skylinegale"},
    {"name": "Tetrisponse", "color": "black", "container": "Tetrisponse"},
    {"name": "Communication", "color": "white", "container": None},
]
ALIASES = {"Personal": ["Your Chrome"], "Tetrisponse": ["tetrisponse claude"]}


def state():
    return {"profile": {"last_used": "Profile 2", "profiles_order": ["Default", "Profile 2"], "info_cache": {
        "Default": {"name": "Your Chrome", "is_using_default_name": True, "profile_color_seed": 1},
        "Profile 2": {"name": "tetrisponse claude", "user_name": "claude@tetrisponse.io"},
        "Profile 5": {"name": "Something else"},
    }}}


class Profiles(unittest.TestCase):
    def test_argb_is_signed(self):
        self.assertEqual(c.argb("#ffffff"), -1)
        self.assertEqual(c.argb("#000000"), -16777216)

    def test_one_profile_per_login_jar(self):
        wanted = c.wanted_profiles(CONTEXTS, PALETTE, ALIASES)
        self.assertEqual([p["name"] for p in wanted], ["Personal", "Skylinegale", "Tetrisponse"])
        self.assertEqual(wanted[0]["color"], "#ececec")

    def test_existing_adopted_new_created_others_kept(self):
        wanted = c.wanted_profiles(CONTEXTS, PALETTE, ALIASES)
        out, dirs, changes, fresh = c.merge_local_state(state(), wanted, now=1.0)
        self.assertEqual(fresh, {"Personal", "Skylinegale", "Tetrisponse"})
        cache = out["profile"]["info_cache"]
        self.assertEqual(dirs, {"Personal": "Default", "Skylinegale": "Skylinegale", "Tetrisponse": "Profile 2"})
        self.assertEqual(cache["Default"]["name"], "Personal")
        self.assertEqual(cache["Profile 2"]["name"], "Tetrisponse")
        self.assertEqual(cache["Profile 2"]["user_name"], "claude@tetrisponse.io")
        self.assertEqual(cache["Skylinegale"]["profile_color_seed"], c.argb("#e0862f"))
        self.assertEqual(cache["Profile 5"], {"name": "Something else"})
        self.assertEqual(out["profile"]["profiles_order"], ["Default", "Profile 2", "Skylinegale"])
        self.assertEqual(out["profile"]["last_used"], "Profile 2")
        self.assertIn("Skylinegale: new profile", changes)
        # Chrome crashes on a new entry that lacks any of the keys it writes itself
        self.assertLessEqual(
            {"active_time", "avatar_icon", "background_apps", "default_avatar_fill_color",
             "default_avatar_stroke_color", "force_signin_profile_locked", "gaia_id",
             "is_consented_primary_account", "is_ephemeral", "is_using_default_avatar",
             "is_using_default_name", "managed_user_id", "metrics_bucket_index", "name",
             "profile_color_seed", "profile_highlight_color", "signin.with_credential_provider",
             "user_name"}, set(cache["Skylinegale"]))

    def test_idempotent(self):
        wanted = c.wanted_profiles(CONTEXTS, PALETTE, ALIASES)
        out, _, _, _ = c.merge_local_state(state(), wanted, now=1.0)
        # Chrome turns the color into its own tone: that is not a difference to fix
        out["profile"]["info_cache"]["Profile 2"]["profile_color_seed"] = 5
        again, _, changes, fresh = c.merge_local_state(out, wanted, now=2.0)
        self.assertEqual(fresh, set())
        self.assertEqual(changes, [])
        self.assertEqual(again, out)

    def test_preferences_keep_what_is_there(self):
        prefs = {"profile": {"name": "x", "exit_type": "Normal"}, "browser": {"theme": {"color_scheme2": 2}}}
        out, changed = c.merge_preferences(prefs, {"name": "Cardbook", "color": "#2b2b2b"}, set_color=True)
        self.assertTrue(changed)
        self.assertEqual(out["profile"]["exit_type"], "Normal")
        self.assertEqual(out["browser"]["theme"]["color_scheme2"], 2)
        self.assertEqual(out["browser"]["theme"]["user_color2"], c.argb("#2b2b2b"))
        out["browser"]["theme"]["user_color2"] = 7
        self.assertFalse(c.merge_preferences(out, {"name": "Cardbook", "color": "#2b2b2b"})[1])


if __name__ == "__main__":
    unittest.main()
