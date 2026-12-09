using UnityEngine;
using UnityEngine.UI;

namespace HeroesOfEgypt.UI
{
    /// <summary>
    /// Keeps panels the right height when a font's glyph sheet is rebuilt. The game's fonts are Windows fonts (dynamic):
    /// when new letters or sizes are needed - Arabic, a new tip - the sheet is redrawn. Unity's Text then redraws itself but
    /// keeps the size its layout measured, and a size measured while the sheet was being rebuilt is too small and sticks:
    /// the objective card, the clock and the subtitles squash and their lines draw over each other. After every rebuild all
    /// texts are measured again. The usual letters at the usual sizes are also asked for up front, so rebuilds are rare.
    /// </summary>
    public class TextLayoutFix : MonoBehaviour
    {
        static bool _dirty;
        static TextLayoutFix _inst;
        static int _fixes;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Init()
        {
            Font.textureRebuilt -= OnRebuilt;
            Font.textureRebuilt += OnRebuilt;
            if (_inst) return;
            var go = new GameObject("Text layout fix") { hideFlags = HideFlags.HideInHierarchy };
            DontDestroyOnLoad(go);
            _inst = go.AddComponent<TextLayoutFix>();
            Prewarm();
        }

        static void OnRebuilt(Font f) => _dirty = true;

        /// <summary>How many times the texts were measured again (test log).</summary>
        public static int Fixes => _fixes;

        void LateUpdate()
        {
            if (!_dirty) return;
            _dirty = false;
            _fixes++;
            foreach (var t in FindObjectsByType<Text>(FindObjectsSortMode.None))
            {
                t.cachedTextGeneratorForLayout.Invalidate();
                t.SetLayoutDirty();
            }
        }

        /// <summary>Latin letters, digits and punctuation in the HUD's sizes, plain and bold, at the screen's UI scale.</summary>
        static void Prewarm()
        {
            const string chars = " !\"#$%&'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_`abcdefghijklmnopqrstuvwxyz{|}~·–—‘’“”…★";
            float scale = 1f;
            foreach (var c in FindObjectsByType<Canvas>(FindObjectsSortMode.None))
                if (c.isRootCanvas && c.renderMode != RenderMode.WorldSpace && c.GetComponent<CanvasScaler>()) { scale = c.scaleFactor; break; }
            int[] sizes = { 11, 12, 13, 14, 15, 16, 18, 19, 20, 22, 24, 26, 30, 34 };
            foreach (var f in new[] { UiTheme.Body, UiTheme.Display })
            {
                if (!f || !f.dynamic) continue;
                foreach (int s in sizes)
                {
                    int px = Mathf.Max(1, Mathf.RoundToInt(s * scale));
                    f.RequestCharactersInTexture(chars, px, FontStyle.Normal);
                    f.RequestCharactersInTexture(chars, px, FontStyle.Bold);
                }
            }
        }
    }
}
