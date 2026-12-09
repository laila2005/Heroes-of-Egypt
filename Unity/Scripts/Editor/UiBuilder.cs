using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using HeroesOfEgypt.Story;
using HeroesOfEgypt.UI;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem.UI;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using UnityEngine.SceneManagement;

namespace HeroesOfEgypt.EditorTools
{
    /// <summary>
    /// Builds the title-screen scene (Assets/_Project/Scenes/MainMenu.unity): a Ramadan alley in Islamic Cairo at dusk
    /// with string lights, hanging lanterns, a giant fanous and the crescent, minarets and domes against the dusk sky,
    /// bloom, and a slowly drifting camera. The menu itself is UGUI built at runtime by MainMenuController.
    /// Also copies the asset credits into Resources (for player builds) and keeps MainMenu first in Build Settings.
    /// The in-game HUD needs no builder step: UiServices adds it at runtime to every scene with a HeroJoinManager.
    /// </summary>
    public static class UiBuilder
    {
        const string Root = "Assets/_Project";
        public const string MenuScenePath = Root + "/Scenes/MainMenu.unity";
        public const string WorldScenePath = Root + "/Scenes/RamadanNights_Test.unity";
        const string MenuDir = Root + "/UI/MainMenu";
        const string MatDir = MenuDir + "/Materials";
        const string ResDir = Root + "/UI/Resources";
        const string CreditsAssetPath = ResDir + "/" + CreditsText.ResourceName + ".txt";
        const string SkyHdr = Root + "/ThirdParty/PolyHaven/HDRIs/qwantani_dusk_2_puresky_2k.hdr";
        const string Deco = Root + "/Seasons/Ramadan/Decorations";
        const string Tex = Root + "/ThirdParty/PolyHaven/Textures";

