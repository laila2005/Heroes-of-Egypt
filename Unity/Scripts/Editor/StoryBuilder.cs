using System;
using System.Collections.Generic;
using System.Linq;
using HeroesOfEgypt.AI;
using HeroesOfEgypt.Missions;
using HeroesOfEgypt.Seasons;
using HeroesOfEgypt.Story;
using HeroesOfEgypt.World;
using UnityEditor;
using UnityEditor.Events;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.AI;
using UnityEngine.Events;
using static HeroesOfEgypt.EditorTools.RamadanSceneBuilder;
using Object = UnityEngine.Object;

namespace HeroesOfEgypt.EditorTools
{
    /// <summary>
    /// Adds the playable story to the open-world scene: the StoryDirector with every chapter's start, date and season,
    /// the story characters (persona assets in Assets/_Project/Story/Personas), and each chapter's mission and set:
    /// the kids' hara off El-Moez by Al-Ghouri, Hagga Samira's kitchen on Al-Azhar Street, the pickpocket at Al-Hussein,
    /// Amm Hassan's lantern workshop in Taht el-Rab' by Bab Zuweila, Zain's family flat on Talaat Harb Square, and the
    /// Orientation Day / Graduation sets on the SUTech campus. RamadanSceneBuilder.Build() calls AddRamadanStory() and
    /// AddCampusStory() before its material fix and scene save. Safe to run again: it removes what it made before.
    /// </summary>
    public static class StoryBuilder
    {
        const string StoryDir = Root + "/Story";
        const string PersonaDir = StoryDir + "/Personas";
        const string MatDir = StoryDir + "/Materials";
        const string Men = Root + "/ThirdParty/Quaternius/UltimateModularMen/Animated";
        const string Women = Root + "/ThirdParty/Quaternius/UltimateModularWomen/Animated";
        const string Kenney = Root + "/ThirdParty/Kenney";
        const string PH = Root + "/ThirdParty/PolyHaven/Textures";

        static readonly Dictionary<string, RuntimeAnimatorController> Controllers = new Dictionary<string, RuntimeAnimatorController>();

        // characters built by one level and used again by a later one (the hara kids and the Al-Hussein regulars in Eid Eve)
        static StoryNpc _haraMido, _haraFarida, _haraYassin, _ammReda, _captainTarek;
        static Transform _haraStartZ, _haraStartN;
        static Vector3 _husseinCentre;

        // =====================================================================================================
        // entry points
        // =====================================================================================================

        public static void AddRamadanStory()
        {
            Prepare();
            RemoveOld("_Story_Ramadan");
            var root = new GameObject("_Story_Ramadan").transform;
            var director = Director();
            Step("Decorate the Hara", () => BuildDecorateHara(root, director));
            Step("Iftar Rush", () => BuildIftarRush(root, director));
            Step("Pickpocket", () => BuildPickpocket(root, director));
            Step("Lantern Workshop", () => BuildLanternWorkshop(root, director));
            Step("Family Iftar", () => BuildFamilyIftar(root, director));
            Step("Ambulance Shift", () => BuildAmbulanceShift(root, director));
            Step("Khamaseen Rescue", () => BuildKhamaseenRescue(root, director));
            Step("Air Ambulance", () => BuildAirAmbulance(root, director));
            Step("Suhoor on the Nile", () => BuildNileSuhoor(root, director));
            Step("Eid Eve", () => BuildEidEve(root, director));
            Step("Iftar cannon", () => BuildCannon(root));
            Physics.SyncTransforms();
            EditorUtility.SetDirty(director);
            Debug.Log("[HoE Story] Ramadan story added: Decorate the Hara, Iftar Rush, Pickpocket, Lantern Workshop, Ambulance Shift, Family Iftar, Khamaseen Rescue, Air Ambulance, Suhoor on the Nile, Eid Eve.");
        }

        public static void AddCampusStory()
        {
            Prepare();
            RemoveOld("_Story_Campus");
            var campusGo = GameObject.Find(GameScenes.CampusRoot);
            if (campusGo == null)
            {
                Debug.LogWarning($"[HoE Story] No '{GameScenes.CampusRoot}' object in the scene: Orientation and Graduation were not added.");
                return;
            }
            var root = new GameObject("_Story_Campus").transform;
            var director = Director();
            Step("Campus (Orientation + Graduation)", () => BuildCampus(campusGo.transform, root, director));
            Physics.SyncTransforms();
            EditorUtility.SetDirty(director);
        }

        [MenuItem("Heroes of Egypt/Story/Add Story To Open Scene", priority = 30)]
        public static void AddToOpenScene()
        {
            AddRamadanStory();
            AddCampusStory();
            EditorSceneManager.MarkSceneDirty(EditorSceneManager.GetActiveScene());
        }

        [MenuItem("Heroes of Egypt/Story/Rewrite Story Personas", priority = 31)]
        public static void RewritePersonas()
        {
            EnsureFolder(PersonaDir);
            foreach (var id in StoryPersonas.Ids.ToList())
            {
                string p = PersonaPath(id);
                var asset = AssetDatabase.LoadAssetAtPath<NpcPersona>(p);
                if (asset == null) { Persona(id); continue; }
                StoryPersonas.Fill(asset, StoryPersonas.Get(id));
                asset.name = System.IO.Path.GetFileNameWithoutExtension(p);
                EditorUtility.SetDirty(asset);
            }
            AssetDatabase.SaveAssets();
            Debug.Log("[HoE Story] Persona assets rewritten from StoryPersonas.cs.");
        }

        [MenuItem("Heroes of Egypt/Story/Reset Story Progress", priority = 32)]
        public static void ResetProgress()
        {
            PlayerPrefs.DeleteKey("HoE_StoryChapter"); PlayerPrefs.DeleteKey("HoE_StoryReached");
            StoryMemory.Clear();
            Debug.Log("[HoE Story] Story progress cleared: the next Play starts at Orientation Day.");
        }

        static void Prepare()
        {
            Physics.SyncTransforms();
            EnsureFolder(StoryDir); EnsureFolder(PersonaDir); EnsureFolder(MatDir); EnsureFolder(GenDir + "/Materials");
            foreach (var id in StoryPersonas.Ids.ToList()) Persona(id);
        }

        static void Step(string label, Action a)
        {
            try { a(); }
            catch (Exception e) { Debug.LogError($"[HoE Story] {label} could not be built: {e}"); }
        }

        static void RemoveOld(string name)
        {
            foreach (var go in EditorSceneManager.GetActiveScene().GetRootGameObjects())
                if (go.name == name) Object.DestroyImmediate(go);
        }

        static StoryDirector Director()
        {
            StoryDirector d = null;
            foreach (var go in EditorSceneManager.GetActiveScene().GetRootGameObjects())
                if (go.name == "_StoryDirector") d = go.GetComponent<StoryDirector>() ?? go.AddComponent<StoryDirector>();
            if (d == null) d = new GameObject("_StoryDirector").AddComponent<StoryDirector>();
            d.chapters.RemoveAll(s => s == null || s.mission == null);
            return d;
        }

        static void AddSetup(StoryDirector d, StoryDirector.ChapterSetup s)
        {
            d.chapters.RemoveAll(x => x == null || x.chapter == s.chapter);
            d.chapters.Add(s);
            d.chapters.Sort((a, b) => ((int)a.chapter).CompareTo((int)b.chapter));
        }

        /// <summary>The level's star times (StoryLevels.DefaultStarSeconds: generous for 2 stars, a real challenge for 3).
        /// Levels with their own measure (hot meals, the chase, misses, the table ready) keep these only as a fallback.</summary>
        static void SetStarTimes(StoryMission m, StoryChapter c)
        {
            if (m == null) return;
            var t = StoryLevels.DefaultStarSeconds(c);
            m.twoStarSeconds = t.x; m.threeStarSeconds = t.y;
            EditorUtility.SetDirty(m);
        }

        // =====================================================================================================
        // DECORATE THE HARA - a hara off El-Moez Street by Al-Ghouri (eve of Ramadan)
        // =====================================================================================================

        static void BuildDecorateHara(Transform root, StoryDirector director)
        {
            var set = new GameObject("Hara_ElGhouriya (Decorate the Hara)").transform;
            set.SetParent(root, false);
            var centre = Ground(LatLon(30.0455, 31.2597));
            var crossings = FindAlley(centre, 5, 12f);
            if (crossings.Count < 3) crossings = FindAlley(centre, 5, 18f);
            if (crossings.Count < 2) crossings = PoleCrossings(centre, set);
            // along the alley: from the first crossing (the entrance) to the last
            var first = Mid(crossings[0]); var last = Mid(crossings[crossings.Count - 1]);
            var along = Flat(last - first); if (along.sqrMagnitude < 0.01f) along = Vector3.forward; along.Normalize();

            var wood = Mat("Story_Wood_Ladder", new Color(0.45f, 0.30f, 0.16f), 0.25f);
            string[] labels = { "Foil garland", "Triangle bunting", "String lights", "Gold foil garland" };
            string[] strands = { "Garlands/FoilFringeGarland_8m_GoldRed.glb", "Bunting/TriangleBunting_10m.glb", "StringLights/StringLights_10m.glb", "Garlands/FoilFringeGarland_8m_Gold.glb" };
            int mid = crossings.Count / 2;
            var order = Enumerable.Range(0, crossings.Count).Where(i => i != mid).ToList();
            order.Add(mid);                                                  // the big fanous last, in the middle
            var spots = new List<DecorationSpot>();
            var lights = new List<Light>();
            for (int k = 0; k < order.Count; k++)
            {
                var (a, b) = crossings[order[k]];
                bool fanous = k == order.Count - 1;
                var spotRoot = new GameObject($"Spot_{k + 1}_{(fanous ? "BigFanous" : labels[Mathf.Min(k, labels.Length - 1)].Replace(' ', '_'))}").transform;
                spotRoot.SetParent(set, false);
                spotRoot.position = GroundAt(Mid((a, b)));
                var spot = BuildLadderSpot(spotRoot, a, b, wood);
                spot.label = fanous ? "The big fanous" : labels[Mathf.Min(k, labels.Length - 1)];
                var variants = new List<GameObject>();
                if (fanous)
                {
                    var c = new GameObject("BigFanous").transform;
                    c.SetParent(spotRoot, true);
                    var d = Flat(b - a);
                    c.SetPositionAndRotation(a, Quaternion.Euler(0f, -Mathf.Atan2(d.z, d.x) * Mathf.Rad2Deg, 0f));
                    SpanStrand("StringLights/StringLights_10m.glb", "Cable_Lights", a, b, c);
                    var midP = Mid((a, b));
                    HangAt("Lanterns/Fanous_Medium.glb", "Fanous_Big", midP + Vector3.down * 0.5f, c.eulerAngles.y, c);
                    var big = c.Find("Fanous_Big");
                    if (big) big.localScale *= 1.8f;
                    variants.Add(c.gameObject);
                    lights.Add(MakeLight(spotRoot, midP + Vector3.down * 1.9f, new Color(1f, 0.68f, 0.32f), 12f, 3f));
                }
                else if (k == 0)
                {
                    string[] choice = { "Garlands/FoilFringeGarland_8m_GoldRed.glb", "Garlands/FoilFringeGarland_8m_Gold.glb", "Bunting/TriangleBunting_10m.glb", "StringLights/StringLights_10m.glb" };
                    foreach (var rel in choice)
                    {
                        var s = SpanStrand(rel, "Choice_" + System.IO.Path.GetFileNameWithoutExtension(rel), a, b, spotRoot);
                        if (s != null) variants.Add(s);
                    }
                    spot.variantNames = new[] { "Gold & red foil", "All-gold foil", "Colourful bunting", "Warm fairy lights" }.Take(variants.Count).ToArray();
                }
                else
                {
                    var s = SpanStrand(strands[Mathf.Min(k, strands.Length - 1)], "Strand", a, b, spotRoot);
                    if (s != null) variants.Add(s);
                }
                if (!fanous) lights.Add(MakeLight(spotRoot, Mid((a, b)) + Vector3.down * 1.2f, new Color(1f, 0.7f, 0.38f), 9f, 1.6f));
                foreach (var v in variants) v.SetActive(false);
                spot.variants = variants.ToArray();
                spots.Add(spot);
            }
            foreach (var l in lights) l.enabled = false;

            // the kids and a box of decorations
            var entrance = Open(first - along * 3.5f);
            var middle = Open(Mid(crossings[mid]));
            var side = Vector3.Cross(Vector3.up, along).normalized;
            var mido = Npc("mido", $"{Men}/Casual_2.fbx", 1.63f, Open(entrance + side * 0.8f, 3f), Yaw(-along), set);
            var farida = Npc("farida", $"{Women}/Casual.fbx", 1.42f, Open(middle + side * 1.3f - along * 1.5f, 3f), Yaw(-along), set,
                              recolor: n => n == "Orange" ? new Color(0.92f, 0.35f, 0.6f) : (Color?)null);
            var yassin = Npc("yassin", $"{Men}/Beach.fbx", 1.24f, Open(middle + side * 1.3f - along * 0.5f, 3f), Yaw(-along), set);
            _haraMido = mido; _haraFarida = farida; _haraYassin = yassin;
            var boxP = Open(middle + side * 1.9f - along * 1.0f, 3f);
            PutModel($"{Kenney}/FurnitureKit/cardboardBoxOpen.fbx", "Box of decorations", set, set.InverseTransformPoint(boxP), 20f, fitHeight: 0.45f);
            PutModel(Deco + "/Lanterns/Fanous_Small.glb", "Fanous_InTheBox", set, set.InverseTransformPoint(boxP) + Vector3.up * 0.45f, 0f);

            var missionGo = new GameObject("Mission_DecorateHara");
            missionGo.transform.SetParent(set, false);
            var m = missionGo.AddComponent<DecorateHaraMission>();
            m.missionId = "decorate_hara"; m.title = "Decorate the Hara"; m.titleArabic = "زينة الحارة";
            m.briefing = "Help Mido and the kids decorate their alley for the first night of Ramadan."; m.district = "Islamic Cairo"; m.reputationReward = 60;
            m.mido = mido; m.farida = farida; m.yassin = yassin;
            m.spots = spots.ToArray();
            m.eveningLights = lights.ToArray();
            SetStarTimes(m, StoryChapter.DecorateHara);

            var zs = Spot("Start_Zain (hara entrance)", set, Open(first - along * 6.5f), Quaternion.LookRotation(along));
            var ns = Spot("Start_Nour (hara entrance)", set, Open(zs.position + side * 1.3f, 3f), Quaternion.LookRotation(along));
            _haraStartZ = zs; _haraStartN = ns;
            AddSetup(director, new StoryDirector.ChapterSetup
            {
                chapter = StoryChapter.DecorateHara, mission = m, zainStart = zs, nourStart = ns,
                ramadanDay = 0, startHour = 15.75f, season = SeasonManager.Mode.FollowDate, clockSpeed = 0.2f,
                travelNote = "Four months later. The SUTech bus back to Cairo on the Cairo-Ismailia Desert Road, then a walk down El-Moez Street to Mido's hara by Al-Ghouri.",
            });
            Debug.Log($"[HoE Story] Hara: {spots.Count} decoration spots near Al-Ghouri.");
        }

        /// <summary>Wall-to-wall crossings of one narrow alley near a point, ordered along the alley.</summary>
        static List<(Vector3 a, Vector3 b)> FindAlley(Vector3 centre, int want, float maxWidth)
        {
            var result = new List<(Vector3, Vector3)>();
            (Vector3 a, Vector3 b)? start = null;
            for (float r = 0f; r <= 70f && start == null; r += 3f)
            {
                int steps = r == 0f ? 1 : Mathf.CeilToInt(r * 0.7f);
                for (int i = 0; i < steps && start == null; i++)
                {
                    float ang = i * Mathf.PI * 2f / steps;
                    var p = new Vector3(centre.x + Mathf.Cos(ang) * r, 0f, centre.z + Mathf.Sin(ang) * r);
                    if (!StreetLevel(p, out float gy)) continue;
                    if (TryCrossing(new Vector3(p.x, gy + 5.2f, p.z), out var a, out var b) && Flat(b - a).magnitude <= maxWidth) start = (a, b);
                }
            }
            if (start == null) return result;
            result.Add(start.Value);
            var m0 = Mid(start.Value);
            var dir = Vector3.Cross(Vector3.up, Flat(start.Value.b - start.Value.a).normalized).normalized;
            foreach (float sgn in new[] { 1f, -1f })
            {
                for (int k = 1; k <= 8 && result.Count < want; k++)
                {
                    var p = m0 + dir * sgn * 6.5f * k;
                    if (!StreetLevel(p, out float gy)) break;
                    if (!TryCrossing(new Vector3(p.x, gy + 5.2f, p.z), out var a, out var b)) break;
                    if (Flat(b - a).magnitude > maxWidth + 2f) break;
                    var mm = Mid((a, b));
                    float lateral = Mathf.Abs(Vector3.Dot(Flat(mm - m0), Vector3.Cross(Vector3.up, dir)));
                    if (lateral > 4f) break;
                    if (result.Any(x => Vector3.Distance(Mid(x), mm) < 4f)) continue;
                    result.Add((a, b));
                }
            }
            return result.OrderBy(x => Vector3.Dot(Mid(x) - m0, dir)).ToList();
        }

        /// <summary>No alley found: wooden poles on both sides of an open spot carry the decorations.</summary>
        static List<(Vector3 a, Vector3 b)> PoleCrossings(Vector3 centre, Transform parent)
        {
            Debug.LogWarning("[HoE Story] No narrow alley found near Al-Ghouri: using wooden poles for the hara decorations.");
            var g = FreeGround(new Vector2(centre.x, centre.z), new Vector2(5f, 10f), 40f) ?? centre;
            var wood = Mat("Story_Wood_Pole", new Color(0.36f, 0.24f, 0.13f), 0.2f);
            var list = new List<(Vector3, Vector3)>();
            for (int i = 0; i < 4; i++)
            {
                var a = g + new Vector3(-4f, 0f, -9f + i * 6f); var b = g + new Vector3(4f, 0f, -9f + i * 6f);
                foreach (var p in new[] { a, b })
                {
                    var pole = Cyl("Pole", parent, parent.InverseTransformPoint(p + Vector3.up * 2.8f), new Vector3(0.18f, 2.8f, 0.18f), wood, true);
                    pole.transform.position = p + Vector3.up * 2.8f;
                }
                list.Add((a + Vector3.up * 5.2f, b + Vector3.up * 5.2f));
            }
            return list;
        }

        /// <summary>A wooden ladder leaning on wall a, with the "hold the ladder" spot at its foot.</summary>
        static DecorationSpot BuildLadderSpot(Transform spotRoot, Vector3 a, Vector3 b, Material wood)
        {
            var into = Flat(b - a).normalized;                    // from wall a into the alley
            var baseP = GroundAt(a + into * 1.05f);
            float h = Mathf.Max(1.5f, a.y - 0.4f - baseP.y);
            float L = Mathf.Sqrt(1.05f * 1.05f + h * h);
            float theta = Mathf.Atan2(1.05f, h) * Mathf.Rad2Deg;
            var ladder = new GameObject("Ladder (wood)").transform;
            ladder.SetParent(spotRoot, true);
            ladder.SetPositionAndRotation(baseP, Quaternion.LookRotation(-into) * Quaternion.Euler(theta, 0f, 0f));
            foreach (float x in new[] { -0.22f, 0.22f }) Box("Rail", ladder, new Vector3(x, L / 2f, 0f), new Vector3(0.07f, L, 0.05f), wood, false);
            for (float y = 0.3f; y < L - 0.1f; y += 0.3f) Box("Rung", ladder, new Vector3(0f, y, 0f), new Vector3(0.44f, 0.04f, 0.045f), wood, false);

            var foot = new GameObject("Ladder_Foot (hold here)");
            foot.transform.SetParent(spotRoot, true);
            foot.transform.SetPositionAndRotation(baseP, Quaternion.LookRotation(-into));
            var trig = foot.AddComponent<BoxCollider>();
            trig.isTrigger = true; trig.size = new Vector3(1.4f, 2f, 1.6f); trig.center = new Vector3(0f, 1f, -0.4f);
            var spot = foot.AddComponent<DecorationSpot>();
            spot.holdSpot = Spot("HoldSpot", spotRoot, GroundAt(baseP + into * 0.75f), Quaternion.LookRotation(-into));
            var climb = baseP + ladder.rotation * Vector3.up * Mathf.Max(0.8f, L - 1.75f);
            spot.climbSpot = Spot("ClimbSpot (Mido on the ladder)", spotRoot, climb, Quaternion.LookRotation(-into));
            return spot;
        }

        // =====================================================================================================
        // IFTAR RUSH - Hagga Samira's kitchen at the start of Al-Azhar Street
        // =====================================================================================================

        static void BuildIftarRush(Transform root, StoryDirector director)
        {
            IftarRushMission rush = null;
            var rushGo = GameObject.Find("Mission_IftarRush");
            if (rushGo != null) rush = rushGo.GetComponent<IftarRushMission>();
            if (rush == null) rush = Object.FindFirstObjectByType<IftarRushMission>(FindObjectsInactive.Include);
            if (rush == null) { Debug.LogWarning("[HoE Story] Mission_IftarRush not found: Iftar Rush chapter skipped."); return; }

            var set = new GameObject("AlAzhar_HaggaSamira (Iftar Rush)").transform;
            set.SetParent(root, false);
            var xz = LatLon(30.0507, 31.2487);
            // her kitchen is a stall on the pavement against a building front - never out in the road where cars pass
            var g = BesideWall(xz, new Vector2(1.4f, 1.2f), 45f) ?? FreeGround(xz, new Vector2(1.4f, 1.2f), 30f) ?? Ground(xz);
            var stall = AgainstWallFrame("HaggaSamira_Kitchen", set, g, 1.0f);
            Debug.Log($"[HoE Story] Iftar Rush: Hagga Samira's kitchen at {stall.position} ({Vector3.Distance(stall.position, Ground(xz)):0} m from the map point), " +
                      $"{(stall.rotation == Quaternion.identity ? "NO wall found behind it" : "against a building front")}.");
            var cloth = Mat("Story_Cloth_Oilcloth", new Color(0.75f, 0.12f, 0.14f), 0.4f);
            Box("Table", stall, new Vector3(0f, 0.42f, 0f), new Vector3(1.8f, 0.84f, 0.75f), cloth, true);
            for (int i = 0; i < 2; i++) PutModel($"{Kenney}/FoodKit/pot-stew.fbx", "Pot (molokheya)", stall, new Vector3(-0.55f + i * 0.45f, 0.84f, -0.1f), 0f, fitHeight: 0.28f);
            for (int i = 0; i < 6; i++)
                PutModel($"{Kenney}/FoodKit/styrofoam-dinner.fbx", "Iftar meal box", stall, new Vector3(0.35f + (i % 2) * 0.27f, 0.84f + (i / 2) * 0.08f, 0.05f), 0f, fitLength: 0.25f);
            PutModel(Deco + "/Lanterns/Fanous_Small.glb", "Fanous", stall, new Vector3(-0.8f, 0.84f, 0.25f), 0f);
            AddLight(stall, new Vector3(0f, 2.4f, 0.6f), new Color(1f, 0.75f, 0.45f), 8f, 2f);
            var sign = Board("Sign", stall, new Vector3(0f, 2.35f, -0.45f), new Vector2(1.9f, 0.45f), Mat("Story_Sign_Green", new Color(0.05f, 0.32f, 0.16f), 0.3f), 180f);
            AddSign(sign, "Matbakh Hagga Samira - Iftar for the neighbours", Color.white, 0.12f);

            StoryNpc samira;
            if (WomenLookBuilder.HasAbaya)
            {
                // Hagga Samira wears a black abaya with a gold trim and a brown hijab
                samira = Npc("hagga_samira", WomenLookBuilder.AbayaModel, 1.60f, stall.TransformPoint(new Vector3(0f, 0f, -0.75f)), stall.eulerAngles.y, set);
                WomenLookBuilder.DressAbaya(samira.animator ? samira.animator.gameObject : null, WomenLookBuilder.Samira);
            }
            else
                samira = Npc("hagga_samira", $"{Women}/Formal.fbx", 1.62f, stall.TransformPoint(new Vector3(0f, 0f, -0.75f)), stall.eulerAngles.y, set,
                             recolor: n => n == "Red" ? new Color(0.32f, 0.1f, 0.2f) : n == "LimeGreen" ? new Color(0.12f, 0.25f, 0.15f) : n == "Gold" ? new Color(0.55f, 0.48f, 0.38f) : (Color?)null);
            StoryNpc mary = null;
            if (rush.deliveries != null && rush.deliveries.Length > 0 && rush.deliveries[rush.deliveries.Length - 1] != null)
            {
                var door = rush.deliveries[rush.deliveries.Length - 1].transform.position;
                var mp = FreeGround(new Vector2(door.x + 1.5f, door.z + 1.5f), new Vector2(0.4f, 0.4f), 8f) ?? door;
                mary = Npc("tant_mary", $"{Women}/Suit.fbx", 1.62f, mp, Yaw(door - mp), set);
            }
            rush.giver = samira;
            rush.thanker = mary;
            EditorUtility.SetDirty(rush);

            var front = stall.position + stall.forward * 3.2f;
            var zs = Spot("Start_Zain (Hagga Samira's kitchen)", set, Open(front), Quaternion.LookRotation(-stall.forward));
            var ns = Spot("Start_Nour (Hagga Samira's kitchen)", set, Open(zs.position + stall.right * 1.3f, 3f), Quaternion.LookRotation(-stall.forward));

            // roadworks across the streets between the families: full-width barriers that force a detour (checked on a
            // walking grid so every door can still be reached), shown only in this chapter; the run's clock follows the walk
            var works = new GameObject("Roadworks (Iftar Rush only)").transform;
            works.SetParent(set, false);
            var stops = rush.deliveries != null ? rush.deliveries.Where(d => d != null).Select(d => d.transform.position).ToArray() : new Vector3[0];
            float carRoute = -1f;
            float route = stops.Length > 0 ? BuildRoadworks(works, zs.position, stops, 3, out carRoute) : -1f;
            if (route <= 0f) route = StraightRoute(zs.position, stops) * 1.35f;

            // Zain's family car in the street by the kitchen (this level only): the meals go on the back seat and the
            // round is driven - on foot it is a long, dull jog, and only the car gets every meal there hot. Parked after
            // the roadworks so it never stands in a barrier line, and clear of the heroes' start spots.
            const string CarPath = Art + "/Vehicles/2024VolkswagenJetta.glb";
            var carGo = ParkInStreet(CarPath, "Zain's family car (Iftar Rush)", set, zs.position,
                                     stops.Length > 0 ? stops[0] : zs.position + stall.right, new[] { zs.position, ns.position, samira.transform.position });
            if (carGo != null)
            {
                rush.car = MakeDrivable(carGo, CarPath, "Zain's family car", 17f, 3);
                rush.carSpot = Spot("Zain's family car (start)", set, carGo.transform.position, carGo.transform.rotation);
                rush.chapterOnlyObjects = new[] { works.gameObject, carGo };
                Debug.Log($"[HoE Story] Iftar Rush: Zain's car parked {Vector3.Distance(carGo.transform.position, zs.position):0.0} m from the kitchen.");
            }
            else
            {
                rush.car = null; rush.carSpot = null;
                rush.chapterOnlyObjects = new[] { works.gameObject };
                Debug.LogWarning("[HoE Story] Iftar Rush: no room for Zain's car by the kitchen - the run is on foot.");
            }
            TuneIftarRush(rush, route, rush.car != null ? carRoute : -1f);
            SetStarTimes(rush, StoryChapter.IftarRush);
            EditorUtility.SetDirty(rush);

            AddSetup(director, new StoryDirector.ChapterSetup
            {
                chapter = StoryChapter.IftarRush, mission = rush, zainStart = zs, nourStart = ns,
                ramadanDay = 1, startHour = 16.3f, season = SeasonManager.Mode.FollowDate, clockSpeed = 0.25f,
                travelNote = "The next day, 1 Ramadan. Hagga Samira's kitchen at the start of Al-Azhar Street.",
            });
        }

