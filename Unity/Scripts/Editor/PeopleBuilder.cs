using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using HeroesOfEgypt.AI;
using HeroesOfEgypt.World;
using UnityEditor;
using UnityEditor.Animations;
using UnityEngine;
using UnityEngine.AI;

namespace HeroesOfEgypt.EditorTools
{
    /// <summary>
    /// RenderPeople 3D-scanned people (free samples, see ThirdParty/RenderPeople/CREDITS.md) as street pedestrians.
    /// Their rigs are Humanoid, so they play the Quaternius clips through Unity's humanoid retargeting: a copy of a
    /// Quaternius animated FBX (Animations/Humanoid/QuaterniusHumanoidAnims.fbx) is switched to Humanoid here with an
    /// explicit bone map (Quaternius feet hang off the Root bone, so Unity's automatic mapping cannot do it).
    /// Safe to run again: importers are only touched when their settings are not right yet.
    /// </summary>
    public static class PeopleBuilder
    {
        const string Root = "Assets/_Project";
        const string GenDir = Root + "/Generated";
        const string PeopleDir = GenDir + "/People";
        const string RpDir = Root + "/ThirdParty/RenderPeople";
        public const string HumanoidAnimsPath = Root + "/Animations/Humanoid/QuaterniusHumanoidAnims.fbx";
        public const string ControllerPath = GenDir + "/Locomotion_RP_Humanoid.controller";
        const string UrpLit = "Universal Render Pipeline/Lit";
        const int MaxTex = 2048;

        /// <summary>One RenderPeople person: prefab name ("W_" = woman for CrowdSpawner), folder, file ids.</summary>
        class Person
        {
            public string prefab, folder, fbx, mat, baseMap, normalMap, msMap;
            public float fallbackHeight;
            public Person(string prefab, string folder, string id, string fbxFile, string matFile, string baseSuffix, string normalSuffix, float h)
            {
                this.prefab = prefab; this.folder = folder; fallbackHeight = h;
                string d = $"{RpDir}/{folder}";
                fbx = $"{d}/{fbxFile}"; mat = $"{d}/Materials/{matFile}";
                baseMap = $"{d}/Materials/{id}{baseSuffix}"; normalMap = $"{d}/Materials/{id}{normalSuffix}"; msMap = $"{d}/Materials/{id}_ms.png";
            }
        }

        static readonly Person[] Walkers =
        {
            new Person("RP_Eric", "Eric", "rp_eric_rigged_001", "rp_eric_rigged_001_u3d.fbx", "rp_eric_rigged_001_mat.mat", "_dif.jpg", "_norm.jpg", 1.80f),
            new Person("W_RP_Carla", "Carla", "rp_carla_rigged_001", "rp_carla_rigged_001_u3d.fbx", "rp_carla_rigged_001_mat.mat", "_dif.jpg", "_norm.jpg", 1.70f),
            new Person("W_RP_Claudia", "Claudia", "rp_claudia_rigged_002", "rp_claudia_rigged_002_u3d.fbx", "rp_claudia_rigged_002_mat.mat", "_dif.jpg", "_norm.jpg", 1.72f),
        };

        /// <summary>The posed scan: a young woman in a headscarf standing, one hand at her scarf, the other in her pocket.</summary>
        static readonly Person Posed = new Person("W_RP_Posed_Hijab", "Posed_00178_29", "rp_posed_00178_29", "rp_posed_00178_29.fbx",
                                                  "M_rp_posed_00178_29.mat", "_basecolor.jpg", "_normals.jpg", 1.70f);

        [MenuItem("Heroes of Egypt/Build RenderPeople Pedestrians", priority = 40)]
        static void BuildMenu()
        {
            var made = BuildRenderPeoplePrefabs();
            var posed = BuildPosedPersonPrefab();
            Debug.Log($"[HoE People] Built {made.Length} RenderPeople pedestrians ({string.Join(", ", made.Select(p => p.name))})" +
                      (posed ? $" and the static NPC {posed.name}." : "."));
        }

        // ---------------------------------------------------------------- pedestrians

