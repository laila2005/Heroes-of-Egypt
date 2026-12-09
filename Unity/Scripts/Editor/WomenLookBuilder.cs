using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

namespace HeroesOfEgypt.EditorTools
{
    /// <summary>
    /// The hijabi women built by Tools/build_hijabi_women.py:
    ///   * Art/Characters/Woman_Abaya.fbx: a woman in a snug hijab and a long, loose abaya with a thin trim. The street
    ///     crowds get five colour variants of her (plain and floral hijabs; black, navy and mocha abayas), and Hagga
    ///     Samira wears her too.
    ///   * Art/Characters/DrMai_Hijabi.fbx: Dr. Mai Salem, the professor (dark grey hijab, thin glasses, a long teal
    ///     tunic, straight dark trousers, grey shoes).
    /// This class gives the models their materials (and makes the floral prints and the soft blush texture).
    /// </summary>
    public static class WomenLookBuilder
    {
        internal const string AbayaModel = RamadanSceneBuilder.Root + "/Art/Characters/Woman_Abaya.fbx";
        internal const string MaiModel = RamadanSceneBuilder.Root + "/Art/Characters/DrMai_Hijabi.fbx";
        const string Dir = RamadanSceneBuilder.GenDir + "/Women";

        public static bool HasAbaya => AssetDatabase.LoadAssetAtPath<GameObject>(AbayaModel) != null;
        public static bool HasMai => AssetDatabase.LoadAssetAtPath<GameObject>(MaiModel) != null;

        /// <summary>Dr. Mai's model when it has been built, the given fallback otherwise.</summary>
        internal static string MaiModelOr(string fallback) => HasMai ? MaiModel : fallback;

        internal enum Print { Plain, FloralCream, FloralNavy }

        /// <summary>One woman's colours: skin, abaya, its trim, hijab (and its print), shoes; and her height.</summary>
        internal sealed class Look
        {
            public readonly string name;
            public readonly Color32 skin, robe, trim, hijab, shoes;
            public readonly Print print;
            public readonly float height;

            public Look(string name, Color32 skin, Color32 robe, Color32 trim, Color32 hijab, Print print, Color32 shoes, float height)
            {
                this.name = name; this.skin = skin; this.robe = robe; this.trim = trim; this.hijab = hijab;
                this.print = print; this.shoes = shoes; this.height = height;
            }
        }

        static Color32 C(byte r, byte g, byte b) => new Color32(r, g, b, 255);

        /// <summary>The street variants (prefab names start with "W_": CrowdSpawner treats them as women).</summary>
        internal static readonly Look[] Street =
        {
            new Look("W_Abaya_Floral", C(232, 198, 170), C(22, 22, 26), C(176, 104, 116), C(255, 255, 255), Print.FloralCream, C(30, 28, 28), 1.62f),
            new Look("W_Abaya_Beige", C(214, 172, 138), C(24, 24, 28), C(168, 138, 96), C(212, 194, 168), Print.Plain, C(52, 40, 32), 1.65f),
            new Look("W_Abaya_Navy", C(198, 152, 116), C(30, 36, 62), C(150, 154, 170), C(190, 192, 200), Print.Plain, C(26, 26, 30), 1.60f),
            new Look("W_Abaya_Mocha", C(226, 188, 158), C(66, 48, 40), C(196, 170, 128), C(255, 255, 255), Print.FloralNavy, C(58, 42, 32), 1.66f),
            new Look("W_Abaya_Black", C(220, 180, 150), C(18, 18, 20), C(70, 70, 74), C(34, 34, 38), Print.Plain, C(20, 20, 22), 1.63f),
        };

        /// <summary>Hagga Samira, who cooks Iftar for the neighbours: a black abaya with a gold trim and a warm brown hijab.</summary>
        internal static readonly Look Samira =
            new Look("Npc_HaggaSamira", C(210, 166, 132), C(20, 20, 22), C(176, 142, 92), C(122, 88, 70), Print.Plain, C(40, 32, 28), 1.60f);

        /// <summary>Generic rig (same skeleton as the Quaternius base), so the locomotion controllers and SitPose work.</summary>
        internal static void PrepareImporter()
        {
            foreach (var path in new[] { AbayaModel, MaiModel })
                if (AssetImporter.GetAtPath(path) is ModelImporter mi && mi.animationType != ModelImporterAnimationType.Generic)
                {
                    mi.animationType = ModelImporterAnimationType.Generic;
                    mi.SaveAndReimport();
                }
        }