        // =====================================================================================================
        // PICKPOCKET - Al-Hussein Square at night
        // =====================================================================================================

        static void BuildPickpocket(Transform root, StoryDirector director)
        {
            var set = new GameObject("AlHussein_Pickpocket").transform;
            set.SetParent(root, false);
            var c = Ground(LatLon(30.0478, 31.2626));
            Vector3 Near(float dx, float dz, float r = 12f) => FreeGround(new Vector2(c.x + dx, c.z + dz), new Vector2(0.45f, 0.45f), r) ?? GroundAt(c + new Vector3(dx, 0f, dz));

            var hannahP = Near(5f, 4f);
            // a tourist dressed for Cairo: a light-blue T-shirt and long khaki trousers (the hiker model wears short shorts)
            var hannah = Npc("hannah", $"{Women}/Casual.fbx", 1.68f, hannahP, Yaw(c - hannahP), set,
                             recolor: n => n == "White" ? new Color(0.55f, 0.72f, 0.88f) : n == "Orange" ? new Color(0.62f, 0.55f, 0.4f) : (Color?)null);
            var redaP = Near(-7f, -3f);
            var reda = Npc("amm_reda", $"{Men}/Casual_2.fbx", 1.70f, redaP, Yaw(c - redaP), set,
                           recolor: n => n == "Red_Dark" ? new Color(0.55f, 0.08f, 0.06f) : n == "LightBlue" ? new Color(0.85f, 0.82f, 0.74f) : (Color?)null);
            // a brass 'erq sous jug for Amm Reda (a squashed sphere on his chest)
            var brass = Mat("Story_Brass", new Color(0.8f, 0.6f, 0.25f), 0.7f, 0.9f);
            var jug = Sphere("ErqSous_Jug", reda.transform, new Vector3(0f, 1.12f, 0.22f), new Vector3(0.34f, 0.42f, 0.26f), brass);

            _ammReda = reda; _husseinCentre = c;
            var postP = Near(14f, -9f, 16f);
            var officer = Npc("captain_tarek", $"{Men}/Suit.fbx", 1.80f, postP, Yaw(c - postP), set, agent: true,
                              recolor: n => n == "Suit" ? new Color(0.05f, 0.05f, 0.06f) : n == "Tie" ? new Color(0.02f, 0.02f, 0.02f) : (Color?)null);
            var post = Spot("TouristPolice_Post", set, postP, officer.transform.rotation);
            _captainTarek = officer;
            // the Tourist Police booth
            var booth = new GameObject("TouristPolice_Booth").transform;
            booth.SetParent(set, false);
            var boothP = postP - officer.transform.forward * 1.6f + officer.transform.right * 1.2f;
            booth.SetPositionAndRotation(FreeGround(new Vector2(boothP.x, boothP.z), new Vector2(0.8f, 0.8f), 8f) ?? GroundAt(boothP), officer.transform.rotation);
            Box("Booth", booth, new Vector3(0f, 1.2f, 0f), new Vector3(1.4f, 2.4f, 1.4f), Mat("Story_Booth_White", new Color(0.9f, 0.9f, 0.88f), 0.4f), true);
            Box("Stripe", booth, new Vector3(0f, 2.0f, 0f), new Vector3(1.42f, 0.25f, 1.42f), Mat("Story_Booth_Blue", new Color(0.08f, 0.2f, 0.5f), 0.4f), false);
            var bs = Board("Sign", booth, new Vector3(0f, 2.62f, 0.72f), new Vector2(1.4f, 0.32f), Mat("Story_Sign_Blue", new Color(0.06f, 0.16f, 0.42f), 0.3f), 180f);
            AddSign(bs, "TOURIST POLICE", Color.white, 0.14f);
            var obstacle = booth.gameObject.AddComponent<NavMeshObstacle>();
            obstacle.shape = NavMeshObstacleShape.Box; obstacle.size = new Vector3(1.5f, 2.4f, 1.5f); obstacle.center = new Vector3(0f, 1.2f, 0f); obstacle.carving = true;

            // the thief: a young man in a green tracksuit (as Amm Reda says)
            var thiefP = FreeGround(new Vector2(hannahP.x + 2.2f, hannahP.z + 0.8f), new Vector2(0.4f, 0.4f), 5f) ?? hannahP + new Vector3(2.2f, 0f, 0.8f);
            var thief = new GameObject("Pickpocket (green tracksuit)");
            thief.transform.SetParent(set, true);
            thief.transform.SetPositionAndRotation(thiefP, Quaternion.Euler(0f, Yaw(hannahP - thiefP), 0f));
            var agent = thief.AddComponent<NavMeshAgent>();
            agent.radius = 0.3f; agent.height = 1.75f; agent.speed = 5.4f; agent.acceleration = 14f; agent.angularSpeed = 720f;
            agent.stoppingDistance = 0.4f; agent.autoBraking = false; agent.obstacleAvoidanceType = ObstacleAvoidanceType.LowQualityObstacleAvoidance;
            var cap = thief.AddComponent<CapsuleCollider>(); cap.height = 1.72f; cap.radius = 0.27f; cap.center = new Vector3(0f, 0.86f, 0f);
            var model = AddModel(thief.transform, $"{Men}/Casual_2.fbx", 1.72f, n => IsBody(n) ? (Color?)null : new Color(0.07f, 0.36f, 0.15f), "Thief");
            var st = thief.AddComponent<StoryThief>();
            st.animator = model ? model.GetComponentInChildren<Animator>() : null;

            var hideP = Ground(LatLon(30.0481, 31.2612));
            var hide = Spot("Thief_Hideout (Sikket el-Badestan, Khan el-Khalili)", set, hideP, Quaternion.identity);

            var missionGo = new GameObject("Mission_Pickpocket");
            missionGo.transform.SetParent(set, false);
            var m = missionGo.AddComponent<PickpocketMission>();
            m.missionId = "pickpocket"; m.title = "Pickpocket in the Crowd"; m.titleArabic = "حرامي في الزحمة";
            m.briefing = "A tourist's wallet was snatched. Find a witness, keep the thief in sight until he gives up, and let the police make the arrest.";
            m.district = "Islamic Cairo"; m.reputationReward = 100;
            m.tourist = hannah; m.witness = reda; m.officer = officer; m.thief = st; m.hideout = hide; m.policePost = post;
            m.loseDistance = 45f; m.loseSeconds = 30f;                        // he slips away if nobody is within 45 m for 30 s
            m.chaseTwoStarSeconds = 60f; m.chaseThreeStarSeconds = 40f;       // stars by the chase
            SetStarTimes(m, StoryChapter.Pickpocket);

            var startP = Near(-4f, -10f, 16f);
            var zs = Spot("Start_Zain (Al-Hussein)", set, startP, Quaternion.LookRotation(Flat(hannahP - startP).normalized + Vector3.forward * 0.001f));
            var ns = Spot("Start_Nour (Al-Hussein)", set, Open(startP + zs.right * 1.3f, 3f), zs.rotation);
            AddSetup(director, new StoryDirector.ChapterSetup
            {
                chapter = StoryChapter.Pickpocket, mission = m, zainStart = zs, nourStart = ns,
                ramadanDay = 1, startHour = 20.75f, season = SeasonManager.Mode.FollowDate, clockSpeed = 0.15f,
                travelNote = "After Iftar and the Taraweeh prayers, everyone heads to Al-Hussein Square.",
            });
        }

        // =====================================================================================================
        // LANTERN WORKSHOP - Taht el-Rab', just outside Bab Zuweila
        // =====================================================================================================

        static void BuildLanternWorkshop(Transform root, StoryDirector director)
        {
            var set = new GameObject("TahtElRab_AmmHassan (Lantern Workshop)").transform;
            set.SetParent(root, false);
            var xz = LatLon(30.04278, 31.25768);
            var g = FreeGround(xz, new Vector2(1.6f, 1.3f), 28f) ?? Ground(xz);
            var ws = AgainstWallFrame("Workshop", set, g, 1.35f);
            var wood = Mat("Story_Wood_Bench", new Color(0.38f, 0.25f, 0.14f), 0.3f);
            var tin = Mat("Story_Tin", new Color(0.62f, 0.63f, 0.64f), 0.55f, 0.85f);
            var bench = Box("Workbench", ws, new Vector3(0f, 0.45f, 0f), new Vector3(1.8f, 0.9f, 0.8f), wood, true);
            Box("Tin sheet", ws, new Vector3(-0.45f, 0.905f, 0.05f), new Vector3(0.6f, 0.01f, 0.4f), tin, false);
            Box("Tin strips", ws, new Vector3(-0.1f, 0.91f, -0.2f), new Vector3(0.35f, 0.02f, 0.08f), tin, false);
            Color[] glass = { new Color(0.9f, 0.1f, 0.08f), new Color(0.1f, 0.65f, 0.2f), new Color(0.15f, 0.3f, 0.95f), new Color(1f, 0.6f, 0.08f), new Color(0.6f, 0.2f, 0.85f) };
            for (int i = 0; i < glass.Length; i++)
                Box("Glass piece", ws, new Vector3(0.05f + i * 0.13f, 0.915f, 0.22f), new Vector3(0.1f, 0.012f, 0.14f), Mat("Story_Glass_" + i, glass[i], 0.9f, 0f, glass[i] * 0.6f), false);
            var iron = Cyl("Soldering iron", ws, new Vector3(-0.7f, 0.93f, -0.25f), new Vector3(0.03f, 0.18f, 0.03f), tin, false);
            iron.transform.localRotation = Quaternion.Euler(0f, 0f, 90f);
            Cyl("Iron handle", ws, new Vector3(-0.92f, 0.93f, -0.25f), new Vector3(0.05f, 0.08f, 0.05f), wood, false).transform.localRotation = Quaternion.Euler(0f, 0f, 90f);
            // the shelf of finished lanterns against the wall, and lanterns hanging from a rod
            Box("Shelf", ws, new Vector3(0f, 0.9f, -1.05f), new Vector3(2.6f, 1.8f, 0.3f), wood, true);
            for (int i = 0; i < 5; i++) PutModel(Deco + "/Lanterns/Fanous_Small.glb", "Fanous_ForSale", ws, new Vector3(-1.0f + i * 0.5f, 1.8f, -1.02f), i * 30f);
            for (int i = 0; i < 4; i++) PutModel(Deco + "/Lanterns/Fanous_Small.glb", "Fanous_ForSale", ws, new Vector3(-0.9f + i * 0.6f, 0.95f, -0.87f), i * 45f);
            Box("Hanging rod", ws, new Vector3(0f, 2.75f, -0.55f), new Vector3(3.0f, 0.05f, 0.05f), tin, false);
            for (int i = 0; i < 4; i++)
            {
                var hook = ws.TransformPoint(new Vector3(-1.2f + i * 0.8f, 2.72f, -0.55f));
                HangAt("Lanterns/Fanous_Medium.glb", "Fanous_Hanging", hook, ws.eulerAngles.y + i * 20f, ws);
            }
            AddLight(ws, new Vector3(0f, 2.3f, 0.5f), new Color(1f, 0.72f, 0.42f), 9f, 2.4f);
            AddLight(ws, new Vector3(-1.2f, 2.0f, -0.3f), new Color(0.9f, 0.45f, 0.3f), 4f, 1.2f);
            AddLight(ws, new Vector3(1.2f, 2.0f, -0.3f), new Color(0.35f, 0.6f, 1f), 4f, 1.2f);
            var sign = Board("Sign", ws, new Vector3(0f, 3.25f, -1.1f), new Vector2(2.4f, 0.5f), Mat("Story_Sign_Wood", new Color(0.22f, 0.13f, 0.07f), 0.3f), 180f);
            AddSign(sign, "FAWANEES AMM HASSAN - Taht el-Rab'", new Color(1f, 0.85f, 0.45f), 0.13f);

            var hassan = Npc("amm_hassan", $"{Men}/Farmer.fbx", 1.68f, ws.TransformPoint(new Vector3(0.35f, 0f, -0.65f)), ws.eulerAngles.y, set);
            var use = new GameObject("Workbench (make a fanous)");
            use.transform.SetParent(ws, false);
            use.transform.localPosition = new Vector3(0f, 0.9f, 0.45f);
            var trig = use.AddComponent<BoxCollider>(); trig.isTrigger = true; trig.size = new Vector3(2.2f, 1.8f, 1.2f);
            var benchUse = use.AddComponent<StoryInteractable>();
            benchUse.prompt = "Make a fanous at Amm Hassan's bench"; benchUse.usable = false;

            var done = PutModel(Deco + "/Lanterns/Fanous_Small.glb", "Fanous_Finished (yours)", ws, new Vector3(0.5f, 0.9f, 0.12f), 15f);
            var doneLight = MakeLight(ws, ws.TransformPoint(new Vector3(0.5f, 1.15f, 0.12f)), new Color(1f, 0.75f, 0.4f), 3.5f, 1.6f);
            doneLight.enabled = false;
            if (done != null) done.SetActive(false);

            var missionGo = new GameObject("Mission_LanternWorkshop");
            missionGo.transform.SetParent(set, false);
            var m = missionGo.AddComponent<LanternWorkshopMission>();
            m.missionId = "lantern_workshop"; m.title = "The Lantern Workshop"; m.titleArabic = "ورشة الفوانيس";
            m.briefing = "Learn to make a fanous from tin and coloured glass with Amm Hassan in Taht el-Rab'."; m.district = "Islamic Cairo"; m.reputationReward = 70;
            m.lanternMaker = hassan; m.bench = benchUse; m.finishedLantern = done; m.finishedLight = doneLight;
            SetStarTimes(m, StoryChapter.LanternWorkshop);                     // (stars by misses: none = 3, one = 2)

            var front = ws.position + ws.forward * 3.4f;
            var zs = Spot("Start_Zain (Taht el-Rab')", set, Open(front), Quaternion.LookRotation(-ws.forward));
            var ns = Spot("Start_Nour (Taht el-Rab')", set, Open(zs.position + ws.right * 1.3f, 3f), Quaternion.LookRotation(-ws.forward));
            AddSetup(director, new StoryDirector.ChapterSetup
            {
                chapter = StoryChapter.LanternWorkshop, mission = m, zainStart = zs, nourStart = ns,
                ramadanDay = 1, startHour = 21.5f, season = SeasonManager.Mode.FollowDate, clockSpeed = 0.15f,
                travelNote = "A walk down El-Moez Street, under the Al-Ghouri arches, to Bab Zuweila.",
            });
        }

        // =====================================================================================================
        // THE FAMILY IFTAR - Zain's building on Talaat Harb Square, and the flat
        // =====================================================================================================

        static void BuildFamilyIftar(Transform root, StoryDirector director)
        {
            var set = new GameObject("TalaatHarb_ZainsHome (Family Iftar)").transform;
            set.SetParent(root, false);
            var sq = Ground(LatLon(30.04769, 31.23861));

            // Zain's building: the nearest tall facade on the square with open air in front of its third floor
            Vector3 wall = default, n = default; bool found = false; float best = float.MaxValue;
            for (int k = 0; k < 32; k++)
            {
                float ang = k * Mathf.PI * 2f / 32f;
                var dir = new Vector3(Mathf.Cos(ang), 0f, Mathf.Sin(ang));
                // probe above the shop fronts and awnings; a street lamp or the statue is not a building
                if (!Physics.Raycast(sq + Vector3.up * 6.5f, dir, out var hit, 80f, ~0, QueryTriggerInteraction.Ignore)) continue;
                if (hit.distance < 14f || !IsFacade(hit, 9f)) continue;
                var nn = Flat(hit.normal).normalized;
                var rot = Quaternion.LookRotation(nn);
                var airCentre = new Vector3(hit.point.x, sq.y + 14.6f, hit.point.z) + nn * 5.6f;     // the flat + balcony, 12.5-17 m up
                if (Physics.CheckBox(airCentre, new Vector3(4.9f, 2.6f, 4.6f), rot, ~0, QueryTriggerInteraction.Ignore)) continue;
                if (hit.distance < best) { best = hit.distance; wall = hit.point; n = nn; found = true; }
            }
            if (!found)
            {
                Debug.LogWarning("[HoE Story] No facade found on Talaat Harb Square for Zain's building; the flat floats above the square.");
                n = Vector3.forward; wall = sq + new Vector3(0f, 0f, -14f);
            }
            var side = Vector3.Cross(Vector3.up, n);
            var doorG = GroundAt(new Vector3(wall.x, sq.y, wall.z) + n * 0.9f);
            // the building entrance must not be hidden behind a shop front: clear the shop module(s) in front of it
            foreach (var c in Physics.OverlapBox(doorG + Vector3.up * 1.4f - n * 0.4f, new Vector3(1.4f, 1.2f, 0.9f), Quaternion.LookRotation(n), ~0, QueryTriggerInteraction.Ignore))
            {
                if (c == null) continue;
                for (var tr = c.transform; tr != null; tr = tr.parent)
                    if (tr.name.StartsWith("Shop_")) { Object.DestroyImmediate(tr.gameObject); break; }
            }
            Physics.SyncTransforms();

            // street: the building door, the bawab on his plastic chair
            var street = new GameObject("Street (building door)").transform;
            street.SetParent(set, false);
            street.SetPositionAndRotation(doorG, Quaternion.LookRotation(n));
            Box("Building door (wood)", street, new Vector3(0f, 1.35f, -0.86f), new Vector3(1.7f, 2.7f, 0.12f), Mat("Story_Wood_Door", new Color(0.22f, 0.13f, 0.07f), 0.35f), false);
            Box("Door glass (wrought iron)", street, new Vector3(0f, 1.8f, -0.79f), new Vector3(1.2f, 1.2f, 0.02f), Mat("Story_Iron_Glass", new Color(0.12f, 0.14f, 0.16f), 0.8f, 0.5f), false);
            var doorUse = new GameObject("Building door (go home)");
            doorUse.transform.SetParent(street, false);
            doorUse.transform.localPosition = new Vector3(0f, 1.2f, 0f);
            var dt = doorUse.AddComponent<BoxCollider>(); dt.isTrigger = true; dt.size = new Vector3(2.0f, 2.4f, 1.6f);
            var buildingDoor = doorUse.AddComponent<StoryInteractable>();
            buildingDoor.prompt = "Go home (Zain's building, 3rd floor)"; buildingDoor.usable = false;
            var chairP = GroundAt(doorG + side * 1.7f + n * 0.3f);
            var chair = PutModel($"{Art}/Props/MonoblocPlasticGardenChair.glb", "Bawab's chair", street, street.InverseTransformPoint(chairP), 0f);
            Seat bawabSeat = null;
            if (chair != null) { AddBoxColliders(chair); bawabSeat = chair.AddComponent<Seat>(); }
            var saber = Npc("amm_saber", $"{Men}/Farmer.fbx", 1.72f, chairP + n * 0.5f, Yaw(n), set,
                            recolor: x => x == "Beige" ? new Color(0.62f, 0.66f, 0.7f) : (Color?)null);
            if (bawabSeat != null) saber.startSeat = bawabSeat;

            // the flat (switched on only while the heroes are inside), its balcony over the square, and the landing upstairs
            var flat = new GameObject("ZainHome_Interior (3rd floor)").transform;
            flat.SetParent(set, false);
            flat.SetPositionAndRotation(new Vector3(wall.x, sq.y + 12.5f, wall.z) + n * 1.2f, Quaternion.LookRotation(n));
            var refs = BuildFlat(flat);

            var zs = Spot("Start_Zain (Talaat Harb Sq.)", set, FreeGround(new Vector2((doorG + n * 5f).x, (doorG + n * 5f).z), new Vector2(0.4f, 0.4f), 10f) ?? doorG + n * 5f, Quaternion.LookRotation(-n));
            var ns = Spot("Start_Nour (Talaat Harb Sq.)", set, Open(zs.position + side * 1.3f, 3f), Quaternion.LookRotation(-n));

            var missionGo = new GameObject("Mission_FamilyIftar");
            missionGo.transform.SetParent(set, false);
            var m = missionGo.AddComponent<FamilyIftarMission>();
            m.missionId = "family_iftar"; m.title = "The Family Iftar Table"; m.titleArabic = "سفرة الإفطار";
            m.briefing = "Get home before the Adhan, help set the Iftar table, and break the fast with Zain's family."; m.district = "Downtown"; m.reputationReward = 80;
            m.buildingDoor = buildingDoor; m.bawab = saber;
            m.interior = flat.gameObject;
            m.zainInside = refs.zainInside; m.nourInside = refs.nourInside;
            m.mama = refs.mama; m.baba = refs.baba; m.salma = refs.salma; m.gedo = refs.gedo; m.girgis = refs.girgis; m.mona = refs.mona;
            m.gedoSofa = refs.sofa; m.tableSeats = refs.seats; m.familySeats = refs.familySeats;
            m.salmaBalconySpot = refs.salmaBalcony; m.balconySpot = refs.balcony;
            m.plateCounter = refs.plateCounter; m.flatDoor = refs.flatDoor; m.landingDoor = refs.landingDoor; m.datesTray = refs.datesTray; m.tableDrop = refs.tableDrop;
            m.landingSpot = refs.landingSpot; m.flatDoorInsideSpot = refs.flatDoorInside;
            m.plateOnCounter = refs.plateOnCounter; m.trayOnCounter = refs.trayOnCounter; m.trayOnTable = refs.trayOnTable; m.iftarFood = refs.iftarFood; m.videoCall = refs.videoCall;
            m.balconyLantern = refs.balconyLantern; m.balconyLanternLight = refs.balconyLanternLight;
            m.hardDeadline = true;                                             // the Adhan does not wait: every job before Maghrib
            m.tableTwoStarSeconds = 240f; m.tableThreeStarSeconds = 150f;      // stars by how fast the table is ready
            SetStarTimes(m, StoryChapter.FamilyIftar);
            flat.gameObject.SetActive(false);

            AddSetup(director, new StoryDirector.ChapterSetup
            {
                chapter = StoryChapter.FamilyIftar, mission = m, zainStart = zs, nourStart = ns,
                ramadanDay = 2, startHour = 16.9f, season = SeasonManager.Mode.FollowDate, clockSpeed = 0.12f,
                travelNote = "2 Ramadan. A black-and-white taxi back to Downtown through the pre-Iftar traffic - 2.3 km to Talaat Harb Square.",
            });
        }

        sealed class FlatRefs
        {
            public Transform zainInside, nourInside, salmaBalcony, balcony, landingSpot, flatDoorInside;
            public StoryNpc mama, baba, salma, gedo, girgis, mona;
            public Seat sofa; public Seat[] seats, familySeats;
            public StoryInteractable plateCounter, flatDoor, landingDoor, datesTray, tableDrop;
            public GameObject plateOnCounter, trayOnCounter, trayOnTable, iftarFood, videoCall, balconyLantern;
            public Light balconyLanternLight;
        }