        /// <summary>
        /// Pedestrian prefabs RP_Eric, W_RP_Carla, W_RP_Claudia in Generated/People (saved inactive, same set-up as the
        /// Quaternius pedestrians of RamadanSceneBuilder) playing the Quaternius idle/walk/run/wave clips as Humanoid.
        /// </summary>
        public static GameObject[] BuildRenderPeoplePrefabs()
        {
            if (!EnsureImported(Walkers[0].fbx)) return new GameObject[0];
            var clips = EnsureHumanoidAnims();
            if (clips.idle == null && clips.walk == null)
            {
                Debug.LogError("[HoE People] No humanoid clips: RenderPeople pedestrians not built (see the messages above).");
                return new GameObject[0];
            }
            var ctrl = BuildController(clips);
            EnsureFolder(PeopleDir);
            var made = new List<GameObject>();
            foreach (var p in Walkers)
            {
                if (AssetDatabase.LoadAssetAtPath<GameObject>(p.fbx) == null) { Debug.LogWarning($"[HoE People] Missing {p.fbx}"); continue; }
                var mat = EnsureMaterial(p);
                EnsureRigImporter(p, mat);

                var root = new GameObject(p.prefab);
                root.SetActive(false);                                             // the crowd spawner wakes them
                var agent = root.AddComponent<NavMeshAgent>();
                agent.radius = 0.3f; agent.height = 1.8f; agent.speed = 1.3f; agent.angularSpeed = 360f; agent.acceleration = 6f;
                agent.stoppingDistance = 0.3f; agent.obstacleAvoidanceType = ObstacleAvoidanceType.LowQualityObstacleAvoidance;
                var rb = root.AddComponent<Rigidbody>(); rb.isKinematic = true;
                var cap = root.AddComponent<CapsuleCollider>();
                root.AddComponent<SitPose>();
                var ped = root.AddComponent<Pedestrian>();
                // SitPose bends Quaternius-named leg bones only; a seated RenderPeople person would stand inside the chair
                ped.sitChance = 0f;
                root.AddComponent<NpcDialogueClient>();

                var model = InstantiateModel(p.fbx, "Model");
                float h = ModelBounds(model).size.y;                               // real scans: keep their real height
                if (h < 1.55f || h > 1.92f) { FitHeight(model, p.fallbackHeight); h = p.fallbackHeight; }
                model.transform.SetParent(root.transform, false);
                cap.height = Mathf.Clamp(h, 1.6f, 1.9f); cap.radius = 0.28f; cap.center = new Vector3(0f, cap.height * 0.5f, 0f);
                AssignMaterial(model, mat);

                var anim = model.GetComponentInChildren<Animator>();
                if (anim == null) anim = model.AddComponent<Animator>();
                if (anim.avatar == null) anim.avatar = ModelAvatar(p.fbx);
                if (anim.avatar == null || !anim.avatar.isValid || !anim.avatar.isHuman)
                    Debug.LogError($"[HoE People] {p.prefab}: the model has no valid Humanoid avatar ({p.fbx}); it will not animate.");
                anim.applyRootMotion = false;
                anim.cullingMode = AnimatorCullingMode.CullUpdateTransforms;
                anim.runtimeAnimatorController = ctrl;
                ped.animator = anim;
                AddDistanceCull(model, 0.02f);                                     // ~20k-triangle scans: drop tiny far-away ones

                Debug.Log($"[HoE People] {p.prefab}: {h:0.00} m, avatar {(anim.avatar ? anim.avatar.name : "none")}.");
                made.Add(PrefabUtility.SaveAsPrefabAsset(root, $"{PeopleDir}/{p.prefab}.prefab"));
                Object.DestroyImmediate(root);                                      // log above: anim dies with root
            }
            AssetDatabase.SaveAssets();
            return made.ToArray();
        }