        /// <summary>Dress an instance of Woman_Abaya.fbx in one look.</summary>
        internal static void DressAbaya(GameObject model, Look v)
        {
            if (model == null || v == null) return;
            RamadanSceneBuilder.EnsureFolder(Dir);
            string p = v.name + "_";
            var hijabTex = v.print == Print.Plain ? null : Floral(v.print);
            var mats = new Dictionary<string, Material>
            {
                ["Abaya_Skin"] = Lit(p + "Skin", v.skin, 0.32f),
                ["Abaya_Robe"] = Lit(p + "Robe", v.robe, 0.28f),            // a soft sheen, like crepe
                ["Abaya_Legs"] = Lit(p + "Legs", v.robe, 0.2f),
                ["Abaya_Trim"] = Lit(p + "Trim", v.trim, 0.35f),
                ["Abaya_Hijab"] = Lit(p + "Hijab", v.hijab, 0.12f, hijabTex),
                ["Abaya_Shoes"] = Lit(p + "Shoes", v.shoes, 0.4f),
                ["Abaya_Eyes"] = Lit("Abaya_Eyes", C(248, 246, 242), 0.5f),
                ["Abaya_Iris"] = Lit("Abaya_Iris", C(74, 46, 28), 0.75f),
                ["Abaya_Pupil"] = Lit("Abaya_Pupil", C(26, 16, 10), 0.7f),
                ["Abaya_EyeShine"] = Unlit("Abaya_EyeShine", C(255, 255, 255)),
                ["Abaya_Brows"] = Lit("Abaya_Brows", C(44, 30, 24), 0.1f),
                ["Abaya_Liner"] = Lit("Abaya_Liner", C(30, 22, 20), 0.4f),
                ["Abaya_Lips"] = Lit("Abaya_Lips", C(168, 92, 90), 0.4f),
                ["Abaya_Blush"] = Transparent("Abaya_Blush", new Color32(232, 132, 128, 90), BlushFade()),
            };
            Apply(model, mats, v.name);
        }

        /// <summary>Dress an instance of DrMai_Hijabi.fbx.</summary>
        internal static void DressMai(GameObject model)
        {
            if (model == null) return;
            RamadanSceneBuilder.EnsureFolder(Dir);
            var mats = new Dictionary<string, Material>
            {
                ["Mai_Skin"] = Lit("Mai_Skin", C(232, 198, 172), 0.32f),
                ["Mai_Eyes"] = Lit("Mai_Eyes", C(248, 246, 242), 0.5f),
                ["Mai_Iris"] = Lit("Mai_Iris", C(84, 54, 34), 0.75f),
                ["Mai_Pupil"] = Lit("Mai_Pupil", C(26, 16, 10), 0.7f),
                ["Mai_EyeShine"] = Unlit("Mai_EyeShine", C(255, 255, 255)),
                ["Mai_Brows"] = Lit("Mai_Brows", C(52, 38, 30), 0.1f),
                ["Mai_Hijab"] = Lit("Mai_Hijab", C(72, 74, 80), 0.12f),
                ["Mai_Tunic"] = Lit("Mai_Tunic", C(38, 112, 116), 0.2f),
                ["Mai_Trousers"] = Lit("Mai_Trousers", C(44, 46, 52), 0.15f),
                ["Mai_Shoes"] = Lit("Mai_Shoes", C(128, 128, 132), 0.35f),
                ["Mai_Glasses"] = Lit("Mai_Glasses", C(28, 28, 32), 0.65f),
                ["Mai_Liner"] = Lit("Mai_Liner", C(30, 22, 20), 0.4f),
                ["Mai_Lips"] = Lit("Mai_Lips", C(160, 92, 88), 0.4f),
                ["Mai_Blush"] = Transparent("Mai_Blush", new Color32(226, 136, 128, 70), BlushFade()),
            };
            Apply(model, mats, "Dr. Mai");
        }