        /// <summary>
        /// A big old Downtown flat in local metres: x -4.5..4.5 across, z 0 (front door wall) .. 7 (balcony wall), 4.2 m ceilings,
        /// a 5 x 1.6 m balcony with an iron railing beyond z = 7, and Tant Mona's landing 6 m above.
        /// </summary>
        static FlatRefs BuildFlat(Transform f)
        {
            var r = new FlatRefs();
            var plaster = Mat("Story_Flat_Plaster", new Color(0.93f, 0.86f, 0.72f), 0.15f);
            var ceiling = Mat("Story_Flat_Ceiling", new Color(0.96f, 0.95f, 0.92f), 0.1f);
            var floor = TexMat("Story_Flat_Parquet", "old_planks_02", new Vector2(3f, 2.5f), 0.35f, new Color(0.85f, 0.7f, 0.55f));
            var darkWood = Mat("Story_Wood_Dark", new Color(0.2f, 0.12f, 0.07f), 0.4f);
            var iron = Mat("Story_Iron", new Color(0.05f, 0.05f, 0.05f), 0.4f, 0.6f);
            var velvet = Mat("Story_Velvet_Burgundy", new Color(0.42f, 0.07f, 0.1f), 0.35f);
            var gold = Mat("Story_Gold_Trim", new Color(0.75f, 0.58f, 0.25f), 0.6f, 0.8f);
            var white = Mat("Story_Tablecloth", new Color(0.95f, 0.93f, 0.86f), 0.2f);
            var marble = TexMat("Story_Marble", "marble_01", new Vector2(1f, 1f), 0.6f, Color.white);
            var invisible = Mat("Story_Invisible", new Color(0, 0, 0, 0), 0f);

            // shell
            Box("Floor", f, new Vector3(0f, -0.1f, 3.5f), new Vector3(9.2f, 0.2f, 7.2f), floor, true);
            Box("Ceiling", f, new Vector3(0f, 4.3f, 3.5f), new Vector3(9.2f, 0.2f, 7.2f), ceiling, true);
            Box("Wall_Back", f, new Vector3(0f, 2.1f, -0.1f), new Vector3(9.2f, 4.4f, 0.2f), plaster, true);
            Box("Wall_Left", f, new Vector3(-4.6f, 2.1f, 3.5f), new Vector3(0.2f, 4.4f, 7.2f), plaster, true);
            Box("Wall_Right", f, new Vector3(4.6f, 2.1f, 3.5f), new Vector3(0.2f, 4.4f, 7.2f), plaster, true);
            Box("Wall_Front_L", f, new Vector3(-2.8f, 2.1f, 7.1f), new Vector3(3.4f, 4.4f, 0.2f), plaster, true);
            Box("Wall_Front_R", f, new Vector3(2.8f, 2.1f, 7.1f), new Vector3(3.4f, 4.4f, 0.2f), plaster, true);
            Box("Wall_Front_Lintel", f, new Vector3(0f, 3.65f, 7.1f), new Vector3(2.2f, 1.3f, 0.2f), plaster, true);
            Box("Skirting", f, new Vector3(0f, 0.06f, 0.01f), new Vector3(9f, 0.12f, 0.04f), darkWood, false);
            // tall windows with wooden shutters (Downtown style)
            foreach (float x in new[] { -2.8f, 2.8f })
            {
                Box("Window (evening)", f, new Vector3(x, 1.9f, 6.99f), new Vector3(1.1f, 2.3f, 0.02f), Mat("Story_Window_Dusk", new Color(0.1f, 0.14f, 0.3f), 0.9f, 0f, new Color(0.05f, 0.08f, 0.2f)), false);
                Box("Shutter_L", f, new Vector3(x - 0.75f, 1.9f, 6.96f), new Vector3(0.4f, 2.4f, 0.05f), darkWood, false);
                Box("Shutter_R", f, new Vector3(x + 0.75f, 1.9f, 6.96f), new Vector3(0.4f, 2.4f, 0.05f), darkWood, false);
            }
            Box("Balcony door frame", f, new Vector3(0f, 3.0f, 7.0f), new Vector3(2.3f, 0.1f, 0.25f), darkWood, false);

            // balcony over the square
            Box("Balcony_Floor", f, new Vector3(0f, -0.1f, 7.95f), new Vector3(5.0f, 0.2f, 1.7f), Mat("Story_Balcony_Tiles", new Color(0.62f, 0.56f, 0.5f), 0.3f), true);
            Box("Balcony_Rail", f, new Vector3(0f, 1.05f, 8.75f), new Vector3(5.0f, 0.06f, 0.06f), iron, false);
            foreach (float sx in new[] { -2.5f, 2.5f }) Box("Balcony_SideRail", f, new Vector3(sx, 1.05f, 7.95f), new Vector3(0.06f, 0.06f, 1.7f), iron, false);
            for (float x = -2.45f; x <= 2.46f; x += 0.16f) Box("Iron bar", f, new Vector3(x, 0.52f, 8.75f), new Vector3(0.025f, 1.05f, 0.025f), iron, false);
            var guard = Box("Balcony_Guard (invisible)", f, new Vector3(0f, 1.5f, 8.8f), new Vector3(5.1f, 3f, 0.1f), invisible, true);
            guard.GetComponent<Renderer>().enabled = false;
            foreach (float sx in new[] { -2.55f, 2.55f })
                Box("Balcony_Guard_Side", f, new Vector3(sx, 1.5f, 7.95f), new Vector3(0.1f, 3f, 1.7f), invisible, true).GetComponent<Renderer>().enabled = false;
            SpanStrand("StringLights/StringLights_10m.glb", "Balcony string lights", f.TransformPoint(new Vector3(-2.45f, 1.12f, 8.72f)), f.TransformPoint(new Vector3(2.45f, 1.12f, 8.72f)), f);
            r.balconyLantern = PutModel(Deco + "/Lanterns/Fanous_Small.glb", "Salma's fanous (balcony)", f, new Vector3(1.6f, 1.08f, 8.72f), 0f);
            r.balconyLanternLight = MakeLight(f, f.TransformPoint(new Vector3(1.6f, 1.3f, 8.6f)), new Color(1f, 0.75f, 0.4f), 5f, 1.8f);
            r.balconyLanternLight.enabled = false;
            if (r.balconyLantern) r.balconyLantern.SetActive(false);
            r.balcony = Spot("Balcony", f, f.TransformPoint(new Vector3(0f, 0f, 8.1f)), f.rotation);
            r.salmaBalcony = Spot("Salma on the balcony", f, f.TransformPoint(new Vector3(1.2f, 0f, 7.9f)), f.rotation);
            AddLight(f, new Vector3(0f, 2.6f, 8.0f), new Color(1f, 0.72f, 0.42f), 6f, 1.2f);

            // the dining table, tablecloth, rug and chairs (two long sides and the two ends)
            Box("Rug", f, new Vector3(0f, 0.006f, 3.6f), new Vector3(4.0f, 0.012f, 2.8f), Mat("Story_Rug_Kilim", new Color(0.52f, 0.13f, 0.1f), 0.1f), false);
            Box("Table_Top", f, new Vector3(0f, 0.75f, 3.6f), new Vector3(3.0f, 0.06f, 1.1f), darkWood, false);
            foreach (float lx in new[] { -1.4f, 1.4f }) foreach (float lz in new[] { 3.12f, 4.08f })
                Box("Table_Leg", f, new Vector3(lx, 0.36f, lz), new Vector3(0.07f, 0.72f, 0.07f), darkWood, false);
            Box("Tablecloth", f, new Vector3(0f, 0.785f, 3.6f), new Vector3(3.15f, 0.012f, 1.25f), white, false);
            Box("Table_Blocker (invisible)", f, new Vector3(0f, 0.39f, 3.6f), new Vector3(3.0f, 0.78f, 1.1f), invisible, true).GetComponent<Renderer>().enabled = false;
            var seatPos = new (float x, float z)[] { (1.0f, 2.75f), (-1.85f, 3.6f), (0f, 4.45f), (1.85f, 3.6f), (-1.0f, 4.45f), (-1.0f, 2.75f), (0f, 2.75f), (1.0f, 4.45f) };
            var seats = new List<Seat>();
            foreach (var (sx, sz) in seatPos)
            {
                var target = new Vector3(sx > 1.5f || sx < -1.5f ? 0f : sx, 0f, 3.6f);
                var d = target - new Vector3(sx, 0f, sz);
                float yaw = Mathf.Atan2(d.x, d.z) * Mathf.Rad2Deg;
                var ch = PutModel($"{Cafe}/AhwaChair.glb", "Chair", f, new Vector3(sx, 0f, sz), yaw);
                if (ch == null) continue;
                AddBoxColliders(ch);
                seats.Add(ch.AddComponent<Seat>());
            }
            r.seats = seats.ToArray();
            r.familySeats = seats.Count >= 5 ? seats.Take(5).ToArray() : seats.ToArray();   // Mama, Baba (end), Salma, Gedo (end), Girgis

            // Iftar food (hidden until the family sits) and the tray of dates + qamar el-din
            var food = new GameObject("Iftar food").transform; food.SetParent(f, false);
            var place = new (float x, float z)[] { (1.0f, 3.12f), (-1.4f, 3.6f), (0f, 4.08f), (1.4f, 3.6f), (-1.0f, 4.08f), (-1.0f, 3.12f), (0f, 3.12f), (1.0f, 4.08f) };
            foreach (var (px, pz) in place)
            {
                PutModel($"{Kenney}/FoodKit/plate-dinner.fbx", "Plate", food, new Vector3(px, 0.792f, pz), 0f, fitLength: 0.26f);
                PutModel($"{Kenney}/FoodKit/bowl-soup.fbx", "Lentil soup", food, new Vector3(px, 0.80f, pz), 0f, fitLength: 0.16f);
            }
            PutModel($"{Kenney}/FoodKit/pot-stew.fbx", "Molokheya", food, new Vector3(-0.3f, 0.792f, 3.6f), 0f, fitHeight: 0.22f);
            PutModel($"{Kenney}/FoodKit/turkey.fbx", "Chicken", food, new Vector3(0.35f, 0.792f, 3.6f), 30f, fitLength: 0.32f);
            PutModel($"{Kenney}/FoodKit/salad.fbx", "Salad", food, new Vector3(0.9f, 0.792f, 3.6f), 0f, fitLength: 0.24f);
            for (int i = 0; i < 3; i++) PutModel($"{Kenney}/FoodKit/loaf-round.fbx", "Aish baladi", food, new Vector3(-0.9f + i * 0.12f, 0.792f, 3.55f + (i % 2) * 0.1f), i * 40f, fitLength: 0.18f);
            r.iftarFood = food.gameObject;
            food.gameObject.SetActive(false);
            r.trayOnTable = Tray("Dates & qamar el-din (on the table)", f, new Vector3(0f, 0.792f, 3.6f));
            r.trayOnTable.SetActive(false);

            // salon sofa (burgundy and gold, the classic) where Gedo waits for Iftar
            var sofa = new GameObject("Sofa (salon)").transform; sofa.SetParent(f, false);
            sofa.localPosition = new Vector3(-3.95f, 0f, 3.2f); sofa.localRotation = Quaternion.Euler(0f, 90f, 0f);
            Box("Seat", sofa, new Vector3(0f, 0.22f, 0f), new Vector3(2.2f, 0.44f, 0.8f), velvet, true);
            Box("Back", sofa, new Vector3(0f, 0.65f, -0.38f), new Vector3(2.2f, 0.9f, 0.18f), velvet, true);
            Box("Back_Gold", sofa, new Vector3(0f, 1.12f, -0.38f), new Vector3(2.25f, 0.06f, 0.2f), gold, false);
            foreach (float ax in new[] { -1.12f, 1.12f }) Box("Arm", sofa, new Vector3(ax, 0.4f, 0f), new Vector3(0.14f, 0.6f, 0.8f), velvet, true);
            var sofaSeat = new GameObject("SofaSeat"); sofaSeat.transform.SetParent(sofa, false);
            sofaSeat.transform.localPosition = new Vector3(0f, 0f, 0.05f);
            var sst = sofaSeat.AddComponent<BoxCollider>(); sst.isTrigger = true; sst.size = new Vector3(0.8f, 0.9f, 0.8f); sst.center = new Vector3(0f, 0.45f, 0f);
            r.sofa = sofaSeat.AddComponent<Seat>(); r.sofa.seatHeight = 0.44f;

            // old TV with a Ramadan series, bookcase, the "Ramadan Kareem" banner Baba printed, the kitchen counter
            Box("TV cabinet", f, new Vector3(4.25f, 0.35f, 4.8f), new Vector3(0.5f, 0.7f, 1.4f), darkWood, true);
            Box("TV", f, new Vector3(4.22f, 0.95f, 4.8f), new Vector3(0.45f, 0.5f, 0.72f), Mat("Story_TV_Black", new Color(0.04f, 0.04f, 0.04f), 0.5f), false);
            Box("TV screen", f, new Vector3(3.985f, 0.95f, 4.8f), new Vector3(0.02f, 0.38f, 0.58f), Mat("Story_TV_Screen", new Color(0.2f, 0.3f, 0.5f), 0.9f, 0f, new Color(0.35f, 0.45f, 0.7f)), false);
            Box("Bookcase", f, new Vector3(4.3f, 1.0f, 1.8f), new Vector3(0.36f, 2.0f, 1.4f), darkWood, true);
            Color[] bookCols = { new Color(0.55f, 0.1f, 0.1f), new Color(0.1f, 0.3f, 0.5f), new Color(0.2f, 0.4f, 0.15f), new Color(0.6f, 0.5f, 0.2f) };
            for (int row = 0; row < 3; row++)
                for (int b = 0; b < 4; b++)
                    Box("Books", f, new Vector3(4.12f, 0.45f + row * 0.55f, 1.3f + b * 0.3f), new Vector3(0.02f, 0.3f, 0.24f), Mat("Story_Books_" + b, bookCols[b], 0.3f), false);
            var banner = Board("Banner 'Ramadan Kareem'", f, new Vector3(0f, 3.35f, 0.02f), new Vector2(3.4f, 0.6f), Mat("Story_Banner_Purple", new Color(0.3f, 0.12f, 0.42f), 0.3f), 180f);
            AddSign(banner, "RAMADAN KAREEM  -  printed by Baba's shop", new Color(1f, 0.85f, 0.4f), 0.16f);
            Box("Kitchen counter", f, new Vector3(3.2f, 0.45f, 0.4f), new Vector3(2.2f, 0.9f, 0.6f), Mat("Story_Kitchen_Cabinet", new Color(0.78f, 0.72f, 0.6f), 0.3f), true);
            Box("Counter top", f, new Vector3(3.2f, 0.92f, 0.4f), new Vector3(2.25f, 0.04f, 0.65f), marble, false);
            r.trayOnCounter = Tray("Dates & qamar el-din (counter)", f, new Vector3(2.7f, 0.94f, 0.45f));
            var plate = new GameObject("Tant Mona's plate").transform; plate.SetParent(f, false); plate.localPosition = new Vector3(3.75f, 0.94f, 0.45f);
            PutModel($"{Kenney}/FoodKit/plate.fbx", "Plate", plate, Vector3.zero, 0f, fitLength: 0.26f);
            r.plateOnCounter = plate.gameObject;
            r.datesTray = Use("Use: dates tray", f, new Vector3(2.7f, 1.0f, 0.9f), new Vector3(0.9f, 1.3f, 1.0f), "Carry the dates and qamar el-din");
            r.plateCounter = Use("Use: Tant Mona's plate", f, new Vector3(3.75f, 1.0f, 0.9f), new Vector3(0.8f, 1.3f, 1.0f), "Fill Tant Mona's plate (it never goes back empty!)");
            r.tableDrop = Use("Use: the table", f, new Vector3(0f, 0.9f, 3.6f), new Vector3(3.4f, 1.4f, 1.6f), "Put the dates and qamar el-din on the table");

            // the video call: Baba's phone on the table
            var phone = Box("Phone", f, new Vector3(0.45f, 0.795f, 3.25f), new Vector3(0.08f, 0.01f, 0.16f), Mat("Story_TV_Black", new Color(0.04f, 0.04f, 0.04f), 0.5f), false);
            var call = Box("Video call (screen on)", f, new Vector3(0.45f, 0.802f, 3.25f), new Vector3(0.07f, 0.004f, 0.145f), Mat("Story_Phone_Call", new Color(0.4f, 0.7f, 1f), 0.9f, 0f, new Color(0.6f, 0.85f, 1.2f)), false);
            var callLight = MakeLight(call.transform, call.transform.position + Vector3.up * 0.25f, new Color(0.6f, 0.8f, 1f), 1.5f, 0.8f);
            r.videoCall = call; call.SetActive(false);

            // the flat's front door (Tant Mona is upstairs) and the ceiling lantern
            Box("Front door", f, new Vector3(-3.3f, 1.2f, 0.03f), new Vector3(1.1f, 2.4f, 0.06f), darkWood, false);
            r.flatDoor = Use("Use: front door", f, new Vector3(-3.3f, 1.2f, 0.6f), new Vector3(1.4f, 2.2f, 1.0f), "Take the plate up to Tant Mona (4th floor)");
            r.flatDoorInside = Spot("Inside the front door", f, f.TransformPoint(new Vector3(-3.3f, 0f, 1.1f)), f.rotation);
            HangAt("Lanterns/Fanous_Medium.glb", "Fanous (ceiling)", f.TransformPoint(new Vector3(0f, 4.18f, 3.6f)), f.eulerAngles.y, f);
            AddLight(f, new Vector3(0f, 3.3f, 3.6f), new Color(1f, 0.82f, 0.6f), 10f, 2.4f);
            AddLight(f, new Vector3(-3.2f, 2.4f, 2.2f), new Color(1f, 0.78f, 0.55f), 6f, 1.2f);
            AddLight(f, new Vector3(3.0f, 2.4f, 1.2f), new Color(1f, 0.9f, 0.75f), 5f, 1.0f);
            r.zainInside = Spot("Zain inside", f, f.TransformPoint(new Vector3(-3.3f, 0f, 1.3f)), f.rotation);
            r.nourInside = Spot("Nour inside", f, f.TransformPoint(new Vector3(-2.3f, 0f, 1.3f)), f.rotation);

            // the family
            Vector3 L(float x, float z) => f.TransformPoint(new Vector3(x, 0f, z));
            float Y(float localYaw) => f.eulerAngles.y + localYaw;
            r.mama = Hijabi("mama", MamaLook, L(2.9f, 1.3f), Y(0f), f);
            r.baba = Npc("baba", $"{Men}/Casual_2.fbx", 1.77f, L(3.6f, 3.0f), Y(-90f), f);
            r.salma = Npc("salma", $"{Women}/Casual.fbx", 1.2f, L(-1.0f, 6.0f), Y(180f), f,
                          recolor: x => x == "Orange" ? new Color(0.95f, 0.45f, 0.65f) : (Color?)null);
            r.gedo = Npc("gedo", $"{Men}/Suit.fbx", 1.70f, L(-3.4f, 3.2f), Y(90f), f,
                         recolor: x => x == "Suit" ? new Color(0.36f, 0.3f, 0.24f) : x == "Tie" ? new Color(0.45f, 0.08f, 0.08f) : (Color?)null);
            r.girgis = Npc("amm_girgis", $"{Men}/Suit.fbx", 1.72f, L(-2.0f, 2.0f), Y(90f), f,
                           recolor: x => x == "Suit" ? new Color(0.12f, 0.15f, 0.26f) : (Color?)null);

            // Tant Mona's landing, upstairs (6 m above the flat's floor)
            var landing = new GameObject("Landing (4th floor, Tant Mona)").transform; landing.SetParent(f, false);
            landing.localPosition = new Vector3(-3.0f, 6.0f, 1.5f);
            var stair = Mat("Story_Stairwell", new Color(0.78f, 0.74f, 0.66f), 0.2f);
            Box("Floor", landing, new Vector3(0f, -0.1f, 0f), new Vector3(3.6f, 0.2f, 3.2f), Mat("Story_Stair_Tiles", new Color(0.55f, 0.5f, 0.45f), 0.3f), true);
            Box("Ceiling", landing, new Vector3(0f, 3.1f, 0f), new Vector3(3.6f, 0.2f, 3.2f), ceiling, true);
            Box("Wall_Back", landing, new Vector3(0f, 1.5f, -1.6f), new Vector3(3.6f, 3.2f, 0.2f), stair, true);
            Box("Wall_Front", landing, new Vector3(0f, 1.5f, 1.6f), new Vector3(3.6f, 3.2f, 0.2f), stair, true);
            Box("Wall_Left", landing, new Vector3(-1.8f, 1.5f, 0f), new Vector3(0.2f, 3.2f, 3.2f), stair, true);
            Box("Wall_Right", landing, new Vector3(1.8f, 1.5f, 0f), new Vector3(0.2f, 3.2f, 3.2f), stair, true);
            Box("Mona's door", landing, new Vector3(0f, 1.1f, -1.48f), new Vector3(1.0f, 2.2f, 0.05f), darkWood, false);
            Box("Door brass", landing, new Vector3(0.35f, 1.05f, -1.44f), new Vector3(0.06f, 0.06f, 0.04f), gold, false);
            for (int s = 0; s < 6; s++) Box("Stair up (5th floor)", landing, new Vector3(1.3f, 0.085f + s * 0.17f, -0.2f - s * 0.26f), new Vector3(0.7f, 0.17f + s * 0.34f, 0.26f), stair, false);
            Box("Banister", landing, new Vector3(0.82f, 0.5f, 0.4f), new Vector3(0.05f, 0.05f, 1.4f), darkWood, false);
            AddLight(landing, new Vector3(0f, 2.6f, 0f), new Color(1f, 0.85f, 0.6f), 5f, 0.9f);
            r.mona = Npc("tant_mona", $"{Women}/Suit.fbx", 1.6f, landing.TransformPoint(new Vector3(-0.2f, 0f, -0.9f)), landing.eulerAngles.y, landing);
            r.landingSpot = Spot("Landing spot", landing, landing.TransformPoint(new Vector3(0.2f, 0f, 0.6f)), landing.rotation * Quaternion.Euler(0f, 180f, 0f));
            r.landingDoor = Use("Use: stairs down", landing, new Vector3(1.25f, 0.8f, 1.0f), new Vector3(1.0f, 1.6f, 1.0f), "Go back down to the flat");
            return r;
        }

        static GameObject Tray(string name, Transform parent, Vector3 localPos)
        {
            var t = new GameObject(name).transform; t.SetParent(parent, false); t.localPosition = localPos;
            Box("Brass tray", t, new Vector3(0f, 0.01f, 0f), new Vector3(0.55f, 0.02f, 0.38f), Mat("Story_Brass", new Color(0.8f, 0.6f, 0.25f), 0.7f, 0.9f), false);
            PutModel($"{Kenney}/FoodKit/bowl.fbx", "Bowl of dates", t, new Vector3(-0.12f, 0.02f, 0f), 0f, fitLength: 0.17f);
            var date = Mat("Story_Dates", new Color(0.3f, 0.13f, 0.05f), 0.6f);
            for (int i = 0; i < 7; i++)
                Sphere("Date", t, new Vector3(-0.12f + Mathf.Cos(i) * 0.04f, 0.07f, Mathf.Sin(i) * 0.04f), new Vector3(0.022f, 0.022f, 0.035f), date);
            var qamar = Mat("Story_QamarElDin", new Color(0.95f, 0.52f, 0.08f), 0.85f);
            for (int i = 0; i < 4; i++)
                Cyl("Qamar el-din", t, new Vector3(0.08f + (i % 2) * 0.09f, 0.075f, -0.06f + (i / 2) * 0.12f), new Vector3(0.06f, 0.055f, 0.06f), qamar, false);
            return t.gameObject;
        }

        static StoryInteractable Use(string name, Transform parent, Vector3 localPos, Vector3 size, string prompt)
        {
            var go = new GameObject(name);
            go.transform.SetParent(parent, false);
            go.transform.localPosition = localPos;
            var bc = go.AddComponent<BoxCollider>(); bc.isTrigger = true; bc.size = size;
            var u = go.AddComponent<StoryInteractable>();
            u.prompt = prompt; u.usable = false;
            return u;
        }

        // =====================================================================================================
        // IFTAR RUSH roadworks: barriers wall to wall across the streets between the families
        // =====================================================================================================

        static float StraightRoute(Vector3 start, Vector3[] stops)
        {
            float sum = 0f; var p = start;
            foreach (var s in stops) { sum += Flat(s - p).magnitude; p = s; }
            return sum;
        }

        /// <summary>
        /// Up to <paramref name="want"/> barrier lines wall to wall across the streets between the families. Each must force
        /// a detour of at least 25 m (otherwise the street was not the way anyway) and must never seal a door off (walking
        /// distances on a <see cref="WalkGrid"/>); together they add at most 320 m to the walk. Returns the walking route
        /// with the roadworks in metres, or -1 if the grid found no route at all (then no roadworks are built).
        /// </summary>
        static float BuildRoadworks(Transform parent, Vector3 start, Vector3[] stops, int want, out float carRoute)
        {
            carRoute = -1f;
            var pts = new List<Vector3> { start };
            pts.AddRange(stops);
            Vector3 min = pts[0], max = pts[0];
            foreach (var p in pts) { min = Vector3.Min(min, p); max = Vector3.Max(max, p); }
            var grid = new WalkGrid(min - new Vector3(130f, 0f, 130f), max + new Vector3(130f, 0f, 130f));
            // the same streets for Zain's car: lanes wide enough to drive, each door from the nearest such lane
            var cars = new WalkGrid(min - new Vector3(130f, 0f, 130f), max + new Vector3(130f, 0f, 130f), grid) { Wide = true };
            float Route(WalkGrid w)
            {
                float sum = 0f;
                for (int i = 0; i + 1 < pts.Count; i++)
                {
                    float d = w.Distance(pts[i], pts[i + 1]);
                    if (d < 0f) return -1f;
                    sum += d;
                }
                return sum;
            }

            float open = Route(grid);
            float carOpen = Route(cars), carNow = carOpen;
            if (carOpen < 0f) Debug.LogWarning("[HoE Story] Iftar Rush: no driving route between the families (lanes too narrow) - the roadworks only keep the walk open.");
            if (open < 0f)
            {
                Debug.LogWarning("[HoE Story] Iftar Rush: no walking route between the families on the street grid - no roadworks built.");
                return -1f;
            }
            float current = open;
            var placed = new List<(Vector3 a, Vector3 b, int leg, float t)>();
            float[] tries = { 0.5f, 0.4f, 0.6f, 0.3f, 0.7f, 0.22f, 0.78f };
            int budget = 16;                                                                 // candidate lines to test (keeps the build quick)
            for (int pass = 0; pass < 2 && placed.Count < want && budget > 0; pass++)
                for (int leg = 0; leg + 1 < pts.Count && placed.Count < want && budget > 0; leg++)
                {
                    var a = pts[leg]; var b = pts[leg + 1];
                    float legLength = Flat(b - a).magnitude;
                    if (legLength < 150f) continue;                                          // the first door is just round the corner
                    if (pass == 0 && placed.Any(x => x.leg == leg)) continue;                 // first one line per leg, then a second
                    var dir = Flat(b - a).normalized;
                    foreach (float t in tries)
                    {
                        if (placed.Any(x => x.leg == leg && Mathf.Abs(x.t - t) * legLength < 120f)) continue;
                        if (!grid.Snap(Vector3.Lerp(a, b, t), out _, out _, out var at)) continue;
                        if (!StreetCrossing(at, dir, out var ca, out var cb)) continue;
                        if (pts.Any(q => WalkGrid.DistXZ(q, ca, cb) < 25f)) continue;         // never at a family's door or the kitchen
                        if (budget-- <= 0) break;
                        grid.Barriers.Add((ca, cb));
                        cars.Barriers.Add((ca, cb));
                        float r = Route(grid);
                        float cr = r >= 0f && carOpen >= 0f ? Route(cars) : 0f;          // the car must get round it too
                        if (r >= 0f && cr >= 0f && r - current >= 25f && r - open <= 320f)
                        {
                            placed.Add((ca, cb, leg, t));
                            current = r;
                            if (carOpen >= 0f) carNow = cr;
                            break;
                        }
                        grid.Barriers.RemoveAt(grid.Barriers.Count - 1);
                        cars.Barriers.RemoveAt(cars.Barriers.Count - 1);
                    }
                }
            for (int i = 0; i < placed.Count; i++) BuildBarrierLine(parent, placed[i].a, placed[i].b, i + 1);
            carRoute = carOpen >= 0f ? carNow : -1f;
            Debug.Log($"[HoE Story] Iftar Rush roadworks: {placed.Count} barrier line(s) across the street; the walk is {open:0} m -> {current:0} m, " +
                      $"the drive {carOpen:0} m -> {carRoute:0} m (every family can still be reached; {grid.Probed} grid cells probed).");
            return current;
        }