        /// <summary>
        /// A static NPC from the posed scan (no rig: she keeps her pose). Root is active, with a collider, a NavMeshObstacle
        /// so walkers step around her, and an NpcDialogueClient; add HeroesOfEgypt.Story.StoryNpc (lookAtHeroes = false)
        /// or set a persona to make her talk. Null if the scan is not imported.
        /// </summary>
        public static GameObject BuildPosedPersonPrefab()
        {
            var p = Posed;
            if (!EnsureImported(p.fbx)) return null;
            var mat = EnsureMaterial(p);
            if (AssetImporter.GetAtPath(p.fbx) is ModelImporter mi)
            {
                bool changed = RemapMaterials(mi, mat);
                if (mi.animationType != ModelImporterAnimationType.None) { mi.animationType = ModelImporterAnimationType.None; changed = true; }
                if (changed) mi.SaveAndReimport();
            }
            EnsureFolder(PeopleDir);
            var root = new GameObject(p.prefab);
            var model = InstantiateModel(p.fbx, "Model");
            model.transform.SetParent(root.transform, false);
            float h = ModelBounds(model).size.y;
            if (h < 1.55f || h > 1.92f) { FitHeight(model, p.fallbackHeight); h = p.fallbackHeight; }
            // feet on the root, body centred over it
            var b = ModelBounds(model);
            model.transform.localPosition -= new Vector3(b.center.x, b.min.y, b.center.z);
            AssignMaterial(model, mat);
            AddDistanceCull(model, 0.015f);

            var cap = root.AddComponent<CapsuleCollider>();
            cap.height = h; cap.radius = 0.28f; cap.center = new Vector3(0f, h * 0.5f, 0f);
            var obstacle = root.AddComponent<NavMeshObstacle>();
            obstacle.shape = NavMeshObstacleShape.Capsule; obstacle.radius = 0.3f; obstacle.height = h;
            obstacle.center = new Vector3(0f, h * 0.5f, 0f); obstacle.carving = false;
            root.AddComponent<NpcDialogueClient>();

            var prefab = PrefabUtility.SaveAsPrefabAsset(root, $"{PeopleDir}/{p.prefab}.prefab");
            Object.DestroyImmediate(root);
            AssetDatabase.SaveAssets();
            Debug.Log($"[HoE People] {p.prefab}: static posed NPC, {h:0.00} m.");
            return prefab;
        }

        // ---------------------------------------------------------------- humanoid animations

        struct Clips { public AnimationClip idle, walk, run, wave; }

        /// <summary>Quaternius bone for each Unity human bone (first one found wins).</summary>
        static readonly (string human, string[] bones)[] QuaterniusMap =
        {
            ("Hips", new[] { "Body" }), ("Spine", new[] { "Abdomen" }), ("Chest", new[] { "Torso" }), ("UpperChest", new[] { "Chest" }),
            ("Neck", new[] { "Neck" }), ("Head", new[] { "Head" }),
            ("LeftShoulder", new[] { "Shoulder.L" }), ("LeftUpperArm", new[] { "UpperArm.L" }), ("LeftLowerArm", new[] { "LowerArm.L" }), ("LeftHand", new[] { "Wrist.L" }),
            ("RightShoulder", new[] { "Shoulder.R" }), ("RightUpperArm", new[] { "UpperArm.R" }), ("RightLowerArm", new[] { "LowerArm.R" }), ("RightHand", new[] { "Wrist.R" }),
            ("LeftUpperLeg", new[] { "UpperLeg.L" }), ("LeftLowerLeg", new[] { "LowerLeg.L" }), ("LeftFoot", new[] { "Foot.L", "LowerLeg.L_end" }),
            ("RightUpperLeg", new[] { "UpperLeg.R" }), ("RightLowerLeg", new[] { "LowerLeg.R" }), ("RightFoot", new[] { "Foot.R", "LowerLeg.R_end" }),
        };

        static readonly string[] Fingers = { "Thumb", "Index", "Middle", "Ring", "Little" };
        static readonly string[] Phalanges = { "Proximal", "Intermediate", "Distal" };

        static string QuaterniusFinger(string finger, int phalanx, string side)
        {
            // Quaternius: Thumb1-3; other fingers 1 = palm bone, 2-4 = the three phalanges; little finger = "Pinky"
            string n = finger == "Little" ? "Pinky" : finger;
            return finger == "Thumb" ? $"{n}{phalanx + 1}.{side}" : $"{n}{phalanx + 2}.{side}";
        }