        [MenuItem("Heroes of Egypt/Build Main Menu Scene", priority = 0)]
        public static void BuildMainMenuScene()
        {
            if (!Application.isBatchMode && !EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            if (GraphicsSettings.defaultRenderPipeline == null) RamadanSceneBuilder.SetupURP();
            AssetDatabase.Refresh();
            EnsureFolder(Root + "/Scenes"); EnsureFolder(MatDir); EnsureFolder(ResDir);
            CopyCreditsToResources();

            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            var rnd = new System.Random(1448);

            // ---------- sky, light, fog ----------
            var sky = MakeSky();
            if (sky) RenderSettings.skybox = sky;
            RenderSettings.ambientMode = AmbientMode.Trilight;
            RenderSettings.ambientSkyColor = new Color(0.24f, 0.25f, 0.42f);
            RenderSettings.ambientEquatorColor = new Color(0.26f, 0.19f, 0.22f);
            RenderSettings.ambientGroundColor = new Color(0.07f, 0.06f, 0.07f);
            RenderSettings.fog = true; RenderSettings.fogMode = FogMode.Exponential;
            RenderSettings.fogDensity = 0.0042f;
            RenderSettings.fogColor = new Color(0.33f, 0.25f, 0.29f);

            var moon = new GameObject("Moonlight").AddComponent<Light>();
            moon.type = LightType.Directional; moon.color = new Color(0.58f, 0.64f, 0.95f); moon.intensity = 0.35f;
            moon.shadows = LightShadows.Soft; moon.shadowStrength = 0.6f;
            moon.transform.rotation = Quaternion.Euler(22f, 200f, 0f);           // from behind the skyline: rim light on the minarets
            RenderSettings.sun = moon;

            // ---------- camera ----------
            var camGo = new GameObject("Menu Camera", typeof(Camera), typeof(AudioListener));
            camGo.tag = "MainCamera";
            var cam = camGo.GetComponent<Camera>();
            cam.fieldOfView = 52f; cam.nearClipPlane = 0.1f; cam.farClipPlane = 1500f;
            cam.clearFlags = CameraClearFlags.Skybox; cam.allowHDR = true;
            camGo.transform.SetPositionAndRotation(new Vector3(0f, 1.65f, 0f), Quaternion.Euler(-7f, 0f, 0f));
            var camData = cam.GetUniversalAdditionalCameraData();
            camData.renderPostProcessing = true;
            camData.antialiasing = AntialiasingMode.SubpixelMorphologicalAntiAliasing;
            camGo.AddComponent<MenuCameraDrift>();

            // ---------- post-processing ----------
            var vol = new GameObject("PostProcessing").AddComponent<Volume>();
            vol.isGlobal = true; vol.priority = 10f; vol.sharedProfile = MakePostFx();

            // ---------- the alley, the decorations, the skyline ----------
            var env = new GameObject("Environment").transform;
            BuildAlley(env, rnd);
            BuildSkyline(env, rnd);
            foreach (var t in env.GetComponentsInChildren<Transform>(true))
                GameObjectUtility.SetStaticEditorFlags(t.gameObject, StaticEditorFlags.BatchingStatic);
            var deco = new GameObject("Ramadan_Decorations").transform;
            BuildDecorations(deco);

            // ---------- UI ----------
            new GameObject("EventSystem", typeof(EventSystem), typeof(InputSystemUIInputModule));
            new GameObject("_MainMenu").AddComponent<MainMenuController>();

            // imported lanterns / decorations come with built-in or glTF shaders: convert them like the world scene does
            RamadanSceneBuilder.FixMaterialsForURP(scene);
            EditorSceneManager.SaveScene(scene, MenuScenePath);
            EnsureBuildSettings(true);
            AssetDatabase.SaveAssets();
            Debug.Log("[HoE UI] Main menu scene built: " + MenuScenePath + " (first in Build Settings). Press Play to try it.");
        }

        // =====================================================================================
        // Build settings and credits
        // =====================================================================================

        /// <summary>MainMenu first, then the Cairo world scene, then everything else as it was (campus scene kept if listed).</summary>
        public static void EnsureBuildSettings(bool addMissing)
        {
            var list = EditorBuildSettings.scenes.ToList();
            bool hasMenu = list.Any(s => s.path == MenuScenePath);
            if (!hasMenu && !(addMissing && File.Exists(MenuScenePath))) return;
            var menu = list.FirstOrDefault(s => s.path == MenuScenePath) ?? new EditorBuildSettingsScene(MenuScenePath, true);
            var world = list.FirstOrDefault(s => s.path == WorldScenePath);
            if (world == null && addMissing && File.Exists(WorldScenePath)) world = new EditorBuildSettingsScene(WorldScenePath, true);
            var ordered = new List<EditorBuildSettingsScene>();
            if (addMissing) menu.enabled = true;
            ordered.Add(menu);
            if (world != null) { if (addMissing) world.enabled = true; ordered.Add(world); }
            ordered.AddRange(list.Where(s => s.path != MenuScenePath && s.path != WorldScenePath));
            bool same = ordered.Count == list.Count && ordered.Select(s => s.path + s.enabled).SequenceEqual(list.Select(s => s.path + s.enabled));
            if (!same) EditorBuildSettings.scenes = ordered.ToArray();
        }

        /// <summary>Copy the asset credit files into Resources/HoE_Credits.txt so the credits screen works in a player build.</summary>
        public static void CopyCreditsToResources()
        {
            EnsureFolder(ResDir);
            var files = new List<(string, string)>();
            foreach (var rel in CreditsText.SourceFiles)
            {
                var p = Path.Combine(Application.dataPath, rel);
                if (File.Exists(p)) files.Add((rel, File.ReadAllText(p)));
                else Debug.LogWarning("[HoE UI] Credits file not found: Assets/" + rel);
            }
            string text = CreditsText.Combine(files);
            string full = Path.Combine(Path.GetDirectoryName(Application.dataPath) ?? "", CreditsAssetPath);
            if (File.Exists(full) && File.ReadAllText(full) == text) return;
            File.WriteAllText(full, text, new UTF8Encoding(false));
            AssetDatabase.ImportAsset(CreditsAssetPath);
        }

        // =====================================================================================
        // Look
        // =====================================================================================

        static Material MakeSky()
        {
            var tex = AssetDatabase.LoadAssetAtPath<Texture>(SkyHdr);
            var shader = Shader.Find("Skybox/Panoramic");
            if (tex == null || shader == null)
            {
                Debug.LogWarning("[HoE UI] Dusk HDRI or Skybox/Panoramic missing; using the Cairo dusk sky material if present.");
                return AssetDatabase.LoadAssetAtPath<Material>(Root + "/Generated/Sky_CairoDusk.mat");
            }
            string path = MenuDir + "/Sky_MenuDusk.mat";
            var mat = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (mat == null) { mat = new Material(shader); mat = RamadanSceneBuilder.Persist(mat, path); }
            mat.shader = shader;
            mat.SetTexture("_MainTex", tex);
            if (mat.HasProperty("_Mapping")) mat.SetFloat("_Mapping", 1f);
            if (mat.HasProperty("_Exposure")) mat.SetFloat("_Exposure", 0.42f);           // with bloom on, 0.8 burnt the afterglow to white
            if (mat.HasProperty("_Tint")) mat.SetColor("_Tint", new Color(0.52f, 0.49f, 0.55f));    // 0.5 = neutral; a touch of violet
            if (mat.HasProperty("_Rotation")) mat.SetFloat("_Rotation", SkyRotationFacing(tex, 6f));
            EditorUtility.SetDirty(mat);
            return mat;
        }

        /// <summary>Rotation that puts the brightest part of the HDRI horizon (the afterglow) in front of the camera at `yaw`.</summary>
        static float SkyRotationFacing(Texture tex, float yaw)
        {
            const int W = 512, H = 256;
            try
            {
                var rt = RenderTexture.GetTemporary(W, H, 0, RenderTextureFormat.ARGBHalf, RenderTextureReadWrite.Linear);
                Graphics.Blit(tex, rt);
                var prev = RenderTexture.active;
                RenderTexture.active = rt;
                var read = new Texture2D(W, H, TextureFormat.RGBAHalf, false, true);
                read.ReadPixels(new Rect(0, 0, W, H), 0, 0);
                read.Apply();
                RenderTexture.active = prev;
                RenderTexture.ReleaseTemporary(rt);
                var px = read.GetPixels();
                Object.DestroyImmediate(read);

                var col = new float[W];
                for (int x = 0; x < W; x++)
                for (int y = (int)(H * 0.40f); y < (int)(H * 0.60f); y++) col[x] += px[y * W + x].grayscale;
                float best = -1f; int bestX = 0;
                for (int x = 0; x < W; x++)
                {
                    float s = 0f;
                    for (int k = -24; k <= 24; k++) s += col[(x + k + W) % W];
                    if (s > best) { best = s; bestX = x; }
                }
                float u = (bestX + 0.5f) / W;

                // Skybox/Panoramic samples the unrotated mesh direction: dir = RotY(world, -rotation), u = 0.5 - atan2(z, x) / 2pi
                Vector3 d = Quaternion.Euler(0f, yaw, 0f) * Vector3.forward;
                float bestErr = float.MaxValue, bestRot = 0f;
                for (int r = 0; r < 360; r++)
                {
                    float a = -r * Mathf.Deg2Rad, cs = Mathf.Cos(a), sn = Mathf.Sin(a);
                    float rx = cs * d.x - sn * d.z, rz = sn * d.x + cs * d.z;
                    float uu = Mathf.Repeat(0.5f - Mathf.Atan2(rz, rx) / (2f * Mathf.PI), 1f);
                    float err = Mathf.Abs(Mathf.DeltaAngle(uu * 360f, u * 360f));
                    if (err < bestErr) { bestErr = err; bestRot = r; }
                }
                return bestRot;
            }
            catch (System.Exception e)
            {
                Debug.LogWarning("[HoE UI] Could not analyse the sky texture (" + e.Message + "); sky rotation left at 0.");
                return 0f;
            }
        }

        static VolumeProfile MakePostFx()
        {
            string path = MenuDir + "/PostFX_MainMenu.asset";
            var profile = AssetDatabase.LoadAssetAtPath<VolumeProfile>(path);
            if (profile == null) { profile = ScriptableObject.CreateInstance<VolumeProfile>(); profile = RamadanSceneBuilder.Persist(profile, path); }
            if (!profile.TryGet(out Bloom bloom)) bloom = profile.Add<Bloom>(true);
            bloom.intensity.Override(1.15f); bloom.threshold.Override(0.95f); bloom.scatter.Override(0.72f);
            bloom.tint.Override(new Color(1f, 0.9f, 0.78f));
            if (!profile.TryGet(out Tonemapping tone)) tone = profile.Add<Tonemapping>(true);
            tone.mode.Override(TonemappingMode.ACES);
            if (!profile.TryGet(out ColorAdjustments ca)) ca = profile.Add<ColorAdjustments>(true);
            ca.postExposure.Override(0.25f); ca.contrast.Override(12f); ca.saturation.Override(14f);
            if (!profile.TryGet(out Vignette vig)) vig = profile.Add<Vignette>(true);
            vig.intensity.Override(0.33f); vig.smoothness.Override(0.45f); vig.color.Override(new Color(0.05f, 0.03f, 0.08f));
            EditorUtility.SetDirty(profile);
            return profile;
        }

        // =====================================================================================
        // Environment (primitives only: light to load)
        // =====================================================================================

        const float AlleyHalfWidth = 7f, AlleyEnd = 30f;

        static void BuildAlley(Transform env, System.Random rnd)
        {
            var root = new GameObject("Alley").transform;
            root.SetParent(env, false);
            var ground = Mat("M_Menu_Cobbles", new Color(0.55f, 0.5f, 0.47f), 0.25f, $"{Tex}/patterned_cobblestone/patterned_cobblestone_diff_2k.jpg", new Vector2(4f, 4f),
                             normal: $"{Tex}/patterned_cobblestone/patterned_cobblestone_nor_gl_2k.jpg");
            var far = Mat("M_Menu_Ground", new Color(0.16f, 0.14f, 0.14f), 0.1f);
            // the alley floor in tiles (so every lantern light reaches the stones), then the wide ground
            for (int i = 0; i < 5; i++)
                Prim(PrimitiveType.Plane, "Floor_" + i, root, new Vector3(0f, 0f, 5f + i * 10f), new Vector3(2.4f, 1f, 1f), ground, shadows: false);
            Prim(PrimitiveType.Plane, "Ground", root, new Vector3(0f, -0.02f, 150f), new Vector3(80f, 1f, 40f), far, shadows: false);

            var walls = new[]
            {
                Mat("M_Menu_Facade_Ochre", new Color(0.78f, 0.6f, 0.43f), 0.08f, $"{Tex}/painted_plaster_wall/painted_plaster_wall_diff_2k.jpg", new Vector2(2f, 3f)),
                Mat("M_Menu_Facade_Sand", new Color(0.8f, 0.7f, 0.56f), 0.08f, $"{Tex}/old_sandstone_02/old_sandstone_02_diff_2k.jpg", new Vector2(2f, 3f)),
                Mat("M_Menu_Facade_Rose", new Color(0.72f, 0.5f, 0.46f), 0.08f, $"{Tex}/rough_plaster_brick/rough_plaster_brick_diff_2k.jpg", new Vector2(2f, 3f)),
            };
            var glassDark = Mat("M_Menu_Window_Dark", new Color(0.04f, 0.045f, 0.06f), 0.85f);
            var warm = Mat("M_Menu_Window_Warm", Color.black, 0.6f, emission: new Color(1f, 0.6f, 0.28f) * 2.2f);
            var dim = Mat("M_Menu_Window_Dim", Color.black, 0.6f, emission: new Color(0.95f, 0.55f, 0.3f) * 0.7f);
            var cool = Mat("M_Menu_Window_TV", Color.black, 0.6f, emission: new Color(0.55f, 0.75f, 1f) * 0.9f);
            var shutter = Mat("M_Menu_Shutter", new Color(0.22f, 0.24f, 0.26f), 0.35f, $"{Tex}/painted_metal_shutter/painted_metal_shutter_diff_2k.jpg", new Vector2(2f, 1f));
            var stone = Mat("M_Menu_Stone", new Color(0.45f, 0.4f, 0.36f), 0.15f);
            var signs = new[]
            {
                Mat("M_Menu_Sign_Orange", Color.black, 0.5f, emission: new Color(1f, 0.45f, 0.1f) * 2.4f),
                Mat("M_Menu_Sign_Teal", Color.black, 0.5f, emission: new Color(0.1f, 0.85f, 0.75f) * 1.8f),
                Mat("M_Menu_Sign_White", Color.black, 0.5f, emission: new Color(1f, 0.92f, 0.8f) * 1.8f),
                Mat("M_Menu_Sign_Green", Color.black, 0.5f, emission: new Color(0.2f, 1f, 0.4f) * 1.8f),
            };

            float[][] left = { new[] { 2f, 9f, 11f }, new[] { 9f, 14f, 14.5f }, new[] { 14f, 21f, 10f }, new[] { 21f, AlleyEnd, 15f } };
            float[][] right = { new[] { 2f, 8f, 9f }, new[] { 8f, 15f, 13f }, new[] { 15f, 20f, 16.5f }, new[] { 20f, AlleyEnd, 11f } };
            for (int side = -1; side <= 1; side += 2)
            {
                var blocks = side < 0 ? left : right;
                for (int b = 0; b < blocks.Length; b++)
                {
                    float z0 = blocks[b][0], z1 = blocks[b][1], h = blocks[b][2], len = z1 - z0;
                    var wall = Prim(PrimitiveType.Cube, $"Building_{(side < 0 ? "L" : "R")}{b}", root,
                                    new Vector3(side * (AlleyHalfWidth + 4f), h / 2f, (z0 + z1) / 2f), new Vector3(8f, h, len), walls[(b + (side < 0 ? 0 : 1)) % walls.Length]);
                    float face = side * (AlleyHalfWidth - 0.03f);
                    // cornice
                    Prim(PrimitiveType.Cube, "Cornice", wall.transform.parent, new Vector3(side * (AlleyHalfWidth - 0.15f), h - 0.4f, (z0 + z1) / 2f), new Vector3(0.4f, 0.35f, len), stone);
                    // ground floor: a shop with a lit sign, or a closed shutter
                    bool open = rnd.NextDouble() < 0.6;
                    Prim(PrimitiveType.Cube, "Shopfront", root, new Vector3(face, 1.45f, (z0 + z1) / 2f), new Vector3(0.08f, 2.9f, len - 1.4f), open ? warm : shutter);
                    Prim(PrimitiveType.Cube, "Sign", root, new Vector3(side * (AlleyHalfWidth - 0.08f), 3.25f, (z0 + z1) / 2f), new Vector3(0.12f, 0.55f, Mathf.Min(len - 2f, 4.5f)), signs[rnd.Next(signs.Length)]);
                    // windows above
                    for (float y = 5f; y < h - 1.6f; y += 3.2f)
                    for (float z = z0 + 1.4f; z < z1 - 1f; z += 2.5f)
                    {
                        double r = rnd.NextDouble();
                        var m = r < 0.38 ? warm : r < 0.55 ? dim : r < 0.62 ? cool : glassDark;
                        Prim(PrimitiveType.Cube, "Window", root, new Vector3(face, y, z), new Vector3(0.06f, 1.5f, 0.95f), m, shadows: false);
                        if (rnd.NextDouble() < 0.22)
                        {
                            Prim(PrimitiveType.Cube, "Balcony", root, new Vector3(side * (AlleyHalfWidth - 0.45f), y - 0.95f, z), new Vector3(0.9f, 0.12f, 1.7f), stone);
                            Prim(PrimitiveType.Cube, "Railing", root, new Vector3(side * (AlleyHalfWidth - 0.88f), y - 0.5f, z), new Vector3(0.05f, 0.8f, 1.7f), shutter);
                        }
                    }
                }
            }
            // low houses framing the far end of the alley
            Prim(PrimitiveType.Cube, "House_FarL", root, new Vector3(-17f, 6f, 46f), new Vector3(16f, 12f, 10f), walls[0]);
            Prim(PrimitiveType.Cube, "House_FarR", root, new Vector3(19f, 4.5f, 52f), new Vector3(18f, 9f, 12f), walls[2]);
        }

        static void BuildSkyline(Transform env, System.Random rnd)
        {
            var root = new GameObject("Skyline").transform;
            root.SetParent(env, false);
            var dark = Mat("M_Menu_Silhouette", new Color(0.085f, 0.08f, 0.1f), 0.05f);
            var lit = Mat("M_Menu_FarWindow", Color.black, 0.5f, emission: new Color(1f, 0.62f, 0.3f) * 1.6f);
            var green = Mat("M_Menu_MinaretLights", Color.black, 0.5f, emission: new Color(0.25f, 1f, 0.45f) * 2.6f);
            var white = Mat("M_Menu_MinaretLightsWhite", Color.black, 0.5f, emission: new Color(1f, 0.95f, 0.85f) * 2.2f);

            // the mosque at the end of the street: dome on a drum, two minarets with lit balconies
            Prim(PrimitiveType.Cylinder, "Mosque_Drum", root, new Vector3(5f, 7f, 92f), new Vector3(18f, 7f, 18f), dark, shadows: false);
            Prim(PrimitiveType.Sphere, "Mosque_Dome", root, new Vector3(5f, 14f, 92f), new Vector3(18f, 16f, 18f), dark, shadows: false);
            Prim(PrimitiveType.Sphere, "Mosque_Finial", root, new Vector3(5f, 23f, 92f), new Vector3(0.8f, 2.2f, 0.8f), dark, shadows: false);
            Prim(PrimitiveType.Cube, "Mosque_Hall", root, new Vector3(5f, 5f, 104f), new Vector3(34f, 10f, 22f), dark, shadows: false);
            Minaret(root, new Vector3(-9f, 0f, 86f), 48f, dark, green);
            Minaret(root, new Vector3(19f, 0f, 86f), 44f, dark, green);

            // the Citadel hill with the Muhammad Ali mosque's pencil minarets, far behind on the right
            Prim(PrimitiveType.Sphere, "Citadel_Hill", root, new Vector3(75f, -12f, 345f), new Vector3(260f, 70f, 140f), dark, shadows: false);
            var cit = new Vector3(52f, 20f, 312f);
            Prim(PrimitiveType.Cube, "Citadel_Mosque", root, cit + new Vector3(0f, 12f, 0f), new Vector3(48f, 24f, 48f), dark, shadows: false);
            Prim(PrimitiveType.Cylinder, "Citadel_Drum", root, cit + new Vector3(0f, 28f, 0f), new Vector3(26f, 5f, 26f), dark, shadows: false);
            Prim(PrimitiveType.Sphere, "Citadel_Dome", root, cit + new Vector3(0f, 33f, 0f), new Vector3(28f, 24f, 28f), dark, shadows: false);
            foreach (float dx in new[] { -27f, 27f })
            {
                Prim(PrimitiveType.Cylinder, "Citadel_Minaret", root, cit + new Vector3(dx, 40f, -20f), new Vector3(3f, 40f, 3f), dark, shadows: false);
                Prim(PrimitiveType.Sphere, "Citadel_MinaretTip", root, cit + new Vector3(dx, 82f, -20f), new Vector3(3f, 9f, 3f), dark, shadows: false);
                foreach (float y in new[] { 48f, 64f })
                    Prim(PrimitiveType.Cylinder, "Citadel_Balcony", root, cit + new Vector3(dx, y, -20f), new Vector3(4.6f, 0.4f, 4.6f), white, shadows: false);
            }

            // the city: blocks, lit windows, more minarets ("the city of a thousand minarets")
            for (int i = 0; i < 150; i++)
            {
                float z = 60f + (float)rnd.NextDouble() * 320f;
                float x = ((float)rnd.NextDouble() * 2f - 1f) * (80f + z * 0.9f);
                if (Mathf.Abs(x - 5f) < 26f && z < 125f) continue;                // keep the mosque clear
                float w = 10f + (float)rnd.NextDouble() * 22f, d = 10f + (float)rnd.NextDouble() * 16f;
                float h = 8f + (float)rnd.NextDouble() * (14f + z * 0.06f);
                var b = Prim(PrimitiveType.Cube, "Block", root, new Vector3(x, h / 2f, z), new Vector3(w, h, d), dark, shadows: false);
                b.transform.localRotation = Quaternion.Euler(0f, (float)rnd.NextDouble() * 20f - 10f, 0f);
                if (rnd.NextDouble() < 0.55)
                {
                    int n = 2 + rnd.Next(6);
                    for (int k = 0; k < n; k++)
                    {
                        var p = new Vector3(((float)rnd.NextDouble() - 0.5f) * 0.8f, ((float)rnd.NextDouble() - 0.5f) * 0.8f, -0.51f);
                        var win = Prim(PrimitiveType.Cube, "Lit", b.transform, p, new Vector3(1.3f / w, 1.7f / h, 0.02f), lit, shadows: false);
                        win.transform.localRotation = Quaternion.identity;
                    }
                }
            }
            for (int i = 0; i < 9; i++)
            {
                float z = 140f + (float)rnd.NextDouble() * 200f;
                float x = ((float)rnd.NextDouble() * 2f - 1f) * (60f + z * 0.7f);
                Minaret(root, new Vector3(x, 0f, z), 34f + (float)rnd.NextDouble() * 16f, dark, rnd.NextDouble() < 0.6 ? green : white);
            }
        }

        static void Minaret(Transform root, Vector3 at, float height, Material body, Material lights)
        {
            var m = new GameObject("Minaret").transform;
            m.SetParent(root, false);
            m.localPosition = at;
            float k = height / 48f;
            Prim(PrimitiveType.Cube, "Base", m, new Vector3(0f, 9f * k, 0f), new Vector3(4.2f, 18f, 4.2f) * k, body, shadows: false);
            Prim(PrimitiveType.Cylinder, "Shaft", m, new Vector3(0f, 26f * k, 0f), new Vector3(3.1f, 8f, 3.1f) * k, body, shadows: false);
            Prim(PrimitiveType.Cylinder, "Balcony1", m, new Vector3(0f, 34.2f * k, 0f), new Vector3(4.6f, 0.3f, 4.6f) * k, lights, shadows: false);
            Prim(PrimitiveType.Cylinder, "Shaft2", m, new Vector3(0f, 39f * k, 0f), new Vector3(2.4f, 5f, 2.4f) * k, body, shadows: false);
            Prim(PrimitiveType.Cylinder, "Balcony2", m, new Vector3(0f, 44.1f * k, 0f), new Vector3(3.5f, 0.25f, 3.5f) * k, lights, shadows: false);
            Prim(PrimitiveType.Cylinder, "Top", m, new Vector3(0f, 46f * k, 0f), new Vector3(1.7f, 2f, 1.7f) * k, body, shadows: false);
            Prim(PrimitiveType.Sphere, "Finial", m, new Vector3(0f, 49f * k, 0f), new Vector3(1.7f, 3.4f, 1.7f) * k, body, shadows: false);
        }

        // =====================================================================================
        // Ramadan decorations (the project's own glTF pieces)
        // =====================================================================================

        static void BuildDecorations(Transform root)
        {
            var warmLight = new Color(1f, 0.68f, 0.36f);
            string[] strands = { "StringLights/StringLights_10m.glb", "Bunting/TriangleBunting_10m.glb", "StringLights/StringLights_10m.glb",
                                 "Garlands/FoilFringeGarland_8m_GoldRed.glb", "StringLights/StringLights_10m.glb", "Bunting/TriangleBunting_10m.glb" };
            float[] spanZ = { 7f, 11.5f, 16f, 21f, 25.5f, 29f };
            for (int i = 0; i < spanZ.Length; i++)
            {
                float z = spanZ[i], y = 6.3f + (i % 3) * 0.45f, skew = (i % 2 == 0 ? 1f : -1f) * 1.2f;
                var a = new Vector3(-AlleyHalfWidth + 0.05f, y, z + skew);
                var b = new Vector3(AlleyHalfWidth - 0.05f, y, z - skew);
                SpanStrand(strands[i], "Strand_" + i, a, b, root);
                if (i % 2 == 0) AddLight(root, new Vector3(0f, y - 1.3f, z), warmLight, 9f, 1.5f, true);
            }
            // lanterns hanging under the cables, the crescent over the middle of the street
            HangAt("Lanterns/Fanous_Small.glb", "Fanous_Small", new Vector3(0.6f, 6.0f, 7f), root, true);
            HangAt("Lanterns/Fanous_Medium.glb", "Fanous_Medium", new Vector3(-2.6f, 6.4f, 11.6f), root, true);
            HangAt("Lanterns/Fanous_Small.glb", "Fanous_Small", new Vector3(-1.4f, 6.5f, 16f), root, true);
            HangAt("Lanterns/Fanous_Medium.glb", "Fanous_Medium", new Vector3(3.0f, 6.6f, 25.4f), root, true);
            HangAt("LightShapes/CrescentStarLights_3m.glb", "CrescentStar", new Vector3(0.4f, 7.0f, 21f), root, true, 1.2f);
            AddLight(root, new Vector3(0.4f, 5.4f, 20.6f), new Color(1f, 0.86f, 0.6f), 8f, 1.3f, false);

            // the giant fanous on a stone plinth, right foreground
            var stone = Mat("M_Menu_Stone", new Color(0.45f, 0.4f, 0.36f), 0.15f);
            var spot = new Vector3(3.5f, 0f, 9.6f);
            Prim(PrimitiveType.Cylinder, "Fanous_Plinth", root, spot + new Vector3(0f, 0.3f, 0f), new Vector3(1.9f, 0.3f, 1.9f), stone);
            var giant = Instantiate("Lanterns/Fanous_Giant.glb", "Fanous_Giant", root);
            if (giant)
            {
                giant.transform.SetPositionAndRotation(spot, Quaternion.Euler(0f, 20f, 0f));
                FitHeight(giant, 3.1f);
                var bb = RendererBounds(giant);
                giant.transform.position += new Vector3(spot.x - bb.center.x, 0.6f - bb.min.y, spot.z - bb.center.z);
                AddLight(root, RendererBounds(giant).center, new Color(1f, 0.66f, 0.32f), 10f, 3.6f, true);
            }
            // small lanterns on the shop ledges
            var p1 = Instantiate("Lanterns/Fanous_Small.glb", "Fanous_Ledge", root);
            if (p1) { p1.transform.position = new Vector3(-5.2f, 0f, 13f); FitHeight(p1, 0.7f); SnapBottom(p1, 0f); }
            var p2 = Instantiate("Lanterns/Fanous_Medium.glb", "Fanous_Ground", root);
            if (p2) { p2.transform.position = new Vector3(5.6f, 0f, 17f); FitHeight(p2, 1.1f); SnapBottom(p2, 0f); }
            AddLight(root, new Vector3(5.4f, 1.0f, 17f), new Color(1f, 0.6f, 0.3f), 5f, 1.2f, true);
        }

        static GameObject Instantiate(string rel, string name, Transform parent)
        {
            var asset = AssetDatabase.LoadAssetAtPath<GameObject>($"{Deco}/{rel}");
            if (asset == null) { Debug.LogWarning("[HoE UI] Decoration not found: " + rel); return null; }
            var go = PrefabUtility.InstantiatePrefab(asset) as GameObject;
            if (go == null) go = Object.Instantiate(asset);
            go.name = name;
            go.transform.SetParent(parent, true);
            return go;
        }

        /// <summary>A cable decoration from a to b (its mesh runs along local X from its origin; scaled to the span).</summary>
        static void SpanStrand(string rel, string name, Vector3 a, Vector3 b, Transform parent)
        {
            var go = Instantiate(rel, name, parent);
            if (go == null) return;
            go.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
            var bb = RendererBounds(go);
            float len = bb.size.x;
            var d = b - a; d.y = 0f;
            float dist = d.magnitude;
            if (len < 0.1f || dist < 0.1f) { go.transform.position = a; return; }
            d /= dist;
            var x = bb.center.x >= 0f ? d : -d;
            var s = go.transform.localScale; s.x *= dist / len; go.transform.localScale = s;
            go.transform.SetPositionAndRotation(a, Quaternion.Euler(0f, -Mathf.Atan2(x.z, x.x) * Mathf.Rad2Deg, 0f));
        }

        static void HangAt(string rel, string name, Vector3 hook, Transform parent, bool sway, float scale = 1f)
        {
            var go = Instantiate(rel, name, parent);
            if (go == null) return;
            go.transform.SetPositionAndRotation(hook, Quaternion.identity);
            go.transform.localScale *= scale;
            if (sway) go.AddComponent<GentleSway>();
        }

        static void AddLight(Transform parent, Vector3 pos, Color color, float range, float intensity, bool flicker)
        {
            var l = new GameObject("Glow").AddComponent<Light>();
            l.transform.SetParent(parent, false);
            l.transform.position = pos;
            l.type = LightType.Point; l.color = color; l.range = range; l.intensity = intensity; l.shadows = LightShadows.None;
            if (flicker) l.gameObject.AddComponent<LightFlicker>();
        }

        // =====================================================================================
        // helpers
        // =====================================================================================

        static GameObject Prim(PrimitiveType type, string name, Transform parent, Vector3 localPos, Vector3 scale, Material m, bool shadows = true)
        {
            var go = GameObject.CreatePrimitive(type);
            go.name = name;
            go.transform.SetParent(parent, false);
            go.transform.localPosition = localPos;
            go.transform.localScale = scale;
            var col = go.GetComponent<Collider>();
            if (col) Object.DestroyImmediate(col);
            var r = go.GetComponent<MeshRenderer>();
            r.sharedMaterial = m;
            r.shadowCastingMode = shadows ? ShadowCastingMode.On : ShadowCastingMode.Off;
            return go;
        }

        static Material Mat(string name, Color color, float smoothness, string albedo = null, Vector2? tiling = null, Color? emission = null, string normal = null)
        {
            string path = $"{MatDir}/{name}.mat";
            var shader = Shader.Find("Universal Render Pipeline/Lit");
            if (shader == null) shader = Shader.Find("Standard");
            var m = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (m == null) { m = new Material(shader); m = RamadanSceneBuilder.Persist(m, path); }
            m.shader = shader;
            m.SetColor("_BaseColor", color);
            m.SetFloat("_Smoothness", smoothness);
            m.SetTexture("_BaseMap", null);
            if (albedo != null)
            {
                var t = AssetDatabase.LoadAssetAtPath<Texture2D>(albedo);
                if (t) { m.SetTexture("_BaseMap", t); m.SetTextureScale("_BaseMap", tiling ?? Vector2.one); }
            }
            m.DisableKeyword("_NORMALMAP");
            if (normal != null && AssetImporter.GetAtPath(normal) is TextureImporter ti && ti.textureType == TextureImporterType.NormalMap)
            {
                var n = AssetDatabase.LoadAssetAtPath<Texture2D>(normal);
                if (n) { m.SetTexture("_BumpMap", n); m.EnableKeyword("_NORMALMAP"); }
            }
            if (emission.HasValue)
            {
                m.EnableKeyword("_EMISSION");
                m.SetColor("_EmissionColor", emission.Value);
                m.globalIlluminationFlags = MaterialGlobalIlluminationFlags.RealtimeEmissive;
            }
            else { m.DisableKeyword("_EMISSION"); m.SetColor("_EmissionColor", Color.black); }
            EditorUtility.SetDirty(m);
            return m;
        }

        static Bounds RendererBounds(GameObject go)
        {
            var rs = go.GetComponentsInChildren<Renderer>(true);
            if (rs.Length == 0) return new Bounds(go.transform.position, Vector3.one);
            var b = rs[0].bounds;
            foreach (var r in rs) b.Encapsulate(r.bounds);
            return b;
        }

        static void FitHeight(GameObject go, float height)
        {
            float h = RendererBounds(go).size.y;
            if (h > 0.01f) go.transform.localScale *= height / h;
        }

        static void SnapBottom(GameObject go, float y)
        {
            var b = RendererBounds(go);
            go.transform.position += Vector3.up * (y - b.min.y);
        }

        static void EnsureFolder(string path)
        {
            if (AssetDatabase.IsValidFolder(path)) return;
            string parent = Path.GetDirectoryName(path)?.Replace('\\', '/');
            if (!string.IsNullOrEmpty(parent)) EnsureFolder(parent);
            AssetDatabase.CreateFolder(parent, Path.GetFileName(path));
        }
    }

    /// <summary>Refresh the credits text in Resources before every player build.</summary>
    class HoECreditsBuildStep : IPreprocessBuildWithReport
    {
        public int callbackOrder => 0;
        public void OnPreprocessBuild(BuildReport report) => UiBuilder.CopyCreditsToResources();
    }

    /// <summary>Keeps MainMenu first in Build Settings even if another builder inserts its scene at the top.</summary>
    [InitializeOnLoad]
    static class HoEBuildOrderGuard
    {
        static bool _queued;

        static HoEBuildOrderGuard() => EditorBuildSettings.sceneListChanged += OnChanged;

        static void OnChanged()
        {
            if (_queued) return;
            _queued = true;
            EditorApplication.delayCall += () =>
            {
                _queued = false;
                if (EditorBuildSettings.scenes.Length > 0 && EditorBuildSettings.scenes[0].path != UiBuilder.MenuScenePath)
                    UiBuilder.EnsureBuildSettings(false);
            };
        }
    }
}