        /// <summary>The street crossing through p, roughly across <paramref name="along"/>: building front to building front
        /// (lamp posts, kiosks and parked cars in between are passed), 4-60 m wide. a and b are at body height.</summary>
        static bool StreetCrossing(Vector3 p, Vector3 along, out Vector3 a, out Vector3 b)
        {
            a = b = default;
            float best = float.MaxValue;
            var o = p + Vector3.up * 1.2f;
            var across = Vector3.Cross(Vector3.up, along).normalized;
            for (int k = -4; k <= 4; k++)
            {
                var d = Quaternion.Euler(0f, k * 10f, 0f) * across;
                if (!FacadeHit(o, d, 45f, out var h1) || !FacadeHit(o, -d, 45f, out var h2)) continue;
                float len = h1.distance + h2.distance;
                if (len < 4f || len > 60f || len >= best) continue;
                best = len; a = h2.point; b = h1.point;
            }
            return best < float.MaxValue;
        }

        static readonly RaycastHit[] RayHits = new RaycastHit[32];

        /// <summary>The nearest building front along a ray (things in front of it are ignored).</summary>
        static bool FacadeHit(Vector3 o, Vector3 d, float max, out RaycastHit hit)
        {
            hit = default;
            int n = Physics.RaycastNonAlloc(o, d, RayHits, max, ~0, QueryTriggerInteraction.Ignore);
            float best = float.MaxValue;
            for (int i = 0; i < n; i++)
                if (RayHits[i].distance < best && IsFacade(RayHits[i], 4f)) { best = RayHits[i].distance; hit = RayHits[i]; }
            return best < float.MaxValue;
        }

        /// <summary>Concrete barriers from wall a to wall b, cones on both sides, a bilingual detour sign on top, two blinking
        /// work lights, and one tall invisible collider over the whole line (nobody hops over, crowds walk round).</summary>
        static void BuildBarrierLine(Transform parent, Vector3 a, Vector3 b, int index)
        {
            var along = Flat(b - a);
            float len = along.magnitude;
            if (len < 1f) return;
            along /= len;
            // the street under a point at body height (a ray from below the shop awnings)
            Vector3 Floor(Vector3 p) => Physics.Raycast(p + Vector3.up * 0.3f, Vector3.down, out var h, 4f, ~0, QueryTriggerInteraction.Ignore) ? h.point : p - Vector3.up * 1.2f;
            var mid = Floor((a + b) * 0.5f);
            var line = new GameObject($"Roadworks_{index} (barrier across the street)").transform;
            line.SetParent(parent, false);
            line.SetPositionAndRotation(mid, Quaternion.LookRotation(Vector3.Cross(along, Vector3.up)));   // local X runs a -> b
            var concrete = Mat("Story_Roadworks_Concrete", new Color(0.74f, 0.72f, 0.68f), 0.2f);
            int count = Mathf.Max(1, Mathf.CeilToInt(len / 2.45f));
            float step = len / count;
            for (int i = 0; i < count; i++)
            {
                var g = Floor(a + along * (step * (i + 0.5f)));
                var local = line.InverseTransformPoint(g);
                if (PutModel($"{Art}/Roadside/ConcreteBarrier_Tall.glb", "ConcreteBarrier", line, local, 0f) == null)
                    Box("ConcreteBarrier", line, local + Vector3.up * 0.75f, new Vector3(step - 0.05f, 1.5f, 0.46f), concrete, false);
            }
            // cones a step in front of and behind the barriers
            foreach (float side in new[] { -1f, 1f })
                foreach (float f in new[] { -0.36f, -0.12f, 0.12f, 0.36f })
                {
                    var g = Floor(line.TransformPoint(new Vector3(f * len, 1.2f, side * 1.3f)));
                    PutModel($"{Kenney}/CityKitRoads/construction-cone.fbx", "Cone", line, line.InverseTransformPoint(g), 0f, fitHeight: 0.7f);
                }
            // work lights on the barrier tops, blinking orange
            var blink = line.gameObject.AddComponent<SirenLights>();
            blink.rate = 1.6f; blink.intensity = 2.5f; blink.on = true;
            Light WorkLight(float x)
            {
                PutModel($"{Kenney}/CityKitRoads/construction-light.fbx", "Work light", line, new Vector3(x, 1.5f, 0f), 0f, fitHeight: 0.45f);
                return MakeLight(line, line.TransformPoint(new Vector3(x, 2.1f, 0f)), new Color(1f, 0.55f, 0.1f), 7f, 2.5f);
            }
            blink.red = WorkLight(-0.3f * len); blink.blue = WorkLight(0.3f * len);
            // the detour sign, readable from both sides
            Cyl("Sign post", line, new Vector3(0f, 1.8f, 0f), new Vector3(0.06f, 0.3f, 0.06f), Mat("Story_Pole_Steel", new Color(0.35f, 0.36f, 0.38f), 0.5f, 0.8f), false);
            Box("Detour sign", line, new Vector3(0f, 2.45f, 0f), new Vector3(1.9f, 0.75f, 0.05f), Mat("Story_Roadworks_Yellow", new Color(0.98f, 0.78f, 0.08f), 0.35f), false);
            foreach (float side in new[] { 1f, -1f })
            {
                var t = new GameObject("Sign text").transform;
                t.SetParent(line, false);
                t.localPosition = new Vector3(0f, 2.45f, side * 0.035f);
                t.localRotation = Quaternion.Euler(0f, side > 0f ? 0f : 180f, 0f);
                var st = t.gameObject.AddComponent<SignText>();
                st.arabic = "أعمال طرق - اتبع التحويلة"; st.english = "ROADWORKS - DETOUR";
                st.size = new Vector2(1.75f, 0.62f); st.color = new Color(0.08f, 0.06f, 0.04f);
            }
            // nobody hops over: one tall collider over the whole line, poking into both walls; crowds walk round it
            var block = new GameObject("Blocker (no way through)");
            block.transform.SetParent(line, false);
            block.transform.localPosition = new Vector3(0f, 1.5f, 0f);
            var bc = block.AddComponent<BoxCollider>();
            bc.size = new Vector3(len + 0.8f, 3.4f, 0.8f);
            var ob = block.AddComponent<NavMeshObstacle>();
            ob.shape = NavMeshObstacleShape.Box; ob.size = bc.size; ob.carving = true;
        }

        /// <summary>
        /// Iftar Rush's clock follows the real walk (with the detours, plus 10 % because nobody walks the ideal line): a
        /// jogger (3.8 m/s) just makes Maghrib; running all the way (4.5 m/s) leaves the 2-star minutes to spare; sprinting
        /// most of the way (5.8 m/s, or splitting up in co-op) keeps every meal hot for 3 stars.
        /// </summary>
        /// <summary>A car standing in the open street near 'near' (within 16 m), along the street (the heading with the
        /// longest clear run), its front towards 'towards', at least 3 m from every 'keepClear' spot.</summary>
        static GameObject ParkInStreet(string path, string name, Transform parent, Vector3 near, Vector3 towards, Vector3[] keepClear)
        {
            const float Length = 4.75f, HalfW = 1.05f, HalfL = 2.5f;
            float ClearRun(Vector3 o, Vector3 d)
            {
                float run = 0f;
                foreach (var dd in new[] { d, -d })
                    run += Physics.Raycast(o, dd, out var h, 25f, ~0, QueryTriggerInteraction.Ignore) ? h.distance : 25f;
                return run;
            }
            Vector3 bestP = default, bestD = default; float bestScore = float.MaxValue;
            var corners = new[] { new Vector3(-HalfW, 0f, -HalfL), new Vector3(HalfW, 0f, -HalfL), new Vector3(-HalfW, 0f, HalfL), new Vector3(HalfW, 0f, HalfL) };
            for (float r = 3f; r <= 16f; r += 1f)
                for (int a = 0; a < 24; a++)
                {
                    var p = near + Quaternion.Euler(0f, a * 15f, 0f) * Vector3.forward * r;
                    // open sky and street level (no roof, no flyover deck above the car)
                    if (!Physics.Raycast(new Vector3(p.x, 120f, p.z), Vector3.down, out var top, 240f, ~0, QueryTriggerInteraction.Ignore) || top.point.y > 1.2f) continue;
                    p = top.point;
                    var pp = p;
                    if (keepClear.Any(k => Flat(k - pp).magnitude < 3f)) continue;
                    for (int hd = 0; hd < 12; hd++)
                    {
                        var d = Quaternion.Euler(0f, hd * 15f, 0f) * Vector3.forward;
                        var rot = Quaternion.LookRotation(d);
                        if (Physics.CheckBox(p + Vector3.up * 1.15f, new Vector3(HalfW + 0.25f, 0.8f, HalfL + 0.4f), rot, ~0, QueryTriggerInteraction.Ignore)) continue;
                        bool flat = true;                                                       // flat under all four corners
                        foreach (var c in corners)
                        {
                            var q = p + rot * c;
                            if (!Physics.Raycast(q + Vector3.up * 1.0f, Vector3.down, out var g, 2.5f, ~0, QueryTriggerInteraction.Ignore) || Mathf.Abs(g.point.y - p.y) > 0.22f) { flat = false; break; }
                        }
                        if (!flat) continue;
                        float score = r - 0.12f * ClearRun(p + Vector3.up * 0.8f, d);          // near, and along a street
                        score += Mathf.Abs(Mathf.Min(WallDistance(p, 8f), 8f) - 3.2f) * 0.6f;   // by the kerb, not mid-road
                        if (score < bestScore) { bestScore = score; bestP = p; bestD = d; }
                    }
                }
            if (bestScore == float.MaxValue) return null;
            if (Vector3.Dot(bestD, Flat(towards - bestP)) < 0f) bestD = -bestD;               // facing the first family
            var car = PlaceVehicle(path, name, parent, bestP, bestD, Length);
            Physics.SyncTransforms();
            return car;
        }

        static void TuneIftarRush(IftarRushMission rush, float routeMetres, float carMetres)
        {
            float window = rush.startHoursBeforeMaghrib * 60f;                     // game minutes from the start of the run
            float walk = Mathf.Max(200f, routeMetres * 1.1f);
            // on foot (a jog through the pre-Iftar crowds, ~3.6 m/s on average) the run just makes it before the Adhan
            rush.clockSpeedDuringRun = Mathf.Clamp(window / (walk / 3.6f), 0.07f, 0.18f);
            // every meal hot (3 stars): by car - ~8.5 m/s on average through the traffic, plus ~15 s a door to stop, hop out,
            // run the meal in and get back in; without a car, a fast runner
            int doors = rush.deliveries != null ? rush.deliveries.Length : 3;
            float hotSecs = carMetres > 0f ? carMetres * 1.1f / 8.5f + doors * 15f : walk / 5.8f;
            rush.hotMinutes = Mathf.Round(rush.clockSpeedDuringRun * hotSecs);
            rush.twoStarSpareMinutes = Mathf.Max(3f, Mathf.Floor(window - rush.clockSpeedDuringRun * walk / 4.5f));
            Debug.Log($"[HoE Story] Iftar Rush tuned to a {walk:0} m walk" + (carMetres > 0f ? $" / {carMetres * 1.1f:0} m drive" : "") +
                      $": {window / rush.clockSpeedDuringRun:0} s to Maghrib, all meals hot within {rush.hotMinutes} game min ({hotSecs:0} s), " +
                      $"2 stars with {rush.twoStarSpareMinutes} min to spare.");
        }

        /// <summary>
        /// Street-level walking on a lazy 1.5 m grid (each cell is probed once, when first needed): open sky (or under a
        /// flyover) at street height with nothing in the way at body height. A* over it gives walking distances; barrier
        /// lines block a 2.2 m band. Used to make sure the Iftar Rush roadworks never seal a family's door off.
        /// </summary>
        sealed class WalkGrid
        {
            const float Cell = 1.5f, MaxStep = 0.6f, BarrierBand = 1.1f;
            static readonly int[] DX = { 1, -1, 0, 0, 1, 1, -1, -1 }, DZ = { 0, 0, 1, -1, 1, -1, 1, -1 };
            static readonly RaycastHit[] Hits = new RaycastHit[32];
            readonly Dictionary<long, float> _ground;                                         // NaN = not walkable
            readonly int _minX, _maxX, _minZ, _maxZ;
            public readonly List<(Vector3 a, Vector3 b)> Barriers = new List<(Vector3, Vector3)>();
            public int Probed => _ground.Count;
            /// <summary>A car instead of a walker: a cell is open only when the 3x3 block round it is (a lane at least
            /// ~3.6 m wide), and points snap to the nearest such lane within 40 m (a door down an alley: park there).</summary>
            public bool Wide;

            public WalkGrid(Vector3 min, Vector3 max, WalkGrid shareProbes = null)
            {
                _minX = C(min.x); _maxX = C(max.x); _minZ = C(min.z); _maxZ = C(max.z);
                _ground = shareProbes != null ? shareProbes._ground : new Dictionary<long, float>();
            }

            static int C(float v) => Mathf.FloorToInt(v / Cell);
            static long Key(int x, int z) => ((long)x << 32) | (uint)z;
            static Vector3 Centre(int x, int z) => new Vector3((x + 0.5f) * Cell, 0f, (z + 0.5f) * Cell);

            public static float DistXZ(Vector3 p, Vector3 a, Vector3 b)
            {
                var ab = new Vector2(b.x - a.x, b.z - a.z); var ap = new Vector2(p.x - a.x, p.z - a.z);
                float t = Mathf.Clamp01(Vector2.Dot(ap, ab) / Mathf.Max(1e-4f, ab.sqrMagnitude));
                return (ap - ab * t).magnitude;
            }

            float Ground(int x, int z)
            {
                long k = Key(x, z);
                if (!_ground.TryGetValue(k, out float g)) { g = Probe((x + 0.5f) * Cell, (z + 0.5f) * Cell); _ground[k] = g; }
                return g;
            }

            /// <summary>Street height at (x, z), or NaN: roofs, walls, kiosks and parked cars are not walkable.</summary>
            static float Probe(float x, float z)
            {
                int n = Physics.RaycastNonAlloc(new Vector3(x, 400f, z), Vector3.down, Hits, 800f, ~0, QueryTriggerInteraction.Ignore);
                if (n == 0) return float.NaN;
                int top = 0;
                for (int i = 1; i < n; i++) if (Hits[i].distance < Hits[top].distance) top = i;
                float gy = float.NaN;
                if (Hits[top].point.y < 1.5f) gy = Hits[top].point.y;
                else if (IsBridge(Hits[top].collider.transform))
                {
                    // under a flyover: the street below it, with headroom
                    float deck = Hits[top].point.y, below = float.MinValue;
                    for (int i = 0; i < n; i++)
                    {
                        float y = Hits[i].point.y;
                        if (y < 1.5f && deck - y > 2.3f && y > below) below = y;
                    }
                    if (below > float.MinValue) gy = below;
                }
                if (float.IsNaN(gy)) return gy;
                // something in the way at body height: a wall, a kiosk, a parked car, a lamp post
                return Physics.CheckBox(new Vector3(x, gy + 1.05f, z), new Vector3(0.3f, 0.55f, 0.3f), Quaternion.identity, ~0, QueryTriggerInteraction.Ignore)
                    ? float.NaN : gy;
            }

            static bool IsBridge(Transform t)
            {
                for (; t != null; t = t.parent) if (t.name.StartsWith("Bridges")) return true;
                return false;
            }

            bool InBarrier(int x, int z)
            {
                if (Barriers.Count == 0) return false;
                var c = Centre(x, z);
                foreach (var (a, b) in Barriers) if (DistXZ(c, a, b) <= BarrierBand) return true;
                return false;
            }

            bool Open1(int x, int z, float fromY)
            {
                if (x < _minX || x > _maxX || z < _minZ || z > _maxZ) return false;
                float g = Ground(x, z);
                return !float.IsNaN(g) && Mathf.Abs(g - fromY) <= MaxStep && !InBarrier(x, z);
            }

            bool Open(int x, int z, float fromY)
            {
                if (!Open1(x, z, fromY)) return false;
                if (!Wide) return true;
                for (int dx = -1; dx <= 1; dx++)
                    for (int dz = -1; dz <= 1; dz++)
                        if ((dx != 0 || dz != 0) && !Open1(x + dx, z + dz, fromY)) return false;
                return true;
            }

            /// <summary>The walkable cell nearest to p (within 12 m) and its ground point.</summary>
            public bool Snap(Vector3 p, out int sx, out int sz, out Vector3 at)
            {
                int cx = C(p.x), cz = C(p.z);
                for (int r = 0; r <= (Wide ? 27 : 8); r++)
                    for (int dx = -r; dx <= r; dx++)
                        for (int dz = -r; dz <= r; dz++)
                        {
                            if (Mathf.Max(Mathf.Abs(dx), Mathf.Abs(dz)) != r) continue;
                            int x = cx + dx, z = cz + dz;
                            float g = Ground(x, z);
                            if (float.IsNaN(g) || InBarrier(x, z)) continue;
                            if (Wide && !Open(x, z, g)) continue;
                            sx = x; sz = z; at = Centre(x, z); at.y = g;
                            return true;
                        }
                sx = sz = 0; at = p;
                return false;
            }

            /// <summary>Walking distance in metres (A*, no corner cutting), or -1 when there is no way within the bounds.</summary>
            public float Distance(Vector3 from, Vector3 to, int maxCells = 300000)
            {
                if (!Snap(from, out int sx, out int sz, out _) || !Snap(to, out int gx, out int gz, out _)) return -1f;
                long start = Key(sx, sz), goal = Key(gx, gz);
                var best = new Dictionary<long, float> { [start] = 0f };
                var closed = new HashSet<long>();
                var open = new List<(float f, long k)>();
                Push(open, H(sx, sz, gx, gz), start);
                while (open.Count > 0 && closed.Count < maxCells)
                {
                    long k = Pop(open);
                    if (!closed.Add(k)) continue;
                    if (k == goal) return best[k];
                    int x = (int)(k >> 32), z = (int)(uint)(k & 0xffffffffL);
                    float g0 = best[k], y0 = Ground(x, z);
                    for (int d = 0; d < 8; d++)
                    {
                        int nx = x + DX[d], nz = z + DZ[d];
                        long nk = Key(nx, nz);
                        if (closed.Contains(nk) || !Open(nx, nz, y0)) continue;
                        if (d >= 4 && (!Open(x + DX[d], z, y0) || !Open(x, z + DZ[d], y0))) continue;
                        float ng = g0 + (d < 4 ? Cell : Cell * 1.41421f);
                        if (best.TryGetValue(nk, out float old) && old <= ng) continue;
                        best[nk] = ng;
                        Push(open, ng + H(nx, nz, gx, gz), nk);
                    }
                }
                return -1f;
            }

            static float H(int x, int z, int gx, int gz) => Mathf.Sqrt((float)(x - gx) * (x - gx) + (float)(z - gz) * (z - gz)) * Cell;

            static void Push(List<(float f, long k)> h, float f, long k)
            {
                h.Add((f, k));
                int i = h.Count - 1;
                while (i > 0)
                {
                    int p = (i - 1) / 2;
                    if (h[p].f <= h[i].f) break;
                    (h[p], h[i]) = (h[i], h[p]);
                    i = p;
                }
            }

            static long Pop(List<(float f, long k)> h)
            {
                long top = h[0].k;
                var last = h[h.Count - 1];
                h.RemoveAt(h.Count - 1);
                if (h.Count == 0) return top;
                h[0] = last;
                int i = 0;
                while (true)
                {
                    int l = 2 * i + 1, r = l + 1, m = i;
                    if (l < h.Count && h[l].f < h[m].f) m = l;
                    if (r < h.Count && h[r].f < h[m].f) m = r;
                    if (m == i) break;
                    (h[m], h[i]) = (h[i], h[m]);
                    i = m;
                }
                return top;
            }
        }

        // =====================================================================================================
        // AMBULANCE SHIFT - Zain's ambulance on Talaat Harb Street, rush hour in the rain (2 Ramadan)
        // =====================================================================================================

        static void BuildAmbulanceShift(Transform root, StoryDirector director)
        {
            var calls = Object.FindFirstObjectByType<AmbulanceCallMission>(FindObjectsInactive.Include);
            if (calls == null || calls.ambulance == null)
            {
                Debug.LogWarning("[HoE Story] No ambulance calls (Mission_AmbulanceCall) in the scene: Ambulance Shift skipped.");
                return;
            }
            var set = new GameObject("Downtown_AmbulanceShift (Ambulance Shift)").transform;
            set.SetParent(root, false);
            var amb = calls.ambulance;
            // the shift starts at the ambulance bay of the Downtown Emergency Hospital: every call is a short drive along
            // Downtown's wide streets in the rain (the patients once went 2.7 km to Al-Hussein, down 6 m alleys where the
            // van got stuck)
            var ambPos = amb.transform.position;
            var ambRot = amb.transform.rotation;
            var heading = Flat(amb.Heading);
            var hospital = calls.hospitalEntrance ? calls.hospitalEntrance.parent : null;
            if (calls.hospitalEntrance && hospital)
            {
                var outward = Flat(calls.hospitalEntrance.forward);                // the bay faces out of the building
                if (outward.sqrMagnitude < 0.01f || calls.hospitalEntrance.rotation == Quaternion.identity)
                    outward = Flat(calls.hospitalEntrance.position - RendererBounds(hospital.gameObject).center);
                outward = outward.sqrMagnitude > 0.01f ? outward.normalized : Vector3.forward;
                var along = Vector3.Cross(Vector3.up, outward);
                var bay = calls.hospitalEntrance.position + outward * 3f + along * 10f;
                ambPos = FreeGround(new Vector2(bay.x, bay.z), new Vector2(1.4f, 3.4f), 8f) ?? bay;
                heading = along; ambRot = Quaternion.LookRotation(along) * Quaternion.Euler(0f, amb.modelYaw, 0f);
            }
            var ambSpot = Spot("Ambulance (start of the shift, hospital bay)", set, ambPos, ambRot);

            // the heroes start on open ground beside the ambulance
            heading = heading.sqrMagnitude > 0.01f ? heading.normalized : Vector3.forward;
            var side = Vector3.Cross(Vector3.up, heading);
            var b = RendererBounds(amb.gameObject);
            b.center += ambPos - amb.transform.position;                       // where it will stand at the start
            float halfW = Mathf.Abs(side.x) * b.extents.x + Mathf.Abs(side.z) * b.extents.z;
            Vector3? start = null;
            foreach (float s in new[] { 1f, -1f })
            {
                var p = b.center + side * s * (halfW + 1.3f);
                start = FreeGround(new Vector2(p.x, p.z), new Vector2(0.35f, 0.35f), 3f);
                if (start.HasValue) break;
            }
            var zp = start ?? Open(b.center + side * (halfW + 1.3f), 6f);
            var zs = Spot("Start_Zain (beside the ambulance)", set, zp, Quaternion.LookRotation(heading));
            var ns = Spot("Start_Nour (beside the ambulance)", set, Open(zp + heading * 1.4f, 3f), Quaternion.LookRotation(heading));

            var go = new GameObject("Mission_AmbulanceShift");
            go.transform.SetParent(set, false);
            var m = go.AddComponent<AmbulanceShiftMission>();
            m.missionId = "ambulance_shift"; m.title = "Ambulance Shift"; m.titleArabic = "وردية الإسعاف";
            m.briefing = "Zain's volunteer shift with the ambulance: three patients to the hospital before the shift ends, in the rain.";
            m.district = "Downtown Cairo"; m.reputationReward = 120;
            m.calls = calls; m.ambulanceSpot = ambSpot;
            m.patients = 3; m.shiftMinutes = 14f; m.callRadius = 600f; m.pauseBetweenCalls = 6f; m.weather = Core.Weather.Rain;
            SetStarTimes(m, StoryChapter.AmbulanceShift);
            AddSetup(director, new StoryDirector.ChapterSetup
            {
                chapter = StoryChapter.AmbulanceShift, mission = m, zainStart = zs, nourStart = ns,
                // the afternoon rush hour, before the Family Iftar of the same day (16:54)
                ramadanDay = 2, startHour = 15.33f, season = SeasonManager.Mode.FollowDate, clockSpeed = 0.1f,
                travelNote = "2 Ramadan, the afternoon rush hour. Zain's volunteer shift with the ambulance starts at the ambulance bay of the Downtown Emergency Hospital.",
            });
            Debug.Log($"[HoE Story] Ambulance Shift: the shift starts at the hospital bay ({ambPos}), {(calls.hospitalEntrance ? Vector3.Distance(ambPos, calls.hospitalEntrance.position) : -1f):0} m from the entrance.");
        }

        // =====================================================================================================
        // KHAMASEEN RESCUE - the Cairo-Ismailia Desert Road at night, from the Chillout fuel station at km 3
        // =====================================================================================================