        static Clips LoadClips(string path)
        {
            var all = AssetDatabase.LoadAllAssetsAtPath(path).OfType<AnimationClip>().Where(c => !c.name.StartsWith("__preview__")).ToList();
            AnimationClip Pick(string exact, string key) =>
                all.FirstOrDefault(c => c.name == "CharacterArmature|" + exact) ?? all.FirstOrDefault(c => c.name.ToLowerInvariant().Contains(key));
            return new Clips { idle = Pick("Idle", "idle"), walk = Pick("Walk", "walk"), run = Pick("Run", "run"), wave = Pick("Wave", "wave") };
        }

        /// <summary>Switch the Quaternius copy to Humanoid (explicit map + T-pose skeleton) and set the clip loops.</summary>
        static Clips EnsureHumanoidAnims()
        {
            if (!EnsureImported(HumanoidAnimsPath) || !(AssetImporter.GetAtPath(HumanoidAnimsPath) is ModelImporter mi))
            {
                Debug.LogError($"[HoE People] {HumanoidAnimsPath} is missing (copy of Quaternius Casual_2.fbx).");
                return default;
            }
            var avatar = ModelAvatar(HumanoidAnimsPath);
            bool ok = mi.animationType == ModelImporterAnimationType.Human && avatar != null && avatar.isValid && avatar.isHuman
                      && (mi.humanDescription.human ?? new HumanBone[0]).Any(b => b.humanName == "Hips" && b.boneName == "Body");
            if (!ok)
            {
                var model = AssetDatabase.LoadAssetAtPath<GameObject>(HumanoidAnimsPath);
                var inst = Object.Instantiate(model);                             // "(Clone)" root, as Unity's own avatar tool does
                try
                {
                    var desc = mi.humanDescription;
                    desc.skeleton = Skeleton(inst.transform);
                    if (ParentNameField == null) desc = NoSkeletonParents(desc);  // match bones by name only
                    desc.upperArmTwist = 0.5f; desc.lowerArmTwist = 0.5f; desc.upperLegTwist = 0.5f; desc.lowerLegTwist = 0.5f;
                    desc.armStretch = 0.05f; desc.legStretch = 0.05f; desc.feetSpacing = 0f; desc.hasTranslationDoF = false;
                    desc.human = HumanMap(inst.transform, true);
                    if (!TryAvatar(inst, desc))
                    {
                        Debug.LogWarning("[HoE People] Humanoid map with fingers rejected, trying without fingers.");
                        desc.human = HumanMap(inst.transform, false);
                        if (!TryAvatar(inst, desc))
                            Debug.LogError("[HoE People] Unity rejected the Quaternius humanoid map; check the Avatar of " + HumanoidAnimsPath);
                    }
                    mi.animationType = ModelImporterAnimationType.Human;
                    mi.avatarSetup = ModelImporterAvatarSetup.CreateFromThisModel;
                    mi.humanDescription = desc;
                }
                finally { Object.DestroyImmediate(inst); }
            }
            // clip settings: idle / walk / run loop; root motion baked in place (the NavMeshAgent moves people)
            var src = mi.clipAnimations.Length > 0 ? mi.clipAnimations : mi.defaultClipAnimations;
            bool clipsChanged = !ok;
            foreach (var c in src)
            {
                string n = c.name.ToLowerInvariant();
                bool loop = n.EndsWith("|idle") || n.EndsWith("|idle_neutral") || n.EndsWith("|walk") || n.EndsWith("|run");
                if (c.loopTime != loop || !c.lockRootRotation || !c.lockRootHeightY || !c.lockRootPositionXZ || !c.heightFromFeet)
                {
                    c.loopTime = loop;
                    c.lockRootRotation = true; c.keepOriginalOrientation = true;
                    c.lockRootHeightY = true; c.keepOriginalPositionY = false; c.heightFromFeet = true;
                    c.lockRootPositionXZ = true; c.keepOriginalPositionXZ = true;
                    clipsChanged = true;
                }
            }
            if (clipsChanged)
            {
                mi.clipAnimations = src;
                mi.SaveAndReimport();
                avatar = ModelAvatar(HumanoidAnimsPath);
            }
            if (avatar == null || !avatar.isValid || !avatar.isHuman)
                Debug.LogError($"[HoE People] {HumanoidAnimsPath}: Humanoid avatar is not valid; open the model's Rig tab > Configure to check the bone map.");
            var clips = LoadClips(HumanoidAnimsPath);
            Debug.Log($"[HoE People] Humanoid clips: idle={clips.idle?.name}, walk={clips.walk?.name}, run={clips.run?.name}, wave={clips.wave?.name}");
            return clips;
        }

