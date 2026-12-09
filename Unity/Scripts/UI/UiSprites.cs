using System;
using System.Collections.Generic;
using UnityEngine;

namespace HeroesOfEgypt.UI
{
    /// <summary>
    /// All UI shapes are drawn in code (signed distance fields, anti-aliased): rounded panels, rings, soft shadows,
    /// circles, arrows, the crescent, stars, the eight-point khatam star and a tiling Islamic star pattern.
    /// No image files are imported. Sprites are white; tint them with Image.color.
    /// </summary>
    public static class UiSprites
    {
        static readonly Dictionary<string, Sprite> Cache = new Dictionary<string, Sprite>();

        static Sprite Get(string key, Func<Sprite> make)
        {
            if (Cache.TryGetValue(key, out var s) && s) return s;
            s = make();
            Cache[key] = s;
            return s;
        }

        /// <summary>Rounded rectangle, 9-sliced (corner radius in UI units).</summary>
        public static Sprite Rounded(int radius = 16) => Get("round" + radius, () =>
        {
            int pad = 2, size = 2 * (radius + pad) + 2;
            return Make(size, size, (x, y) => Cover(SdRoundRect(x, y, size, size, pad, radius)), new Vector4(radius + pad, radius + pad, radius + pad, radius + pad));
        });

        /// <summary>Outline of a rounded rectangle, 9-sliced.</summary>
        public static Sprite RoundedRing(int radius = 16, float thickness = 2f) => Get($"ring{radius}_{thickness}", () =>
        {
            int pad = 2, size = 2 * (radius + pad) + 2;
            return Make(size, size, (x, y) => Cover(Mathf.Abs(SdRoundRect(x, y, size, size, pad, radius) + thickness * 0.5f) - thickness * 0.5f),
                        new Vector4(radius + pad, radius + pad, radius + pad, radius + pad));
        });

        /// <summary>Soft drop shadow / glow around a rounded rectangle, 9-sliced. Place it larger than the panel by `blur`.</summary>
        public static Sprite Shadow(int radius = 16, int blur = 18) => Get($"shadow{radius}_{blur}", () =>
        {
            int pad = blur, size = 2 * (radius + pad) + 2;
            return Make(size, size, (x, y) =>
            {
                float d = SdRoundRect(x, y, size, size, pad, radius);
                float a = Mathf.Clamp01(1f - Mathf.Max(0f, d) / blur);
                return a * a * (3f - 2f * a);
            }, new Vector4(radius + pad, radius + pad, radius + pad, radius + pad));
        });

        public static Sprite Circle => Get("circle", () => Shape(128, p => p.magnitude - 0.96f));
        public static Sprite CircleRing => Get("circlering", () => Shape(128, p => Mathf.Abs(p.magnitude - 0.9f) - 0.06f));
        public static Sprite Diamond => Get("diamond", () => Shape(64, p => (Mathf.Abs(p.x) + Mathf.Abs(p.y) - 0.92f) * 0.7071f));
        public static Sprite DiamondRing => Get("diamondring", () => Shape(64, p => Mathf.Abs((Mathf.Abs(p.x) + Mathf.Abs(p.y) - 0.84f) * 0.7071f) - 0.045f));
        public static Sprite Triangle => Get("tri", () => Shape(64, p => SdPolygon(p, new Vector2(0f, 0.9f), new Vector2(0.85f, -0.7f), new Vector2(-0.85f, -0.7f))));
        public static Sprite Chevron => Get("chev", () => Shape(64, p => SdPolygon(p, new Vector2(-0.35f, 0.9f), new Vector2(0.55f, 0f), new Vector2(-0.35f, -0.9f), new Vector2(-0.6f, -0.65f), new Vector2(0.05f, 0f), new Vector2(-0.6f, 0.65f))));
        public static Sprite Check => Get("check", () => Shape(64, p => SdPolygon(p, new Vector2(-0.85f, 0.05f), new Vector2(-0.6f, 0.3f), new Vector2(-0.25f, -0.05f), new Vector2(0.62f, 0.8f), new Vector2(0.87f, 0.55f), new Vector2(-0.25f, -0.55f))));
        public static Sprite Cross => Get("cross", () => Shape(64, p =>
        {
            var q = new Vector2(Mathf.Abs(p.x + p.y), Mathf.Abs(p.x - p.y)) * 0.7071f;
            float a = Mathf.Max(q.x - 0.15f, q.y - 0.85f), b = Mathf.Max(q.y - 0.15f, q.x - 0.85f);
            return Mathf.Min(a, b);
        }));