        /// <summary>The Cairo-Ismailia Desert Road's centre line: the same waypoints as RamadanSceneBuilder.BuildDesertRoad
        /// (the city edge, Heliopolis, El-Shorouk / Obour, Badr, SUTech).</summary>
        static List<Vector3> DesertRoadLine()
        {
            var way = new List<Vector3> { new Vector3(3800f, 0f, 2600f) };
            foreach (var (lat, lon) in new[] { (30.0800, 31.3300), (30.1120, 31.3900), (30.1550, 31.4700), (30.1950, 31.5600), (30.2250, 31.6500) })
            {
                var p = LatLon(lat, lon);
                way.Add(new Vector3(p.x, 0f, p.y));
            }
            var campus = LatLon(SutechLat, SutechLon);
            way.Add(new Vector3(campus.x + 60f, 0f, campus.y + 48f));
            return way;
        }

        /// <summary>The point <paramref name="s"/> metres along the road and the road's direction there.</summary>
        static Vector3 AlongRoad(List<Vector3> way, float s, out Vector3 dir)
        {
            for (int i = 0; i + 1 < way.Count; i++)
            {
                var seg = way[i + 1] - way[i];
                float L = seg.magnitude;
                if (s <= L || i + 2 == way.Count) { dir = seg / L; return way[i] + dir * Mathf.Clamp(s, 0f, L); }
                s -= L;
            }
            dir = Vector3.forward;
            return way[0];
        }

        static void BuildKhamaseenRescue(Transform root, StoryDirector director)
        {
            if (GameObject.Find("Cairo-Ismailia Desert Road") == null)
            {
                Debug.LogWarning("[HoE Story] The Cairo-Ismailia Desert Road is not in the scene: Khamaseen Rescue skipped.");
                return;
            }
            const float Station = 3000f;            // RamadanSceneBuilder puts the Chillout fuel station at pts[60] (3 km), 52 m right of the road
            const float Breakdown = Station + 2000f;
            var way = DesertRoadLine();
            // the ground on the road or the sand (a ray from below car roofs: highway traffic is not the ground)
            Vector3 Down(Vector3 p) => Physics.Raycast(new Vector3(p.x, 0.6f, p.z), Vector3.down, out var h, 5f, ~0, QueryTriggerInteraction.Ignore)
                ? h.point : new Vector3(p.x, 0f, p.z);
            Vector3 Road(float s, float offset, out Vector3 dir)        // offset > 0: right of the road towards Ismailia (the outbound side)
            {
                var c = AlongRoad(way, s, out dir);
                return Down(c + new Vector3(dir.z, 0f, -dir.x) * offset);
            }

            var set = new GameObject("DesertRoad_Khamaseen (Khamaseen Rescue)").transform;
            set.SetParent(root, false);
            var scene = new GameObject("Storm scene (Khamaseen Rescue only)").transform;
            scene.SetParent(set, false);
            var levelLights = new List<Light>();
            var blinkers = new List<SirenLights>();

            // the Civil Defence rescue van by the fuel station, facing Ismailia
            var vanPos = Road(Station, 20f, out var d0);
            var right0 = new Vector3(d0.z, 0f, -d0.x);
            const string VanPath = Art + "/Vehicles/VolkswagenCrafter.glb";
            var van = PlaceVehicle(VanPath, "Civil Defence rescue van (Khamaseen Rescue)", set, vanPos, d0, 5.9f);
            if (van == null) { Debug.LogWarning("[HoE Story] Rescue van model missing: " + VanPath); return; }
            var dc = MakeDrivable(van, VanPath, "the rescue van", 25f, 3, 6f);
            levelLights.AddRange(AddHeadlights(van, dc.modelYaw));
            blinkers.Add(RoofLights(van, new Color(1f, 0.12f, 0.08f), new Color(0.15f, 0.3f, 1f), 3.2f, 6f));
            var vanSpot = Spot("Rescue van (start)", set, van.transform.position, van.transform.rotation);
            var safe = Spot("Safe point (Chillout station, km 3)", set, vanPos, Quaternion.LookRotation(d0));
            var zs = Spot("Start_Zain (Chillout station)", set, Down(vanPos + right0 * 2.6f - d0 * 1.0f), Quaternion.LookRotation(d0));
            var ns = Spot("Start_Nour (Chillout station)", set, Down(vanPos + right0 * 2.6f - d0 * 2.5f), Quaternion.LookRotation(d0));

            // stalled cars with their hazard lights on, and concrete barriers closing lanes, on the way out
            (float s, float off, float skew, string path, float len)[] stalled =
            {
                (Station + 350f, 8.2f, 14f, Art + "/Vehicles/Taxi_Lada.glb", 4.2f),
                (Station + 1000f, 3.0f, -10f, Art + "/Vehicles/HondaN6001970.glb", 3.4f),
                (Station + 1500f, 7.4f, 18f, Art + "/Vehicles/2026ChevroletSparkEUV.glb", 4.2f),
            };
            foreach (var (s, off, skew, path, len) in stalled)
            {
                var p = Road(s, off, out var d);
                var cd = Quaternion.Euler(0f, skew, 0f) * d;
                var car = PlaceVehicle(path, "Stalled car (hazard lights)", scene, p, cd, len);
                if (car != null) blinkers.Add(Hazards(car, cd, scene, levelLights));
            }
            // each leaves at least a 5 m lane open (beside the median, or towards the edge and the hard sand beyond)
            (float s, float from, float to)[] closures = { (Station + 650f, 0.6f, 7.0f), (Station + 1250f, 5.4f, 12.6f), (Station + 1750f, 0.6f, 6.4f) };

            // on the way: a taxi driver by his stalled taxi with his daughter, waving a torch (an optional good deed)
            var taxiAt = Road(Station + 350f, 8.2f, out var dT);
            var rightT = new Vector3(dT.z, 0f, -dT.x);
            var redaGo = new GameObject("Amm Reda (taxi driver, Khamaseen Rescue)");
            redaGo.transform.SetParent(scene, true);
            redaGo.transform.SetPositionAndRotation(Down(taxiAt + rightT * 3.4f + dT * 1.5f), Quaternion.LookRotation(-rightT));
            AddModel(redaGo.transform, $"{Men}/Worker.fbx", 1.74f, null, "Khamaseen_Reda");
            var rcap = redaGo.AddComponent<CapsuleCollider>(); rcap.height = 1.74f; rcap.radius = 0.28f; rcap.center = Vector3.up * 0.87f;
            var reda = redaGo.AddComponent<StoryInteractable>();
            reda.prompt = "Check on Amm Reda and his daughter"; reda.usable = false;
            var girl = new GameObject("Mariam (Amm Reda's daughter)");
            girl.transform.SetParent(scene, true);
            girl.transform.SetPositionAndRotation(Down(taxiAt + rightT * 3.7f + dT * 0.5f), Quaternion.LookRotation(-rightT + dT * 0.3f));
            AddModel(girl.transform, $"{Women}/Formal.fbx", 1.25f, null, "Khamaseen_Mariam");
            levelLights.Add(MakeLight(scene, taxiAt + rightT * 3.4f + dT * 1.9f + Vector3.up * 1.5f, new Color(1f, 0.9f, 0.7f), 7f, 1.8f));   // his torch

            // camels across the road with their herder: slow right down or sound the horn, and he moves them on
            const float CamelsAt = Station + 850f;
            var herd = new GameObject("Camels on the road (Khamaseen Rescue)").transform;
            herd.SetParent(scene, false);
            var onRoad = Road(CamelsAt, 5.5f, out var dC);
            var rightC = new Vector3(dC.z, 0f, -dC.x);
            var offRoad = Road(CamelsAt + 6f, 30f, out _);
            var walkDir = Flat(offRoad - onRoad).normalized;
            var walkers = new List<Transform>();
            (float al, float sd, float yw)[] camelSpots = { (-2.5f, -2.2f, 10f), (1.0f, 0.3f, -12f), (3.6f, 2.4f, 8f), (-0.8f, 3.2f, -6f) };
            for (int i = 0; i < camelSpots.Length; i++)
            {
                var (al, sd, yw) = camelSpots[i];
                var cgo = new GameObject("Camel " + (i + 1));
                cgo.transform.SetParent(herd, true);
                cgo.transform.SetPositionAndRotation(Down(onRoad + dC * al + rightC * sd), Quaternion.LookRotation(walkDir) * Quaternion.Euler(0f, yw, 0f));
                PutModel(Art + "/Animals/Camel.glb", "Model", cgo.transform, Vector3.zero, 180f, fitHeight: 2.1f);   // the model faces -Z
                var cbox = cgo.AddComponent<BoxCollider>(); cbox.center = new Vector3(0f, 1.05f, 0f); cbox.size = new Vector3(0.9f, 2.1f, 2.7f);
                cgo.AddComponent<Rigidbody>().isKinematic = true;
                walkers.Add(cgo.transform);
            }
            var herderGo = new GameObject("Hagg Salem (camel herder)");
            herderGo.transform.SetParent(herd, true);
            herderGo.transform.SetPositionAndRotation(Down(onRoad + rightC * 5.2f + dC * 1.2f), Quaternion.LookRotation(walkDir));
            var herderModel = AddModel(herderGo.transform, $"{Men}/Farmer.fbx", 1.72f, null, "Khamaseen_Herder");
            var hcap = herderGo.AddComponent<CapsuleCollider>(); hcap.height = 1.72f; hcap.radius = 0.28f; hcap.center = Vector3.up * 0.86f;
            herderGo.AddComponent<Rigidbody>().isKinematic = true;
            levelLights.Add(MakeLight(herderGo.transform, herderGo.transform.position + Vector3.up * 1.5f + walkDir * 0.4f, new Color(1f, 0.85f, 0.6f), 9f, 2f));   // his torch
            walkers.Add(herderGo.transform);
            var crossing = herd.gameObject.AddComponent<CamelCrossing>();
            crossing.watch = dc; crossing.walkers = walkers.ToArray(); crossing.herderIndex = walkers.Count - 1;
            crossing.herder = herderModel ? herderModel.GetComponentInChildren<Animator>() : null;
            crossing.onRoad = onRoad; crossing.offRoad = offRoad; crossing.speed = 2f;
            int ci = 0;
            foreach (var (s, from, to) in closures)
            {
                AlongRoad(way, s, out var d);
                var group = new GameObject($"Lane closure {++ci} (concrete barriers)").transform;
                group.SetParent(scene, false);
                group.SetPositionAndRotation(Road(s, (from + to) * 0.5f, out _), Quaternion.LookRotation(d));   // local X across the road
                int n = Mathf.Max(1, Mathf.RoundToInt((to - from) / 3f));
                float w = (to - from) / n;
                for (int i = 0; i < n; i++)
                {
                    var g = Road(s, from + w * (i + 0.5f), out _);
                    var seg = PutModel($"{Art}/Roadside/JerseyBarrier_Painted.glb", "Concrete barrier", group, group.InverseTransformPoint(g), 0f);
                    if (seg == null) seg = Box("Concrete barrier", group, group.InverseTransformPoint(g) + Vector3.up * 0.4f, new Vector3(w - 0.05f, 0.81f, 0.6f),
                                               Mat("Story_Roadworks_Concrete", new Color(0.74f, 0.72f, 0.68f), 0.2f), false);
                    SolidBox(seg);
                }
                // the taper: cones on a diagonal over the 45 m before the barriers, from the closed side to the open lane
                float tFrom = from < 1f ? from : Mathf.Min(to, 11.6f), tTo = from < 1f ? to : from;
                for (int k = 0; k < 8; k++)
                {
                    float f = k / 7f;
                    var cp = Road(s - 48f + f * 45f, Mathf.Lerp(tFrom, tTo, f), out _);
                    PutModel($"{Kenney}/CarKit/cone.fbx", "Traffic cone (taper)", group, group.InverseTransformPoint(cp), 0f, fitHeight: 0.7f);
                }
                var blink = group.gameObject.AddComponent<SirenLights>();
                blink.rate = 1.5f; blink.intensity = 3f;
                foreach (float end in new[] { -0.5f, 0.5f })
                {
                    var lp = group.TransformPoint(new Vector3(end * (to - from), 0.81f, 0f));
                    PutModel($"{Kenney}/CityKitRoads/construction-light.fbx", "Work light", group, group.InverseTransformPoint(lp), 0f, fitHeight: 0.45f);
                    var l = MakeLight(group, lp + Vector3.up * 0.6f, new Color(1f, 0.55f, 0.1f), 12f, 3f);
                    levelLights.Add(l);
                    if (end < 0f) blink.red = l; else blink.blue = l;
                }
                blinkers.Add(blink);
            }

            // the broken-down microbus on the hard shoulder, its driver, and three passengers waiting in the sand
            var mbPos = Road(Breakdown, 10.8f, out var dB);
            var rightB = new Vector3(dB.z, 0f, -dB.x);
            var mb = PlaceVehicle(Art + "/Vehicles/Microbus_ToyotaHiace.glb", "Broken-down microbus", scene, mbPos, dB, 5.5f);
            var microbus = mb != null ? mb.transform : Spot("Broken-down microbus (missing model)", scene, mbPos, Quaternion.LookRotation(dB));
            if (mb != null) blinkers.Add(Hazards(mb, dB, scene, levelLights));
            // Amm Saeed's red flare on the road behind the microbus: the first thing you see of it through the dust
            var flareAt = Down(mbPos - dB * 26f - rightB * 1.2f);
            var flare = new GameObject("Red road flare").AddComponent<SirenLights>();
            flare.transform.SetParent(scene, true); flare.transform.position = flareAt;
            flare.rate = 7f; flare.intensity = 9f;
            flare.red = MakeLight(flare.transform, flareAt + Vector3.up * 0.4f, new Color(1f, 0.12f, 0.05f), 34f, 9f);
            flare.blue = MakeLight(flare.transform, flareAt + Vector3.up * 0.6f, new Color(1f, 0.28f, 0.08f), 28f, 8f);
            levelLights.Add(flare.red); levelLights.Add(flare.blue); blinkers.Add(flare);
            Box("Flare stick", scene, scene.InverseTransformPoint(flareAt) + Vector3.up * 0.05f, new Vector3(0.06f, 0.1f, 0.3f),
                Mat("Story_Flare_Red", new Color(0.9f, 0.08f, 0.05f), 0.3f), false);
            foreach (float back in new[] { 9f, 18f })
                PutModel($"{Kenney}/CarKit/cone.fbx", "Warning cone", scene, scene.InverseTransformPoint(Down(mbPos - dB * back - rightB * 0.8f)), 0f, fitHeight: 0.6f);
            var driverGo = new GameObject("Amm Saeed (microbus driver)");
            driverGo.transform.SetParent(scene, true);
            driverGo.transform.SetPositionAndRotation(Down(mbPos + dB * 3.6f + rightB * 0.4f), Quaternion.LookRotation(-dB));
            AddModel(driverGo.transform, $"{Men}/Farmer.fbx", 1.72f, null, "Khamaseen_Driver");
            var cap = driverGo.AddComponent<CapsuleCollider>(); cap.height = 1.72f; cap.radius = 0.28f; cap.center = Vector3.up * 0.86f;

            string[] names = { "Om Hany", "Karim", "Hagg Mahmoud" };
            string[] models = { $"{Women}/Formal.fbx", $"{Men}/Casual_2.fbx", $"{Men}/Suit.fbx" };
            float[] heights = { 1.6f, 1.76f, 1.7f };
            string[] lines =
            {
                "Shokran ya ibni! My grandchildren are waiting for me in Ismailia - they can wait one more night.",
                "I'm a first-year at SUTech, I was going home for the weekend... I owe you one, seriously.",
                "Allah yebarek feek. Seventy years on this road and I have never seen sand like tonight.",
            };
            var passengers = new List<StoryInteractable>();
            for (int i = 0; i < names.Length; i++)
            {
                var p = Down(mbPos + rightB * (3.4f + (i % 2) * 1.2f) + dB * (-2.2f + i * 2.2f));
                var pgo = new GameObject("Passenger: " + names[i]);
                pgo.transform.SetParent(scene, true);
                pgo.transform.SetPositionAndRotation(p, Quaternion.LookRotation(-rightB));            // facing the road, waiting for help
                var pc = pgo.AddComponent<CapsuleCollider>(); pc.height = heights[i]; pc.radius = 0.28f; pc.center = Vector3.up * heights[i] * 0.5f;
                var use = pgo.AddComponent<StoryInteractable>();
                use.prompt = "Help " + names[i] + " into the van"; use.usable = false;
                AddModel(pgo.transform, models[i], heights[i], null, "Khamaseen_Passenger_" + i);
                passengers.Add(use);
            }
            levelLights.Add(MakeLight(scene, mbPos + rightB * 4f + Vector3.up * 1.4f, new Color(1f, 0.85f, 0.6f), 8f, 1.4f));   // their phone torches

            var go = new GameObject("Mission_KhamaseenRescue");
            go.transform.SetParent(set, false);
            var m = go.AddComponent<KhamaseenRescueMission>();
            m.missionId = "khamaseen_rescue"; m.title = "Khamaseen Rescue"; m.titleArabic = "إنقاذ في الخماسين";
            m.briefing = "A microbus broke down in a sandstorm on the Cairo-Ismailia road: reach it and bring the passengers to safety - through gusts, roadworks and camels.";
            m.district = "Cairo-Ismailia Road"; m.reputationReward = 140;
            m.vehicle = dc; m.vehicleSpot = vanSpot; m.safePoint = safe; m.safeName = "the Chillout station";
            m.microbus = microbus; m.driverName = "Amm Saeed (microbus driver)";
            m.passengers = passengers.ToArray(); m.passengerNames = names; m.passengerLines = lines;
            m.minutes = 8f; m.weather = Core.Weather.Khamaseen;
            m.sideHelper = reda; m.sideName = "Amm Reda (taxi driver)"; m.camels = crossing;
            m.levelLights = levelLights.ToArray(); m.blinkers = blinkers.ToArray();
            m.chapterOnlyObjects = new[] { scene.gameObject };
            SetStarTimes(m, StoryChapter.KhamaseenRescue);
            foreach (var l in levelLights) if (l) l.enabled = false;

            AddSetup(director, new StoryDirector.ChapterSetup
            {
                chapter = StoryChapter.KhamaseenRescue, mission = m, zainStart = zs, nourStart = ns,
                ramadanDay = 3, startHour = 21f, season = SeasonManager.Mode.FollowDate, clockSpeed = 0.1f,
                travelNote = "3 Ramadan, after Taraweeh: a Civil Defence call-out. The Chillout fuel station at km 3 of the Cairo-Ismailia Desert Road, in a khamaseen.",
            });
            Debug.Log($"[HoE Story] Khamaseen Rescue: rescue van at {vanPos}, microbus {Breakdown - Station:0} m on at {mbPos}.");
        }


        // =====================================================================================================
        // AIR AMBULANCE - the hospital helipad and a building site at the foot of the Moqattam (4 Ramadan)
        // =====================================================================================================

