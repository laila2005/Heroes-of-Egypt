using System.Collections.Generic;
using System.IO;
using HeroesOfEgypt.Players;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace HeroesOfEgypt.EditorTools
{
    /// <summary>
    /// Nour as a hijabi student (Art/Characters/Nour_Hijabi.fbx, built by Tools/build_nour_v2.py): her materials (fair
    /// skin, a smooth one-piece hijab, a long open charcoal coat over a cream top, a long black plisse skirt, black tights,
    /// white sneakers, winged eyeliner, beauty mark, rosy cheeks), the HeroLook component that colours the hijab from the
    /// saved setting, and the portraits the title screen's "Choose your hero" page shows.
    /// </summary>
    public static class HeroLookBuilder
    {
        internal const string NourHijabiModel = RamadanSceneBuilder.Root + "/Art/Characters/Nour_Hijabi.fbx";
        internal const string ZainHeroModel = RamadanSceneBuilder.Root + "/Art/Characters/Zain_Hero.fbx";   // Tools/blender_build_zain.py
        internal const string ZainSuitModel = RamadanSceneBuilder.Root + "/Art/Characters/Zain_Suit.fbx";   // Tools/blender_build_zain_suit.py
        const string Dir = RamadanSceneBuilder.GenDir + "/Nour";
        const string ZainDir = RamadanSceneBuilder.GenDir + "/Zain";
        internal const string PortraitDir = RamadanSceneBuilder.Root + "/Resources/HoE_UI/Portraits";

        public static bool HasHijabiModel => AssetDatabase.LoadAssetAtPath<GameObject>(NourHijabiModel) != null;

        /// <summary>The model to use for Nour (the hijabi one when it has been built, the plain base model otherwise).</summary>
        internal static string NourModelOr(string fallback) => HasHijabiModel ? NourHijabiModel : fallback;

        public static bool HasZainModel => AssetDatabase.LoadAssetAtPath<GameObject>(ZainHeroModel) != null;

        /// <summary>The model to use for Zain (the stylised varsity-jacket one when it has been built).</summary>
        internal static string ZainModelOr(string fallback) => HasZainModel ? ZainHeroModel : fallback;

        /// <summary>Generic rig (same as the Quaternius base), so the locomotion controller and SitPose work unchanged.</summary>
        internal static void PrepareImporter()
        {
            foreach (var path in new[] { NourHijabiModel, ZainHeroModel, ZainSuitModel })
                if (AssetImporter.GetAtPath(path) is ModelImporter mi && mi.animationType != ModelImporterAnimationType.Generic)
                {
                    mi.animationType = ModelImporterAnimationType.Generic;
                    mi.SaveAndReimport();
                }
        }

        static void EnsureDir(string path)
        {
            if (AssetDatabase.IsValidFolder(path)) return;
            var parent = Path.GetDirectoryName(path).Replace('\\', '/');
            EnsureDir(parent);
            AssetDatabase.CreateFolder(parent, Path.GetFileName(path));
        }

        static Material Lit(string name, Color32 c, float smooth, Texture2D tex = null)
        {
            var m = new Material(Shader.Find("Universal Render Pipeline/Lit")) { name = name };
            m.SetColor("_BaseColor", c);
            m.SetFloat("_Smoothness", smooth);
            m.SetFloat("_Metallic", 0f);
            if (tex) m.SetTexture("_BaseMap", tex);
            return RamadanSceneBuilder.Persist(m, $"{DirFor(name)}/{name}.mat");
        }

        static string DirFor(string name) => name.StartsWith("Zain_") ? ZainDir : Dir;

        /// <summary>Catchlights: always bright, whatever the light.</summary>
        static Material Unlit(string name, Color32 c)
        {
            var m = new Material(Shader.Find("Universal Render Pipeline/Unlit")) { name = name };
            m.SetColor("_BaseColor", c);
            return RamadanSceneBuilder.Persist(m, $"{DirFor(name)}/{name}.mat");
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

        /// <summary>A soft round fade for the cheeks (white; the material tints it pink).</summary>
        static Texture2D BlushTexture()
        {
            const int N = 64;
            var t = new Texture2D(N, N, TextureFormat.RGBA32, true);
            var px = new Color32[N * N];
            for (int y = 0; y < N; y++)
                for (int x = 0; x < N; x++)
                {
                    float u = (x + 0.5f) / N * 2f - 1f, v = (y + 0.5f) / N * 2f - 1f;
                    float r = Mathf.Sqrt(u * u * 1.0f + v * v * 1.3f);
                    float a = Mathf.Clamp01(1f - r); a = a * a * (3f - 2f * a);
                    px[y * N + x] = new Color32(255, 255, 255, (byte)(a * 255f));
                }
            t.SetPixels32(px); t.Apply();
            return SaveTexture("Nour_BlushFade", t, false, true);
        }

        /// <summary>Give Nour's model her materials and the hijab-colour component. Returns the HeroLook (or null).</summary>
        internal static HeroLook DressNour(GameObject model)
        {
            if (model == null) return null;
            EnsureDir(Dir);
            var mats = new System.Collections.Generic.Dictionary<string, Material>
            {
                ["Nour_Skin"] = Lit("Nour_Skin", new Color32(242, 212, 194, 255), 0.32f),
                ["Nour_Eyes"] = Lit("Nour_Eyes", new Color32(248, 246, 242, 255), 0.5f),          // the whites
                ["Nour_Iris"] = Lit("Nour_Iris", new Color32(112, 68, 38, 255), 0.75f),
                ["Nour_Pupil"] = Lit("Nour_Pupil", new Color32(26, 16, 10, 255), 0.7f),
                ["Nour_EyeShine"] = Unlit("Nour_EyeShine", new Color32(255, 255, 255, 255)),
                ["Nour_Brows"] = Lit("Nour_Brows", new Color32(66, 44, 33, 255), 0.1f),
                ["Nour_Coat"] = Lit("Nour_Coat", new Color32(58, 56, 62, 255), 0.12f),
                ["Nour_Top"] = Lit("Nour_Top", new Color32(236, 229, 216, 255), 0.08f),
                ["Nour_Skirt"] = Lit("Nour_Skirt", new Color32(28, 28, 32, 255), 0.3f),          // a little sheen on the pleats
                ["Nour_Tights"] = Lit("Nour_Tights", new Color32(30, 30, 34, 255), 0.2f),
                ["Nour_Sneakers"] = Lit("Nour_Sneakers", new Color32(242, 242, 238, 255), 0.35f),
                ["Nour_Hijab"] = Lit("Nour_Hijab", HeroLook.HijabColours[0].colour, 0.12f),
                ["Nour_Liner"] = Lit("Nour_Liner", new Color32(30, 22, 20, 255), 0.4f),
                ["Nour_Lips"] = Lit("Nour_Lips", new Color32(176, 88, 90, 255), 0.4f),
                ["Nour_Blush"] = Transparent("Nour_Blush", new Color32(236, 128, 128, 120), BlushTexture()),
            };
            HeroLook look = null;
            foreach (var r in model.GetComponentsInChildren<Renderer>(true))
            {
                var shared = r.sharedMaterials;
                bool face = false;
                for (int i = 0; i < shared.Length; i++)
                {
                    string n = shared[i] ? shared[i].name.Replace(" (Instance)", "") : "";
                    if (!mats.TryGetValue(n, out var m)) continue;
                    shared[i] = m;
                    if (n == "Nour_Hijab")
                    {
                        if (!model.TryGetComponent(out look)) look = model.AddComponent<HeroLook>();
                        look.hijab = r; look.hijabSlot = i;
                    }
                    if (n == "Nour_Blush" || n == "Nour_Liner" || n == "Nour_Lips" || n == "Nour_Iris") face = true;
                }
                r.sharedMaterials = shared;
                if (face) r.shadowCastingMode = ShadowCastingMode.Off;      // tiny face details: no shadow specks on her face
                if (r is SkinnedMeshRenderer smr) smr.updateWhenOffscreen = false;
            }
            return look;
        }

        /// <summary>Zain's materials: royal blue varsity jacket with light grey sleeves and white trim, dark jeans,
        /// white sneakers, warm skin, brown eyes with catchlights.</summary>
        internal static void DressZain(GameObject model)
        {
            if (model == null) return;
            EnsureDir(ZainDir);
            var mats = new System.Collections.Generic.Dictionary<string, Material>
            {
                ["Zain_Skin"] = Lit("Zain_Skin", new Color32(222, 172, 132, 255), 0.3f),
                ["Zain_Hair"] = Lit("Zain_Hair", new Color32(52, 36, 28, 255), 0.38f),
                ["Zain_Brows"] = Lit("Zain_Brows", new Color32(46, 31, 24, 255), 0.1f),
                ["Zain_Eyes"] = Lit("Zain_Eyes", new Color32(246, 244, 240, 255), 0.5f),
                ["Zain_Iris"] = Lit("Zain_Iris", new Color32(98, 62, 36, 255), 0.75f),
                ["Zain_Pupil"] = Lit("Zain_Pupil", new Color32(24, 15, 10, 255), 0.7f),
                ["Zain_EyeShine"] = Unlit("Zain_EyeShine", new Color32(255, 255, 255, 255)),
                ["Zain_Lash"] = Lit("Zain_Lash", new Color32(34, 24, 20, 255), 0.2f),
                ["Zain_Jacket"] = Lit("Zain_Jacket", new Color32(38, 70, 170, 255), 0.18f),
                ["Zain_Sleeves"] = Lit("Zain_Sleeves", new Color32(214, 215, 220, 255), 0.12f),
                ["Zain_Trim"] = Lit("Zain_Trim", new Color32(242, 242, 240, 255), 0.12f),
                ["Zain_Jeans"] = Lit("Zain_Jeans", new Color32(40, 52, 88, 255), 0.12f),
                ["Zain_Sneakers"] = Lit("Zain_Sneakers", new Color32(246, 246, 244, 255), 0.35f),
                ["Zain_SneakerAccent"] = Lit("Zain_SneakerAccent", new Color32(150, 192, 232, 255), 0.3f),
                // the suit for presentation day (AddZainSuit)
                ["Zain_Suit"] = Lit("Zain_Suit", new Color32(40, 46, 64, 255), 0.3f),
                ["Zain_Shirt"] = Lit("Zain_Shirt", new Color32(244, 244, 240, 255), 0.15f),
                ["Zain_Tie"] = Lit("Zain_Tie", new Color32(118, 28, 42, 255), 0.45f),
                ["Zain_Shoes"] = Lit("Zain_Shoes", new Color32(22, 20, 20, 255), 0.7f),
            };
            var missing = new System.Collections.Generic.HashSet<string>();
            foreach (var r in model.GetComponentsInChildren<Renderer>(true))
            {
                var shared = r.sharedMaterials;
                bool eyes = false;
                for (int i = 0; i < shared.Length; i++)
                {
                    string n = shared[i] ? shared[i].name.Replace(" (Instance)", "") : "";
                    if (!mats.TryGetValue(n, out var m)) { missing.Add(n); continue; }
                    shared[i] = m;
                    if (n == "Zain_Iris") eyes = true;
                }
                r.sharedMaterials = shared;
                if (eyes) r.shadowCastingMode = ShadowCastingMode.Off;
                if (r is SkinnedMeshRenderer smr) smr.updateWhenOffscreen = false;
            }
            if (missing.Count > 0) Debug.LogWarning("[HoE Builder] Zain materials not mapped: " + string.Join(", ", missing));
        }

        /// <summary>Zain's suit for presentation day: the body, trousers and shoes of Art/Characters/Zain_Suit.fbx (the same
        /// Quaternius rig) moved onto Zain's own skeleton, so his head, face and animations stay his. Hidden until a chapter
        /// asks for formal clothes (HeroOutfit). Call before DressZain, which gives the suit its materials.</summary>
        internal static void AddZainSuit(GameObject model)
        {
            if (model == null) return;
            var src = AssetDatabase.LoadAssetAtPath<GameObject>(ZainSuitModel);
            if (src == null) { Debug.LogWarning($"[HoE Builder] {ZainSuitModel} not found: Zain keeps his jacket on presentation day."); return; }
            var bones = new Dictionary<string, Transform>();
            foreach (var t in model.GetComponentsInChildren<Transform>(true)) if (!bones.ContainsKey(t.name)) bones[t.name] = t;
            var tmp = Object.Instantiate(src);
            var formal = new List<GameObject>();
            foreach (var smr in tmp.GetComponentsInChildren<SkinnedMeshRenderer>(true))
            {
                var b = smr.bones;
                bool ok = smr.rootBone != null && bones.ContainsKey(smr.rootBone.name);
                for (int i = 0; ok && i < b.Length; i++) ok = b[i] != null && bones.TryGetValue(b[i].name, out b[i]);
                if (!ok) { Debug.LogWarning($"[HoE Builder] Zain's suit: {smr.name} uses bones Zain's skeleton does not have."); continue; }
                var rootBone = bones[smr.rootBone.name];
                smr.transform.SetParent(model.transform, false);
                smr.bones = b; smr.rootBone = rootBone;
                smr.updateWhenOffscreen = false;
                smr.gameObject.SetActive(false);
                formal.Add(smr.gameObject);
            }
            Object.DestroyImmediate(tmp);
            if (formal.Count == 0) return;
            var casual = new List<GameObject>();
            foreach (var r in model.GetComponentsInChildren<SkinnedMeshRenderer>(true))
                if (r.name == "Zain_Body" || r.name == "Zain_Legs" || r.name == "Zain_Feet") casual.Add(r.gameObject);
            if (!model.TryGetComponent<HeroOutfit>(out var outfit)) outfit = model.AddComponent<HeroOutfit>();
            outfit.casualParts = casual.ToArray();
            outfit.formalParts = formal.ToArray();
            Debug.Log($"[HoE Builder] Zain's suit: {formal.Count} parts on his skeleton, {casual.Count} everyday parts swap out.");
        }

        /// <summary>Nour on presentation day: a navy coat over a crisp white top and polished black shoes, with her long
        /// black skirt and her hijab (its colour from the hero page stays). Call after DressNour.</summary>
        internal static void AddNourFormal(GameObject model)
        {
            if (model == null) return;
            EnsureDir(Dir);
            var swaps = new Dictionary<string, Material>
            {
                ["Nour_Coat"] = Lit("Nour_FormalCoat", new Color32(30, 40, 72, 255), 0.25f),
                ["Nour_Top"] = Lit("Nour_FormalTop", new Color32(248, 248, 246, 255), 0.15f),
                ["Nour_Sneakers"] = Lit("Nour_FormalShoes", new Color32(20, 18, 20, 255), 0.65f),
            };
            var renderers = new List<Renderer>();
            var from = new List<Material>(); var to = new List<Material>();
            foreach (var r in model.GetComponentsInChildren<Renderer>(true))
            {
                bool uses = false;
                foreach (var m in r.sharedMaterials)
                    if (m && swaps.TryGetValue(m.name, out var f))
                    {
                        uses = true;
                        if (!from.Contains(m)) { from.Add(m); to.Add(f); }
                    }
                if (uses) renderers.Add(r);
            }
            if (renderers.Count == 0) { Debug.LogWarning("[HoE Builder] Nour's formal look: none of her clothes found."); return; }
            if (!model.TryGetComponent<HeroOutfit>(out var outfit)) outfit = model.AddComponent<HeroOutfit>();
            outfit.renderers = renderers.ToArray();
            outfit.casualMaterials = from.ToArray();
            outfit.formalMaterials = to.ToArray();
        }

        // ------------------------------------------------------------------ portraits for the hero page

        [MenuItem("Heroes of Egypt/Render Hero Portraits", priority = 40)]
        public static void RenderPortraits()
        {
            EnsureDir(PortraitDir);
            var zain = AssetDatabase.LoadAssetAtPath<GameObject>(RamadanSceneBuilder.GenDir + "/Hero_Zain.prefab");
            var nour = AssetDatabase.LoadAssetAtPath<GameObject>(RamadanSceneBuilder.GenDir + "/Hero_Nour.prefab");
            if (zain) Portrait(zain, "Hero_Zain", -1);
            if (nour) for (int i = 0; i < HeroLook.HijabColours.Length; i++) Portrait(nour, "Hero_Nour_" + HeroLook.HijabColours[i].name, i);
            AssetDatabase.Refresh();
            foreach (var guid in AssetDatabase.FindAssets("t:Texture2D", new[] { PortraitDir }))
            {
                var p = AssetDatabase.GUIDToAssetPath(guid);
                if (AssetImporter.GetAtPath(p) is TextureImporter ti && (ti.textureType != TextureImporterType.Sprite || !ti.alphaIsTransparency))
                {
                    ti.textureType = TextureImporterType.Sprite; ti.alphaIsTransparency = true; ti.mipmapEnabled = false;
                    ti.SaveAndReimport();
                }
            }
            Debug.Log("[HoE Builder] Hero portraits rendered to " + PortraitDir);
        }

        static void Portrait(GameObject prefab, string file, int hijab)
        {
            const int W = 512, H = 640;
            var active = UnityEngine.SceneManagement.SceneManager.GetActiveScene();
            var tmp = UnityEditor.SceneManagement.EditorSceneManager.NewScene(UnityEditor.SceneManagement.NewSceneSetup.EmptyScene, UnityEditor.SceneManagement.NewSceneMode.Additive);
            UnityEngine.SceneManagement.SceneManager.SetActiveScene(tmp);
            var rt = new RenderTexture(W, H, 24, RenderTextureFormat.ARGB32) { antiAliasing = 8 };
            var fog = RenderSettings.fog; var amb = RenderSettings.ambientMode; var ambCol = RenderSettings.ambientLight;
            Material worn = null;
            try
            {
                RenderSettings.fog = false;
                RenderSettings.ambientMode = AmbientMode.Flat;
                RenderSettings.ambientLight = new Color(0.6f, 0.58f, 0.61f);
                var origin = new Vector3(0f, 2600f, 0f);         // high above the city, near the origin: far out (x 91 km) floats snap vertices to ~8 mm steps
                var key = new GameObject("Key").AddComponent<Light>();
                key.type = LightType.Directional; key.intensity = 0.9f; key.color = new Color(1f, 0.95f, 0.88f);
                key.transform.rotation = Quaternion.Euler(28f, 150f, 0f);
                var rim = new GameObject("Rim").AddComponent<Light>();
                rim.type = LightType.Directional; rim.intensity = 0.42f; rim.color = new Color(0.75f, 0.85f, 1f);
                rim.transform.rotation = Quaternion.Euler(20f, -40f, 0f);

                var go = (GameObject)PrefabUtility.InstantiatePrefab(prefab, tmp);
                go.transform.SetPositionAndRotation(origin, Quaternion.Euler(0f, 180f, 0f));       // facing the camera (-z)
                foreach (var c in go.GetComponentsInChildren<Camera>(true)) c.enabled = false;
                foreach (var l in go.GetComponentsInChildren<AudioListener>(true)) l.enabled = false;
                var anim = go.GetComponentInChildren<Animator>();
                if (anim && anim.runtimeAnimatorController)
                    foreach (var clip in anim.runtimeAnimatorController.animationClips)
                        if (clip.name.ToLowerInvariant().Contains("idle")) { clip.SampleAnimation(anim.gameObject, 0.4f); break; }
                if (hijab >= 0)
                {
                    var look = go.GetComponentInChildren<HeroLook>(true);
                    if (look && look.hijab)
                    {
                        var mats = look.hijab.sharedMaterials;
                        worn = new Material(mats[look.hijabSlot]);
                        worn.SetColor("_BaseColor", HeroLook.HijabColours[hijab].colour);
                        mats[look.hijabSlot] = worn; look.hijab.sharedMaterials = mats;
                    }
                }
                // frame the head and shoulders, a little from her right
                Transform head = null;
                foreach (var t in go.GetComponentsInChildren<Transform>(true)) if (t.name == "Head") { head = t; break; }
                Vector3 focus = head ? head.position + Vector3.up * 0.02f : origin + Vector3.up * 1.5f;
                var cam = new GameObject("Cam").AddComponent<Camera>();
                cam.fieldOfView = 22f; cam.nearClipPlane = 0.05f; cam.farClipPlane = 50f; cam.targetTexture = rt;
                cam.gameObject.AddComponent<UniversalAdditionalCameraData>().renderPostProcessing = false;
                var dir = Quaternion.Euler(0f, -18f, 0f) * new Vector3(0f, 0.05f, -1f);
                // the Head bone sits at the bottom of the skull: aim just below it so the whole head (and the top of the
                // hijab) and the shoulders fit (at 2.35 m the 22 degree view is ~0.9 m tall)
                var aim = focus + Vector3.down * 0.07f;
                cam.transform.position = aim + dir.normalized * 2.35f;
                cam.transform.LookAt(aim);

                // two renders (black and white backgrounds) give the alpha
                var black = Grab(cam, rt, Color.black, W, H);
                var white = Grab(cam, rt, Color.white, W, H);
                cam.targetTexture = null;
                var outPx = new Color[W * H];
                for (int i = 0; i < outPx.Length; i++)
                {
                    var b = black[i]; var w = white[i];
                    float a = Mathf.Clamp01(1f - ((w.r - b.r) + (w.g - b.g) + (w.b - b.b)) / 3f);
                    outPx[i] = a > 0.004f ? new Color(b.r / a, b.g / a, b.b / a, a) : Color.clear;
                }
                var tex = new Texture2D(W, H, TextureFormat.RGBA32, false);
                tex.SetPixels(outPx); tex.Apply();
                File.WriteAllBytes($"{PortraitDir}/{file}.png", tex.EncodeToPNG());
                Object.DestroyImmediate(tex);
            }
            finally
            {
                if (worn) Object.DestroyImmediate(worn);
                RenderSettings.fog = fog; RenderSettings.ambientMode = amb; RenderSettings.ambientLight = ambCol;
                rt.Release(); Object.DestroyImmediate(rt);
                UnityEngine.SceneManagement.SceneManager.SetActiveScene(active);
                UnityEditor.SceneManagement.EditorSceneManager.CloseScene(tmp, true);
            }
        }

        static Color[] Grab(Camera cam, RenderTexture rt, Color bg, int w, int h)
        {
            cam.clearFlags = CameraClearFlags.SolidColor; cam.backgroundColor = bg;
            var req = new UniversalRenderPipeline.SingleCameraRequest { destination = rt };
            if (RenderPipeline.SupportsRenderRequest(cam, req)) RenderPipeline.SubmitRenderRequest(cam, req); else cam.Render();
            var prev = RenderTexture.active; RenderTexture.active = rt;
            var t = new Texture2D(w, h, TextureFormat.RGBA32, false);
            t.ReadPixels(new Rect(0, 0, w, h), 0, 0); t.Apply();
            RenderTexture.active = prev;
            var px = t.GetPixels();
            Object.DestroyImmediate(t);
            return px;
        }
    }
}