        /// <summary>Ramadan crescent (opening to the right, like the decorations).</summary>
        public static Sprite Crescent => Get("crescent", () => Shape(128, p =>
            Mathf.Max(p.magnitude - 0.92f, -((p - new Vector2(0.38f, 0.16f)).magnitude - 0.78f))));

        public static Sprite Star5 => Get("star5", () => Shape(128, p => SdPolygon(p, StarPoints(5, 0.95f, 0.42f, 90f))));

        /// <summary>The eight-point star (khatam / Rub el Hizb): two overlapping squares.</summary>
        public static Sprite Khatam => Get("khatam", () => Shape(128, p => SdPolygon(p, StarPoints(8, 0.95f, 0.95f * 0.7654f, 90f))));
        public static Sprite KhatamOutline => Get("khatamline", () =>
        {
            var pts = StarPoints(8, 0.9f, 0.9f * 0.7654f, 90f);
            return Shape(128, p => Mathf.Abs(SdPolygon(p, pts)) - 0.05f);
        });

        /// <summary>Tiling Islamic star lattice for backgrounds (use Image.type = Tiled at low alpha).</summary>
        public static Sprite Pattern => Get("pattern", () =>
        {
            const int size = 160;
            var star = StarPoints(8, 0.36f, 0.36f * 0.7654f, 90f);
            var small = StarPoints(4, 0.16f, 0.07f, 45f);
            float px = 2f / size;
            return Make(size, size, (x, y) =>
            {
                var p = new Vector2((x + 0.5f) / size * 2f - 1f, (y + 0.5f) / size * 2f - 1f);   // -1..1, tile corners at +-1
                float d = Mathf.Abs(SdPolygon(p, star)) - px * 1.2f;
                foreach (var c in new[] { new Vector2(-1, -1), new Vector2(1, -1), new Vector2(-1, 1), new Vector2(1, 1) })
                    d = Mathf.Min(d, Mathf.Abs(SdPolygon(p - c, star)) - px * 1.2f);
                foreach (var c in new[] { new Vector2(0, -1), new Vector2(0, 1), new Vector2(-1, 0), new Vector2(1, 0) })
                    d = Mathf.Min(d, SdPolygon(p - c, small));
                return Cover(d / px);
            }, Vector4.zero, TextureWrapMode.Repeat);
        });

        /// <summary>Alpha 1 at the bottom fading to 0 at the top (rotate/flip the Image for other directions).</summary>
        public static Sprite FadeUp => Get("fadeup", () => Make(4, 128, (x, y) => { float t = 1f - (y + 0.5f) / 128f; return t * t; }, Vector4.zero));
        /// <summary>Alpha 1 at the left fading to 0 at the right.</summary>
        public static Sprite FadeRight => Get("faderight", () => Make(256, 4, (x, y) => { float t = 1f - (x + 0.5f) / 256f; return Mathf.SmoothStep(0f, 1f, t); }, Vector4.zero));
        /// <summary>Horizontal band: opaque in the middle, transparent at top and bottom.</summary>
        public static Sprite Band => Get("band", () => Make(4, 128, (x, y) => { float t = Mathf.Abs((y + 0.5f) / 128f * 2f - 1f); return 1f - t * t; }, Vector4.zero));
        /// <summary>Thin line fading out at both ends (dividers).</summary>
        public static Sprite LineFade => Get("linefade", () => Make(256, 4, (x, y) => { float t = Mathf.Abs((x + 0.5f) / 256f * 2f - 1f); return 1f - t * t * t; }, Vector4.zero));
        /// <summary>Clear in the middle, rising to opaque at the edges and corners (a screen-edge flash when hurt).</summary>
        public static Sprite Vignette => Get("vignette", () => Make(128, 128, (x, y) =>
        {
            float u = (x + 0.5f) / 128f * 2f - 1f, v = (y + 0.5f) / 128f * 2f - 1f;
            float d = Mathf.Max(Mathf.Sqrt(u * u + v * v) / 1.4142f, Mathf.Max(Mathf.Abs(u), Mathf.Abs(v)) * 0.92f);
            float t = Mathf.InverseLerp(0.55f, 1f, d);
            return t * t * (3f - 2f * t);
        }, Vector4.zero));
        /// <summary>Soft round glow.</summary>
        public static Sprite Glow => Get("glow", () => Shape(128, p => 0f, p => { float t = Mathf.Clamp01(1f - p.magnitude); return t * t; }));

