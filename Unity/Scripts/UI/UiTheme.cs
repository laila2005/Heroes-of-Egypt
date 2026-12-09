using System.Collections.Generic;
using System.Linq;
using HeroesOfEgypt.Story;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace HeroesOfEgypt.UI
{
    /// <summary>One colour set for the whole UI.</summary>
    public sealed class UiPalette
    {
        public string Name;
        public Color Backdrop;    // opaque screen background (loading screen)
        public Color Panel;       // translucent panel fill
        public Color PanelSoft;   // buttons, inner boxes
        public Color Edge;        // panel outline
        public Color Accent;      // gold / teal: headings, selection
        public Color Accent2;     // lantern orange / purple: highlights
        public Color Text;
        public Color TextMuted;
        public Color TextOnAccent;
        public Color Good = new Color(0.36f, 0.82f, 0.54f);
        public Color Bad = new Color(1f, 0.42f, 0.35f);
    }

    /// <summary>
    /// Look of the UI: the Ramadan-night palette (deep navy, gold, lantern orange) for the Cairo chapters and the main menu,
    /// SUTech purple and teal for the campus chapters (Orientation, Graduation). Fonts are the OS's own (no font files
    /// shipped): Segoe UI for text, Palatino/Georgia for titles, Sakkal Majalla/Arial for Arabic (all have the Arabic
    /// presentation forms ArabicShaper needs).
    /// </summary>
    public static class UiTheme
    {
        public static readonly UiPalette Ramadan = new UiPalette
        {
            Name = "Ramadan",
            Backdrop = Hex("070D22"),
            Panel = Hex("0B1533", 0.88f),
            PanelSoft = Hex("1A2A57", 0.72f),
            Edge = Hex("E3B45A"),
            Accent = Hex("F2C063"),
            Accent2 = Hex("FF8C2E"),
            Text = Hex("FFF5E1"),
            TextMuted = Hex("C9BFA8"),
            TextOnAccent = Hex("1A1206"),
        };

        public static readonly UiPalette Campus = new UiPalette
        {
            Name = "Campus",
            Backdrop = Hex("120A24"),
            Panel = Hex("1C1235", 0.88f),
            PanelSoft = Hex("31215C", 0.72f),
            Edge = Hex("22C7B8"),
            Accent = Hex("2FD8C8"),
            Accent2 = Hex("A57BFF"),
            Text = Hex("F5F2FF"),
            TextMuted = Hex("BDB3D9"),
            TextOnAccent = Hex("071A19"),
        };

        public static readonly Color ZainColor = Hex("3FA9FF");
        public static readonly Color NourColor = Hex("FF6FA5");

        public static bool IsCampusChapter(StoryChapter c) => c == StoryChapter.Orientation || c == StoryChapter.Graduation;
        public static UiPalette ForChapter(StoryChapter c) => IsCampusChapter(c) ? Campus : Ramadan;

        static int _chapter = -1, _sceneHandle = -1;
        static string _sceneName = "";
        /// <summary>Forget the cached chapter (called when the chapter or the scene changes).</summary>
        public static void Invalidate() => _chapter = -1;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics() { _chapter = -1; _sceneHandle = -1; _sceneName = ""; }

        /// <summary>Palette for what is on screen now: main menu = Ramadan night; in the world it follows the chapter.</summary>
        public static UiPalette Current
        {
            get
            {
                var active = SceneManager.GetActiveScene();
                if (active.handle != _sceneHandle) { _sceneHandle = active.handle; _sceneName = active.name; }
                string scene = _sceneName;
                if (scene == GameScenes.MainMenu) return Ramadan;
                if (scene == GameScenes.Campus) return Campus;       // the old standalone campus scene
                if (_chapter < 0) _chapter = (int)StoryProgress.Current;
                return ForChapter((StoryChapter)_chapter);
            }
        }

        public static Color Hex(string hex, float alpha = 1f)
        {
            ColorUtility.TryParseHtmlString("#" + hex, out var c);
            c.a = alpha;
            return c;
        }

        public static string ToHex(Color c) => "#" + ColorUtility.ToHtmlStringRGBA(c);
        public static Color A(this Color c, float alpha) { c.a = alpha; return c; }

        // ---------- fonts ----------
        static Font _body, _display, _arabic;
        static HashSet<string> _installed;

        public static Font Body => _body ? _body : (_body = OsFont("Body", "Segoe UI", "Arial", "Tahoma", "Helvetica", "Liberation Sans", "DejaVu Sans"));
        public static Font Display => _display ? _display : (_display = OsFont("Display", "Palatino Linotype", "Constantia", "Georgia", "Book Antiqua", "Times New Roman", "Segoe UI"));
        public static Font Arabic => _arabic ? _arabic : (_arabic = OsFont("Arabic", "Sakkal Majalla", "Arial", "Segoe UI", "Tahoma", "Times New Roman", "Noto Naskh Arabic", "DejaVu Sans"));

        /// <summary>A Windows font for the UI, made once and kept: the editor keeps it across Play sessions and script
        /// reloads, and it is found again by name. (Making new ones every session added up until Windows stopped loading
        /// them: every label came out in a broken fallback with its lines drawn over each other.) A font that did not load
        /// properly is not used: Unity's own font instead.</summary>
        static Font OsFont(string key, params string[] preferred)
        {
            string tag = "HoE UI font: " + key;
            var all = Resources.FindObjectsOfTypeAll<Font>();
            foreach (var old in all)
                if (old && old.name == tag && Healthy(old)) return old;
            // one made by an older version of this code (not named yet) that still works
            foreach (var old in all)
                if (old && old.dynamic && (old.hideFlags & HideFlags.DontSave) != 0 && preferred.Contains(old.name) && Healthy(old))
                { old.name = tag; Debug.Log($"[HoE UI] the {key} font: reusing {preferred[0]}"); return old; }
            try
            {
                _installed ??= new HashSet<string>(Font.GetOSInstalledFontNames());
                var names = preferred.Where(_installed.Contains).ToList();
                // keep the others as glyph fallbacks (e.g. Arabic in a Latin font)
                foreach (var extra in new[] { "Segoe UI", "Arial", "Tahoma" })
                    if (_installed.Contains(extra) && !names.Contains(extra)) names.Add(extra);
                if (names.Count > 0)
                {
                    var f = Font.CreateDynamicFontFromOSFont(names.ToArray(), 32);
                    if (f && Healthy(f))
                    {
                        f.name = tag; f.hideFlags = HideFlags.DontSave;
                        f.GetCharacterInfo('H', out var ci, 32, FontStyle.Normal);
                        Debug.Log($"[HoE UI] the {key} font: {names[0]} (capital {ci.glyphHeight} px, line {f.lineHeight} at size 32)");
                        return f;
                    }
                    Debug.LogWarning($"[HoE UI] the {key} font ({names[0]}) did not load properly" + (f ? $" (line height {f.lineHeight} at size {f.fontSize})" : "") + ": using Unity's own font");
                    if (f) { if (Application.isPlaying) Object.Destroy(f); else Object.DestroyImmediate(f); }
                }
            }
            catch (System.Exception e) { Debug.LogWarning("[HoE UI] OS font lookup failed: " + e.Message); }
            return Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
        }

        /// <summary>Did the font really load: a capital A of about the right height, and a sensible line height.</summary>
        static bool Healthy(Font f)
        {
            if (!f || !f.dynamic) return f;
            const int size = 32;
            f.RequestCharactersInTexture("AgH", size, FontStyle.Normal);
            if (!f.GetCharacterInfo('H', out var h, size, FontStyle.Normal) || !f.GetCharacterInfo('g', out var g, size, FontStyle.Normal)) return false;
            float cap = h.glyphHeight;
            // a capital is about 0.6-0.8 of the size; a line (ascent to descent) about 1.1-1.5 of it
            return cap > size * 0.45f && cap < size * 1.1f && f.lineHeight > size * 0.95f && g.minY < 0;
        }
    }
}