        static HumanBone[] HumanMap(Transform root, bool fingers)
        {
            var byName = new Dictionary<string, Transform>();
            foreach (var t in root.GetComponentsInChildren<Transform>(true)) if (!byName.ContainsKey(t.name)) byName[t.name] = t;
            var map = new Dictionary<string, string>();
            foreach (var (human, bones) in QuaterniusMap)
            {
                foreach (var b in bones)
                {
                    if (!byName.TryGetValue(b, out var t)) continue;
                    // a humanoid foot must sit under the shin: Quaternius IK feet hang off Root, so use the shin's end bone
                    if (human.EndsWith("Foot"))
                    {
                        string shin = human.StartsWith("Left") ? "LowerLeg.L" : "LowerLeg.R";
                        if (!byName.TryGetValue(shin, out var s) || !t.IsChildOf(s)) continue;
                    }
                    map[human] = b; break;
                }
            }
            if (fingers)
                foreach (var side in new[] { "Left", "Right" })
                    foreach (var f in Fingers)
                        for (int i = 0; i < 3; i++)
                        {
                            string bone = QuaterniusFinger(f, i, side == "Left" ? "L" : "R");
                            if (byName.ContainsKey(bone)) map[$"{side} {f} {Phalanges[i]}"] = bone;
                        }
            var valid = new HashSet<string>(HumanTrait.BoneName);
            return map.Where(kv => valid.Contains(kv.Key))
                      .Select(kv => new HumanBone { humanName = kv.Key, boneName = kv.Value, limit = new HumanLimit { useDefaultValues = true } })
                      .ToArray();
        }

        static readonly FieldInfo ParentNameField =
            typeof(SkeletonBone).GetField("parentName", BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public)
            ?? typeof(SkeletonBone).GetField("m_ParentName", BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public);

        /// <summary>Every transform in its default (T-) pose, like Unity's avatar configuration tool records it.</summary>
        static SkeletonBone[] Skeleton(Transform root)
        {
            var list = new List<SkeletonBone>();
            foreach (var t in root.GetComponentsInChildren<Transform>(true))
            {
                object sb = new SkeletonBone { name = t.name, position = t.localPosition, rotation = t.localRotation, scale = t.localScale };
                ParentNameField?.SetValue(sb, t == root || t.parent == null ? "" : t.parent.name);
                list.Add((SkeletonBone)sb);
            }
            return list.ToArray();
        }

        static HumanDescription NoSkeletonParents(HumanDescription desc)
        {
            var f = typeof(HumanDescription).GetField("m_SkeletonHasParents", BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public);
            if (f == null) return desc;
            object boxed = desc; f.SetValue(boxed, false); return (HumanDescription)boxed;
        }

        static bool TryAvatar(GameObject inst, HumanDescription desc)
        {
            var a = AvatarBuilder.BuildHumanAvatar(inst, desc);
            bool ok = a != null && a.isValid && a.isHuman;
            if (a != null) Object.DestroyImmediate(a);
            return ok;
        }

        /// <summary>Humanoid locomotion: blend tree on Speed (idle 0, walk 2.2, run 4.5), Grounded, Wave trigger.</summary>
        static AnimatorController BuildController(Clips clips)
        {
            EnsureFolder(GenDir);
            var ctrl = RamadanSceneBuilder.FreshController(ControllerPath);
            ctrl.AddParameter("Speed", AnimatorControllerParameterType.Float);
            ctrl.AddParameter("Grounded", AnimatorControllerParameterType.Bool);
            ctrl.AddParameter("Wave", AnimatorControllerParameterType.Trigger);
            ctrl.CreateBlendTreeInController("Locomotion", out BlendTree tree, 0);
            tree.blendParameter = "Speed";
            tree.useAutomaticThresholds = false;
            if (clips.idle) tree.AddChild(clips.idle, 0f);
            if (clips.walk) tree.AddChild(clips.walk, 2.2f);
            if (clips.run) { tree.AddChild(clips.run, 4.5f); tree.AddChild(clips.run, 7f); }
            if (clips.wave != null)
            {
                var sm = ctrl.layers[0].stateMachine;
                var loco = sm.defaultState;
                var ws = sm.AddState("Wave");
                ws.motion = clips.wave;
                var tin = loco.AddTransition(ws); tin.AddCondition(AnimatorConditionMode.If, 0f, "Wave"); tin.hasExitTime = false; tin.duration = 0.15f;
                var tout = ws.AddTransition(loco); tout.hasExitTime = true; tout.exitTime = 0.9f; tout.duration = 0.2f;
            }
            EditorUtility.SetDirty(ctrl);
            return ctrl;
        }