        static void Apply(GameObject model, Dictionary<string, Material> mats, string who)
        {
            var missing = new HashSet<string>();
            foreach (var r in model.GetComponentsInChildren<Renderer>(true))
            {
                var shared = r.sharedMaterials;
                bool small = false;
                for (int i = 0; i < shared.Length; i++)
                {
                    string n = shared[i] ? shared[i].name.Replace(" (Instance)", "") : "";
                    if (!mats.TryGetValue(n, out var m)) { missing.Add(n); continue; }
                    shared[i] = m;
                    if (n.EndsWith("_Blush") || n.EndsWith("_Liner") || n.EndsWith("_Lips") || n.EndsWith("_Iris") || n.EndsWith("_Glasses")) small = true;
                }
                r.sharedMaterials = shared;
                if (small) r.shadowCastingMode = ShadowCastingMode.Off;          // tiny face details: no shadow specks
                if (r is SkinnedMeshRenderer smr) smr.updateWhenOffscreen = false;
            }
            if (missing.Count > 0) Debug.LogWarning($"[HoE Builder] {who}: materials not mapped: {string.Join(", ", missing)}");
        }

        // ------------------------------------------------------------------ materials and textures

        static Material Lit(string name, Color32 c, float smooth, Texture2D tex = null)
        {
            var m = new Material(Shader.Find("Universal Render Pipeline/Lit")) { name = name };
            m.SetColor("_BaseColor", c);
            m.SetFloat("_Smoothness", smooth);
            m.SetFloat("_Metallic", 0f);
            if (tex) m.SetTexture("_BaseMap", tex);
            return RamadanSceneBuilder.Persist(m, $"{Dir}/{name}.mat");
        }

        static Material Unlit(string name, Color32 c)
        {
            var m = new Material(Shader.Find("Universal Render Pipeline/Unlit")) { name = name };
            m.SetColor("_BaseColor", c);
            return RamadanSceneBuilder.Persist(m, $"{Dir}/{name}.mat");
        }

        static Material Transparent(string name, Color32 c, Texture2D tex)
        {
            var m = new Material(Shader.Find("Universal Render Pipeline/Lit")) { name = name };
            m.SetColor("_BaseColor", c);
            m.SetTexture("_BaseMap", tex);
            m.SetFloat("_Smoothness", 0.2f);
            m.SetFloat("_Surface", 1f); m.SetFloat("_Blend", 0f);
            m.SetOverrideTag("RenderType", "Transparent");
            m.SetInt("_SrcBlend", (int)BlendMode.SrcAlpha);
            m.SetInt("_DstBlend", (int)BlendMode.OneMinusSrcAlpha);
            m.SetInt("_SrcBlendAlpha", (int)BlendMode.One);
            m.SetInt("_DstBlendAlpha", (int)BlendMode.OneMinusSrcAlpha);
            m.SetInt("_ZWrite", 0);
            m.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
            m.renderQueue = (int)RenderQueue.Transparent;
            return RamadanSceneBuilder.Persist(m, $"{Dir}/{name}.mat");
        }

        static Texture2D SaveTexture(string name, Texture2D t, bool repeat, bool alpha)
        {
            string path = $"{Dir}/{name}.png";
            File.WriteAllBytes(path, t.EncodeToPNG());
            Object.DestroyImmediate(t);
            AssetDatabase.ImportAsset(path, ImportAssetOptions.ForceUpdate);
            if (AssetImporter.GetAtPath(path) is TextureImporter ti)
            {
                ti.wrapMode = repeat ? TextureWrapMode.Repeat : TextureWrapMode.Clamp;
                ti.mipmapEnabled = true; ti.anisoLevel = 4; ti.sRGBTexture = true;
                ti.alphaIsTransparency = alpha;
                ti.SaveAndReimport();
            }
            return AssetDatabase.LoadAssetAtPath<Texture2D>(path);
        }

        static Texture2D _blush;

        /// <summary>A soft round fade for the cheeks (white; the material tints it).</summary>
        static Texture2D BlushFade()
        {
            if (_blush) return _blush;
            const int N = 64;
            var t = new Texture2D(N, N, TextureFormat.RGBA32, true);
            var px = new Color32[N * N];
            for (int y = 0; y < N; y++)
                for (int x = 0; x < N; x++)
                {
                    float u = (x + 0.5f) / N * 2f - 1f, v = (y + 0.5f) / N * 2f - 1f;
                    float a = Mathf.Clamp01(1f - Mathf.Sqrt(u * u + v * v * 1.3f)); a = a * a * (3f - 2f * a);
                    px[y * N + x] = new Color32(255, 255, 255, (byte)(a * 255f));
                }
            t.SetPixels32(px); t.Apply();
            return _blush = SaveTexture("Women_BlushFade", t, false, true);
        }