        static void BuildAirAmbulance(Transform root, StoryDirector director)
        {
            var heliGo = GameObject.Find("the air ambulance");
            var dc = heliGo ? heliGo.GetComponent<DrivableCar>() : null;
            if (dc == null || heliGo.GetComponent<Helicopter>() == null)
            {
                Debug.LogWarning("[HoE Story] No air ambulance helicopter in the scene (RamadanSceneBuilder.BuildAviation): Air Ambulance skipped.");
                return;
            }
            var set = new GameObject("Moqattam_AirAmbulance (Air Ambulance)").transform;
            set.SetParent(root, false);
            var heliSpot = Spot("Air ambulance (on the hospital helipad)", set, heliGo.transform.position, heliGo.transform.rotation);
            var pad = Spot("Hospital helipad (land here)", set, heliGo.transform.position, Quaternion.identity);
            var fwd = Flat(dc.Heading); fwd = fwd.sqrMagnitude > 0.01f ? fwd.normalized : Vector3.forward;
            var side = Vector3.Cross(Vector3.up, fwd);
            var zp = GroundAt(heliGo.transform.position + side * 3.4f);
            var zs = Spot("Start_Zain (hospital helipad)", set, zp, Quaternion.LookRotation(-side));
            var ns = Spot("Start_Nour (hospital helipad)", set, GroundAt(zp + fwd * 1.6f), Quaternion.LookRotation(-side));

            // the building site: on open ground just north-east of the Moqattam ridge's foot (no distant city there)
            var cit = LatLon(30.0287, 31.2599);
            var centre = GroundAt(new Vector3(cit.x + 1250f + 480f, 5f, cit.y + 300f + 2080f));
            var site = new GameObject("Building site by the Moqattam").transform;
            site.SetParent(set, false);
            site.SetPositionAndRotation(centre, Quaternion.identity);
            var dirt = Mat("Story_Site_Dirt", new Color(0.62f, 0.5f, 0.36f), 0.05f);
            var concrete = Mat("Story_Site_Concrete", new Color(0.66f, 0.65f, 0.62f), 0.12f);
            var brick = Mat("Story_Site_RedBrick", new Color(0.62f, 0.3f, 0.2f), 0.1f);
            var lime = Mat("Story_Site_LimeWhite", new Color(0.95f, 0.95f, 0.92f), 0.1f);
            var yellow = Mat("Story_Site_CraneYellow", new Color(0.95f, 0.72f, 0.08f), 0.35f, 0.2f);
            var steel = Mat("Story_Site_Scaffold", new Color(0.55f, 0.56f, 0.58f), 0.45f, 0.6f);
            var orange = Mat("Story_Site_Orange", new Color(1f, 0.45f, 0.08f), 0.3f);
            var sand = Mat("Story_Site_Sand", new Color(0.86f, 0.74f, 0.52f), 0.05f);

            // the yard (walkable, the helicopter lands on it)
            Box("Yard (packed earth)", site, new Vector3(0f, 0.015f, 0f), new Vector3(130f, 0.03f, 95f), dirt, true);

            // the landing zone: a lime-painted H in a ring of cones
            var lz = Spot("Landing zone (the H)", site, site.TransformPoint(new Vector3(-28f, 0.03f, -6f)), Quaternion.identity);
            Box("H left", lz, new Vector3(-2.4f, 0.01f, 0f), new Vector3(1.1f, 0.02f, 8f), lime, false);
            Box("H right", lz, new Vector3(2.4f, 0.01f, 0f), new Vector3(1.1f, 0.02f, 8f), lime, false);
            Box("H bar", lz, new Vector3(0f, 0.01f, 0f), new Vector3(3.8f, 0.02f, 1.1f), lime, false);
            for (int i = 0; i < 12; i++)
            {
                float a = i * Mathf.PI * 2f / 12f;
                PutModel($"{Kenney}/CityKitRoads/construction-cone.fbx", "Cone", lz, new Vector3(Mathf.Cos(a) * 9.5f, 0f, Mathf.Sin(a) * 9.5f), 0f, fitHeight: 0.7f);
            }

            // the windsock on its pole by the landing zone
            var pole = Cyl("Windsock pole", site, new Vector3(-40f, 2.5f, -16f), new Vector3(0.12f, 2.5f, 0.12f), steel, false);
            var sockPivot = Spot("Windsock (turns downwind)", site, site.TransformPoint(new Vector3(-40f, 4.9f, -16f)), Quaternion.identity);
            for (int i = 0; i < 4; i++)
            {
                var seg = Cyl("Sock " + i, sockPivot, new Vector3(0f, 0f, 0.45f + i * 0.7f), new Vector3(0.62f - i * 0.1f, 0.35f, 0.62f - i * 0.1f), i % 2 == 0 ? orange : lime, false);
                seg.transform.localRotation = Quaternion.Euler(90f, 0f, 0f);
            }

            // orange smoke at the landing zone's edge (shows the wind, and the spot from the air)
            var smokeGo = new GameObject("Orange smoke");
            smokeGo.transform.SetParent(site, false);
            smokeGo.transform.localPosition = new Vector3(-28f, 0.3f, -18f);
            var ps = smokeGo.AddComponent<ParticleSystem>();
            ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            var main = ps.main;
            main.loop = true; main.startLifetime = new ParticleSystem.MinMaxCurve(4f, 7f); main.startSpeed = new ParticleSystem.MinMaxCurve(0.4f, 1.2f);
            main.startSize = new ParticleSystem.MinMaxCurve(1.2f, 2.4f); main.maxParticles = 220; main.simulationSpace = ParticleSystemSimulationSpace.World;
            main.startColor = new Color(1f, 0.5f, 0.15f, 0.55f);
            var em = ps.emission; em.rateOverTime = 26f;
            var sh = ps.shape; sh.shapeType = ParticleSystemShapeType.Cone; sh.angle = 12f; sh.radius = 0.3f; sh.rotation = new Vector3(-90f, 0f, 0f);
            var sz = ps.sizeOverLifetime; sz.enabled = true; sz.size = new ParticleSystem.MinMaxCurve(1f, AnimationCurve.Linear(0f, 0.6f, 1f, 3.2f));
            var col = ps.colorOverLifetime; col.enabled = true;
            var g = new Gradient();
            g.SetKeys(new[] { new GradientColorKey(new Color(1f, 0.55f, 0.2f), 0f), new GradientColorKey(new Color(0.95f, 0.7f, 0.5f), 1f) },
                      new[] { new GradientAlphaKey(0f, 0f), new GradientAlphaKey(0.6f, 0.1f), new GradientAlphaKey(0f, 1f) });
            col.color = g;
            var psr = smokeGo.GetComponent<ParticleSystemRenderer>();
            psr.sharedMaterial = SmokeMaterial();
            psr.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            ps.Play();

            // the building going up: a 3 x 3 bay concrete frame, six floors, red brick filled in on the lower three
            var bld = Spot("Building under construction", site, site.TransformPoint(new Vector3(22f, 0f, 8f)), Quaternion.identity);
            const float Bay = 5f, FloorH = 3.2f; const int Floors = 6;
            for (int f = 0; f <= Floors; f++)
            {
                if (f > 0) Box($"Slab {f}", bld, new Vector3(0f, f * FloorH - 0.12f, 0f), new Vector3(3 * Bay + 0.6f, 0.25f, 3 * Bay + 0.6f), concrete, true);
                if (f == Floors) break;
                for (int ix = 0; ix <= 3; ix++)
                    for (int iz = 0; iz <= 3; iz++)
                        Box("Column", bld, new Vector3((ix - 1.5f) * Bay, f * FloorH + FloorH * 0.5f, (iz - 1.5f) * Bay), new Vector3(0.4f, FloorH, 0.4f), concrete, true);
                if (f < 3)
                    foreach (var (pos, size) in new[] { (new Vector3(0f, 0f, -1.5f * Bay), new Vector3(3 * Bay, 0f, 0.25f)), (new Vector3(0f, 0f, 1.5f * Bay), new Vector3(3 * Bay, 0f, 0.25f)),
                                                        (new Vector3(-1.5f * Bay, 0f, 0f), new Vector3(0.25f, 0f, 3 * Bay)), (new Vector3(1.5f * Bay, 0f, 0f), new Vector3(0.25f, 0f, 3 * Bay)) })
                    {
                        var wall = Box("Brick infill", bld, pos + Vector3.up * (f * FloorH + 1.35f), size + Vector3.up * 2.7f, brick, true);
                        if (f == 0 && pos.z < 0f) Object.DestroyImmediate(wall);                      // the ground floor stays open towards the yard
                    }
            }
            // scaffolding along the yard side
            for (int i = 0; i <= 8; i++)
                Box("Scaffold pole", bld, new Vector3(-7.5f + i * 1.875f, Floors * FloorH * 0.5f, -1.5f * Bay - 1.4f), new Vector3(0.06f, Floors * FloorH, 0.06f), steel, false);
            for (int f = 1; f <= Floors; f++)
                Box("Scaffold plank", bld, new Vector3(0f, f * FloorH - 0.1f, -1.5f * Bay - 1.1f), new Vector3(15f, 0.05f, 0.8f), Mat("Story_Site_Plank", new Color(0.55f, 0.42f, 0.28f), 0.1f), false);

            // the tower crane behind it (one solid collider for the mast, so the helicopter can't fly through)
            var crane = Spot("Tower crane", site, site.TransformPoint(new Vector3(36f, 0f, 30f)), Quaternion.identity);
            const float MastH = 42f;
            foreach (var (x, z) in new[] { (-0.8f, -0.8f), (0.8f, -0.8f), (-0.8f, 0.8f), (0.8f, 0.8f) })
                Box("Mast chord", crane, new Vector3(x, MastH * 0.5f, z), new Vector3(0.16f, MastH, 0.16f), yellow, false);
            for (float y = 2f; y < MastH; y += 3f)
            {
                Box("Brace", crane, new Vector3(0f, y, -0.8f), new Vector3(1.6f, 0.1f, 0.1f), yellow, false);
                Box("Brace", crane, new Vector3(0f, y, 0.8f), new Vector3(1.6f, 0.1f, 0.1f), yellow, false);
                Box("Brace", crane, new Vector3(-0.8f, y, 0f), new Vector3(0.1f, 0.1f, 1.6f), yellow, false);
                Box("Brace", crane, new Vector3(0.8f, y, 0f), new Vector3(0.1f, 0.1f, 1.6f), yellow, false);
            }
            var mastCol = crane.gameObject.AddComponent<BoxCollider>();
            mastCol.center = new Vector3(0f, MastH * 0.5f, 0f); mastCol.size = new Vector3(1.8f, MastH, 1.8f);
            Box("Jib", crane, new Vector3(-4f, MastH + 0.6f, 18f), new Vector3(1.1f, 1.1f, 40f), yellow, true);
            Box("Counter-jib", crane, new Vector3(0f, MastH + 0.6f, -6f), new Vector3(1.1f, 0.8f, 12f), yellow, true);
            Box("Counterweight", crane, new Vector3(0f, MastH - 0.2f, -10.5f), new Vector3(2.4f, 2.2f, 2.4f), concrete, true);
            Box("Operator cab", crane, new Vector3(1.1f, MastH - 1.2f, 1f), new Vector3(1.6f, 2f, 1.8f), Mat("Story_Site_CabGlass", new Color(0.3f, 0.4f, 0.45f), 0.8f), true);
            Box("Hook line", crane, new Vector3(-4f, MastH - 10f, 26f), new Vector3(0.04f, 20f, 0.04f), steel, false);

            // materials lying around, a fence along the street side
            Sphere("Sand pile", site, new Vector3(4f, -0.6f, -26f), new Vector3(9f, 4.5f, 7f), sand);
            for (int i = 0; i < 5; i++)
                Box("Rebar bundle", site, new Vector3(-2f + i * 0.35f, 0.15f, -14f), new Vector3(0.12f, 0.12f, 9f), Mat("Story_Site_Rebar", new Color(0.35f, 0.22f, 0.15f), 0.4f, 0.7f), false);
            var bags = Box("Cement bags", site, new Vector3(4f, 0.22f, -6f), new Vector3(2.2f, 0.45f, 1.4f), Mat("Story_Site_CementBags", new Color(0.82f, 0.8f, 0.74f), 0.1f), true);
            for (int i = 0; i < 10; i++)
                PutModel($"{Kenney}/CityKitRoads/construction-fence.fbx", "Site fence", site, new Vector3(-60f + i * 12f, 0f, -46f), 0f, fitLength: 4f);

            // the people, only during the level: Amm Ragab sitting on the cement bags with his hurt leg, the foreman, a stretcher
            var levelOnly = new GameObject("Rescue (Air Ambulance only)").transform;
            levelOnly.SetParent(site, false);
            var pgo = new GameObject("Patient: Amm Ragab");
            pgo.transform.SetParent(levelOnly, true);
            pgo.transform.SetPositionAndRotation(bags.transform.position + Vector3.up * 0.23f, Quaternion.LookRotation(Vector3.left));   // facing the landing zone
            var model = AddModel(pgo.transform, $"{Men}/Worker.fbx", 1.72f, null, "AirAmb_Patient");
            if (model != null)
            {
                model.transform.localPosition = Vector3.down * 0.42f;                    // hips on the bags
                if (!model.TryGetComponent(out SitPose sit)) sit = model.AddComponent<SitPose>();
                sit.sitting = true;
            }
            var pcap = pgo.AddComponent<CapsuleCollider>(); pcap.height = 1.3f; pcap.radius = 0.45f; pcap.center = Vector3.up * 0.4f;
            var use = pgo.AddComponent<StoryInteractable>();
            use.prompt = "Help Amm Ragab onto the stretcher"; use.usable = false;
            var stretcher = PutModel(Art + "/Gear/Stretcher.glb", "Stretcher", pgo.transform, new Vector3(0.2f, -0.45f, 2.2f), 90f, fitLength: 2f);
            var fgo = new GameObject("Hagg Sobhy (the foreman)");
            fgo.transform.SetParent(levelOnly, true);
            fgo.transform.SetPositionAndRotation(GroundAt(pgo.transform.position + new Vector3(-1.2f, 0f, 1.6f)), Quaternion.LookRotation(Vector3.left));
            AddModel(fgo.transform, $"{Men}/Casual_2.fbx", 1.75f, null, "AirAmb_Foreman");
            var fcap = fgo.AddComponent<CapsuleCollider>(); fcap.height = 1.75f; fcap.radius = 0.28f; fcap.center = Vector3.up * 0.88f;
            AddMapLabel(site, "Building site", lz.position, HeroesOfEgypt.UI.MapLabel.Kind.Place);

            var go = new GameObject("Mission_AirAmbulance");
            go.transform.SetParent(set, false);
            var m = go.AddComponent<AirAmbulanceMission>();
            m.missionId = "air_ambulance"; m.title = "Air Ambulance"; m.titleArabic = "الإسعاف الطائر";
            m.briefing = "A worker fell at a building site by the Moqattam and the roads are jammed: fly the air ambulance to him and back.";
            m.district = "Al-Hussein / Moqattam"; m.reputationReward = 150;
            m.helicopter = dc; m.helicopterSpot = heliSpot; m.hospitalPad = pad;
            m.landingZone = lz; m.patient = use; m.windsock = sockPivot; m.smoke = ps;
            m.minutes = 8f; m.gust = 4.5f;
            m.chapterOnlyObjects = new[] { levelOnly.gameObject };
            SetStarTimes(m, StoryChapter.AirAmbulance);
            AddSetup(director, new StoryDirector.ChapterSetup
            {
                chapter = StoryChapter.AirAmbulance, mission = m, zainStart = zs, nourStart = ns,
                ramadanDay = 4, startHour = 15f, season = SeasonManager.Mode.FollowDate, clockSpeed = 0.1f,
                travelNote = "4 Ramadan, three in the afternoon: the air ambulance on Al-Hussein University Hospital's helipad. A call comes in from a building site by the Moqattam.",
            });
            Debug.Log($"[HoE Story] Air Ambulance: helicopter at {heliGo.transform.position}, building site at {centre} ({Vector3.Distance(heliGo.transform.position, centre):0} m away).");
        }

        // =====================================================================================================
        // SUHOOR ON THE NILE - the Nile Jet Cars pontoon on the Corniche by the Qasr el-Nil Bridge (25 Ramadan, before Fajr)
        // =====================================================================================================

        static readonly string[] SuhoorFeluccaNames = { "the felucca Umm Hashem", "the felucca Al-Amal", "the felucca Nour el-Nil", "the felucca Bint el-Balad" };

        /// <summary>Someone small aboard a boat (the families' kids): SeatedNpc, scaled down with the hips kept on the seat.</summary>
        static GameObject SeatedKid(string who, Transform boat, Vector3 hipLocal, Vector3 face, float scale)
        {
            var g = SeatedNpc(who, boat, hipLocal, face);
            if (g == null) return null;
            float hip = hipLocal.y - g.transform.localPosition.y;
            g.transform.localScale = Vector3.one * scale;
            g.transform.localPosition = hipLocal - Vector3.up * hip * scale;
            g.name = who + " (child, aboard)";
            return g;
        }

        static void BuildNileSuhoor(Transform root, StoryDirector director)
        {
            var dockGo = GameObject.Find("Nile Jet Cars dock");
            var jetGo = GameObject.Find("the red jet car (8 min rental)");
            var jet = jetGo ? jetGo.GetComponent<DrivableCar>() : null;
            if (dockGo == null || jet == null || !NileDockSpot(out var bank, out var toWater))
            {
                Debug.LogWarning("[HoE Story] No Nile Jet Cars dock / red jet car in the scene (RamadanSceneBuilder.BuildNileBoats): Suhoor on the Nile skipped.");
                return;
            }
            var dock = dockGo.transform;
            float dz = dock.position.z;
            var set = new GameObject("Corniche_NileSuhoor (Suhoor on the Nile)").transform;
            set.SetParent(root, false);
            var levelOnly = new GameObject("Suhoor on the Nile (level only)").transform;
            levelOnly.SetParent(set, false);
            var rent = jetGo.GetComponent<BoatRental>();
            var load = Spot("Loading spot (the red jet car's mooring)", set, rent ? rent.mooringPosition : jetGo.transform.position, rent ? rent.mooringRotation : jetGo.transform.rotation);

            // Rayes Sayed by the suhoor boxes on the pontoon
            var deckRot = Quaternion.LookRotation(toWater);
            Vector3 Deck(float x, float z) => dock.TransformPoint(new Vector3(x, 0.4f, z));
            var rayes = Npc("rayes_sayed", $"{Men}/Farmer.fbx", 1.74f, Deck(4.3f, 2.4f), Yaw(-toWater), levelOnly,
                            recolor: n => n.Contains("Hat") ? new Color(0.9f, 0.88f, 0.82f) : (Color?)null);
            var cardboard = Mat("Story_Suhoor_Box", new Color(0.72f, 0.56f, 0.36f), 0.15f);
            var ribbon = Mat("Story_Suhoor_Ribbon", new Color(0.75f, 0.12f, 0.12f), 0.3f);
            var stack = new GameObject("Suhoor boxes (pontoon)").transform;
            stack.SetParent(levelOnly, false);
            stack.SetPositionAndRotation(Deck(7.0f, 2.6f), deckRot);
            var boxes = new List<GameObject>();
            for (int k = 0; k < 4; k++)
            {
                var b = Box($"Suhoor box {k + 1}", stack, new Vector3((k % 2) * 0.55f - 0.27f, 0.18f + (k / 2) * 0.36f, 0f), new Vector3(0.5f, 0.34f, 0.4f), cardboard, false);
                Box("Ribbon", b.transform, new Vector3(0f, 0.505f, 0f), new Vector3(1.02f, 0.02f, 0.18f), ribbon, false);
                boxes.Add(b);
            }
            MakeLight(stack, stack.position + Vector3.up * 2.2f, new Color(1f, 0.8f, 0.55f), 7f, 1.8f);

            // four feluccas of families waiting out on the river (north of the pontoon, away from the bridge)
            var lane = ChannelLoop(dz + 70f, dz + 620f, 0.66f, 0.36f, 55f);
            var fels = new List<DrivableCar>(); var lights = new List<Light>(); var outro = new List<Transform>(); var fairy = new List<GameObject>();
            Color[] bulbCol = { new Color(1f, 0.78f, 0.3f), new Color(1f, 0.25f, 0.2f), new Color(0.3f, 0.9f, 0.4f), new Color(0.35f, 0.6f, 1f) };
            var bulbMats = bulbCol.Select((bc, k) => Mat($"Story_FairyBulb_{k}", bc, 0.6f, 0f, bc * 4f)).ToArray();
            string[][] families =
            {
                new[] { "W_Abaya_Floral", "M_Casual" }, new[] { "M_Shirt", "W_Abaya_Navy" }, new[] { "W_Abaya_Beige", "M_Suit" }, new[] { "M_Casual", "W_Abaya_Mocha" },
            };
            string[] kids = { "M_Hoodie", "W_Casual", "W_Jacket", "M_Casual" };
            float[] sailYaw = { 20f, -24f, 28f, -16f };
            for (int i = 0; i < 4 && lane.Length > 4; i++)
            {
                int start = (int)((0.12f + 0.25f * i) * lane.Length) % lane.Length;
                var at = lane[start]; var nx = lane[(start + 1) % lane.Length];
                var fel = MakeBoat(levelOnly, "Felucca.glb", SuhoorFeluccaNames[i], at, Quaternion.LookRotation((nx - at).XZ()), 3.2f, 1, null, false);
                if (fel == null) continue;
                fel.passengersOnly = true;
                var fb = fel.GetComponent<Boat>(); fb.spray = false; fb.turnRate = 18f; fb.acceleration = 0.8f; fb.bob = 0.08f;
                var ap = fel.gameObject.AddComponent<BoatAutopilot>(); ap.route = lane; ap.next = (start + 1) % lane.Length; ap.cruise = 0.5f;
                var sail = FindDeep(fel.transform, "Sail"); if (sail) sail.localRotation = Quaternion.Euler(0f, sailYaw[i], 0f) * sail.localRotation;
                SeatedNpc("M_Farmer", fel.transform, new Vector3(0f, 0.62f, -3.95f), Vector3.forward);
                SeatedNpc(families[i][0], fel.transform, new Vector3(0.9f, 0.5f, -2.2f), Vector3.left);
                SeatedNpc(families[i][1], fel.transform, new Vector3(-0.9f, 0.5f, -0.9f), Vector3.right);
                SeatedKid(kids[i], fel.transform, new Vector3(0.85f, 0.5f, 0.3f), Vector3.left, 0.68f);
                PutModel(Deco + "/Lanterns/Fanous_Small.glb", "Fanous (bow)", fel.transform, new Vector3(0f, 1.1f, 3.0f), 0f);
                var lamp = new GameObject("Felucca lantern").AddComponent<Light>();
                lamp.transform.SetParent(fel.transform, false); lamp.transform.localPosition = new Vector3(0f, 2.0f, 0.8f);
                lamp.type = LightType.Point; lamp.range = 11f; lamp.intensity = 3.2f; lamp.color = new Color(1f, 0.72f, 0.42f); lamp.shadows = LightShadows.None;
                // strings of coloured bulbs along both gunwales and up to the bow, off until her suhoor arrives
                var fl = new GameObject("Fairy lights (after suhoor)").transform;
                fl.SetParent(fel.transform, false);
                int bulb = 0;
                foreach (float sx in new[] { -1f, 1f })                                           // along both gunwales (hull top 1.3 m, 10 m long)
                    for (float bz = -4.4f; bz <= 4.41f; bz += 0.45f, bulb++)
                    {
                        float half = 1.3f * Mathf.Sqrt(Mathf.Max(0.05f, 1f - (bz / 5.1f) * (bz / 5.1f)));
                        float sag = 0.1f * Mathf.Abs(Mathf.Sin((bz + 4.4f) / 8.8f * Mathf.PI * 4f));
                        Sphere("Bulb", fl, new Vector3(sx * half, 1.34f - sag, bz), Vector3.one * 0.09f, bulbMats[bulb % bulbMats.Length]);
                    }
                for (int k = 0; k < 14; k++, bulb++)                                              // a string from the bow up to the masthead
                {
                    float f = k / 13f;
                    Sphere("Bulb", fl, Vector3.Lerp(new Vector3(0f, 1.4f, 4.85f), new Vector3(0f, 5.8f, 1.75f), f) + Vector3.down * (0.3f * Mathf.Sin(f * Mathf.PI)),
                           Vector3.one * 0.1f, bulbMats[bulb % bulbMats.Length]);
                }
                var flLight = new GameObject("Fairy glow").AddComponent<Light>();
                flLight.transform.SetParent(fl, false); flLight.transform.localPosition = new Vector3(0f, 2.2f, 0.5f);
                flLight.type = LightType.Point; flLight.range = 14f; flLight.intensity = 2.2f; flLight.color = new Color(1f, 0.6f, 0.75f); flLight.shadows = LightShadows.None;
                fl.gameObject.SetActive(false);
                fairy.Add(fl.gameObject);
                fels.Add(fel); lights.Add(lamp);
                // where she drops anchor for the closing scene: a fan of lit feluccas in front of the pontoon
                var op = dock.TransformPoint(new Vector3(-16f + i * 10.5f, 0f, 24f + (i % 2) * 6f)); op.y = NileWaterY;
                outro.Add(Spot($"Outro anchorage {i + 1}", set, op, deckRot * Quaternion.Euler(0f, i % 2 == 0 ? 90f : -90f, 0f)));
            }

            // the paper fanous a child drops in the river (a bonus to catch)
            var ff = new GameObject("Floating fanous (bonus)").transform;
            ff.SetParent(levelOnly, false);
            var ffp = dock.TransformPoint(new Vector3(0f, 0f, 40f)); ffp.y = NileWaterY + 0.12f;
            ff.position = ffp;
            var ffm = PutModel(Deco + "/Lanterns/Fanous_Small.glb", "Fanous", ff, Vector3.zero, 0f);
            if (ffm) ffm.transform.localScale *= 1.6f;
            MakeLight(ff, ff.position + Vector3.up * 0.6f, new Color(1f, 0.7f, 0.35f), 7f, 3f);
            ff.gameObject.SetActive(false);

            var go = new GameObject("Mission_NileSuhoor");
            go.transform.SetParent(set, false);
            var m = go.AddComponent<NileSuhoorMission>();
            m.missionId = "nile_suhoor"; m.title = "Suhoor on the Nile"; m.titleArabic = "سحور على النيل";
            m.briefing = "The suhoor kitchen boat broke down: take the jet car and bring suhoor to every felucca on the Nile before Fajr.";
            m.district = "Corniche, Downtown"; m.reputationReward = 150;
            m.jetCar = jet; m.loadingSpot = load; m.rayes = rayes; m.boxStack = boxes.ToArray();
            m.feluccas = fels.ToArray(); m.felucaNames = SuhoorFeluccaNames.Take(fels.Count).ToArray(); m.lanterns = lights.ToArray(); m.outroSpots = outro.ToArray(); m.fairyLights = fairy.ToArray();
            m.floatingFanous = ff;
            m.minutes = 9f;
            m.chapterOnlyObjects = new[] { levelOnly.gameObject };
            SetStarTimes(m, StoryChapter.NileSuhoor);

            var zs = Spot("Start_Zain (Nile Jet Cars pontoon)", set, dock.TransformPoint(new Vector3(3.2f, 0.45f, 0.3f)), deckRot);
            var ns = Spot("Start_Nour (Nile Jet Cars pontoon)", set, dock.TransformPoint(new Vector3(1.9f, 0.45f, 0.3f)), deckRot);
            AddSetup(director, new StoryDirector.ChapterSetup
            {
                chapter = StoryChapter.NileSuhoor, mission = m, zainStart = zs, nourStart = ns,
                ramadanDay = 25, startHour = 3.4f, season = SeasonManager.Mode.FollowDate, clockSpeed = 0.15f,
                travelNote = "25 Ramadan, a little after three in the morning: suhoor time on the Corniche by the Qasr el-Nil Bridge.",
            });
            Debug.Log($"[HoE Story] Suhoor on the Nile: {fels.Count} feluccas on a {lane.Length}-point loop north of the dock at {dock.position}.");
        }

        // =====================================================================================================
        // EID EVE - the finale: the hara, Al-Hussein Square, the Corniche and back (29 Ramadan, 11:30 pm)
        // =====================================================================================================

        // Zain's mother at home: a deep blue house abaya and a light beige hijab
        static readonly WomenLookBuilder.Look MamaLook =
            new WomenLookBuilder.Look("Npc_Mama", new Color32(214, 172, 140, 255), new Color32(34, 52, 74, 255), new Color32(176, 160, 124, 255),
                                      new Color32(222, 206, 182, 255), WomenLookBuilder.Print.Plain, new Color32(40, 32, 28, 255), 1.64f);
        static readonly WomenLookBuilder.Look UmmYassinLook =
            new WomenLookBuilder.Look("Npc_UmmYassin", new Color32(222, 182, 150, 255), new Color32(46, 30, 52, 255), new Color32(190, 150, 96, 255),
                                      new Color32(150, 64, 92, 255), WomenLookBuilder.Print.Plain, new Color32(36, 28, 26, 255), 1.62f);
        static readonly WomenLookBuilder.Look TantHodaLook =
            new WomenLookBuilder.Look("Npc_TantHoda", new Color32(200, 158, 124, 255), new Color32(28, 40, 58, 255), new Color32(170, 176, 190, 255),
                                      new Color32(232, 226, 214, 255), WomenLookBuilder.Print.FloralNavy, new Color32(30, 30, 34, 255), 1.64f);

        static StoryNpc Hijabi(string id, WomenLookBuilder.Look look, Vector3 p, float yaw, Transform parent, string name = null)
        {
            if (WomenLookBuilder.HasAbaya)
            {
                var n = Npc(id, WomenLookBuilder.AbayaModel, look.height, p, yaw, parent, name: name);
                WomenLookBuilder.DressAbaya(n.animator ? n.animator.gameObject : null, look);
                return n;
            }
            return Npc(id, $"{Women}/Formal.fbx", look.height, p, yaw, parent, name: name,
                       recolor: x => x == "LimeGreen" ? (Color)look.robe : x == "Red" ? (Color)look.hijab : (Color?)null);
        }