        // ---------------------------------------------------------------- importers and materials

        static void EnsureRigImporter(Person p, Material mat)
        {
            if (!(AssetImporter.GetAtPath(p.fbx) is ModelImporter mi)) return;
            bool changed = RemapMaterials(mi, mat);
            if (mi.animationType != ModelImporterAnimationType.Human) { mi.animationType = ModelImporterAnimationType.Human; changed = true; }
            if (mi.avatarSetup != ModelImporterAvatarSetup.CreateFromThisModel) { mi.avatarSetup = ModelImporterAvatarSetup.CreateFromThisModel; changed = true; }
            if (changed) mi.SaveAndReimport();
            var a = ModelAvatar(p.fbx);
            if (a == null || !a.isValid || !a.isHuman)
                Debug.LogError($"[HoE People] {p.fbx}: Humanoid avatar not valid (RenderPeople ships a bone map in the .meta); check Rig > Configure.");
        }

        /// <summary>Point every material the model brings at our URP material.</summary>
        static bool RemapMaterials(ModelImporter mi, Material mat)
        {
            if (mat == null) return false;
            bool changed = false;
            var map = mi.GetExternalObjectMap();
            var keys = map.Keys.Where(k => k.type == typeof(Material)).ToList();
            foreach (var k in keys)
                if (map[k] != mat) { mi.AddRemap(k, mat); changed = true; }
            return changed;
        }

        /// <summary>The person's URP/Lit material (written with the import; rebuilt here if it is missing or not URP).</summary>
        static Material EnsureMaterial(Person p)
        {
            EnsureTexture(p.baseMap, false, true);
            EnsureTexture(p.normalMap, true, false);
            EnsureTexture(p.msMap, false, false);
            var shader = Shader.Find(UrpLit);
            var mat = AssetDatabase.LoadAssetAtPath<Material>(p.mat);
            if (mat == null)
            {
                if (shader == null) { Debug.LogError("[HoE People] URP/Lit shader not found."); return null; }
                mat = new Material(shader) { name = System.IO.Path.GetFileNameWithoutExtension(p.mat) };
                mat = RamadanSceneBuilder.Persist(mat, p.mat);
            }
            else if (shader != null && mat.shader != shader) mat.shader = shader;
            var baseTex = AssetDatabase.LoadAssetAtPath<Texture2D>(p.baseMap);
            var normal = AssetDatabase.LoadAssetAtPath<Texture2D>(p.normalMap);
            var ms = AssetDatabase.LoadAssetAtPath<Texture2D>(p.msMap);
            mat.SetTexture("_BaseMap", baseTex); mat.SetTexture("_MainTex", baseTex);
            mat.SetColor("_BaseColor", Color.white); mat.SetColor("_Color", Color.white);
            mat.SetTexture("_BumpMap", normal); mat.SetFloat("_BumpScale", 1f);
            mat.SetTexture("_MetallicGlossMap", ms);
            mat.SetFloat("_WorkflowMode", 1f); mat.SetFloat("_Metallic", 0f);
            mat.SetFloat("_Smoothness", ms ? 1f : 0.25f);                          // with the map: smoothness = map alpha
            mat.SetFloat("_SmoothnessTextureChannel", 0f);
            if (normal) mat.EnableKeyword("_NORMALMAP"); else mat.DisableKeyword("_NORMALMAP");
            if (ms) mat.EnableKeyword("_METALLICSPECGLOSSMAP"); else mat.DisableKeyword("_METALLICSPECGLOSSMAP");
            mat.enableInstancing = true;
            EditorUtility.SetDirty(mat);
            return mat;
        }