        static readonly Dictionary<Print, Texture2D> _floral = new Dictionary<Print, Texture2D>();

        /// <summary>A small tileable floral print for the scarves (the hijab's texture coordinates repeat it 8 times around
        /// and once every 11 cm down): five-petal flowers with a centre and two leaves, a few dots between them.</summary>
        static Texture2D Floral(Print print)
        {
            if (_floral.TryGetValue(print, out var cached) && cached) return cached;
            bool cream = print == Print.FloralCream;
            Color bg = cream ? (Color)C(238, 229, 216) : C(38, 50, 86);
            Color[] petals = cream
                ? new Color[] { C(206, 122, 134), C(178, 72, 86), C(232, 170, 150) }
                : new Color[] { C(238, 234, 226), C(150, 182, 222), C(226, 196, 206) };
            Color centre = cream ? (Color)C(232, 192, 96) : C(232, 200, 120);
            Color leaf = cream ? (Color)C(128, 150, 108) : C(104, 140, 118);
            const int N = 256, G = 3;
            var px = new Color[N * N];
            for (int i = 0; i < px.Length; i++) px[i] = bg;
            var rnd = new System.Random(cream ? 11 : 23);
            float F() => (float)rnd.NextDouble();
            for (int gx = 0; gx < G; gx++)
                for (int gy = 0; gy < G; gy++)
                {
                    float cx = (gx + 0.5f + (F() - 0.5f) * 0.5f) * N / G, cy = (gy + 0.5f + (F() - 0.5f) * 0.5f) * N / G;
                    float R = N * (0.07f + 0.03f * F());
                    var pc = petals[rnd.Next(petals.Length)];
                    float a0 = F() * Mathf.PI * 2f;
                    for (int l = 0; l < 2; l++)
                    {
                        float la = a0 + Mathf.PI * (0.3f + l * 1.1f) + F() * 0.4f;
                        Ellipse(px, N, cx + Mathf.Cos(la) * R * 1.15f, cy + Mathf.Sin(la) * R * 1.15f, R * 0.62f, R * 0.26f, la, leaf);
                    }
                    for (int k = 0; k < 5; k++)
                    {
                        float a = a0 + k * Mathf.PI * 2f / 5f;
                        Ellipse(px, N, cx + Mathf.Cos(a) * R * 0.52f, cy + Mathf.Sin(a) * R * 0.52f, R * 0.5f, R * 0.38f, a, pc);
                    }
                    Ellipse(px, N, cx, cy, R * 0.26f, R * 0.26f, 0f, centre);
                }
            for (int d = 0; d < 14; d++)
            {
                float r = N * 0.008f;
                Ellipse(px, N, F() * N, F() * N, r, r, 0f, petals[rnd.Next(petals.Length)]);
            }
            var t = new Texture2D(N, N, TextureFormat.RGBA32, true);
            t.SetPixels(px); t.Apply();
            return _floral[print] = SaveTexture(cream ? "Hijab_FloralCream" : "Hijab_FloralNavy", t, true, false);
        }

        /// <summary>A filled, anti-aliased, rotated ellipse that wraps around the tile's edges.</summary>
        static void Ellipse(Color[] px, int n, float cx, float cy, float rx, float ry, float ang, Color c)
        {
            float ca = Mathf.Cos(ang), sa = Mathf.Sin(ang);
            float rmax = Mathf.Max(rx, ry) + 2f, rmin = Mathf.Min(rx, ry);
            for (int y = Mathf.FloorToInt(cy - rmax); y <= Mathf.CeilToInt(cy + rmax); y++)
                for (int x = Mathf.FloorToInt(cx - rmax); x <= Mathf.CeilToInt(cx + rmax); x++)
                {
                    float dx = x + 0.5f - cx, dy = y + 0.5f - cy;
                    float u = (dx * ca + dy * sa) / rx, v = (-dx * sa + dy * ca) / ry;
                    float a = Mathf.Clamp01(0.5f - (Mathf.Sqrt(u * u + v * v) - 1f) * rmin);
                    if (a <= 0f) continue;
                    int ix = ((x % n) + n) % n, iy = ((y % n) + n) % n;
                    px[iy * n + ix] = Color.Lerp(px[iy * n + ix], c, a);
                }
        }
    }
}