        static void BuildEidEve(Transform root, StoryDirector director)
        {
            if (_haraMido == null || _haraYassin == null || _haraStartZ == null || _ammReda == null || _captainTarek == null)
            {
                Debug.LogWarning("[HoE Story] Eid Eve needs the hara kids (Decorate the Hara) and the Al-Hussein regulars (Pickpocket): skipped.");
                return;
            }
            var dockGo = GameObject.Find("Nile Jet Cars dock");
            if (dockGo == null || !NileDockSpot(out var bank, out var toWater))
            {
                Debug.LogWarning("[HoE Story] Eid Eve needs the Nile Jet Cars dock (RamadanSceneBuilder.BuildNileBoats): skipped.");
                return;
            }
            var dock = dockGo.transform;
            var set = new GameObject("EidEve (the finale)").transform;
            set.SetParent(root, false);
            var levelOnly = new GameObject("Eid Eve (level only)").transform;
            levelOnly.SetParent(set, false);

            // ---- the hara: Umm Yassin by Mido, a tray of kahk ----
            var along = Flat(_haraStartZ.forward).normalized;
            var side = Vector3.Cross(Vector3.up, along).normalized;
            var midoP = _haraMido.transform.position;
            var ummP = Open(midoP + along * 1.5f + side * 0.5f, 3f);                    // just behind Mido, out of the way in
            var umm = Hijabi("umm_yassin", UmmYassinLook, ummP, Yaw(_haraStartZ.position - ummP), levelOnly);
            var trayP = Open(ummP + along * 1.6f + side * 0.6f, 3f);
            var tray = new GameObject("Kahk tray (Eid Eve)").transform;
            tray.SetParent(levelOnly, false); tray.SetPositionAndRotation(trayP, Quaternion.LookRotation(along));
            var wood = Mat("Story_Kahk_Table", new Color(0.42f, 0.28f, 0.16f), 0.25f);
            var metal = Mat("Story_Kahk_Tray", new Color(0.78f, 0.7f, 0.5f), 0.7f, 0.8f);
            var kahk = Mat("Story_Kahk", new Color(0.93f, 0.86f, 0.72f), 0.2f);
            Box("Table", tray, new Vector3(0f, 0.36f, 0f), new Vector3(0.8f, 0.72f, 0.6f), wood, true);
            Cyl("Tray", tray, new Vector3(0f, 0.74f, 0f), new Vector3(0.6f, 0.012f, 0.6f), metal, false);
            for (int k = 0; k < 9; k++)
                Cyl("Kahk", tray, new Vector3(((k % 3) - 1) * 0.13f, 0.765f, ((k / 3) - 1) * 0.13f), new Vector3(0.09f, 0.02f, 0.09f), kahk, false);
            var yassinStart = Spot("Yassin runs home from here (reunion)", set, Open(_haraStartZ.position - side * 1.1f + along * 0.4f, 2f), Quaternion.LookRotation(along));

            // ---- Al-Hussein Square: the balloon seller joins Amm Reda and Captain Tarek ----
            var c = _husseinCentre;
            var hussein = Spot("Al-Hussein Square (ask around)", set, c, Quaternion.identity);
            var sellerP = FreeGround(new Vector2(c.x + 2f, c.z + 9f), new Vector2(0.5f, 0.5f), 10f) ?? GroundAt(c + new Vector3(2f, 0f, 9f));
            var seller = Npc("amm_saad", $"{Men}/Worker.fbx", 1.72f, sellerP, Yaw(c - sellerP), levelOnly,
                             recolor: n => n.Contains("Orange") || n.Contains("Yellow") ? new Color(0.25f, 0.4f, 0.6f) : (Color?)null);
            var stringMat = Mat("Story_Balloon_String", new Color(0.9f, 0.9f, 0.9f), 0.2f);
            Color[] balloon = { new Color(1f, 0.82f, 0.15f), new Color(0.9f, 0.15f, 0.2f), new Color(0.2f, 0.55f, 0.95f), new Color(0.3f, 0.8f, 0.35f), new Color(0.95f, 0.45f, 0.8f), new Color(1f, 0.55f, 0.1f) };
            var bunch = new GameObject("Eid balloons").transform;
            bunch.SetParent(seller.transform, false); bunch.localPosition = new Vector3(0.35f, 0f, 0.15f);
            var hand = new Vector3(0f, 1.15f, 0f);
            for (int k = 0; k < balloon.Length; k++)
            {
                float a = k * Mathf.PI * 2f / balloon.Length;
                var top = new Vector3(Mathf.Cos(a) * 0.32f, 2.55f + (k % 2) * 0.22f, Mathf.Sin(a) * 0.32f);
                Sphere($"Balloon {k + 1}", bunch, top, new Vector3(0.36f, 0.42f, 0.36f), Mat($"Story_Balloon_{k}", balloon[k], 0.75f, 0f, balloon[k] * 0.25f));
                var str = Cyl("String", bunch, (top + hand) * 0.5f, new Vector3(0.008f, (top - hand).magnitude * 0.5f, 0.008f), stringMat, false);
                str.transform.localRotation = Quaternion.FromToRotation(Vector3.up, top - hand);
            }
            var redaHome = Spot("Home_AmmReda (Eid Eve)", set, _ammReda.transform.position, _ammReda.transform.rotation);
            var tarekHome = Spot("Home_CaptainTarek (Eid Eve)", set, _captainTarek.transform.position, _captainTarek.transform.rotation);

            // ---- the Musaharati and his round just off the square ----
            var route = new List<Transform>();
            foreach (var (dx, dz) in new[] { (-16f, -10f), (-14f, 12f), (10f, 16f), (16f, -6f) })
            {
                var p = FreeGround(new Vector2(c.x + dx, c.z + dz), new Vector2(0.45f, 0.45f), 8f);
                if (p.HasValue) route.Add(Spot($"Musaharati round {route.Count + 1}", set, p.Value, Quaternion.identity));
            }
            StoryNpc musaharati = null;
            if (route.Count >= 2)
            {
                musaharati = Npc("musaharati", $"{Men}/Farmer.fbx", 1.72f, route[0].position, Yaw(route[1].position - route[0].position), levelOnly,
                                 recolor: n => n.Contains("Hat") ? new Color(0.85f, 0.2f, 0.15f) : (Color?)null);
                musaharati.walkSpeed = 1.15f;
                var drumSkin = Mat("Story_Drum_Skin", new Color(0.86f, 0.78f, 0.62f), 0.2f);
                var drumBody = Mat("Story_Drum_Body", new Color(0.48f, 0.24f, 0.12f), 0.35f);
                var drum = Cyl("Bazza drum", musaharati.transform, new Vector3(0.18f, 1.05f, 0.26f), new Vector3(0.36f, 0.07f, 0.36f), drumBody, false);
                drum.transform.localRotation = Quaternion.Euler(80f, 0f, 0f);
                Cyl("Skin", drum.transform, new Vector3(0f, 1.02f, 0f), new Vector3(0.96f, 0.05f, 0.96f), drumSkin, false);
                var lantern = MakeLight(musaharati.transform, musaharati.transform.position + Vector3.up * 1.4f + musaharati.transform.forward * 0.4f, new Color(1f, 0.75f, 0.45f), 6f, 1.6f);
                lantern.transform.SetParent(musaharati.transform, true);
            }

            // ---- Abu Yassin's car, parked on Al-Azhar Street just below the square (the square itself is for walkers: palms,
            //      umbrellas and stalls; Al-Azhar Street runs straight on to the Al-Azhar Bridge and Downtown) ----
            const string CarPath = Art + "/Vehicles/2025VolkswagenGolfRVariant.glb";
            var nearRoad = NearestRoadPoint(c, 12f) ?? NearestRoadPoint(c) ?? c;
            if (Flat(nearRoad - c).magnitude > 320f) nearRoad = NearestRoadPoint(c) ?? c;
            var carGo = ParkInStreet(CarPath, "Abu Yassin's car (Eid Eve)", levelOnly, nearRoad, c,
                                     new[] { c, sellerP, redaHome.position, tarekHome.position });
            DrivableCar car = null; Transform carSpot = null;
            if (carGo != null)
            {
                car = MakeDrivable(carGo, CarPath, "Abu Yassin's car", 17f, 3);
                if (car) car.takesDamage = false;                                         // the finale never ends in a breakdown
                carSpot = Spot("Abu Yassin's car (start)", set, carGo.transform.position, carGo.transform.rotation);
            }

            // ---- the Corniche: Yassin and Tant Hoda on the jet-car pontoon ----
            var right = Quaternion.LookRotation(toWater) * Vector3.right;
            var foot = bank + right * -5.5f - toWater * 5.6f; foot.y = GroundYAt(foot, 0f);
            var corniche = Spot("Corniche by the Nile Jet Cars dock", set, foot, Quaternion.LookRotation(toWater));
            var alongBank = Vector3.Cross(toWater, Vector3.up).normalized;
            var cp = NearestRoadPoint(foot);
            var carCorniche = cp.HasValue && Flat(cp.Value - foot).magnitude < 60f ? cp.Value : foot - toWater * 9f + alongBank * 6f;
            carCorniche.y = GroundYAt(carCorniche, 0f);
            var cornicheCarSpot = Spot("Abu Yassin's car (Corniche, if left far away)", set, carCorniche, Quaternion.LookRotation(alongBank));
            var lost = Npc("yassin", $"{Men}/Beach.fbx", 1.24f, dock.TransformPoint(new Vector3(0.4f, 0.4f, 1.9f)), Yaw(toWater), levelOnly, name: "Yassin (on the pontoon)");
            var hoda = Hijabi("tant_hoda", TantHodaLook, dock.TransformPoint(new Vector3(-0.9f, 0.4f, 1.2f)), Yaw(toWater + right * 0.6f), levelOnly);

            // ---- where Yassin gets out: the street nearest the hara ----
            var drop = NearestRoadPoint(_haraStartZ.position, 8f);
            if (!drop.HasValue || Flat(drop.Value - _haraStartZ.position).magnitude > 170f) drop = NearestRoadPoint(_haraStartZ.position);
            var dropP = drop ?? _haraStartZ.position;
            var dropSpot = Spot("Drop-off (the street by the hara)", set, dropP, Quaternion.identity);

            var go = new GameObject("Mission_EidEve");
            go.transform.SetParent(set, false);
            var m = go.AddComponent<EidEveMission>();
            m.missionId = "eid_eve"; m.title = "Eid Eve"; m.titleArabic = "ليلة العيد";
            m.briefing = "Little Yassin got lost in the Eid Eve crowd: follow the clues across Cairo, find him and bring him home before Eid.";
            m.district = "Islamic Cairo / Corniche"; m.reputationReward = 250;
            m.mido = _haraMido; m.ummYassin = umm; m.haraYassin = _haraYassin; m.haraFriends = _haraFarida ? new[] { _haraFarida } : new StoryNpc[0];
            m.reunionSpot = _haraStartZ; m.reunionSpotNour = _haraStartN; m.reunionYassinStart = yassinStart;
            m.alHussein = hussein;
            m.witnesses = new[] { seller, _ammReda, _captainTarek };
            m.clues = new[]
            {
                "A little one in a blue shirt, about eight? Yes! He bought a crescent-moon balloon with a whole 20-pound note - then he heard the Musaharati's drum and ran after it, singing.",
                "Yassin from El-Ghouriya? The cheeky one asked me for a free cup of 'erq sous! On Eid Eve, how could I say no? Then off he went behind the Musaharati's drum - dum, dum-dum...",
                "A lost boy? I'm radioing every post in Cairo right now. The Musaharati, Amm Bayoumi, drums his round around this square every night - if the boy followed anyone, it was him. Find the drum.",
            };
            m.witnessHomes = new[] { Spot("Home_AmmSaad (Eid Eve)", set, sellerP, seller.transform.rotation), redaHome, tarekHome };
            m.musaharati = musaharati; m.musaharatiRoute = route.ToArray();
            m.car = car; m.carSpot = carSpot; m.cornicheCarSpot = cornicheCarSpot; m.cornicheTarget = corniche;
            m.lostYassin = lost; m.tantHoda = hoda;
            m.dropOff = dropSpot; m.dropRadius = 18f;
            m.chapterOnlyObjects = new[] { levelOnly.gameObject };
            SetStarTimes(m, StoryChapter.EidEve);

            AddSetup(director, new StoryDirector.ChapterSetup
            {
                chapter = StoryChapter.EidEve, mission = m, zainStart = _haraStartZ, nourStart = _haraStartN,
                ramadanDay = 29, startHour = 23.5f, season = SeasonManager.Mode.FollowDate, clockSpeed = 0.1f,
                travelNote = "29 Ramadan, half past eleven at night: the crescent of Shawwal was seen - tomorrow is Eid! The hara is baking kahk.",
            });
            Debug.Log($"[HoE Story] Eid Eve: car {(car ? "parked " + Flat(car.transform.position - c).magnitude.ToString("0") + " m from Al-Hussein" : "MISSING")}, " +
                      $"drop-off {Flat(dropP - _haraStartZ.position).magnitude:0} m from the hara, musaharati round of {route.Count} points, Corniche at {foot}.");
        }

        static Material _smokeMat;
        static Material SmokeMaterial()
        {
            if (_smokeMat) return _smokeMat;
            string path = $"{MatDir}/Story_Smoke_Orange.mat";
            var m = AssetDatabase.LoadAssetAtPath<Material>(path);
            var sh = Shader.Find("Universal Render Pipeline/Particles/Unlit");
            if (m == null) { m = new Material(sh); m = RamadanSceneBuilder.Persist(m, path); }
            m.shader = sh;
            var tex = AssetDatabase.GetBuiltinExtraResource<Texture2D>("Default-Particle.psd");
            if (tex) { m.SetTexture("_BaseMap", tex); m.mainTexture = tex; }
            m.SetColor("_BaseColor", Color.white);
            m.SetFloat("_Surface", 1f); m.SetFloat("_Blend", 0f);
            m.SetInt("_SrcBlend", (int)UnityEngine.Rendering.BlendMode.SrcAlpha);
            m.SetInt("_DstBlend", (int)UnityEngine.Rendering.BlendMode.OneMinusSrcAlpha);
            m.SetInt("_ZWrite", 0);
            m.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
            m.renderQueue = (int)UnityEngine.Rendering.RenderQueue.Transparent;
            EditorUtility.SetDirty(m);
            return _smokeMat = m;
        }

        /// <summary>A vehicle model standing on p, its front along dir (vehicle_fronts.json), resized to length, solid.</summary>
        static GameObject PlaceVehicle(string path, string name, Transform parent, Vector3 p, Vector3 dir, float length)
        {
            var car = InstantiateAsset(path, name);
            if (car == null) { Debug.LogWarning("[HoE Story] Vehicle missing: " + path); return null; }
            MarkVehicle(car);
            car.transform.SetParent(parent, true);
            car.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
            if (length > 0f) FitLength(car, length);
            var b0 = RendererBounds(car);
            dir.y = 0f; if (dir.sqrMagnitude < 1e-4f) dir = Vector3.forward;
            car.transform.rotation = Quaternion.LookRotation(dir.normalized) * Quaternion.Euler(0f, ModelYaw(path, b0.size.x > b0.size.z), 0f);
            var b = RendererBounds(car);
            car.transform.position = new Vector3(p.x - b.center.x, p.y - b.min.y, p.z - b.center.z);
            SolidBox(car);
            return car;
        }

        static Dictionary<string, float> _modelYaw;

        /// <summary>Which way a vehicle model faces (Art/Vehicles/vehicle_fronts.json, as RamadanSceneBuilder reads it).</summary>
        static float ModelYaw(string path, bool alongX)
        {
            if (_modelYaw == null)
            {
                _modelYaw = new Dictionary<string, float>();
                string json = System.IO.Path.Combine(Application.dataPath, "_Project/Art/Vehicles/vehicle_fronts.json");
                if (System.IO.File.Exists(json))
                    foreach (System.Text.RegularExpressions.Match mm in System.Text.RegularExpressions.Regex.Matches(
                        System.IO.File.ReadAllText(json), "\"([^\"]+\\.glb)\":\\s*\\{\\s*\"modelYaw\":\\s*(-?[0-9.]+)"))
                        _modelYaw[mm.Groups[1].Value] = float.Parse(mm.Groups[2].Value, System.Globalization.CultureInfo.InvariantCulture);
            }
            return _modelYaw.TryGetValue(System.IO.Path.GetFileName(path), out float y) ? y : (alongX ? -90f : 0f);
        }

        /// <summary>One box collider round the whole model (its renderers), on the model's root.</summary>
        static void SolidBox(GameObject go)
        {
            if (go == null) return;
            var rot = go.transform.rotation; var pos = go.transform.position;
            go.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
            var b = RendererBounds(go); var sc = go.transform.lossyScale;
            go.transform.SetPositionAndRotation(pos, rot);
            if (!go.TryGetComponent(out BoxCollider box)) box = go.AddComponent<BoxCollider>();
            box.center = new Vector3(b.center.x / sc.x, b.center.y / sc.y, b.center.z / sc.z);
            box.size = new Vector3(b.size.x / sc.x, b.size.y / sc.y, b.size.z / sc.z);
        }

        /// <summary>The model's bounds in its own space (and the local unit of its root, for child offsets).</summary>
        static (Bounds b, Vector3 scale, Vector3 front, Vector3 side) LocalFrame(GameObject car, float modelYaw)
        {
            var rot = car.transform.rotation; var pos = car.transform.position;
            car.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
            var b = RendererBounds(car);
            car.transform.SetPositionAndRotation(pos, rot);
            var front = Quaternion.Euler(0f, -modelYaw, 0f) * Vector3.forward;
            return (b, car.transform.lossyScale, front, Vector3.Cross(Vector3.up, front));
        }

        static Vector3 Unscale(Vector3 v, Vector3 s) => new Vector3(v.x / s.x, v.y / s.y, v.z / s.z);

        /// <summary>Two headlights (spot lights) at the front of a vehicle, off until the level switches them on.</summary>
        static Light[] AddHeadlights(GameObject car, float modelYaw)
        {
            var (b, sc, front, side) = LocalFrame(car, modelYaw);
            float reach = Mathf.Abs(front.x) * b.extents.x + Mathf.Abs(front.z) * b.extents.z;
            float half = Mathf.Abs(side.x) * b.extents.x + Mathf.Abs(side.z) * b.extents.z;
            var lights = new List<Light>();
            foreach (float s in new[] { -0.62f, 0.62f })
            {
                var l = new GameObject("Headlight").AddComponent<Light>();
                l.transform.SetParent(car.transform, false);
                var local = b.center + front * (reach + 0.15f) + side * (half * s);
                local.y = b.min.y + 0.75f;
                l.transform.localPosition = Unscale(local, sc);
                l.transform.localRotation = Quaternion.LookRotation(front + Vector3.down * 0.07f);
                l.type = LightType.Spot; l.spotAngle = 75f; l.range = 60f; l.intensity = 5f;
                l.color = new Color(1f, 0.95f, 0.84f); l.shadows = LightShadows.None; l.enabled = false;
                lights.Add(l);
            }
            return lights.ToArray();
        }

        /// <summary>Emergency lights on a vehicle's roof (two colours flashing in turn).</summary>
        static SirenLights RoofLights(GameObject car, Color a, Color c, float rate, float intensity)
        {
            var (b, sc, _, side) = LocalFrame(car, 0f);
            var go = new GameObject("RoofLights");
            go.transform.SetParent(car.transform, false);
            var siren = go.AddComponent<SirenLights>();
            siren.rate = rate; siren.intensity = intensity;
            Light Lamp(string n, float s, Color col)
            {
                var l = new GameObject(n).AddComponent<Light>();
                l.transform.SetParent(go.transform, false);
                l.transform.localPosition = Unscale(b.center + side * (s * 0.4f * Mathf.Min(b.extents.x, b.extents.z)) + Vector3.up * (b.extents.y + 0.25f), sc);
                l.type = LightType.Point; l.color = col; l.range = 16f; l.intensity = 0f; l.shadows = LightShadows.None; l.enabled = false;
                return l;
            }
            siren.red = Lamp("Roof_Red", -1f, a);
            siren.blue = Lamp("Roof_Blue", 1f, c);
            return siren;
        }

        /// <summary>Hazard lights: orange lamps just in front of and behind a parked vehicle (facing dir), blinking in turn.</summary>
        static SirenLights Hazards(GameObject car, Vector3 dir, Transform parent, List<Light> levelLights)
        {
            var b = RendererBounds(car);
            var along = Flat(dir).normalized;
            float reach = Mathf.Abs(along.x) * b.extents.x + Mathf.Abs(along.z) * b.extents.z + 0.25f;
            var go = new GameObject("Hazard lights");
            go.transform.SetParent(parent, true);
            go.transform.position = b.center;
            var blink = go.AddComponent<SirenLights>();
            blink.rate = 1.4f; blink.intensity = 3.5f;
            blink.red = MakeLight(go.transform, b.center + along * reach, new Color(1f, 0.55f, 0.08f), 10f, 3.5f);
            blink.blue = MakeLight(go.transform, b.center - along * reach, new Color(1f, 0.5f, 0.06f), 10f, 3.5f);
            levelLights.Add(blink.red); levelLights.Add(blink.blue);
            return blink;
        }

        // =====================================================================================================
        // the Iftar cannon from the Citadel
        // =====================================================================================================

        static void BuildCannon(Transform root)
        {
            var cannon = Object.FindFirstObjectByType<IftarCannon>(FindObjectsInactive.Include);
            if (cannon == null)
            {
                var go = new GameObject("IftarCannon (Citadel)");
                go.transform.SetParent(root, false);
                var xz = LatLon(30.0287, 31.2599);
                go.transform.position = new Vector3(xz.x, 75f, xz.y);
                cannon = go.AddComponent<IftarCannon>();
                var so = new SerializedObject(cannon);
                foreach (var field in new[] { "cannonSound", "adhanSound" })
                {
                    var p = so.FindProperty(field);
                    if (p == null || p.objectReferenceValue != null) continue;
                    var src = new GameObject(field == "cannonSound" ? "CannonSound" : "AdhanSound (licensed recording)").AddComponent<AudioSource>();
                    src.transform.SetParent(go.transform, false);
                    src.playOnAwake = false; src.spatialBlend = 0f;            // heard all over the city
                    p.objectReferenceValue = src;
                }
                so.ApplyModifiedPropertiesWithoutUndo();
            }
            var fx = cannon.GetComponent<StoryCannonFx>() ?? cannon.gameObject.AddComponent<StoryCannonFx>();
            if (cannon.onIftar == null) cannon.onIftar = new UnityEvent();
            for (int i = cannon.onIftar.GetPersistentEventCount() - 1; i >= 0; i--)
                if (cannon.onIftar.GetPersistentTarget(i) is StoryCannonFx) UnityEventTools.RemovePersistentListener(cannon.onIftar, i);
            UnityEventTools.AddPersistentListener(cannon.onIftar, fx.Fire);
            EditorUtility.SetDirty(cannon);
        }

        // =====================================================================================================
        // SUTech: Orientation Day and the Graduation Project
        // =====================================================================================================

