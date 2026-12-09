using HeroesOfEgypt.UI;
using UnityEngine;

namespace HeroesOfEgypt.World
{
    /// <summary>
    /// Writes a shop or street sign at runtime: an Arabic line (properly joined and right-to-left, with an OS font that
    /// has Arabic letters) and a Latin line, centred on the board and scaled to fit it. Fonts are taken from the system at
    /// runtime, so no font files ship with the game.
    /// </summary>
    public class SignText : MonoBehaviour
    {
        [TextArea] public string arabic;
        public string english;
        public Color color = Color.white;
        [Tooltip("Board size in metres (local X = width, local Y = height); the text faces local +Z.")]
        public Vector2 size = new Vector2(4f, 0.9f);
        public bool twoSided;

        TextMesh[] _lines;
        int _fitFrames = 2;
        static Material _template;

        /// <summary>A depth-tested text material for this font (Unity's default font material draws through walls).</summary>
        static Material TextMaterial(Font font)
        {
            if (font == null) return null;
            if (_template == null) _template = Resources.Load<Material>("HoE_SignText");
            if (_template == null) { var sh = Shader.Find("HoE/SignText"); if (sh != null) _template = new Material(sh); }
            if (_template == null) return font.material;
            var m = new Material(_template) { mainTexture = font.material.mainTexture };
            return m;
        }

        void OnEnable() { Font.textureRebuilt += OnFontRebuilt; }
        void OnDisable() { Font.textureRebuilt -= OnFontRebuilt; }
        void OnFontRebuilt(Font f)
        {
            if (_lines == null) return;
            foreach (var tm in _lines)
                if (tm != null && tm.font == f) tm.GetComponent<MeshRenderer>().sharedMaterial.mainTexture = f.material.mainTexture;
        }

        void Start()
        {
            bool hasAr = !string.IsNullOrEmpty(arabic), hasEn = !string.IsNullOrEmpty(english);
            if (!hasAr && !hasEn) { enabled = false; return; }
            var list = new System.Collections.Generic.List<TextMesh>();
            foreach (float side in twoSided ? new[] { 1f, -1f } : new[] { 1f })
            {
                if (hasAr) list.Add(Line(ArabicShaper.FixRtl(arabic), UiTheme.Arabic, side, hasEn ? 0.22f : 0f, hasEn ? 0.55f : 0.85f));
                if (hasEn) list.Add(Line(english, UiTheme.Body, side, hasAr ? -0.25f : 0f, hasAr ? 0.38f : 0.7f));
            }
            _lines = list.ToArray();
        }

        TextMesh Line(string text, Font font, float side, float yFrac, float hFrac)
        {
            var go = new GameObject("Text");
            go.transform.SetParent(transform, false);
            go.transform.localPosition = new Vector3(0f, yFrac * size.y, 0.015f * side);
            go.transform.localRotation = side > 0 ? Quaternion.Euler(0f, 180f, 0f) : Quaternion.identity;   // TextMesh reads toward -Z
            var tm = go.AddComponent<TextMesh>();
            tm.font = font; tm.fontSize = 96; tm.characterSize = 0.1f;
            tm.anchor = TextAnchor.MiddleCenter; tm.alignment = TextAlignment.Center;
            tm.color = color; tm.text = text;
            var mr = go.GetComponent<MeshRenderer>();
            if (font != null) mr.sharedMaterial = TextMaterial(font);
            mr.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            go.name = "Text (" + hFrac.ToString("0.00") + ")";
            return tm;
        }

        // the text mesh only exists after the first render: then scale each line to fit its share of the board
        void LateUpdate()
        {
            if (_lines == null || --_fitFrames > 0) return;
            foreach (var tm in _lines)
            {
                if (tm == null) continue;
                var mr = tm.GetComponent<MeshRenderer>();
                var b = mr.localBounds;
                if (b.size.x < 1e-4f || b.size.y < 1e-4f) continue;
                float hFrac = float.Parse(tm.gameObject.name.Substring(6, 4), System.Globalization.CultureInfo.InvariantCulture);
                float s = Mathf.Min(size.x * 0.9f / b.size.x, size.y * hFrac / b.size.y);
                tm.transform.localScale = Vector3.one * s;
            }
            _fitFrames = int.MaxValue;
        }
    }
}