        static void EnsureTexture(string path, bool normal, bool srgb)
        {
            if (!(AssetImporter.GetAtPath(path) is TextureImporter ti)) { Debug.LogWarning($"[HoE People] Missing texture {path}"); return; }
            bool changed = false;
            if (normal && ti.textureType != TextureImporterType.NormalMap) { ti.textureType = TextureImporterType.NormalMap; changed = true; }
            if (!normal && ti.sRGBTexture != srgb) { ti.sRGBTexture = srgb; changed = true; }
            if (ti.maxTextureSize > MaxTex) { ti.maxTextureSize = MaxTex; changed = true; }
            if (changed) ti.SaveAndReimport();
        }

        static void AssignMaterial(GameObject model, Material mat)
        {
            if (mat == null) return;
            foreach (var r in model.GetComponentsInChildren<Renderer>(true))
                r.sharedMaterials = Enumerable.Repeat(mat, Mathf.Max(1, r.sharedMaterials.Length)).ToArray();
        }

        /// <summary>Hide a heavy scan when it is a few pixels tall on screen.</summary>
        static void AddDistanceCull(GameObject model, float screenHeight)
        {
            var rs = model.GetComponentsInChildren<Renderer>(true);
            if (rs.Length == 0) return;
            var lod = model.GetComponent<LODGroup>();
            if (lod == null) lod = model.AddComponent<LODGroup>();
            lod.SetLODs(new[] { new LOD(screenHeight, rs) });
            lod.RecalculateBounds();
        }

        // ---------------------------------------------------------------- helpers

        static bool EnsureImported(string path)
        {
            if (AssetDatabase.LoadAssetAtPath<Object>(path) != null) return true;
            if (System.IO.File.Exists(path)) AssetDatabase.Refresh();             // files copied in but not imported yet
            bool ok = AssetDatabase.LoadAssetAtPath<Object>(path) != null;
            if (!ok) Debug.LogWarning($"[HoE People] {path} is not in the project.");
            return ok;
        }

        static Avatar ModelAvatar(string path) => AssetDatabase.LoadAllAssetsAtPath(path).OfType<Avatar>().FirstOrDefault();

        static GameObject InstantiateModel(string path, string name)
        {
            var asset = AssetDatabase.LoadAssetAtPath<GameObject>(path);
            var go = PrefabUtility.InstantiatePrefab(asset) as GameObject;
            if (go == null) go = Object.Instantiate(asset);
            go.name = name;
            return go;
        }

        /// <summary>World bounds from the meshes themselves (bind pose), valid even for inactive objects.</summary>
        static Bounds ModelBounds(GameObject go)
        {
            bool any = false; var b = new Bounds(go.transform.position, Vector3.zero);
            foreach (var r in go.GetComponentsInChildren<Renderer>(true))
            {
                var mf = r.GetComponent<MeshFilter>();
                Mesh mesh = r is SkinnedMeshRenderer smr ? smr.sharedMesh : mf != null ? mf.sharedMesh : null;
                if (mesh == null) continue;
                var mb = mesh.bounds; var m = r.transform.localToWorldMatrix;
                for (int i = 0; i < 8; i++)
                {
                    var c = m.MultiplyPoint3x4(mb.center + Vector3.Scale(mb.extents, new Vector3((i & 1) == 0 ? -1 : 1, (i & 2) == 0 ? -1 : 1, (i & 4) == 0 ? -1 : 1)));
                    if (!any) { b = new Bounds(c, Vector3.zero); any = true; } else b.Encapsulate(c);
                }
            }
            return b;
        }

        static void FitHeight(GameObject go, float height)
        {
            float h = ModelBounds(go).size.y;
            if (h > 0.001f) go.transform.localScale *= height / h;
        }

        static void EnsureFolder(string path)
        {
            if (AssetDatabase.IsValidFolder(path)) return;
            string parent = System.IO.Path.GetDirectoryName(path).Replace('\\', '/');
            EnsureFolder(parent);
            AssetDatabase.CreateFolder(parent, System.IO.Path.GetFileName(path));
        }
    }
}