        static void BuildCampus(Transform campus, Transform root, StoryDirector director)
        {
            // the glTF origin is the centre of the front plaza; the main building is toward +Y in Blender, which the importer
            // turns into local -Z (both horizontal axes flip): find out from the building itself
            bool flip = true;
            var all = RendererBounds(campus.gameObject);
            foreach (var r in campus.GetComponentsInChildren<Renderer>(true))
                if (r.gameObject.name == "SUTech_MainBuilding") { flip = campus.InverseTransformPoint(r.bounds.center).z < 0f; break; }
            float baseY = campus.position.y;
            Vector3 P(float bx, float by)
            {
                var w = campus.TransformPoint(flip ? new Vector3(-bx, 0f, -by) : new Vector3(bx, 0f, by));
                return OpenNear(new Vector3(w.x, baseY, w.z), baseY, new Vector2(0.5f, 0.5f), 6f);
            }
            var toB = Flat(campus.TransformDirection(flip ? Vector3.back : Vector3.forward)).normalized;    // toward the building
            if (toB.sqrMagnitude < 0.5f) toB = Vector3.forward;
            var right = Vector3.Cross(Vector3.up, toB).normalized;
            var faceB = Quaternion.LookRotation(toB); var faceAway = Quaternion.LookRotation(-toB);

            var gate = GameObject.Find("SUTech_Gate");
            var busStop = GameObject.Find("BusStop_SUTech");
            Vector3 startP = gate != null ? gate.transform.position : P(0f, -16f);

            // ---------------- Orientation Day ----------------
            var ori = new GameObject("Orientation_Set").transform; ori.SetParent(root, false);
            var purple = Mat("Story_SUTech_Purple", new Color(0.36f, 0.16f, 0.52f), 0.35f);
            var teal = Mat("Story_SUTech_Teal", new Color(0.05f, 0.55f, 0.58f), 0.35f);
            var whiteM = Mat("Story_White_Plastic", new Color(0.92f, 0.92f, 0.9f), 0.4f);
            var pole = Mat("Story_Pole_Steel", new Color(0.35f, 0.36f, 0.38f), 0.5f, 0.8f);

            var deskP = P(-6f, -4f);
            var desk = new GameObject("Welcome desk").transform; desk.SetParent(ori, false); desk.SetPositionAndRotation(deskP, faceAway);
            Box("Desk", desk, new Vector3(0f, 0.38f, 0f), new Vector3(1.8f, 0.76f, 0.7f), whiteM, true);
            Box("Desk skirt", desk, new Vector3(0f, 0.4f, 0.36f), new Vector3(1.82f, 0.7f, 0.02f), purple, false);
            foreach (float x in new[] { -1.5f, 1.5f }) Cyl("Banner pole", desk, new Vector3(x, 1.4f, -0.6f), new Vector3(0.06f, 1.4f, 0.06f), pole, true);
            var bannerB = Board("Banner", desk, new Vector3(0f, 2.3f, -0.6f), new Vector2(3.0f, 0.8f), purple, 180f);
            AddSign(bannerB, "SUTech ORIENTATION DAY 2026\nWelcome, first-years!", Color.white, 0.2f);
            var yara = Npc("yara", $"{Women}/Casual.fbx", 1.65f, desk.TransformPoint(new Vector3(0f, 0f, -0.75f)), desk.eulerAngles.y, ori,
                           recolor: n => n == "Orange" ? new Color(0.36f, 0.16f, 0.52f) : (Color?)null);

            // cafeteria tables
            var cafeC = P(8f, -5f);
            var cafe = new GameObject("Cafeteria tables").transform; cafe.SetParent(ori, false); cafe.SetPositionAndRotation(cafeC, faceB);
            PutModel($"{Cafe}/AhwaTable_Square.glb", "Table", cafe, Vector3.zero, 0f);
            var chairs = new List<Seat>();
            foreach (var off in new[] { new Vector3(0f, 0f, 0.8f), new Vector3(0f, 0f, -0.8f), new Vector3(0.85f, 0f, 0f), new Vector3(-0.85f, 0f, 0f) })
            {
                var d = -off;
                var ch = PutModel($"{Cafe}/AhwaChair_Green.glb", "Chair", cafe, off, Mathf.Atan2(d.x, d.z) * Mathf.Rad2Deg);
                if (ch == null) continue;
                AddBoxColliders(ch);
                chairs.Add(ch.AddComponent<Seat>());
            }
            var tableModel = cafe.Find("Table"); if (tableModel) AddBoxColliders(tableModel.gameObject);

            var nourP = P(6f, 5f);
            // the teammate by the palm trees when nobody plays them: Nour (hijabi, as the hero), or Zain when Nour leads
            var nourNpc = Npc("nour_npc", HeroLookBuilder.NourModelOr($"{Women}/Casual.fbx"), 1.65f, nourP, Yaw(startP - nourP), ori);
            HeroLookBuilder.DressNour(nourNpc.animator ? nourNpc.animator.gameObject : null);
            var zainNpc = Npc("nour_npc", HeroLookBuilder.ZainModelOr(Root + "/ThirdParty/Quaternius/UltimateModularMen/Animated/Casual_Hoodie.fbx"), 1.76f, nourP, Yaw(startP - nourP), ori, name: "Zain (teammate stand-in)");
            HeroLookBuilder.DressZain(zainNpc.animator ? zainNpc.animator.gameObject : null);
            zainNpc.gameObject.SetActive(false);
            var maiP = P(0f, 13f);
            var mai = Npc("dr_mai", WomenLookBuilder.MaiModelOr($"{Women}/Suit.fbx"), 1.66f, maiP, Yaw(-toB), ori);
            if (WomenLookBuilder.HasMai) WomenLookBuilder.DressMai(mai.animator ? mai.animator.gameObject : null);
            var teamBoard = new GameObject("Team lists").transform; teamBoard.SetParent(ori, false);
            teamBoard.SetPositionAndRotation(P(2.6f, 13.4f), faceAway);
            foreach (float x in new[] { -0.7f, 0.7f }) Cyl("Leg", teamBoard, new Vector3(x, 0.7f, 0f), new Vector3(0.05f, 0.7f, 0.05f), pole, true);
            var tb = Board("Board", teamBoard, new Vector3(0f, 1.75f, 0f), new Vector2(1.7f, 1.1f), teal, 180f);
            AddSign(tb, "FIRST-YEAR PROJECT TEAMS\n...\nTeam 7:\nZain - Cybersecurity\nNour - Computer Science & AI", Color.white, 0.1f);

            var oriGo = new GameObject("Mission_Orientation"); oriGo.transform.SetParent(root, false);
            var om = oriGo.AddComponent<OrientationMission>();
            om.missionId = "orientation"; om.title = "Orientation Day"; om.titleArabic = "يوم التعارف";
            om.briefing = "Your first day at SUTech: find your way around and meet your project teammate."; om.district = "SUTech"; om.reputationReward = 20;
            om.guide = yara; om.professor = mai; om.nourStandIn = nourNpc; om.zainStandIn = zainNpc; om.welcomeDesk = desk; om.chairs = chairs.ToArray();
            om.chapterOnlyObjects = new[] { ori.gameObject };
            SetStarTimes(om, StoryChapter.Orientation);

            var zsO = Spot("Start_Zain (SUTech gate)", root, startP, faceB);
            var nsO = Spot("Start_Nour (SUTech gate)", root, OpenNear(startP + right * 1.5f, startP.y, new Vector2(0.35f, 0.35f), 4f), faceB);
            AddSetup(director, new StoryDirector.ChapterSetup
            {
                chapter = StoryChapter.Orientation, mission = om, zainStart = zsO, nourStart = nsO,
                ramadanDay = -1, year = 2026, month = 10, day = 4, startHour = 9.5f, season = SeasonManager.Mode.ForceNormal, clockSpeed = 0.2f,
                travelNote = "The SUTech bus along the Cairo-Ismailia Desert Road: Orientation Day.",
            });

            // ---------------- the Graduation Project ----------------
            var grad = new GameObject("Graduation_Set").transform; grad.SetParent(root, false);
            var tableC = P(0f, 9f);
            var panel = new GameObject("Discussion panel").transform; panel.SetParent(grad, false); panel.SetPositionAndRotation(tableC, faceAway);
            Box("Panel table", panel, new Vector3(0f, 0.38f, 0f), new Vector3(3.6f, 0.76f, 0.9f), whiteM, true);
            Box("Table cloth (SUTech purple)", panel, new Vector3(0f, 0.42f, 0.46f), new Vector3(3.62f, 0.68f, 0.02f), purple, false);
            for (int i = 0; i < 3; i++)
            {
                Cyl("Water bottle", panel, new Vector3(-1.2f + i * 1.2f + 0.3f, 0.87f, 0.15f), new Vector3(0.07f, 0.11f, 0.07f), Mat("Story_Bottle", new Color(0.6f, 0.8f, 0.95f), 0.9f), false);
                Box("Name plate", panel, new Vector3(-1.2f + i * 1.2f, 0.82f, 0.32f), new Vector3(0.3f, 0.12f, 0.03f), teal, false);
            }
            var hesham = Npc("dr_hesham", $"{Men}/Suit.fbx", 1.78f, panel.TransformPoint(new Vector3(-1.2f, 0f, -0.75f)), panel.eulerAngles.y, grad,
                             recolor: n => n == "Suit" ? new Color(0.16f, 0.17f, 0.19f) : (Color?)null);
            var maiG = Npc("dr_mai", WomenLookBuilder.MaiModelOr($"{Women}/Suit.fbx"), 1.66f, panel.TransformPoint(new Vector3(0f, 0f, -0.75f)), panel.eulerAngles.y, grad, name: "Dr. Mai Salem (panel chair)");
            if (WomenLookBuilder.HasMai) WomenLookBuilder.DressMai(maiG.animator ? maiG.animator.gameObject : null);
            // an engineer on the panel: a navy trouser suit over a white shirt, dark brown hair
            var rania = Npc("eng_rania", $"{Women}/Suit.fbx", 1.66f, panel.TransformPoint(new Vector3(1.2f, 0f, -0.75f)), panel.eulerAngles.y, grad,
                            recolor: n => n == "Black" ? new Color(0.13f, 0.17f, 0.28f) : n.StartsWith("Hair") ? new Color(0.17f, 0.11f, 0.08f) : (Color?)null);
            var poster = new GameObject("Project poster").transform; poster.SetParent(grad, false);
            poster.SetPositionAndRotation(P(-3.8f, 9.4f), faceAway);
            foreach (float x in new[] { -1.1f, 1.1f }) Cyl("Leg", poster, new Vector3(x, 0.8f, 0f), new Vector3(0.05f, 0.8f, 0.05f), pole, true);
            var pb = Board("Poster", poster, new Vector3(0f, 2.0f, 0f), new Vector2(2.4f, 1.5f), purple, 180f);
            AddSign(pb, "GRADUATION PROJECT 2030\nSANAD\na smart, safe rescue network\nfor Egyptian neighbourhoods\nTeam 7: Zain (Cybersecurity)\n& Nour (CS & AI)", Color.white, 0.11f);
            // the rescue drone on a stand: the project demo
            var drone = new GameObject("Sanad rescue drone (demo)").transform; drone.SetParent(grad, false);
            drone.SetPositionAndRotation(P(2.8f, 7.6f), faceAway);
            Box("Stand", drone, new Vector3(0f, 0.45f, 0f), new Vector3(0.6f, 0.9f, 0.6f), whiteM, true);
            Box("Drone body", drone, new Vector3(0f, 1.0f, 0f), new Vector3(0.28f, 0.09f, 0.28f), Mat("Story_Drone", new Color(0.1f, 0.1f, 0.12f), 0.6f), false);
            foreach (var (dx, dz) in new[] { (0.22f, 0.22f), (-0.22f, 0.22f), (0.22f, -0.22f), (-0.22f, -0.22f) })
            {
                Box("Arm", drone, new Vector3(dx / 2f, 1.0f, dz / 2f), new Vector3(Mathf.Abs(dx) + 0.02f, 0.02f, 0.03f), teal, false).transform.localRotation = Quaternion.Euler(0f, dx * dz > 0 ? 45f : -45f, 0f);
                Cyl("Rotor", drone, new Vector3(dx, 1.06f, dz), new Vector3(0.18f, 0.005f, 0.18f), Mat("Story_Rotor", new Color(0.8f, 0.8f, 0.82f), 0.5f), false);
            }
            var presentSpot = Spot("Presenters' spot", grad, P(0f, 6.6f), faceB);
            // the teammate beside the presenters' spot when nobody plays them, dressed for the day (HeroOutfit: formal in
            // this chapter), facing the panel; busy presenting, so not someone to chat with
            var teamP = P(1.3f, 6.3f);
            var nourG = Npc("nour_npc", HeroLookBuilder.NourModelOr($"{Women}/Casual.fbx"), 1.65f, teamP, faceB.eulerAngles.y, grad, name: "Nour (teammate, graduation day)");
            var nourGModel = nourG.animator ? nourG.animator.gameObject : null;
            HeroLookBuilder.DressNour(nourGModel); HeroLookBuilder.AddNourFormal(nourGModel);
            var zainG = Npc("nour_npc", HeroLookBuilder.ZainModelOr(Root + "/ThirdParty/Quaternius/UltimateModularMen/Animated/Casual_Hoodie.fbx"), 1.76f, teamP, faceB.eulerAngles.y, grad, name: "Zain (teammate, graduation day)");
            var zainGModel = zainG.animator ? zainG.animator.gameObject : null;
            HeroLookBuilder.AddZainSuit(zainGModel); HeroLookBuilder.DressZain(zainGModel);
            foreach (var t in new[] { nourG, zainG }) { t.talkable = false; t.lookAtHeroes = false; }
            zainG.gameObject.SetActive(false);

            var gradGo = new GameObject("Mission_Graduation"); gradGo.transform.SetParent(root, false);
            var gm = gradGo.AddComponent<GraduationMission>();
            gm.missionId = "graduation"; gm.title = "The Graduation Project"; gm.titleArabic = "مشروع التخرج";
            gm.briefing = "Present your graduation project to the panel and answer their questions."; gm.district = "SUTech"; gm.reputationReward = 150;
            gm.panel = new[] { maiG, hesham, rania };
            gm.presentSpot = presentSpot;
            gm.nourStandIn = nourG; gm.zainStandIn = zainG;
            gm.chapterOnlyObjects = new[] { grad.gameObject };
            SetStarTimes(gm, StoryChapter.Graduation);                         // (0, 0): presenting the project earns all 3

            // just off the university bus: a few steps from the shelter on the campus side, facing the presentation (the
            // shelter's own spot put both heroes against its back panel, the camera in a wall)
            var gStart = startP;
            var gFace = faceB; var gRight = right;
            if (busStop != null)
            {
                var bp = busStop.transform.position;
                var toPanel = Flat(presentSpot.position - bp).normalized;
                if (toPanel.sqrMagnitude < 0.5f) toPanel = toB;
                gFace = Quaternion.LookRotation(toPanel); gRight = Vector3.Cross(Vector3.up, toPanel).normalized;
                gStart = OpenNear(bp + toPanel * 4.5f, bp.y, new Vector2(0.4f, 0.4f), 4f);
            }
            var zsG = Spot("Start_Zain (graduation day)", root, gStart, gFace);
            var nsG = Spot("Start_Nour (graduation day)", root, OpenNear(gStart + gRight * 1.5f, gStart.y, new Vector2(0.35f, 0.35f), 4f), gFace);
            AddSetup(director, new StoryDirector.ChapterSetup
            {
                chapter = StoryChapter.Graduation, mission = gm, zainStart = zsG, nourStart = nsG,
                ramadanDay = -1, year = 2030, month = 6, day = 23, startHour = 10f, season = SeasonManager.Mode.ForceNormal, clockSpeed = 0.15f,
                travelNote = "Four years later. The university bus to SUTech along the Cairo-Ismailia Desert Road: presentation day.",
            });
            Debug.Log($"[HoE Story] Campus story added at {campus.position} (building toward {(flip ? "-Z" : "+Z")} in campus space, campus bounds {all.size}).");
        }

        // =====================================================================================================
        // characters
        // =====================================================================================================

        static string PersonaPath(string id) => $"{PersonaDir}/Persona_{id}.asset";

        /// <summary>The persona asset for a story id (created from StoryPersonas.cs if missing; existing assets are kept,
        /// so edits in the Inspector survive a rebuild - use "Rewrite Story Personas" to reset them).</summary>
        static NpcPersona Persona(string id)
        {
            string p = PersonaPath(id);
            var a = AssetDatabase.LoadAssetAtPath<NpcPersona>(p);
            if (a != null) return a;
            a = StoryPersonas.Create(id);
            if (a == null) return null;
            a.name = System.IO.Path.GetFileNameWithoutExtension(p);
            a = RamadanSceneBuilder.Persist(a, p);
            return a;
        }

        static StoryNpc Npc(string id, string modelPath, float height, Vector3 pos, float yaw, Transform parent,
                            bool agent = false, Func<string, Color?> recolor = null, string name = null)
        {
            var def = StoryPersonas.Get(id);
            var go = new GameObject(name ?? (def != null ? def.name : id));
            go.transform.SetParent(parent, true);
            go.transform.SetPositionAndRotation(pos, Quaternion.Euler(0f, yaw, 0f));
            var cap = go.AddComponent<CapsuleCollider>();
            cap.height = height; cap.radius = height < 1.4f ? 0.22f : 0.28f; cap.center = new Vector3(0f, height / 2f, 0f);
            if (agent)
            {
                var a = go.AddComponent<NavMeshAgent>();
                a.radius = 0.3f; a.height = height; a.speed = 1.4f; a.angularSpeed = 360f; a.acceleration = 8f; a.stoppingDistance = 0.4f;
                a.obstacleAvoidanceType = ObstacleAvoidanceType.LowQualityObstacleAvoidance;
            }
            go.AddComponent<SitPose>();
            var talk = go.AddComponent<NpcDialogueClient>();
            talk.persona = Persona(id);
            var npc = go.AddComponent<StoryNpc>();
            npc.npcId = id;
            npc.roleLabel = def?.role ?? "";
            var model = AddModel(go.transform, modelPath, height, recolor, "Npc_" + id);
            npc.animator = model ? model.GetComponentInChildren<Animator>() : null;
            return npc;
        }

        static bool IsBody(string n) =>
            n.Contains("Skin") || n.StartsWith("Eye") || n.Contains("Hair") || n.Contains("Moustache") || n.Contains("Beard") || n == "Eyebrows";

        static GameObject AddModel(Transform root, string modelPath, float height, Func<string, Color?> recolor, string matPrefix)
        {
            var model = InstantiateAsset(modelPath, "Model");
            if (model == null)
            {
                Debug.LogWarning("[HoE Story] Character model missing: " + modelPath + " (capsule instead)");
                var capsule = GameObject.CreatePrimitive(PrimitiveType.Capsule);
                Object.DestroyImmediate(capsule.GetComponent<Collider>());
                capsule.transform.SetParent(root, false);
                capsule.transform.localScale = new Vector3(0.5f, height / 2f, 0.5f);
                capsule.transform.localPosition = Vector3.up * height / 2f;
                return null;
            }
            model.transform.SetParent(root, false);
            model.transform.localPosition = Vector3.zero;
            model.transform.localRotation = Quaternion.identity;
            FitHeight(model, height);
            var anim = model.GetComponentInChildren<Animator>();
            if (anim == null) anim = model.AddComponent<Animator>();
            anim.applyRootMotion = false;
            anim.cullingMode = AnimatorCullingMode.CullUpdateTransforms;
            if (!Controllers.TryGetValue(modelPath, out var ctrl) || ctrl == null)
            {
                string key = "Story_" + (modelPath.Contains("Women") ? "W_" : "M_") + System.IO.Path.GetFileNameWithoutExtension(modelPath);
                ctrl = BuildLocomotionController(modelPath, key);
                Controllers[modelPath] = ctrl;
            }
            anim.runtimeAnimatorController = ctrl;
            if (recolor != null) Recolor(model, matPrefix, recolor);
            return model;
        }

        static void Recolor(GameObject model, string prefix, Func<string, Color?> colorFor)
        {
            foreach (var r in model.GetComponentsInChildren<Renderer>(true))
            {
                var mats = r.sharedMaterials;
                bool changed = false;
                for (int i = 0; i < mats.Length; i++)
                {
                    if (mats[i] == null) continue;
                    string n = mats[i].name.Replace(" (Instance)", "");
                    var c = colorFor(n);
                    if (!c.HasValue) continue;
                    mats[i] = Mat($"{prefix}_{n}", c.Value, 0.25f);
                    changed = true;
                }
                if (changed) r.sharedMaterials = mats;
            }
        }

        // =====================================================================================================
        // small building blocks
        // =====================================================================================================

        static Shader Lit => Shader.Find("Universal Render Pipeline/Lit") ?? Shader.Find("Standard");

        static Material Mat(string name, Color c, float smooth = 0.3f, float metal = 0f, Color? emission = null)
        {
            string p = $"{MatDir}/{name}.mat";
            var m = AssetDatabase.LoadAssetAtPath<Material>(p);
            if (m == null) { m = new Material(Lit); m = RamadanSceneBuilder.Persist(m, p); }
            m.shader = Lit;
            m.SetColor("_BaseColor", c); m.SetColor("_Color", c);
            m.SetFloat("_Smoothness", smooth); m.SetFloat("_Metallic", metal);
            if (emission.HasValue)
            {
                m.EnableKeyword("_EMISSION");
                m.SetColor("_EmissionColor", emission.Value);
                m.globalIlluminationFlags = MaterialGlobalIlluminationFlags.RealtimeEmissive;
            }
            else m.DisableKeyword("_EMISSION");
            EditorUtility.SetDirty(m);
            return m;
        }

        static Material TexMat(string name, string polyHavenId, Vector2 tiling, float smooth, Color tint)
        {
            string albedo = $"{PH}/{polyHavenId}/{polyHavenId}_diff_2k.jpg", normal = $"{PH}/{polyHavenId}/{polyHavenId}_nor_gl_2k.jpg";
            if (AssetDatabase.LoadAssetAtPath<Texture2D>(albedo) == null) return Mat(name, tint, smooth);
            var m = MakeLitMaterial(Lit, name, (albedo, AssetDatabase.LoadAssetAtPath<Texture2D>(normal) != null ? normal : null, Vector2.one, smooth));
            m.SetTextureScale("_BaseMap", tiling);
            m.SetColor("_BaseColor", tint);
            EditorUtility.SetDirty(m);
            return m;
        }

        static GameObject Box(string name, Transform parent, Vector3 localPos, Vector3 size, Material m, bool collider)
        {
            var g = GameObject.CreatePrimitive(PrimitiveType.Cube);
            g.name = name;
            g.transform.SetParent(parent, false);
            g.transform.localPosition = localPos;
            g.transform.localScale = size;
            if (m != null) g.GetComponent<Renderer>().sharedMaterial = m;
            if (!collider) Object.DestroyImmediate(g.GetComponent<Collider>());
            return g;
        }

        static GameObject Cyl(string name, Transform parent, Vector3 localPos, Vector3 scale, Material m, bool collider)
        {
            var g = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
            g.name = name;
            g.transform.SetParent(parent, false);
            g.transform.localPosition = localPos;
            g.transform.localScale = scale;
            if (m != null) g.GetComponent<Renderer>().sharedMaterial = m;
            if (collider) FlatCylinderCollider(g); else Object.DestroyImmediate(g.GetComponent<Collider>());
            return g;
        }

        static GameObject Sphere(string name, Transform parent, Vector3 localPos, Vector3 scale, Material m)
        {
            var g = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            g.name = name;
            g.transform.SetParent(parent, false);
            g.transform.localPosition = localPos;
            g.transform.localScale = scale;
            if (m != null) g.GetComponent<Renderer>().sharedMaterial = m;
            Object.DestroyImmediate(g.GetComponent<Collider>());
            return g;
        }

        /// <summary>A flat board (sign, banner, poster). Text from StorySign is readable from the board's -Z side, so
        /// localYaw 180 turns it to face the parent's +Z (the street / the viewer).</summary>
        static GameObject Board(string name, Transform parent, Vector3 localPos, Vector2 size, Material m, float localYaw)
        {
            var b = Box(name, parent, localPos, new Vector3(size.x, size.y, 0.04f), m, false);
            b.transform.localRotation = Quaternion.Euler(0f, localYaw, 0f);
            return b;
        }

        static void AddSign(GameObject board, string text, Color color, float lineHeight)
        {
            if (board == null) return;
            var s = board.AddComponent<StorySign>();
            s.text = text; s.color = color; s.lineHeight = lineHeight;
            s.localOffset = new Vector3(0f, 0f, -0.6f);              // in board scale (0.04 thick): just in front of the face
        }

        /// <summary>Instantiate a model under parent, turned by localYaw, optionally resized, with the bottom centre of its
        /// bounds on parent-local point p.</summary>
        static GameObject PutModel(string path, string name, Transform parent, Vector3 p, float localYaw, float fitHeight = 0f, float fitLength = 0f)
        {
            var go = InstantiateAsset(path, name);
            if (go == null) { Debug.LogWarning("[HoE Story] Missing model: " + path); return null; }
            go.transform.SetParent(parent, false);
            go.transform.localRotation = Quaternion.Euler(0f, localYaw, 0f);
            if (fitHeight > 0f) FitHeight(go, fitHeight);
            if (fitLength > 0f) FitLength(go, fitLength);
            go.transform.localPosition = p;
            var b = RendererBounds(go);
            var target = parent.TransformPoint(p);
            go.transform.position += new Vector3(target.x - b.center.x, target.y - b.min.y, target.z - b.center.z);
            return go;
        }

        static void AddBoxColliders(GameObject go)
        {
            foreach (var mf in go.GetComponentsInChildren<MeshFilter>())
                if (!mf.GetComponent<Collider>()) mf.gameObject.AddComponent<BoxCollider>();
        }

        static Light MakeLight(Transform parent, Vector3 worldPos, Color c, float range, float intensity)
        {
            var l = new GameObject("Glow").AddComponent<Light>();
            l.transform.SetParent(parent, true);
            l.transform.position = worldPos;
            l.type = LightType.Point; l.color = c; l.range = range; l.intensity = intensity; l.shadows = LightShadows.None;
            return l;
        }

        static Transform Spot(string name, Transform parent, Vector3 pos, Quaternion rot)
        {
            var t = new GameObject(name).transform;
            t.SetParent(parent, true);
            t.SetPositionAndRotation(pos, rot);
            return t;
        }

        /// <summary>The free spot nearest xz (within maxR) with a building front at most 3 m away: room for a stall on the
        /// pavement, its back to a wall.</summary>
        static Vector3? BesideWall(Vector2 xz, Vector2 half, float maxR)
        {
            for (float r = 0f; r <= maxR; r += 1.5f)
            {
                int steps = r == 0f ? 1 : Mathf.CeilToInt(2f * Mathf.PI * r / 1.5f);
                Vector3? best = null; float bestWall = float.MaxValue;
                for (int i = 0; i < steps; i++)
                {
                    float a = i * Mathf.PI * 2f / steps;
                    var g = FreeGround(xz + new Vector2(Mathf.Cos(a), Mathf.Sin(a)) * r, half, 0f);
                    if (!g.HasValue) continue;
                    float w = WallDistance(g.Value, 3f);
                    if (w < bestWall) { bestWall = w; best = g; }
                }
                if (best.HasValue) return best;
            }
            return null;
        }

        /// <summary>How far the nearest building front is (a tall, upright surface at body height), or MaxValue beyond 'max'.</summary>
        static float WallDistance(Vector3 g, float max)
        {
            float best = float.MaxValue;
            for (int k = 0; k < 16; k++)
            {
                float a = k * Mathf.PI / 8f;
                if (Physics.Raycast(g + Vector3.up * 1.2f, new Vector3(Mathf.Cos(a), 0f, Mathf.Sin(a)), out var w, max, ~0, QueryTriggerInteraction.Ignore)
                    && Mathf.Abs(w.normal.y) < 0.2f && w.collider.bounds.size.y > 4f)
                    best = Mathf.Min(best, w.distance);
            }
            return best;
        }

        /// <summary>A frame standing on g with its back to the nearest building front (+Z faces the street), depth metres off the wall.</summary>
        static Transform AgainstWallFrame(string name, Transform parent, Vector3 g, float depth)
        {
            var t = new GameObject(name).transform;
            t.SetParent(parent, false);
            RaycastHit best = default; bool found = false; float bestD = 9f;
            for (int k = 0; k < 16; k++)
            {
                float a = k * Mathf.PI / 8f;
                if (Physics.Raycast(g + Vector3.up * 1.2f, new Vector3(Mathf.Cos(a), 0f, Mathf.Sin(a)), out var w, bestD, ~0, QueryTriggerInteraction.Ignore)
                    && Mathf.Abs(w.normal.y) < 0.2f && w.collider.bounds.size.y > 4f)
                { best = w; bestD = w.distance; found = true; }
            }
            if (found)
            {
                var n = Flat(best.normal).normalized;
                t.SetPositionAndRotation(GroundAt(new Vector3(best.point.x, g.y, best.point.z) + n * depth), Quaternion.LookRotation(n));
            }
            else t.SetPositionAndRotation(g, Quaternion.identity);
            return t;
        }

        /// <summary>The nearest open street spot to p (open sky, flat, nothing in the way), else the ground under p.</summary>
        static Vector3 Open(Vector3 p, float radius = 8f) =>
            FreeGround(new Vector2(p.x, p.z), new Vector2(0.35f, 0.35f), radius) ?? GroundAt(p);

        /// <summary>Like FreeGround, for places that are not at street level 0 (the campus): a flat, clear spot whose ground
        /// is within 0.25 m of baseY.</summary>
        static Vector3 OpenNear(Vector3 near, float baseY, Vector2 half, float maxRadius)
        {
            bool Down(float x, float z, out RaycastHit h) =>
                Physics.Raycast(new Vector3(x, baseY + 60f, z), Vector3.down, out h, 120f, ~0, QueryTriggerInteraction.Ignore);
            for (float radius = 0f; radius <= maxRadius; radius += 0.75f)
            {
                int steps = radius == 0f ? 1 : Mathf.CeilToInt(radius * 3f);
                for (int i = 0; i < steps; i++)
                {
                    float a = i * Mathf.PI * 2f / steps;
                    float x = near.x + Mathf.Cos(a) * radius, z = near.z + Mathf.Sin(a) * radius;
                    if (!Down(x, z, out var hit) || Mathf.Abs(hit.point.y - baseY) > 0.25f || hit.normal.y < 0.95f) continue;
                    var box = new Vector3(half.x + 0.1f, 0.9f, half.y + 0.1f);
                    if (Physics.CheckBox(new Vector3(x, hit.point.y + 1.2f, z), box, Quaternion.identity, ~0, QueryTriggerInteraction.Ignore)) continue;
                    return hit.point;
                }
            }
            return Down(near.x, near.z, out var g) ? g.point : new Vector3(near.x, baseY, near.z);
        }

        static bool StreetLevel(Vector3 p, out float y)
        {
            y = 0f;
            if (!Physics.Raycast(new Vector3(p.x, 600f, p.z), Vector3.down, out var h, 1200f, ~0, QueryTriggerInteraction.Ignore) || h.point.y > 1.5f) return false;
            y = h.point.y; return true;
        }

        /// <summary>The ground right under p (street level when possible).</summary>
        static Vector3 GroundAt(Vector3 p)
        {
            if (Physics.Raycast(new Vector3(p.x, p.y + 3f, p.z), Vector3.down, out var h, 30f, ~0, QueryTriggerInteraction.Ignore)) return h.point;
            return StreetLevel(p, out float y) ? new Vector3(p.x, y, p.z) : p;
        }

        static Vector3 Flat(Vector3 v) { v.y = 0f; return v; }
        static Vector3 Mid((Vector3 a, Vector3 b) c) => (c.a + c.b) * 0.5f;
        static float Yaw(Vector3 dir) { dir.y = 0f; return dir.sqrMagnitude < 1e-4f ? 0f : Mathf.Atan2(dir.x, dir.z) * Mathf.Rad2Deg; }
    }
}
