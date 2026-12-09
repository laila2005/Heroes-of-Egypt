using UnityEngine;

namespace HeroesOfEgypt.Story
{
    /// <summary>
    /// A painted sign or banner with text (the workshop sign, the Orientation Day banner, the graduation poster).
    /// The 3D text is made when the game starts, with Unity's built-in font, so the scene builder's material fixes never touch it.
    /// Latin letters only (the font cannot shape Arabic).
    /// </summary>
    public class StorySign : MonoBehaviour
    {
        [TextArea(1, 4)] public string text = "Sign";
        public Color color = Color.white;
        [Tooltip("Height of one line of text in metres.")]
        public float lineHeight = 0.18f;
        public Vector3 localOffset = new Vector3(0f, 0f, -0.02f);
        public bool bothSides;

        void Start()
        {
            var font = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
            if (font == null) return;
            Make(font, localOffset, Quaternion.identity);
            if (bothSides) Make(font, new Vector3(localOffset.x, localOffset.y, -localOffset.z), Quaternion.Euler(0f, 180f, 0f));
        }

        void Make(Font font, Vector3 pos, Quaternion rot)
        {
            var go = new GameObject("Text");
            go.transform.SetParent(transform, false);
            go.transform.localPosition = pos;
            go.transform.localRotation = rot;
            var ls = transform.lossyScale;
            // undo the board's own scale so the letters keep their proportions
            go.transform.localScale = new Vector3(1f / Mathf.Max(0.001f, ls.x), 1f / Mathf.Max(0.001f, ls.y), 1f / Mathf.Max(0.001f, ls.z));
            var tm = go.AddComponent<TextMesh>();
            tm.font = font;
            tm.text = text;
            tm.anchor = TextAnchor.MiddleCenter;
            tm.alignment = TextAlignment.Center;
            tm.fontSize = 64;
            tm.characterSize = lineHeight * 10f / 64f * 1.4f;
            tm.color = color;
            var mr = go.GetComponent<MeshRenderer>();
            if (mr) { mr.sharedMaterial = font.material; mr.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off; }
        }
    }
}
