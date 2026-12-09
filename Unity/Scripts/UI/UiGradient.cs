using UnityEngine;
using UnityEngine.UI;

namespace HeroesOfEgypt.UI
{
    /// <summary>Vertical colour gradient on a UI graphic (title text gold -> lantern orange). Multiplies the graphic colour.</summary>
    public class UiGradient : BaseMeshEffect
    {
        public Color top = Color.white;
        public Color bottom = new Color(1f, 0.75f, 0.3f);

        public override void ModifyMesh(VertexHelper vh)
        {
            if (!IsActive() || vh.currentVertCount == 0) return;
            var v = new UIVertex();
            float min = float.MaxValue, max = float.MinValue;
            for (int i = 0; i < vh.currentVertCount; i++)
            {
                vh.PopulateUIVertex(ref v, i);
                min = Mathf.Min(min, v.position.y); max = Mathf.Max(max, v.position.y);
            }
            float h = Mathf.Max(0.01f, max - min);
            for (int i = 0; i < vh.currentVertCount; i++)
            {
                vh.PopulateUIVertex(ref v, i);
                Color c = Color.Lerp(bottom, top, (v.position.y - min) / h);
                v.color = (Color32)((Color)v.color * c);
                vh.SetUIVertex(v, i);
            }
        }

        public void Set(Color t, Color b)
        {
            top = t; bottom = b;
            if (graphic) graphic.SetVerticesDirty();
        }
    }
}