        // ---------- helpers ----------
        static float Cover(float signedDistancePx) => Mathf.Clamp01(0.5f - signedDistancePx);

        static float SdRoundRect(int x, int y, int w, int h, int pad, float r)
        {
            float px = x + 0.5f - w * 0.5f, py = y + 0.5f - h * 0.5f;
            float bx = w * 0.5f - pad, by = h * 0.5f - pad;
            float qx = Mathf.Abs(px) - (bx - r), qy = Mathf.Abs(py) - (by - r);
            float outside = new Vector2(Mathf.Max(qx, 0f), Mathf.Max(qy, 0f)).magnitude;
            return outside + Mathf.Min(Mathf.Max(qx, qy), 0f) - r;
        }

        static Vector2[] StarPoints(int points, float outer, float inner, float startDeg)
        {
            var v = new Vector2[points * 2];
            for (int i = 0; i < v.Length; i++)
            {
                float a = (startDeg + i * 180f / points) * Mathf.Deg2Rad;
                float r = i % 2 == 0 ? outer : inner;
                v[i] = new Vector2(Mathf.Cos(a), Mathf.Sin(a)) * r;
            }
            return v;
        }

        /// <summary>Signed distance to a simple polygon (negative inside). After Inigo Quilez.</summary>
        static float SdPolygon(Vector2 p, params Vector2[] v)
        {
            float d = Vector2.Dot(p - v[0], p - v[0]), s = 1f;
            for (int i = 0, j = v.Length - 1; i < v.Length; j = i, i++)
            {
                Vector2 e = v[j] - v[i], w = p - v[i];
                Vector2 b = w - e * Mathf.Clamp01(Vector2.Dot(w, e) / Vector2.Dot(e, e));
                d = Mathf.Min(d, Vector2.Dot(b, b));
                bool c1 = p.y >= v[i].y, c2 = p.y < v[j].y, c3 = e.x * w.y > e.y * w.x;
                if ((c1 && c2 && c3) || (!c1 && !c2 && !c3)) s = -s;
            }
            return s * Mathf.Sqrt(d);
        }

        /// <summary>Square sprite from a distance function in -1..1 space (distance in the same units).</summary>
        static Sprite Shape(int size, Func<Vector2, float> sd, Func<Vector2, float> alphaOverride = null)
        {
            float px = 2f / size;
            return Make(size, size, (x, y) =>
            {
                var p = new Vector2((x + 0.5f) / size * 2f - 1f, (y + 0.5f) / size * 2f - 1f);
                return alphaOverride != null ? alphaOverride(p) : Cover(sd(p) / px);
            }, Vector4.zero);
        }

        static Sprite Make(int w, int h, Func<int, int, float> alpha, Vector4 border, TextureWrapMode wrap = TextureWrapMode.Clamp)
        {
            var tex = new Texture2D(w, h, TextureFormat.RGBA32, false) { name = "HoE_UI", wrapMode = wrap, filterMode = FilterMode.Bilinear, hideFlags = HideFlags.DontSave };
            var px = new Color32[w * h];
            for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++)
                px[y * w + x] = new Color32(255, 255, 255, (byte)Mathf.RoundToInt(Mathf.Clamp01(alpha(x, y)) * 255f));
            tex.SetPixels32(px);
            tex.Apply(false, true);
            var s = Sprite.Create(tex, new Rect(0, 0, w, h), new Vector2(0.5f, 0.5f), 100f, 0, SpriteMeshType.FullRect, border);
            s.hideFlags = HideFlags.DontSave;
            return s;
        }
    }
}
