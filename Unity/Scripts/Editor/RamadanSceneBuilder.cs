using System.Collections.Generic;
using System.Linq;
using HeroesOfEgypt.Core;
using HeroesOfEgypt.Gameplay;
using HeroesOfEgypt.Missions;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Seasons;
using UnityEditor;
using UnityEditor.Animations;
using UnityEditor.SceneManagement;
using HeroesOfEgypt.AI;
using HeroesOfEgypt.World;
using Unity.AI.Navigation;
using UnityEngine;
using UnityEngine.AI;
using UnityEngine.InputSystem;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using UnityEngine.SceneManagement;

namespace HeroesOfEgypt.EditorTools
{
    /// <summary>
    /// Menu: Heroes of Egypt > Build Ramadan Nights Test Scene.
    /// Builds a playable test scene from what is already in the project: the real-OSM greybox map of
    /// Downtown + Islamic Cairo, Zain and Nour (Quaternius stand-in characters) in split-screen,
    /// the game clock / Ramadan season / city rhythm, decorations, a sunset sky and Iftar Rush.
    /// Safe to run again: it rebuilds the scene and the generated prefabs.
    /// </summary>
    public static class RamadanSceneBuilder
    {
        internal const string Root = "Assets/_Project";
        const string ScenePath = Root + "/Scenes/RamadanNights_Test.unity";
        internal const string GenDir = Root + "/Generated";
        const string MapGlb = Root + "/Maps/IslamicCairo/Greybox/CollegeMap_Downtown_IslamicCairo.glb";
        const string InputAsset = Root + "/Input/HeroControls.inputactions";
        const string ZainModel = Root + "/ThirdParty/Quaternius/UltimateModularMen/Animated/Casual_Hoodie.fbx";
        const string NourModel = Root + "/ThirdParty/Quaternius/UltimateModularWomen/Animated/Casual.fbx";
        const string SkyHdr = Root + "/ThirdParty/PolyHaven/HDRIs/qwantani_dusk_2_puresky_2k.hdr";
        internal const string Deco = Root + "/Seasons/Ramadan/Decorations";
        const string TaxiFbx = Root + "/ThirdParty/Kenney/CarKit/taxi.fbx";

        // Same origin as Tools/osm_to_layout.py (Blender x = east, y = north -> Unity x = east, z = north)
        const double OriginLat = 30.0480, OriginLon = 31.2520;
        static readonly double MPerDegLat = 110540.0;
        static readonly double MPerDegLon = 111320.0 * System.Math.Cos(OriginLat * System.Math.PI / 180.0);

        internal static Vector2 LatLon(double lat, double lon) =>
            new Vector2((float)((lon - OriginLon) * MPerDegLon), (float)((lat - OriginLat) * MPerDegLat));

        /// <summary>
        /// Switch the project to URP (the package was installed but no pipeline asset was assigned, so URP materials
        /// showed magenta). Creates a URP asset tuned for a 4 GB GPU, assigns it everywhere, and re-imports the
        /// models whose materials were generated for the old built-in renderer.
        /// </summary>
        [MenuItem("Heroes of Egypt/Setup URP Rendering", priority = 2)]
        public static void SetupURP()
        {
            EnsureFolder(GenDir + "/Rendering");
            string rdPath = GenDir + "/Rendering/HoE_URP_Renderer.asset";
            string pPath = GenDir + "/Rendering/HoE_URP.asset";
            var rd = AssetDatabase.LoadAssetAtPath<UniversalRendererData>(rdPath);
            if (rd == null) { rd = ScriptableObject.CreateInstance<UniversalRendererData>(); rd = Persist(rd, rdPath); }
            // Forward+: a district's pavements and roads are one big mesh each, and plain Forward lights an object with
            // at most 4 extra lights, so at night only a few street lamps made a pool of light on the ground
            if (rd.renderingMode != UnityEngine.Rendering.Universal.RenderingMode.ForwardPlus)
            {
                rd.renderingMode = UnityEngine.Rendering.Universal.RenderingMode.ForwardPlus;
                EditorUtility.SetDirty(rd);
                Debug.Log("[HoE Builder] URP renderer switched to Forward+ (every street lamp lights the street at night).");
            }
            var asset = AssetDatabase.LoadAssetAtPath<UniversalRenderPipelineAsset>(pPath);
            if (asset == null) { asset = UniversalRenderPipelineAsset.Create(rd); asset = Persist(asset, pPath); }
            asset.shadowDistance = 120f;      // modest: Quadro K2200
            asset.supportsHDR = true;         // needed for lantern bloom
            asset.msaaSampleCount = 2;
            EditorUtility.SetDirty(asset);

            bool changed = GraphicsSettings.defaultRenderPipeline != asset;
            GraphicsSettings.defaultRenderPipeline = asset;
            int current = QualitySettings.GetQualityLevel();
            for (int i = 0; i < QualitySettings.names.Length; i++)
            {
                QualitySettings.SetQualityLevel(i, false);
                if (QualitySettings.renderPipeline != asset) { QualitySettings.renderPipeline = asset; changed = true; }
            }
            QualitySettings.SetQualityLevel(current, false);
            AssetDatabase.SaveAssets();

            if (changed)
            {
                // rebuild imported materials for URP: our glTF models + the FBX characters/props the scene uses
                var paths = AssetDatabase.FindAssets("", new[] { Root })
                    .Select(AssetDatabase.GUIDToAssetPath)
                    .Where(p => p.EndsWith(".glb") || p.EndsWith(".gltf")
                             || (p.EndsWith(".fbx") && (p.Contains("/Quaternius/") || p.EndsWith("/CarKit/taxi.fbx"))))
                    .Distinct().ToList();
                AssetDatabase.StartAssetEditing();
                try { foreach (var p in paths) AssetDatabase.ImportAsset(p, ImportAssetOptions.ForceUpdate); }
                finally { AssetDatabase.StopAssetEditing(); }
                Debug.Log($"[HoE Builder] URP is now active ({pPath}); re-imported {paths.Count} models for URP.");
            }
            else Debug.Log("[HoE Builder] URP already active.");
        }

        /// <summary>Set by the capture bridge: build without the "save changes?" dialog (the scene is regenerated anyway).</summary>
        internal static bool Unattended;

        [MenuItem("Heroes of Egypt/Build Ramadan Nights Test Scene", priority = 1)]
        public static void Build()
        {
            if (!Unattended && !EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            VehicleRoots.Clear(); _roadKit = null; Unplated.Clear();
            SetupURP();
            EnsureFolder(Root + "/Scenes"); EnsureFolder(GenDir);

            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);

            // ---------- systems ----------
            var sun = new GameObject("Sun").AddComponent<Light>();
            sun.type = LightType.Directional; sun.shadows = LightShadows.Soft; sun.intensity = 1.2f;
            sun.transform.rotation = Quaternion.Euler(12f, 250f, 0f);

            var systems = new GameObject("_GameSystems");
            var clock = systems.AddComponent<GameClock>();
            Set(clock, "sunLight", sun);
            systems.AddComponent<CityRhythm>();
            var season = systems.AddComponent<SeasonManager>();
            systems.AddComponent<DebugHud>();
            var weather = systems.AddComponent<WeatherSystem>();
            weather.sun = sun;
            var cloudShader = Shader.Find("HoE/Clouds");
            if (cloudShader != null) weather.cloudMaterial = Persist(new Material(cloudShader) { name = "Clouds" }, $"{GenDir}/Materials/Clouds.mat");
            else Debug.LogWarning("[HoE Builder] HoE/Clouds shader not found: clouds are made at runtime.");

            SetupSky();
            SetupPostProcessing();

            // ---------- map ----------
            var map = InstantiateAsset(MapGlb, "Map_Downtown_IslamicCairo");
            if (map != null)
            {
                foreach (var mf in map.GetComponentsInChildren<MeshFilter>(true))
                    if (!mf.GetComponent<Collider>()) mf.gameObject.AddComponent<MeshCollider>().sharedMesh = mf.sharedMesh;
                FixMapOrientation(map);
                ApplyMapMaterials(map);
                // people may cross roads but prefer pavements (area cost set by Pedestrian); flyovers are for cars only
                foreach (var t in map.GetComponentsInChildren<Transform>(true))
                {
                    if (t.name.StartsWith("Roads")) { var m = t.gameObject.AddComponent<Unity.AI.Navigation.NavMeshModifier>(); m.overrideArea = true; m.area = HeroesOfEgypt.AI.Pedestrian.RoadArea; }
                    if (t.name.StartsWith("Bridges")) { var m = t.gameObject.AddComponent<Unity.AI.Navigation.NavMeshModifier>(); m.overrideArea = true; m.area = 1; }
                }
                PlayerSettings.insecureHttpOption = InsecureHttpOption.AlwaysAllowed;   // the NPC dialogue server runs on http://localhost
                Physics.SyncTransforms();
            }
            else Debug.LogError("[HoE Builder] Map not found: " + MapGlb);

            // ---------- real 3D buildings on the hero plots around the two squares ----------
            PlaceHeroBuildings();
            PlasterHeroBuildings();
            CoverHeroGroundFloors();
            BuildHusseinUmbrellas();
            PlaceIslamicCairoLandmarks();          // Abu al-Dahab, Al-Aqmar, Barsbay: real models at their footprints
            EnsureSignTextMaterial();

            // ---------- the rest of Cairo around the playable map: ground, Nile, Citadel, Moqattam, distant city ----------
            var skyline = new GameObject("Skyline_Landmarks").transform;
            BuildOuterCairo(skyline, map != null ? RendererBounds(map) : new Bounds(Vector3.zero, new Vector3(3200f, 10f, 1900f)));

            // ---------- SUTech at its real place on the Cairo-Ismailia Desert Road, same world ----------
            var campusCentre = PlaceCampusInWorld();

            // ---------- Midan Talaat Harb: roundabout island and the statue ----------
            BuildTalaatHarbMonument(LatLon(30.04769, 31.23861));
            // ---------- Tahrir Square: the Ramesses II obelisk and the four sphinxes ----------
            BuildTahrirGarden(LatLon(30.04440, 31.23570));
            BuildTahrirObelisk(LatLon(30.04440, 31.23570));

            // ---------- key places (real coordinates) ----------
            Vector3 talaatHarb = Ground(LatLon(30.04769, 31.23861));        // Zain's home square: where Talaat Harb St meets Kasr El Nil St
            Vector3 alHussein = Ground(LatLon(30.0478, 31.2626));           // Al-Hussein square
            var zainSpawn = Marker("Spawn_Zain (Talaat Harb Sq.)", talaatHarb + Vector3.up * 0.2f);
            var nourSpawn = Marker("Spawn_Nour", talaatHarb + new Vector3(2f, 0.2f, 0f));

            // ---------- heroes ----------
            var inputs = AssetDatabase.LoadAssetAtPath<InputActionAsset>(InputAsset);
            if (inputs == null) Debug.LogError("[HoE Builder] Input actions not found: " + InputAsset);
            HeroLookBuilder.PrepareImporter();
            WomenLookBuilder.PrepareImporter();
            var zainPrefab = BuildHeroPrefab("Zain", "زين", HeroId.Zain, "Cybersecurity, SUTech", HeroLookBuilder.ZainModelOr(ZainModel), 1.76f, inputs);
            var nourPrefab = BuildHeroPrefab("Nour", "نور", HeroId.Nour, "Computer Science & AI, SUTech", HeroLookBuilder.NourModelOr(NourModel), 1.65f, inputs);
            var join = new GameObject("_HeroJoinManager").AddComponent<HeroJoinManager>();
            join.zainPrefab = zainPrefab; join.nourPrefab = nourPrefab;
            join.zainSpawn = zainSpawn; join.nourSpawn = nourSpawn;

            // ---------- Ramadan decorations: strung wall-to-wall across the streets, like the real hara ----------
            var deco = new GameObject("Ramadan_Decorations");
            DecorateArea(deco.transform, talaatHarb, "TalaatHarb", 70f, 14);
            DecorateArea(deco.transform, alHussein, "AlHussein", 70f, 16);
            Set(season, "ramadanObjects", new Object[] { deco });

            // ---------- streets: painted kerbs, lane markings, zebra crossings, lamps along the pavements ----------
            var streets = new GameObject("Streets").transform;
            BuildStreetDetails(streets, talaatHarb, "TalaatHarb", 170f);
            BuildStreetDetails(streets, alHussein, "AlHussein", 150f);
            BuildSidewalks(streets, "TalaatHarb", talaatHarb, 260f, "Road_Footway_Downtown", talaatHarb, 13f, 23f);   // not the island, not the roundabout
            BuildSidewalks(streets, "AlHussein", alHussein, 220f, "Road_Footway", plazaRadius: 60f, plazaKey: "Plaza_Stone");   // the square is pedestrian, cream stone
            BuildStreetDecals(streets, "TalaatHarb", talaatHarb, 260f);
            BuildStreetDecals(streets, "AlHussein", alHussein, 220f);
            BuildStreetDecals(streets, "Bridge", talaatHarb, 4000f);

            // Props stand where they would in a real Cairo street: carts, stalls, crates and cafe tables on the pavement
            // with their backs to the shop fronts, cars parked along the kerb, nothing left in the middle of the road.
            var props = new GameObject("StreetProps").transform;
            var cafePrefab = BuildCafeCornerPrefab();
            if (cafePrefab != null)
            {
                PlaceCafe(cafePrefab, "Ahwa_TalaatHarb", new Vector2(talaatHarb.x + 10f, talaatHarb.z + 8f));
                PlaceCafe(cafePrefab, "Ahwa_KhanElKhalili", new Vector2(alHussein.x - 18f, alHussein.z + 6f));
            }
            var cart = PlaceAgainstWall(Root + "/Seasons/Ramadan/Food/FulCart.glb", "FulCart (Amm Sayed)", new Vector2(talaatHarb.x - 8f, talaatHarb.z + 6f), null);
            if (cart != null)
            {
                var vendor = cart.AddComponent<StreetVendor>();
                vendor.visuals = cart.transform.childCount > 0 ? cart.transform.GetChild(0).gameObject : null;
                // two plastic chairs beside the cart, for the breakfast regulars
                var cp = cart.transform.position;
                PlaceAgainstWall($"{Art}/Props/MonoblocPlasticGardenChair.glb", "PlasticChair", new Vector2(cp.x + 2.2f, cp.z), props, true, 8f, 0f)?.AddComponent<Seat>();
                PlaceAgainstWall($"{Art}/Props/MonoblocPlasticGardenChair.glb", "PlasticChair", new Vector2(cp.x + 3.0f, cp.z), props, true, 8f, 0f)?.AddComponent<Seat>();
            }
            PlaceAgainstWall($"{Art}/Props/KebabCartLOWPOLY.glb", "FoodCart (koshari)", new Vector2(talaatHarb.x - 18f, talaatHarb.z - 6f), props);
            PlaceAgainstWall($"{Art}/Props/GasBottlesSet.glb", "GasBottles", new Vector2(talaatHarb.x + 6f, talaatHarb.z + 16f), props);
            PlaceAgainstWall($"{Art}/Vehicles/Scooter_Old.glb", "Scooter (on the pavement)", new Vector2(talaatHarb.x - 4f, talaatHarb.z + 12f), props);
            // Ramadan lantern sellers at Al-Hussein
            PlaceAgainstWall($"{Art}/Ramadan/DAEBazaarRamadanLanternCartFanoos.glb", "LanternCart", new Vector2(alHussein.x - 5f, alHussein.z + 6f), props);
            PlaceAgainstWall($"{Art}/Ramadan/ArabianLanternSeller.glb", "LanternSeller", new Vector2(alHussein.x + 9f, alHussein.z + 6f), props);
            PlaceAgainstWall($"{Art}/Props/LowPolyFruitBoxAssets.glb", "FruitBoxes", new Vector2(alHussein.x - 14f, alHussein.z - 4f), props);
            PlaceAgainstWall($"{Art}/Props/FruitBox.glb", "FruitStall", new Vector2(alHussein.x - 17f, alHussein.z + 2f), props);

            // ---------- street stalls: vegetables, tea corners, sweet potatoes, sobia, brass ----------
            BuildStreetStalls(props, talaatHarb, alHussein);

            // ---------- open shop fronts on the ground floors (real places where OpenStreetMap has them) ----------
            var shops = new GameObject("ShopFronts").transform;
            PlaceShopfronts(shops, talaatHarb, "Downtown", 210f, 75);
            PlaceShopfronts(shops, alHussein, "Islamic", 180f, 64);
            PlaceDowntownHospital(shops, talaatHarb);
            PlaceHospital();

            // parked cars along the kerbs of the real streets
            const string Veh = Root + "/Art/Vehicles", Kit = Root + "/ThirdParty/Kenney/CarKit";
            var parked = new GameObject("ParkedVehicles").transform;
            // the vehicles the heroes may use: Zain volunteers as a paramedic (the ambulance), and his family's car
            var ambulanceCar = MakeDrivable(ParkAlongKerb($"{Veh}/Ambulance.glb", "Ambulance (Zain - Civil Defence)", talaatHarb, "TalaatHarb", parked),
                         $"{Veh}/Ambulance.glb", "the ambulance", 19f, 2);
            MakeDrivable(ParkAlongKerb($"{Veh}/2024VolkswagenJetta.glb", "Zain's family car", talaatHarb + new Vector3(-8f, 0f, 16f), "TalaatHarb", parked),
                         $"{Veh}/2024VolkswagenJetta.glb", "Zain's family car", 17f, 3);
            ParkAlongKerb($"{Veh}/Taxi_Lada.glb", "Taxi (black & white)", talaatHarb + new Vector3(20f, 0f, -10f), "TalaatHarb", parked, 4.2f);
            ParkAlongKerb($"{Veh}/Microbus_ToyotaHiace.glb", "Microbus", talaatHarb + new Vector3(-25f, 0f, 5f), "TalaatHarb", parked, 5.0f);
            RandomCarPaint(ParkAlongKerb($"{Veh}/HyundaiKona2024.glb", "Parked SUV", talaatHarb + new Vector3(10f, 0f, 30f), "TalaatHarb", parked), $"{Veh}/HyundaiKona2024.glb", new System.Random(7));
            ParkAlongKerb($"{Veh}/OldWagon_1970s.glb", "Parked old estate", talaatHarb + new Vector3(-30f, 0f, 22f), "TalaatHarb", parked);
            ParkAlongKerb($"{Veh}/Taxi_Lada.glb", "Taxi (black & white)", talaatHarb + new Vector3(-15f, 0f, -30f), "TalaatHarb", parked, 4.2f);
            ParkAlongKerb($"{Veh}/2026ChevroletSparkEUV.glb", "Parked hatchback", talaatHarb + new Vector3(35f, 0f, 15f), "TalaatHarb", parked);
            ParkAlongKerb($"{Veh}/TukTuk.glb", "TukTuk", alHussein + new Vector3(6f, 0f, -12f), "AlHussein", parked, 2.7f);
            ParkAlongKerb($"{Veh}/Scooter_Delivery.glb", "Delivery scooter", alHussein + new Vector3(-10f, 0f, 10f), "AlHussein", parked);   // (the tricycle had a sushi-shop box)
            ParkAlongKerb($"{Veh}/Taxi_Lada.glb", "Taxi (black & white)", alHussein + new Vector3(-30f, 0f, -20f), "AlHussein", parked, 4.2f);
            // no parked car right in front of or behind the heroes' own vehicles: a solid box round each keeps the
            // kerb clear while the parking fills up, then goes
            var keepClear = new List<GameObject>();
            foreach (var own in parked.GetComponentsInChildren<DrivableCar>())
            {
                var ob = RendererBounds(own.gameObject);
                var box = new GameObject("KeepClear (" + own.name + ")").AddComponent<BoxCollider>();
                box.transform.position = ob.center;
                box.size = new Vector3(ob.size.x + 13f, ob.size.y, ob.size.z + 13f);
                keepClear.Add(box.gameObject);
            }
            Physics.SyncTransforms();
            FillParking(talaatHarb, "TalaatHarb", parked, 34, 150f, 101);
            FillParking(alHussein, "AlHussein", parked, 24, 130f, 202);
            foreach (var k in keepClear) Object.DestroyImmediate(k);
            Physics.SyncTransforms();

            foreach (var (centre, label) in new[] { (talaatHarb, "TalaatHarb"), (alHussein, "AlHussein") })
            {
                var area = new GameObject("Props_" + label).transform;
                area.SetParent(props, false);
                // rooftop water tanks + AC units on facades: the Cairo skyline
                RooftopTanks(centre, area, 70f, 14);
                RooftopDishes(centre, area, 150f, 90, label);
                RooftopDetails(centre, area, 220f, label);
                FacadeACs(centre, area, 75f, 70);
                // street cats: they doze by the walls, wander about and run from the heroes (StrayCat)
                for (int i = 0; i < 6; i++)
                {
                    var cat = PlaceAgainstWall($"{Art}/Animals/AnAnimatedCat.glb", "Cat", new Vector2(centre.x + 6f - i * 13f, centre.z - 8f + (i % 3) * 11f), area, false, 15f);
                    if (cat) cat.AddComponent<StrayCat>();
                }
            }

            // spawns last, on a clear spot now that everything else is placed
            zainSpawn.position = (FreeGround(new Vector2(talaatHarb.x, talaatHarb.z), new Vector2(0.6f, 0.6f), 25f) ?? talaatHarb) + Vector3.up * 0.15f;
            nourSpawn.position = (FreeGround(new Vector2(zainSpawn.position.x + 2.5f, zainSpawn.position.z), new Vector2(0.6f, 0.6f), 25f) ?? talaatHarb) + Vector3.up * 0.15f;

            // ---------- roadside: billboards, gantry signs, street plates, palm cell towers, gas stations ----------
            BuildRoadside(talaatHarb, alHussein);

            // ---------- a living city: walkable ground, people, traffic ----------
            BuildSatelliteTrees();
            // Talaat Harb, Al-Hussein and every street between them in ONE walkable map (separate maps do not join): the
            // ambulance calls once drove patients from Downtown to Al-Hussein University Hospital (2.7 km), Iftar Rush runs from
            // Hagga Samira's kitchen (x -318) along Al-Azhar Street to the square - without one map the route trail
            // stopped at the edge of a district and the roadworks detour could not be found
            {
                float x0 = Mathf.Min(talaatHarb.x, alHussein.x) - 270f, x1 = Mathf.Max(1300f, alHussein.x + 280f);
                float z0 = Mathf.Min(Mathf.Min(talaatHarb.z, alHussein.z) - 270f, -275f), z1 = Mathf.Max(Mathf.Max(talaatHarb.z, alHussein.z) + 270f, 425f);
                BakeNavMesh(new Vector3((x0 + x1) * 0.5f, talaatHarb.y, (z0 + z1) * 0.5f), "Downtown", new Vector2(x1 - x0, z1 - z0));
                foreach (var old in new[] { "TalaatHarb", "AlHussein" })                 // the old per-district maps
                    foreach (var suffix in new[] { "", "_Car" })
                    {
                        string p = $"{GenDir}/NavMesh_{old}{suffix}.asset";
                        if (AssetDatabase.LoadAssetAtPath<Object>(p) != null) AssetDatabase.DeleteAsset(p);
                    }
            }
            var people = BuildPedestrianPrefabs();
            // The RenderPeople scans play the Quaternius clips through humanoid retargeting and walk crouched and oddly,
            // so the walking crowds use the Quaternius people only (PeopleBuilder.BuildRenderPeoplePrefabs is kept for later).
            AddCrowd("Crowd_TalaatHarb", talaatHarb, people, 30, 75f, 11,
                     "Downtown Cairo, Talaat Harb Square with the statue of Talaat Harb, a Ramadan evening shortly before Iftar.");
            AddCrowd("Crowd_AlHussein", alHussein, people, 34, 70f, 22,
                     "Al-Hussein Square by Al-Hussein Mosque and Khan el-Khalili, Islamic Cairo, a Ramadan evening shortly before Iftar.");
            BuildTraffic(LatLon(30.04769, 31.23861));
            BuildAmbulanceCalls(ambulanceCar, people, talaatHarb, alHussein);
            // SUTech: students on campus, the bus stops at both ends of the desert road
            BakeNavMesh(campusCentre, "SUTech");
            var campusCrowd = new GameObject("Crowd_SUTech");
            campusCrowd.transform.position = campusCentre;
            var cc = campusCrowd.AddComponent<CrowdSpawner>();
            cc.prefabs = people.Where(p => p.name != "M_Farmer").ToArray();      // students and staff dress for university
            cc.count = 24; cc.radius = 36f; cc.seed = 33; cc.campus = true;
            cc.placeContext = "SUTech (ElSewedy University of Technology) campus on the Cairo-Ismailia road, a weekday morning.";
            var stopDowntown = BuildBusStop("BusStop_Downtown", Ground(new Vector2(talaatHarb.x - 30f, talaatHarb.z - 45f)), "SUTech Bus  -  Cairo-Ismailia Road", "TalaatHarb");
            var stopCampus = BuildBusStop("BusStop_SUTech", Ground(new Vector2(campusCentre.x + 14f, campusCentre.z + CampusGateZ + 6f)), "SUTech Bus  -  Downtown / Tahrir", null);
            LinkBusStops(stopDowntown, stopCampus);
            ParkOnCampus(stopCampus, people.Length > 0 ? 8 : 8);

            // ---------- names on the full map (M) ----------
            AddMapLabels(talaatHarb, alHussein, campusCentre);

            // ---------- good deeds around the story: people who need a hand, hidden lanterns ----------
            BuildGoodDeeds(people, talaatHarb, alHussein, campusCentre);
            BuildLanternHunt(talaatHarb, alHussein, campusCentre);

            // ---------- helipads, helicopters and Cairo International Airport ----------
            BuildAviation(talaatHarb, alHussein, campusCentre);
            BuildNileBoats();
            // The walkable map again, now out to the Nile: Eid Eve drives from Al-Azhar Street to the Nile Jet Cars dock and
            // Yassin waits on its pontoon, but the map above stopped ~450 m short of the river, so the route trail had
            // nothing to follow and the pontoon had no walking route. The first bake stays for everything placed before
            // the dock existed; this one (the same streets plus the Corniche, the dock ramp and the pontoon) replaces it.
            if (NileDockSpot(out var dockBank, out _))
            {
                float x0 = Mathf.Min(Mathf.Min(talaatHarb.x, alHussein.x) - 270f, dockBank.x - 90f), x1 = Mathf.Max(1300f, alHussein.x + 280f);
                float z0 = Mathf.Min(Mathf.Min(Mathf.Min(talaatHarb.z, alHussein.z) - 270f, -275f), dockBank.z - 120f);
                float z1 = Mathf.Max(Mathf.Max(Mathf.Max(talaatHarb.z, alHussein.z) + 270f, 425f), dockBank.z + 120f);
                var firstBake = GameObject.Find("NavMesh_Downtown");
                if (firstBake) Object.DestroyImmediate(firstBake);
                Physics.SyncTransforms();
                BakeNavMesh(new Vector3((x0 + x1) * 0.5f, talaatHarb.y, (z0 + z1) * 0.5f), "Downtown", new Vector2(x1 - x0, z1 - z0));
            }

            // ---------- Iftar Rush along Al-Azhar Street ----------
            var missionGo = new GameObject("Mission_IftarRush");
            var rush = missionGo.AddComponent<IftarRushMission>();
            rush.missionId = "iftar_rush"; rush.title = "Iftar Rush"; rush.titleArabic = "سباق الإفطار";
            rush.briefing = "Deliver hot Iftar meals to every family before the Maghrib Adhan.";
            rush.district = "Islamic Cairo"; rush.reputationReward = 80;
            var stops = new (string en, string ar, double lat, double lon)[]
            {
                ("Family El-Masry", "عيلة المصري", 30.0504, 31.2497),
                ("Family Abdel-Fattah", "عيلة عبد الفتاح", 30.0491, 31.2555),
                ("Family Girgis", "عيلة جرجس", 30.0476, 31.2610),
            };
            rush.deliveries = stops.Select(s => BuildDeliveryPoint(missionGo.transform, s.en, s.ar, Ground(LatLon(s.lat, s.lon)))).ToArray();

            // ---------- the story: chapters, characters, missions (Scripts/Editor/StoryBuilder.cs) ----------
            StoryBuilder.AddRamadanStory();
            StoryBuilder.AddCampusStory();

            // ---------- make sure every material can draw in URP (no magenta) ----------
            FixMaterialsForURP(scene);

            // ---------- save ----------
            EditorSceneManager.SaveScene(scene, ScenePath);
            var list = EditorBuildSettings.scenes.Where(s => s.path != ScenePath).ToList();
            list.Insert(0, new EditorBuildSettingsScene(ScenePath, true));
            EditorBuildSettings.scenes = list.ToArray();
            UiBuilder.EnsureBuildSettings(false);                               // the main menu stays first
            try { HeroLookBuilder.RenderPortraits(); }                          // the title screen's "Choose your hero" pictures
            catch (System.Exception e) { Debug.LogWarning("[HoE Builder] Hero portraits: " + e.Message); }

            Selection.activeGameObject = zainSpawn.gameObject;
            SceneView.lastActiveSceneView?.FrameSelected();
            Debug.Log("[HoE Builder] Done: " + ScenePath + ". Press Play. Keyboard/mouse = Zain; plug in or press A on a gamepad for Nour. " +
                      "F1 debug overlay, F3 = 30 min before Maghrib, F5 = start Iftar Rush.");
        }

        // ================= helpers =================

        static GameObject BuildHeroPrefab(string name, string arabic, HeroId id, string programme, string modelPath,
                                          float height, InputActionAsset inputs)
        {
            var root = new GameObject(name);
            var cc = root.AddComponent<CharacterController>();
            cc.height = 1.8f; cc.center = new Vector3(0f, 0.9f, 0f); cc.radius = 0.3f; cc.skinWidth = 0.05f; cc.stepOffset = 0.4f;
            var pi = root.AddComponent<PlayerInput>();
            pi.actions = inputs; pi.defaultActionMap = "Hero";
            var stats = root.AddComponent<HeroStats>();
            stats.hero = id; stats.displayName = name; stats.displayNameArabic = arabic; stats.programme = programme;
            var ctrl = root.AddComponent<HeroController>();
            root.AddComponent<SitPose>();                                       // legs bend when sitting on a chair

            // visual model (Quaternius stand-in) with a simple idle/walk/run animator
            var model = InstantiateAsset(modelPath, name + "_Model");
            if (model != null)
            {
                model.transform.SetParent(root.transform, false);
                FitHeight(model, height);
                var anim = model.GetComponentInChildren<Animator>();
                if (anim == null) anim = model.AddComponent<Animator>();
                anim.applyRootMotion = false;
                anim.runtimeAnimatorController = BuildLocomotionController(modelPath, name);
                ctrl.animator = anim;
                if (id == HeroId.Nour && modelPath == HeroLookBuilder.NourHijabiModel) { HeroLookBuilder.DressNour(model); HeroLookBuilder.AddNourFormal(model); }
                if (id == HeroId.Zain && modelPath == HeroLookBuilder.ZainHeroModel) { HeroLookBuilder.AddZainSuit(model); HeroLookBuilder.DressZain(model); }
            }
            else
            {
                Debug.LogWarning($"[HoE Builder] {modelPath} not found, using a capsule for {name}.");
                var cap = GameObject.CreatePrimitive(PrimitiveType.Capsule);
                Object.DestroyImmediate(cap.GetComponent<Collider>());
                cap.transform.SetParent(root.transform, false); cap.transform.localPosition = Vector3.up * 0.9f;
            }

            // own split-screen camera
            var camGo = new GameObject(name + "_Camera");
            camGo.transform.SetParent(root.transform, false);
            camGo.transform.localPosition = new Vector3(0f, 2.2f, -4.5f);
            var cam = camGo.AddComponent<Camera>();
            cam.nearClipPlane = 0.1f; cam.farClipPlane = 5000f; cam.fieldOfView = 60f;
            camGo.AddComponent<AudioListener>();
            cam.GetUniversalAdditionalCameraData().renderPostProcessing = true;
            var tpc = camGo.AddComponent<ThirdPersonCamera>();
            tpc.target = root.transform; tpc.input = pi;
            ctrl.cameraTransform = camGo.transform;

            string path = $"{GenDir}/Hero_{name}.prefab";
            var prefab = PrefabUtility.SaveAsPrefabAsset(root, path);
            Object.DestroyImmediate(root);
            return prefab;
        }

        /// <summary>
        /// Save a generated asset at path, replacing what is there. If Windows will not let Unity delete the old file
        /// (it happens now and then), the existing asset is updated in place instead and returned, so the build goes on.
        /// Always use the returned object.
        /// </summary>
        internal static T Persist<T>(T obj, string path) where T : Object
        {
            var existing = AssetDatabase.LoadAssetAtPath<T>(path);
            if (existing == null) { AssetDatabase.CreateAsset(obj, path); return obj; }
            if (existing == obj) return obj;
            // update the asset that is there (keeps its GUID, so nothing that points at it breaks; and avoids deleting
            // files, which Windows sometimes refuses while another process is reading them)
            if (existing is Mesh em) em.Clear();
            EditorUtility.CopySerialized(obj, existing);
            existing.name = System.IO.Path.GetFileNameWithoutExtension(path);
            EditorUtility.SetDirty(existing);
            return existing;
        }

        /// <summary>A new, empty animator controller at path. If the old file cannot be deleted (Windows sometimes holds a
        /// just-written file for a moment), the existing controller is emptied and reused instead of failing the build.</summary>
        internal static AnimatorController FreshController(string path)
        {
            if (AssetDatabase.LoadAssetAtPath<Object>(path) == null || AssetDatabase.DeleteAsset(path))
                return AnimatorController.CreateAnimatorControllerAtPath(path);
            var ctrl = AssetDatabase.LoadAssetAtPath<AnimatorController>(path);
            if (ctrl == null) return AnimatorController.CreateAnimatorControllerAtPath(path.Replace(".controller", "_2.controller"));
            foreach (var p in ctrl.parameters) ctrl.RemoveParameter(p);
            while (ctrl.layers.Length > 0) ctrl.RemoveLayer(0);
            foreach (var o in AssetDatabase.LoadAllAssetsAtPath(path))
                if (o is BlendTree || o is AnimatorStateMachine || o is AnimatorState || o is AnimatorStateTransition) AssetDatabase.RemoveObjectFromAsset(o);
            ctrl.AddLayer("Base Layer");
            Debug.LogWarning($"[HoE Builder] {path} was locked; rebuilt it in place.");
            return ctrl;
        }

        internal static AnimatorController BuildLocomotionController(string modelPath, string heroName)
        {
            // make idle / walk / run loop
            if (AssetImporter.GetAtPath(modelPath) is ModelImporter mi)
            {
                var clips = mi.clipAnimations.Length > 0 ? mi.clipAnimations : mi.defaultClipAnimations;
                bool changed = false;
                foreach (var c in clips)
                {
                    string n = c.name.ToLowerInvariant();
                    bool loop = n.Contains("idle") || n.Contains("walk") || n.Contains("run");
                    if (loop && !c.loopTime) { c.loopTime = true; changed = true; }
                }
                if (changed) { mi.clipAnimations = clips; mi.SaveAndReimport(); }
            }
            var all = AssetDatabase.LoadAllAssetsAtPath(modelPath).OfType<AnimationClip>()
                                   .Where(c => !c.name.StartsWith("__preview__")).ToList();
            AnimationClip Pick(params string[] keys) =>
                keys.Select(k => all.FirstOrDefault(c => c.name.ToLowerInvariant().Contains(k))).FirstOrDefault(c => c != null);
            var idle = Pick("idle"); var walk = Pick("walk"); var run = Pick("run", "jog");

            string path = $"{GenDir}/Locomotion_{heroName}.controller";
            var ctrl = FreshController(path);
            ctrl.AddParameter("Speed", AnimatorControllerParameterType.Float);
            ctrl.AddParameter("Grounded", AnimatorControllerParameterType.Bool);
            if (idle == null && walk == null && run == null)
            {
                Debug.LogWarning($"[HoE Builder] No idle/walk/run clips found in {modelPath}. Clips: {string.Join(", ", all.Select(c => c.name))}");
                return ctrl;
            }
            ctrl.CreateBlendTreeInController("Locomotion", out BlendTree tree, 0);
            tree.blendParameter = "Speed";
            tree.useAutomaticThresholds = false;
            if (idle) tree.AddChild(idle, 0f);
            if (walk) tree.AddChild(walk, 2.2f);
            if (run) { tree.AddChild(run, 4.5f); tree.AddChild(run, 7f); }
            // a wave that people play when greeting (trigger "Wave"), then back to walking/standing
            var wave = Pick("wave");
            ctrl.AddParameter("Wave", AnimatorControllerParameterType.Trigger);
            if (wave != null)
            {
                var sm = ctrl.layers[0].stateMachine;
                var loco = sm.defaultState;
                var ws = sm.AddState("Wave");
                ws.motion = wave;
                var tin = loco.AddTransition(ws); tin.AddCondition(AnimatorConditionMode.If, 0f, "Wave"); tin.hasExitTime = false; tin.duration = 0.15f;
                var tout = ws.AddTransition(loco); tout.hasExitTime = true; tout.exitTime = 0.9f; tout.duration = 0.2f;
            }
            Debug.Log($"[HoE Builder] {heroName} animations: idle={idle?.name}, walk={walk?.name}, run={run?.name}");
            return ctrl;
        }

        static DeliveryPoint BuildDeliveryPoint(Transform parent, string family, string arabic, Vector3 pos)
        {
            var go = new GameObject("Delivery_" + family.Replace(' ', '_'));
            go.transform.SetParent(parent, false);
            go.transform.position = pos;
            var box = go.AddComponent<BoxCollider>();
            box.isTrigger = true; box.size = new Vector3(4f, 4f, 4f); box.center = new Vector3(0f, 2f, 0f);
            var dp = go.AddComponent<DeliveryPoint>();
            dp.familyName = family; dp.familyNameArabic = arabic;

            var marker = new GameObject("Marker");
            marker.transform.SetParent(go.transform, false);
            var lantern = InstantiateAsset(Deco + "/Lanterns/Fanous_Small.glb", "Lantern");
            if (lantern != null)
            {
                lantern.transform.SetParent(marker.transform, false);
                lantern.transform.localPosition = new Vector3(0f, 3f, 0f);
                lantern.transform.localScale = Vector3.one * 3f;
            }
            AddLight(marker.transform, new Vector3(0f, 3.5f, 0f), new Color(1f, 0.75f, 0.4f), 10f, 3f);
            marker.SetActive(false);
            dp.marker = marker;
            return dp;
        }

        /// <summary>
        /// Ramadan decorations the way a real Cairo street has them: garlands, bunting and string lights tied from one
        /// facade to the facing one across the street (found by raycasting the buildings), lanterns hanging from the
        /// cables, a crescent over the longest street, khayamiya banners flat on walls, and a giant fanous on a plinth
        /// in the middle of the square.
        /// </summary>
        static void DecorateArea(Transform parent, Vector3 center, string label, float radius, int maxSpans)
        {
            var root = new GameObject("Deco_" + label).transform;
            root.SetParent(parent, false);
            var rnd = new System.Random(Mathf.RoundToInt(center.x * 3f + center.z * 7f));
            string[] strands =
            {
                "StringLights/StringLights_10m.glb", "Bunting/TriangleBunting_10m.glb", "Garlands/FoilFringeGarland_8m_GoldRed.glb",
                "Bunting/TriangleBunting_10m.glb", "StringLights/IcicleLightCurtain_10m.glb", "Garlands/FoilFringeGarland_8m_Gold.glb",
            };

            // 1) find street crossings: open sky above, a wall on both sides 5-20 m apart
            var spans = new List<(Vector3 a, Vector3 b)>();
            for (int tries = 0; tries < 800 && spans.Count < maxSpans; tries++)
            {
                float ang = (float)(rnd.NextDouble() * Mathf.PI * 2), r = Mathf.Sqrt((float)rnd.NextDouble()) * radius;
                var p = new Vector2(center.x + Mathf.Cos(ang) * r, center.z + Mathf.Sin(ang) * r);
                if (!GroundRay(p.x, p.y, out var g) || g.point.y > 1.5f) continue;
                var o = new Vector3(p.x, g.point.y + 6.2f + (float)rnd.NextDouble() * 1.6f, p.y);
                if (!TryCrossing(o, out var a, out var b)) continue;
                var mid = (a + b) / 2f;
                if (spans.Any(s => Vector3.Distance((s.a + s.b) / 2f, mid) < 6f)) continue;
                spans.Add((a, b));
            }

            // 2) cables, with lanterns and lights hanging from them
            int longest = spans.Count == 0 ? -1 : spans.IndexOf(spans.OrderByDescending(s => Vector3.Distance(s.a, s.b)).First());
            for (int i = 0; i < spans.Count; i++)
            {
                var (a, b) = spans[i];
                var mid = (a + b) / 2f;
                var strand = SpanStrand(strands[i % strands.Length], "Cable_" + i, a, b, root);
                float yaw = strand != null ? strand.transform.eulerAngles.y : 0f;
                if (i == longest)
                    HangAt("LightShapes/CrescentStarLights_3m.glb", "CrescentStar", mid + Vector3.down * 0.5f, yaw, root);
                else if (i % 3 == 0)
                    HangAt("Lanterns/Fanous_Medium.glb", "Fanous_Medium", mid + Vector3.down * 0.55f, yaw, root);
                if (i % 2 == 0) AddLight(root, mid + Vector3.down * 1.4f - root.position, new Color(1f, 0.65f, 0.3f), 11f, 2.2f);
            }

            // 3) khayamiya banners flat on facades at first-floor height
            int banners = 0;
            for (int tries = 0; tries < 300 && banners < 4; tries++)
            {
                float ang = (float)(rnd.NextDouble() * Mathf.PI * 2), r = Mathf.Sqrt((float)rnd.NextDouble()) * radius;
                var p = new Vector2(center.x + Mathf.Cos(ang) * r, center.z + Mathf.Sin(ang) * r);
                if (!GroundRay(p.x, p.y, out var g) || g.point.y > 1.5f) continue;
                float dirA = (float)(rnd.NextDouble() * Mathf.PI * 2);
                var o = new Vector3(p.x, g.point.y + 4.6f, p.y);
                if (!Physics.Raycast(o, new Vector3(Mathf.Cos(dirA), 0f, Mathf.Sin(dirA)), out var w, 12f, ~0, QueryTriggerInteraction.Ignore)) continue;
                if (Mathf.Abs(w.normal.y) > 0.15f) continue;
                var n = new Vector3(w.normal.x, 0f, w.normal.z).normalized;
                var side = Vector3.Cross(Vector3.up, n);
                // the wall must continue 1.6 m to both sides (the banner is 3 m wide), not a corner or a pipe
                bool flat = true;
                foreach (float s in new[] { -1.6f, 1.6f })
                    if (!Physics.Raycast(w.point + n * 0.5f + side * s, -n, out var w2, 1.2f, ~0, QueryTriggerInteraction.Ignore) || Vector3.Dot(w2.normal, n) < 0.9f) flat = false;
                if (!flat) continue;
                var ban = InstantiateAsset($"{Deco}/Khayamiya/KhayamiyaBanner_3m.glb", "Khayamiya");
                if (ban == null) break;
                ban.transform.SetParent(root, true);
                ban.transform.SetPositionAndRotation(w.point + n * 0.05f + Vector3.up * 0.6f, Quaternion.LookRotation(n, Vector3.up));
                if (FacingDot(ban, n) < 0f) ban.transform.rotation = Quaternion.LookRotation(-n, Vector3.up);   // show the patterned side
                banners++;
            }

            // 4) giant fanous on a stone plinth in the open middle of the square
            var spot = FreeGround(new Vector2(center.x, center.z), new Vector2(1.6f, 1.6f), 20f);
            if (spot.HasValue)
            {
                var plinth = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
                plinth.name = "Fanous_Plinth";
                plinth.transform.SetParent(root, true);
                plinth.transform.position = spot.Value + Vector3.up * 0.35f;
                plinth.transform.localScale = new Vector3(2.4f, 0.35f, 2.4f);              // 2.4 m wide, 0.7 m tall
                FlatCylinderCollider(plinth);
                var stone = MapMaterialFor("Mosque_Stone");
                var lit = Shader.Find("Universal Render Pipeline/Lit");
                if (stone.HasValue && lit != null) plinth.GetComponent<Renderer>().sharedMaterial = MakeLitMaterial(lit, "Mosque_Stone", stone.Value);
                var giant = InstantiateAsset($"{Deco}/Lanterns/Fanous_Giant.glb", "Fanous_Giant");
                if (giant != null)
                {
                    giant.transform.SetParent(root, true);
                    giant.transform.position = spot.Value;
                    SnapBottom(giant, spot.Value.y + 0.7f);
                    AddLight(root, RendererBounds(giant).center - root.position, new Color(1f, 0.7f, 0.35f), 16f, 3.5f);
                }
                Physics.SyncTransforms();
            }
            Debug.Log($"[HoE Builder] Ramadan decorations at {label}: {spans.Count} street cables, {banners} khayamiya banners.");
        }

        /// <summary>Unity's cylinder primitive uses a capsule collider, which turns into a ball when the cylinder is flat.
        /// Swap it for a convex mesh collider that matches the shape.</summary>
        internal static void FlatCylinderCollider(GameObject cyl)
        {
            var cap = cyl.GetComponent<CapsuleCollider>();
            if (cap != null) Object.DestroyImmediate(cap);
            var mc = cyl.AddComponent<MeshCollider>();
            mc.sharedMesh = cyl.GetComponent<MeshFilter>().sharedMesh;
            mc.convex = true;
        }

        /// <summary>
        /// Midan Talaat Harb: a round island with a kerb and a small garden in the middle of the roundabout, and the bronze
        /// statue of Talaat Harb (founder of Banque Misr) on a tall granite pedestal. The statue is a suited figure posed
        /// in its idle stance and frozen, with a bronze material.
        /// </summary>
        static void BuildTalaatHarbMonument(Vector2 centreXZ)
        {
            var lit = Shader.Find("Universal Render Pipeline/Lit");
            if (lit == null) return;
            Material Mat(string name, Color c, float smooth, float metal)
            {
                string p = $"{GenDir}/Materials/{name}.mat";
                var m = AssetDatabase.LoadAssetAtPath<Material>(p);
                if (m == null) { m = new Material(lit); m = Persist(m, p); }
                m.shader = lit; m.SetColor("_BaseColor", c); m.SetFloat("_Smoothness", smooth); m.SetFloat("_Metallic", metal);
                EditorUtility.SetDirty(m);
                return m;
            }
            float y = GroundRay(centreXZ.x, centreXZ.y, out var gh) ? Mathf.Min(gh.point.y, 0.3f) : 0f;
            var c0 = new Vector3(centreXZ.x, y, centreXZ.y);
            var root = new GameObject("TalaatHarb_Monument").transform;
            root.position = c0;

            GameObject Part(PrimitiveType t, string name, Vector3 local, Vector3 scale, Material m)
            {
                var g = GameObject.CreatePrimitive(t);
                g.name = name; g.transform.SetParent(root, false);
                g.transform.localPosition = local; g.transform.localScale = scale;
                g.GetComponent<Renderer>().sharedMaterial = m;
                if (t == PrimitiveType.Cylinder) FlatCylinderCollider(g);
                return g;
            }
            // as in the real square (reference photo): a small paved island with a black-and-white painted kerb,
            // green cast-iron bollards linked by chains, and a tall white marble pedestal with the inscription panels
            var kerbBlack = Mat("Kerb_Black", new Color(0.06f, 0.06f, 0.06f), 0.25f, 0f);
            var kerbWhite = Mat("Kerb_White", new Color(0.85f, 0.85f, 0.82f), 0.25f, 0f);
            var paving = Tex("Road_Pedestrian", "Monument_Paving", lit);
            var marble = Mat("Monument_Marble", new Color(0.8f, 0.75f, 0.66f), 0.45f, 0f);
            var bronze = Mat("Monument_Bronze", new Color(0.2f, 0.17f, 0.14f), 0.55f, 0.9f);
            var green = Mat("Monument_BollardGreen", new Color(0.1f, 0.42f, 0.25f), 0.5f, 0.2f);
            var chain = Mat("Monument_Chain", new Color(0.12f, 0.3f, 0.2f), 0.4f, 0.6f);
            const float IslandR = 6.5f;
            Part(PrimitiveType.Cylinder, "Island_Paving", new Vector3(0f, 0.2f, 0f), new Vector3(IslandR * 2f - 0.5f, 0.1f, IslandR * 2f - 0.5f), paving);
            for (int k = 0; k < 32; k++)                                                     // painted kerb blocks
            {
                float a = k * Mathf.PI * 2f / 32f;
                var blk = Part(PrimitiveType.Cube, "Kerb", new Vector3(Mathf.Cos(a) * IslandR, 0.12f, Mathf.Sin(a) * IslandR),
                               new Vector3(0.3f, 0.24f, IslandR * 2f * Mathf.PI / 32f + 0.02f), k % 2 == 0 ? kerbBlack : kerbWhite);
                blk.transform.localRotation = Quaternion.Euler(0f, -a * Mathf.Rad2Deg, 0f);
            }
            const int Bollards = 12;
            for (int k = 0; k < Bollards; k++)                                               // green bollards and chains
            {
                float a = k * Mathf.PI * 2f / Bollards, a2 = (k + 1) * Mathf.PI * 2f / Bollards;
                var p = new Vector3(Mathf.Cos(a), 0f, Mathf.Sin(a)) * (IslandR - 0.6f);
                var q = new Vector3(Mathf.Cos(a2), 0f, Mathf.Sin(a2)) * (IslandR - 0.6f);
                Part(PrimitiveType.Cylinder, "Bollard", p + Vector3.up * 0.65f, new Vector3(0.22f, 0.45f, 0.22f), green);
                Part(PrimitiveType.Sphere, "Bollard_Top", p + Vector3.up * 1.12f, new Vector3(0.24f, 0.2f, 0.24f), green);
                var c = Part(PrimitiveType.Cube, "Chain", (p + q) * 0.5f + Vector3.up * 0.8f, new Vector3(0.04f, 0.04f, Vector3.Distance(p, q)), chain);
                c.transform.localRotation = Quaternion.LookRotation(q - p);
                Object.DestroyImmediate(c.GetComponent<Collider>());
            }
            Part(PrimitiveType.Cube, "Pedestal_Step", new Vector3(0f, 0.4f, 0f), new Vector3(3.4f, 0.3f, 3.4f), marble);
            Part(PrimitiveType.Cube, "Pedestal_Base", new Vector3(0f, 0.8f, 0f), new Vector3(2.8f, 0.5f, 2.8f), marble);
            Part(PrimitiveType.Cube, "Pedestal", new Vector3(0f, 2.65f, 0f), new Vector3(2.2f, 3.2f, 2.2f), marble);
            Part(PrimitiveType.Cube, "Pedestal_Cap", new Vector3(0f, 4.35f, 0f), new Vector3(2.6f, 0.2f, 2.6f), marble);
            Part(PrimitiveType.Cube, "Pedestal_Top", new Vector3(0f, 4.55f, 0f), new Vector3(1.6f, 0.2f, 1.6f), marble);

            const string SuitFbx = Root + "/ThirdParty/Quaternius/UltimateModularMen/Animated/Suit.fbx";
            var statue = InstantiateAsset(SuitFbx, "Statue_TalaatHarb (bronze)");
            if (statue != null)
            {
                // freeze the figure in its idle pose (otherwise it stands in a T-pose)
                var idle = AssetDatabase.LoadAllAssetsAtPath(SuitFbx).OfType<AnimationClip>()
                                        .FirstOrDefault(cl => !cl.name.StartsWith("__preview") && cl.name.ToLower().Contains("idle") && !cl.name.ToLower().Contains("gun"));
                if (idle != null) idle.SampleAnimation(statue, 0.2f);
                foreach (var an in statue.GetComponentsInChildren<Animator>()) Object.DestroyImmediate(an);
                foreach (var r in statue.GetComponentsInChildren<Renderer>())
                    r.sharedMaterials = Enumerable.Repeat(bronze, r.sharedMaterials.Length).ToArray();
                statue.transform.SetParent(root, false);
                FitHeight(statue, 2.7f);                                                    // a little larger than life, as statues are
                statue.transform.localPosition = Vector3.zero;
                statue.transform.rotation = Quaternion.Euler(0f, 145f, 0f);              // looking down Talaat Harb Street
                SnapBottom(statue, c0.y + 4.65f);
                // Talaat Harb's tarboosh: a short truncated cone on the head (the statue in the square wears one)
                var head = statue.GetComponentsInChildren<Transform>().FirstOrDefault(t => t.name == "Head");
                var top = RendererBounds(statue).max.y;
                var hat = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
                hat.name = "Tarboosh"; Object.DestroyImmediate(hat.GetComponent<Collider>());
                hat.GetComponent<Renderer>().sharedMaterial = bronze;
                hat.transform.SetParent(head != null ? head : statue.transform, true);
                var hp = head != null ? head.position : statue.transform.position;
                hat.transform.position = new Vector3(hp.x, top + 0.07f, hp.z);
                hat.transform.rotation = Quaternion.identity;
                hat.transform.localScale = Vector3.one;
                var ls = hat.transform.lossyScale;
                hat.transform.localScale = new Vector3(0.24f / ls.x, 0.09f / ls.y, 0.24f / ls.z);
            }
            // warm uplights: the statue and the yellow-lit corner buildings around the square at night
            AddLight(root, new Vector3(0f, 5.5f, 3.4f), new Color(1f, 0.82f, 0.6f), 9f, 1.4f);
            for (int k = 0; k < 4; k++)
            {
                float a = (45f + k * 90f) * Mathf.Deg2Rad;
                AddLight(root, new Vector3(Mathf.Cos(a) * 18f, 3f, Mathf.Sin(a) * 18f), new Color(1f, 0.78f, 0.45f), 26f, 3.5f);
            }
            Physics.SyncTransforms();
        }


        /// <summary>
        /// Midan El-Tahrir's centrepiece (reference photo): the Ramesses II obelisk (~19 m) on a tall pedestal over a
        /// round stepped plinth, with four sphinxes on the corners facing out, warm floodlights at night.
        /// </summary>
        static void BuildTahrirObelisk(Vector2 xz)
        {
            var lit = Shader.Find("Universal Render Pipeline/Lit");
            if (lit == null) return;
            float y = GroundRay(xz.x, xz.y, out var gh) ? Mathf.Min(gh.point.y, 0.3f) : 0f;
            var root = new GameObject("Tahrir_Obelisk").transform;
            root.position = new Vector3(xz.x, y, xz.y);
            var stoneSpec = MapMaterialFor("Mosque_Stone");
            var stone = stoneSpec.HasValue ? MakeLitMaterial(lit, "Mosque_Stone", stoneSpec.Value) : new Material(lit);
            var dark = new Material(lit) { name = "Tahrir_Granite" }; dark.SetColor("_BaseColor", new Color(0.25f, 0.22f, 0.2f));
            GameObject Part(PrimitiveType t, string n, Vector3 lp, Vector3 sc, Material m)
            {
                var g = GameObject.CreatePrimitive(t); g.name = n; g.transform.SetParent(root, false);
                g.transform.localPosition = lp; g.transform.localScale = sc; g.GetComponent<Renderer>().sharedMaterial = m;
                if (t == PrimitiveType.Cylinder) FlatCylinderCollider(g);
                return g;
            }
            Part(PrimitiveType.Cylinder, "Plinth_Lower", new Vector3(0f, 0.3f, 0f), new Vector3(22f, 0.3f, 22f), dark);
            Part(PrimitiveType.Cylinder, "Plinth_Upper", new Vector3(0f, 0.9f, 0f), new Vector3(15f, 0.3f, 15f), stone);
            Part(PrimitiveType.Cube, "Pedestal", new Vector3(0f, 3.1f, 0f), new Vector3(4.6f, 4.2f, 4.6f), stone);
            var ob = InstantiateAsset($"{Art}/AncientEgypt/Obelisk.glb", "Obelisk of Ramesses II");
            if (ob != null)
            {
                ob.transform.SetParent(root, false);
                FitHeight(ob, 19f);
                ob.transform.localPosition = Vector3.zero;
                SnapBottom(ob, root.position.y + 5.2f);
            }
            for (int k = 0; k < 4; k++)
            {
                float a = (45f + k * 90f) * Mathf.Deg2Rad;
                var dir = new Vector3(Mathf.Cos(a), 0f, Mathf.Sin(a));
                var sph = InstantiateAsset($"{Art}/AncientEgypt/SandstoneSphinxStatue.glb", "Sphinx");
                if (sph == null) break;
                sph.transform.SetParent(root, false);
                FitLength(sph, 4.2f);
                sph.transform.position = root.position + dir * 5.6f;
                sph.transform.rotation = Quaternion.LookRotation(dir) * Quaternion.Euler(0f, FrontYaw(sph), 0f);
                SnapBottom(sph, root.position.y + 1.2f);
                AddLight(root, dir * 9f + Vector3.up * 1.5f, new Color(1f, 0.8f, 0.55f), 14f, 2.5f);
            }
            AddLight(root, new Vector3(0f, 2f, 6f), new Color(1f, 0.82f, 0.6f), 26f, 4f);         // floodlight up the obelisk
            Physics.SyncTransforms();
            Debug.Log("[HoE Builder] Tahrir Square obelisk and sphinxes placed.");
        }


        /// <summary>Real monuments of Islamic Cairo that have 3D models, at their OpenStreetMap footprints
        /// (the city map leaves these sites as paved forecourts).</summary>
        static void PlaceIslamicCairoLandmarks()
        {
            var root = new GameObject("IslamicCairo_Landmarks").transform;
            foreach (var (file, name, x, z, w, d) in new[]
            {
                ("AbuAlDahabMosque.glb", "Mosque of Muhammad Bey Abu al-Dahab", 945.5f, -222f, 49f, 33f),
                ("AlAqmarMosque.glb", "Al-Aqmar Mosque (El-Moez Street)", 964f, 393f, 38f, 37f),
                ("MadrasaBarsbay.glb", "Madrasa of Sultan al-Ashraf Barsbay (El-Moez Street)", 772f, -64f, 42f, 47f),
            })
            {
                var go = InstantiateAsset($"{Art}/Landmarks/{file}", name);
                if (go == null) { Debug.LogWarning("[HoE Builder] Landmark missing: " + file); continue; }
                go.transform.SetParent(root, true);
                go.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
                var b = RendererBounds(go);
                bool modelLongX = b.size.x >= b.size.z, siteLongX = w >= d;
                float yaw = modelLongX == siteLongX ? 0f : 90f;
                go.transform.rotation = Quaternion.Euler(0f, yaw, 0f);
                b = RendererBounds(go);
                float s = Mathf.Min(w * 0.95f / Mathf.Max(0.1f, b.size.x), d * 0.95f / Mathf.Max(0.1f, b.size.z));
                go.transform.localScale *= s;
                b = RendererBounds(go);
                float gy = StreetY(new Vector3(x, 0f, z), out float y) ? y : 0f;
                go.transform.position += new Vector3(x - b.center.x, gy - b.min.y, z - b.center.z);
                foreach (var mf in go.GetComponentsInChildren<MeshFilter>())
                    if (!mf.GetComponent<Collider>()) mf.gameObject.AddComponent<MeshCollider>().sharedMesh = mf.sharedMesh;
            }
            Physics.SyncTransforms();
        }

        /// <summary>The big white umbrella canopies of the plaza in front of Al-Hussein Mosque.</summary>
        static void BuildHusseinUmbrellas()
        {
            var lit = Shader.Find("Universal Render Pipeline/Lit");
            var white = new Material(lit) { name = "Hussein_Umbrella" };
            white.SetColor("_BaseColor", new Color(0.95f, 0.94f, 0.9f)); white.SetFloat("_Smoothness", 0.2f);
            white = Persist(white, $"{GenDir}/Materials/Hussein_Umbrella.mat");
            // one inverted-umbrella canopy mesh (12 m square, rim at 11 m, centre dipping to 9.5 m), both sides
            var mesh = new Mesh { name = "UmbrellaCanopy" };
            float H = 6f, rim = 11f, mid = 9.5f;
            var c = new Vector3(0f, mid, 0f);
            var corners = new[] { new Vector3(-H, rim, -H), new Vector3(H, rim, -H), new Vector3(H, rim, H), new Vector3(-H, rim, H) };
            var verts = new List<Vector3>(); var tris = new List<int>();
            for (int i = 0; i < 4; i++)
            {
                var a = corners[i]; var b2 = corners[(i + 1) % 4];
                int k = verts.Count; verts.Add(c); verts.Add(b2); verts.Add(a);           // top side
                tris.AddRange(new[] { k, k + 1, k + 2 });
                k = verts.Count; verts.Add(c); verts.Add(a); verts.Add(b2);               // underside
                tris.AddRange(new[] { k, k + 1, k + 2 });
            }
            mesh.SetVertices(verts); mesh.SetTriangles(tris, 0); mesh.RecalculateNormals(); mesh.RecalculateBounds();
            SaveMesh(mesh, "UmbrellaCanopy");
            var root = new GameObject("AlHussein_Umbrellas").transform;
            var plaza = LatLon(30.0478, 31.2626);
            int n = 0;
            for (int ix = 0; ix < 4; ix++)
                for (int iz = 0; iz < 2; iz++)
                {
                    var p = new Vector3(plaza.x - 38f + ix * 13f, 0f, plaza.y - 14f + iz * 13f);
                    if (!StreetY(p, out float gy)) continue;
                    if (Physics.CheckBox(new Vector3(p.x, gy + 4f, p.z), new Vector3(1.5f, 3f, 1.5f), Quaternion.identity, ~0, QueryTriggerInteraction.Ignore)) continue;
                    var u = new GameObject("Umbrella").transform; u.SetParent(root, false); u.position = new Vector3(p.x, gy, p.z);
                    var pole = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
                    pole.name = "Pole"; pole.transform.SetParent(u, false);
                    pole.transform.localPosition = new Vector3(0f, 5f, 0f); pole.transform.localScale = new Vector3(0.35f, 5f, 0.35f);
                    pole.GetComponent<Renderer>().sharedMaterial = white; FlatCylinderCollider(pole);
                    var canopy = new GameObject("Canopy"); canopy.transform.SetParent(u, false);
                    canopy.AddComponent<MeshFilter>().sharedMesh = mesh;
                    canopy.AddComponent<MeshRenderer>().sharedMaterial = white;
                    AddLight(u, new Vector3(0f, 8.8f, 0f), new Color(1f, 0.88f, 0.7f), 20f, 30f);    // light falls off with distance squared: 8.8 m up needs ~30
                    n++;
                }
            Physics.SyncTransforms();
            Debug.Log($"[HoE Builder] Al-Hussein plaza umbrellas: {n}.");
        }

        /// <summary>
        /// The buildings that frame Midan El-Tahrir (simple massing at their real places): the Egyptian Museum (the pink
        /// neoclassical museum on the north side), the Mogamma (the big curved government building on the south side) and
        /// the Nile Ritz-Carlton by the river. Returns their footprints so the distant city keeps clear of them.
        /// </summary>
        static List<Rect> BuildTahrirFrame(Transform parent)
        {
            var lit = Shader.Find("Universal Render Pipeline/Lit");
            var list = new List<Rect>();
            var root = new GameObject("Tahrir_Frame").transform; root.SetParent(parent, false);
            Material Facade(string key) { var sp = MapMaterialFor(key); return sp.HasValue ? MakeLitMaterial(lit, key, sp.Value) : new Material(lit); }
            var pink = new Material(lit) { name = "EgyptianMuseum_Pink" };
            pink.SetColor("_BaseColor", new Color(0.8f, 0.47f, 0.4f)); pink = Persist(pink, $"{GenDir}/Materials/EgyptianMuseum_Pink.mat");
            foreach (var (lat, lon, w, d, h, yaw, mat, name) in new[]
            {
                (30.0478, 31.2336, 140f, 75f, 20f, 0f, pink, "Egyptian Museum"),
                (30.0437, 31.2346, 120f, 36f, 55f, -28f, Facade("Bld_Downtown_2"), "Mogamma El-Tahrir"),
                (30.0458, 31.2328, 95f, 28f, 50f, 20f, Facade("Bld_Modern_0"), "Nile Ritz-Carlton"),
            })
            {
                var p = LatLon(lat, lon);
                var mb = new MeshBuild(2);
                mb.Block(0, 1, -w / 2f, -d / 2f, w / 2f, d / 2f, -0.1f, h);
                var mesh = mb.ToMesh(name);
                var roof = Facade("Roof_Concrete");
                var go = MeshObject(name, SaveMesh(mesh, name.Replace(' ', '_')), new[] { mat, roof }, root, new Vector3(p.x, 0f, p.y), true);
                go.transform.rotation = Quaternion.Euler(0f, yaw, 0f);
                go.AddComponent<BoxCollider>();
                float r = Mathf.Max(w, d) * 0.6f;
                list.Add(new Rect(p.x - r, p.y - r, r * 2f, r * 2f));
            }
            return list;
        }


        // ---------- shop fronts ----------
        [System.Serializable] class ShopModule { public string name, file; public float width, height, depthInside; public float[] signCenter, signSize, signColor, textColor; }
        [System.Serializable] class ShopKit { public ShopModule[] modules; }
        const string ShopDir = Root + "/Art/Shopfronts";
        const float ShopDepthScale = 0.3f;                         // the shop interior as a shallow lit box in front of the wall

        /// <summary>Shop signs per kind: well-known Egyptian chains (names only, no logos; check the names before any public
        /// release) and everyday neighbourhood shops. A kind not in the kit borrows a module (ShopModuleFor).</summary>
        static readonly Dictionary<string, (string ar, string en)[]> ShopNames = new Dictionary<string, (string, string)[]>
        {
            ["Cafe"] = new[] { ("قهوة الحرية", "Ahwet El-Horreya"), ("قهوة الشباب", "Ahwet El-Shabab"), ("مقهى زهرة البستان", "Zahret El-Bostan Cafe"),
                               ("قهوة المعلم", "Ahwet El-Me'allem"), ("قهوة الفن", "Ahwet El-Fann"), ("سيلانترو", "Cilantro"), ("قهوة البورصة", "Ahwet El-Borsa") },
            ["Koshari"] = new[] { ("كشري التحرير", "Koshari El-Tahrir"), ("كشري أبو طارق", "Koshary Abou Tarek"), ("كشري جحا", "Koshari Goha"), ("كشري الزعيم", "Koshari El-Zaeem") },
            ["FulTaameya"] = new[] { ("فول وطعمية الجحش", "El-Gahsh Ful & Ta'ameya"), ("فلفلة", "Felfela"), ("فول وطعمية عم سيد", "Amm Sayed Ful"),
                                     ("جاد", "Gad"), ("التابعي الدمياطي", "El Tabei El Domyati"), ("الشبراوي", "El Shabrawy"), ("زوبا", "Zooba") },
            ["Sweets"] = new[] { ("حلواني العبد", "El Abd Patisserie"), ("الملكي", "El-Malky Sweets"), ("حلويات الحسين", "Halawiyat El-Hussein"),
                                 ("عبد الرحيم قويدر", "Abdel Rahim Koueider"), ("حلواني الصعيدي", "El-Sa'idy Sweets"), ("كنافة وبسبوسة", "Konafa & Basbousa") },
            ["Bakery"] = new[] { ("مخبز النور", "Makhbaz El-Nour"), ("عيش بلدي", "Baladi Bread Bakery"), ("فرن الأمل", "Forn El-Amal"), ("كعك وبسكويت العيد", "Eid Kahk & Biscuits") },
            ["Juice"] = new[] { ("عصير قصب", "Asab Cane Juice"), ("عصائر الحسين", "Asayer El-Hussein"), ("فرغلي", "Farghaly Juice"), ("سوبيا وتمر هندي", "Sobia & Tamr Hindi"), ("عصير مانجو", "Mango Juice") },
            ["Pharmacy"] = new[] { ("صيدلية العزبي", "El Ezaby Pharmacy"), ("صيدلية سيف", "Seif Pharmacy"), ("صيدلية الإسعاف", "El Esaaf Pharmacy"),
                                   ("صيدليات مصر", "Misr Pharmacies"), ("صيدلية رشدي", "Roshdy Pharmacy"), ("صيدلية الشفاء", "El Shefa Pharmacy") },
            ["Mobile"] = new[] { ("فودافون", "Vodafone"), ("أورنج", "Orange"), ("وي", "WE"), ("اتصالات", "e& Etisalat"), ("موبايلات الحرية", "El-Horreya Mobiles"), ("صيانة موبايل", "Mobile Repair") },
            ["Grocery"] = new[] { ("بقالة عم محمود", "Amm Mahmoud Grocery"), ("سوبر ماركت النصر", "El-Nasr Market"), ("سعودي ماركت", "Seoudi Market"),
                                  ("كازيون", "Kazyon"), ("مترو ماركت", "Metro Market"), ("ألبان المنوفي", "El-Menoufy Dairy") },
            ["Clothes"] = new[] { ("تاون تيم", "Town Team"), ("أزياء النيل", "Azyaa El-Nil"), ("كوتونيل", "Cottonil"), ("كونكريت", "Concrete"), ("موباكو", "Mobaco"), ("ملابس العيد", "Eid Clothes") },
            ["Lanterns"] = new[] { ("فوانيس تحت الربع", "Taht El-Rab' Lanterns"), ("فوانيس رمضان", "Fawanees Ramadan"), ("فوانيس الصاوي", "El-Sawy Lanterns") },
            ["Brass"] = new[] { ("نحاس خان الخليلي", "Khan El-Khalili Brass"), ("فضيات الحسين", "Hussein Silver & Copper"), ("صدف ونحاس", "Mother-of-Pearl & Brass"), ("سجاد وكليم", "Carpets & Kilims") },
            ["Restaurant"] = new[] { ("مطعم فلفلة", "Felfela Restaurant"), ("مشويات الحسين", "Hussein Grill"), ("أبو شقرة", "Abou Shakra"), ("مؤمن", "Mo'men"), ("حواوشي الرفاعي", "El-Refaey Hawawshi") },
            ["Bank"] = new[] { ("بنك مصر", "Banque Misr"), ("البنك الأهلي المصري", "National Bank of Egypt"), ("بنك القاهرة", "Banque du Caire"), ("البنك التجاري الدولي", "CIB") },
            ["HotelEntrance"] = new[] { ("فندق", "Hotel") },
            // kinds that borrow a module from the kit
            ["Spices"] = new[] { ("عطارة الحسين", "El-Hussein Spices & Herbs"), ("عطارة حراز", "Harraz Herbs"), ("بهارات وعطارة", "Spices & Herbs") },
            ["Coffee"] = new[] { ("أبو عوف", "Abu Auf"), ("بن البرازيلي", "El-Brazily Coffee"), ("محمصة النيل", "El-Nil Roastery") },
            ["Shawarma"] = new[] { ("شاورما الريم", "Shawarma El-Reem"), ("شاورما وكبدة", "Shawarma & Kebda"), ("كبدة الفلاح", "Kebdet El-Fallah") },
            ["Electronics"] = new[] { ("بي تك", "B.TECH"), ("راية", "Raya"), ("أجهزة كهربائية", "Home Appliances") },
            ["Shoes"] = new[] { ("أحذية باتا", "Bata Shoes"), ("أحذية الحرية", "El-Horreya Shoes"), ("شنط وأحذية", "Bags & Shoes") },
            ["Books"] = new[] { ("مكتبة مدبولي", "Madbouly Bookshop"), ("مكتبة الشروق", "Dar El Shorouk"), ("كتب ومجلات", "Books & Magazines") },
            ["Perfume"] = new[] { ("عطور الحسين", "El-Hussein Perfumes"), ("عطور ومسك", "Perfumes & Musk"), ("بخور وعطور", "Incense & Perfume") },
            ["Textiles"] = new[] { ("خيامية تحت الربع", "Tentmakers' Khayamiya"), ("مفروشات المحلة", "El-Mahalla Home Textiles"), ("قطن مصري", "Egyptian Cotton") },
        };

        /// <summary>The kit module a shop kind uses (kinds without their own model borrow one with fitting shelves).</summary>
        static string ShopModuleFor(string kind) => kind switch
        {
            "Spices" => "Grocery", "Coffee" => "Grocery", "Books" => "Grocery",
            "Shawarma" => "Restaurant", "Electronics" => "Mobile", "Shoes" => "Clothes",
            "Perfume" => "Pharmacy", "Textiles" => "Clothes",
            _ => kind,
        };

        /// <summary>Real places (OpenStreetMap and well-known Downtown institutions) as (kit type, Arabic, English, x, z).</summary>
        static IEnumerable<(string type, string ar, string en, Vector2 at)> RealShops(Vector3 talaatHarb)
        {
            var th = new Vector2(talaatHarb.x, talaatHarb.z);
            yield return ("Sweets", "جروبي", "Groppi", th + new Vector2(-24f, 10f));                  // on Talaat Harb Square
            yield return ("Cafe", "مقهى ريش", "Cafe Riche", th + new Vector2(-45f, -40f));            // Talaat Harb St towards Tahrir
            yield return ("Sweets", "حلواني العبد", "El Abd", th + new Vector2(40f, 55f));             // Talaat Harb St towards 26 July
            yield return ("Koshari", "كشري أبو طارق", "Koshary Abou Tarek", new Vector2(-1374.3f, 249.1f));
            yield return ("Restaurant", "فسحة سمية", "Fasahat Somaya", new Vector2(-1206.8f, -246.1f));
            yield return ("FulTaameya", "قزاز", "Kazaz", new Vector2(-1230.9f, -100.6f));
            yield return ("Restaurant", "لو جريون", "Le Grillon", new Vector2(-1441.7f, -58.7f));
            yield return ("Restaurant", "الجمهورية", "Al Gomhouriya", new Vector2(-1172.1f, -264.8f));
            yield return ("FulTaameya", "بابا عبده", "Baba Abdou", new Vector2(-1119.6f, 91.7f));
            yield return ("Restaurant", "أبو خالد", "Abu Khaled", new Vector2(-1399.9f, 158.0f));
            yield return ("Bank", "البنك الأهلي المصري", "National Bank of Egypt", new Vector2(-1134.8f, 124.6f));
            yield return ("Bank", "إتش إس بي سي", "HSBC", new Vector2(-1485.8f, -138.0f));
            yield return ("HotelEntrance", "فندق كابيتال", "Capital Hotel", new Vector2(-1176.3f, 29.8f));
            yield return ("HotelEntrance", "فندق فالنسيا", "Valencia Hotel", new Vector2(-1194.3f, 88.8f));
            yield return ("HotelEntrance", "فندق جريشام", "Gresham Hotel", new Vector2(-1227.1f, 128.8f));
            yield return ("Cafe", "قهوة الفيشاوي", "El-Fishawy Cafe", new Vector2(1000f, -12f));      // Khan el-Khalili edge of Al-Hussein
            yield return ("Brass", "خان الخليلي", "Khan El-Khalili", new Vector2(970.4f, -28.6f));
        }

        static ShopKit _shopKit;
        static ShopKit LoadShopKit()
        {
            if (_shopKit != null) return _shopKit;
            string json = System.IO.Path.Combine(Application.dataPath, "_Project/Art/Shopfronts/shopfronts.json");
            if (!System.IO.File.Exists(json)) { Debug.LogWarning("[HoE Builder] shopfronts.json missing"); return null; }
            return _shopKit = JsonUtility.FromJson<ShopKit>(System.IO.File.ReadAllText(json));
        }

        static Color Col(float[] c, Color fallback) => c != null && c.Length >= 3 ? new Color(c[0], c[1], c[2]) : fallback;

        /// <summary>Mount one shop module on a building front at wall point p (normal n), with its sign written in Arabic and English.</summary>
        static GameObject MountShop(ShopModule m, Vector3 wallPoint, Vector3 n, float groundY, string ar, string en, Transform parent)
        {
            var go = InstantiateAsset($"{ShopDir}/{m.file}", m.name + " - " + en);
            if (go == null) return null;
            go.transform.SetParent(parent, true);
            float depth = m.depthInside * ShopDepthScale;
            go.transform.SetPositionAndRotation(new Vector3(wallPoint.x, groundY, wallPoint.z) + n * (depth + 0.03f), Quaternion.LookRotation(n));
            go.transform.localScale = new Vector3(1f, 1f, ShopDepthScale);
            var sign = new GameObject("SignText");
            sign.transform.SetParent(go.transform, false);
            var sc = m.signCenter != null && m.signCenter.Length >= 3 ? new Vector3(m.signCenter[0], m.signCenter[1], m.signCenter[2]) : new Vector3(0f, 4.05f, 0.2f);
            sign.transform.localPosition = sc + Vector3.forward * 0.03f;
            var st = sign.AddComponent<SignText>();
            st.arabic = ar; st.english = en;
            st.size = m.signSize != null && m.signSize.Length >= 2 ? new Vector2(m.signSize[0], m.signSize[1]) : new Vector2(m.width, 0.9f);
            st.color = Col(m.textColor, Color.white);
            var box = go.AddComponent<BoxCollider>();                       // one simple collider for the whole shop front
            box.center = new Vector3(0f, 2.2f, 0.1f); box.size = new Vector3(m.width, 4.4f, depth * 2f + 0.8f);
            return go;
        }

        /// <summary>A building front at street level near xz: wall hit point + outward normal + street height.</summary>
        static bool FrontNear(Vector2 xz, float radius, out Vector3 wall, out Vector3 n, out float gy)
        {
            wall = n = Vector3.zero; gy = 0f;
            for (float r = 0f; r <= radius; r += 2f)
            {
                int steps = r == 0f ? 1 : Mathf.CeilToInt(r * 0.8f);
                for (int s = 0; s < steps; s++)
                {
                    float a = s * Mathf.PI * 2f / steps;
                    var p = new Vector3(xz.x + Mathf.Cos(a) * r, 0f, xz.y + Mathf.Sin(a) * r);
                    if (!StreetY(p, out gy)) continue;
                    float best = 12f; bool found = false;
                    for (int k = 0; k < 16; k++)
                    {
                        float ang = k * Mathf.PI / 8f;
                        if (Physics.Raycast(new Vector3(p.x, gy + 1.5f, p.z), new Vector3(Mathf.Cos(ang), 0f, Mathf.Sin(ang)), out var h, best, ~0, QueryTriggerInteraction.Ignore)
                            && IsFacade(h, 6f))
                        { best = h.distance; wall = h.point; n = new Vector3(h.normal.x, 0f, h.normal.z).normalized; found = true; }
                    }
                    if (found) return true;
                }
            }
            return false;
        }

        /// <summary>Is the strip of wall wide enough and free (no other shop, prop or door) for a module of this width?</summary>
        static bool ShopFits(Vector3 wall, Vector3 n, float gy, float width)
        {
            var along = Vector3.Cross(Vector3.up, n);
            foreach (float s in new[] { -width * 0.5f, 0f, width * 0.5f })
            {
                var o = new Vector3(wall.x, gy + 1.5f, wall.z) + along * s + n * 1.2f;
                if (!Physics.Raycast(o, -n, out var h, 2f, ~0, QueryTriggerInteraction.Ignore) || Vector3.Dot(h.normal, n) < 0.9f) return false;
            }
            var c = new Vector3(wall.x, gy + 2.2f, wall.z) + n * 0.75f;
            return !Physics.CheckBox(c, new Vector3(width * 0.5f + 0.2f, 1.9f, 0.65f), Quaternion.LookRotation(n), ~0, QueryTriggerInteraction.Ignore);
        }

        /// <summary>
        /// Open shop fronts along the building fronts around a square: the real places first (at their OpenStreetMap
        /// positions), then the ground floors filled with the shops each district really has.
        /// </summary>
        static void PlaceShopfronts(Transform parent, Vector3 centre, string district, float radius, int max)
        {
            var kit = LoadShopKit();
            if (kit == null) return;
            var byType = kit.modules.Where(m => m.name.StartsWith("Shop_")).GroupBy(m => m.name.Substring(5).Replace("_Narrow", ""))
                                    .ToDictionary(g => g.Key, g => g.ToArray());
            var root = new GameObject("Shops_" + district).transform; root.SetParent(parent, false);
            var rnd = new System.Random(district.Length * 977);
            int placed = 0;
            // 1) the real ones
            foreach (var (type, ar, en, at) in RealShops(Ground(new Vector2(-1290.2f, -34.3f))))
            {
                if (Vector2.Distance(at, new Vector2(centre.x, centre.z)) > radius + 60f || !byType.TryGetValue(type, out var mods)) continue;
                var m = mods.OrderByDescending(x => x.width).First();
                if (FrontNear(at, 25f, out var wall, out var n, out var gy) && ShopFits(wall, n, gy, m.width))
                { if (MountShop(m, wall, n, gy, ar, en, root) != null) { placed++; Physics.SyncTransforms(); } }
            }
            // 2) the rest of the ground floors
            string[] types = district == "Islamic"
                ? new[] { "Lanterns", "Lanterns", "Brass", "Brass", "Spices", "Spices", "Perfume", "Perfume", "Textiles", "Coffee", "Juice", "FulTaameya", "Sweets", "Grocery", "Pharmacy", "Cafe", "Cafe", "Clothes", "Bakery", "Shawarma" }
                : new[] { "Cafe", "Cafe", "Koshari", "FulTaameya", "Sweets", "Bakery", "Juice", "Pharmacy", "Pharmacy", "Mobile", "Mobile", "Electronics", "Grocery", "Coffee",
                          "Clothes", "Clothes", "Shoes", "Books", "Bank", "Restaurant", "Shawarma", "Perfume" };
            for (int tries = 0; tries < max * 12 && placed < max; tries++)
            {
                float a = (float)(rnd.NextDouble() * Mathf.PI * 2), r = Mathf.Sqrt((float)rnd.NextDouble()) * radius;
                var at = new Vector2(centre.x + Mathf.Cos(a) * r, centre.z + Mathf.Sin(a) * r);
                if (!FrontNear(at, 6f, out var wall, out var n, out var gy)) continue;
                string type = types[rnd.Next(types.Length)];
                if (!byType.TryGetValue(ShopModuleFor(type), out var mods)) continue;
                var m = mods[rnd.Next(mods.Length)];
                if (!ShopFits(wall, n, gy, m.width)) continue;
                var names = ShopNames.TryGetValue(type, out var ns) ? ns : new[] { ("", type) };
                var (ar, en) = names[rnd.Next(names.Length)];
                if (MountShop(m, wall, n, gy, ar, en, root) != null) { placed++; Physics.SyncTransforms(); }
            }
            Debug.Log($"[HoE Builder] Shop fronts in {district}: {placed}.");
        }

        internal const string DowntownHospital = "Downtown Emergency Hospital";

        /// <summary>
        /// The Downtown Emergency Hospital: the hospital entrance front (shop kit) on a building along one of Downtown's
        /// wide streets (9-11 m), a few blocks from Talaat Harb Square, its ambulance bay on the pavement in front. The
        /// ambulance calls and the Ambulance Shift stay on these wide streets, so the van never has to squeeze down a lane
        /// (the patients used to go to Al-Hussein, 2.7 km away through Islamic Cairo's 6 m alleys).
        /// </summary>
        static void PlaceDowntownHospital(Transform parent, Vector3 talaatHarb)
        {
            var mod = LoadShopKit()?.modules.FirstOrDefault(m => m.name == "Hospital_Entrance");
            var data = _roads ?? LoadTrafficRoads();
            if (mod == null || data == null) { Debug.LogWarning("[HoE Builder] No hospital front module or no road data: no Downtown hospital."); return; }
            Physics.SyncTransforms();
            var wide = data.roads.Where(r => r.zone == "TalaatHarb" && r.w >= 9f).ToList();
            var narrow = data.roads.Where(r => r.zone != "Bridge" && r.w < 9f).ToList();
            Vector3 bestWall = default, bestN = default; float bestGy = 0f, bestScore = float.MaxValue; string bestRoad = "";
            foreach (var r in wide)
                for (int i = 0; i + 1 < r.xs.Length; i++)
                {
                    var a = new Vector3(r.xs[i], 0f, r.ys[i]); var b = new Vector3(r.xs[i + 1], 0f, r.ys[i + 1]);
                    float len = Vector3.Distance(a, b);
                    if (len < 20f) continue;
                    var d = (b - a) / len; var side = Vector3.Cross(Vector3.up, d);
                    for (float t = 10f; t < len - 10f; t += 10f)
                        foreach (float sd in new[] { -1f, 1f })
                        {
                            var p = a + d * t + side * sd * (r.w * 0.5f + 2.5f);           // on the pavement
                            if (!FrontNear(new Vector2(p.x, p.z), 4f, out var wall, out var n, out var gy)) continue;
                            if (Vector3.Dot(n, -side * sd) < 0.85f) continue;              // a front that faces this street
                            float own = DistToRoad(wall, r) - r.w * 0.5f;
                            if (own > 9f) continue;
                            if (narrow.Any(o => DistToRoad(wall, o) - o.w * 0.5f < 18f)) continue;   // not at a corner with a lane
                            if (!ShopFits(wall, n, gy, mod.width)) continue;
                            float score = Mathf.Abs(Vector3.Distance(wall.XZ(), talaatHarb.XZ()) - 160f) + (r.w >= 11f ? 0f : 40f);
                            if (score < bestScore) { bestScore = score; bestWall = wall; bestN = n; bestGy = gy; bestRoad = r.name; }
                        }
                }
            if (bestScore == float.MaxValue) { Debug.LogWarning("[HoE Builder] No free building front on a wide Downtown street: no Downtown hospital."); return; }
            var front = MountShop(mod, bestWall, bestN, bestGy, "مستشفى الطوارئ", "EMERGENCY HOSPITAL", parent);
            if (front == null) return;
            front.name = DowntownHospital;
            Physics.SyncTransforms();
            // the ambulance bay: on the pavement in front of the doors, facing the street (StoryBuilder parks the shift's
            // ambulance beside it, facing along the street with the hospital on its right, as traffic drives in Egypt)
            var bay = new Vector3(bestWall.x, bestGy, bestWall.z) + bestN * 3.2f;
            if (GroundRay(bay.x, bay.z, out var g) && g.point.y < bestGy + 0.6f) bay = g.point;
            var entrance = new GameObject("Hospital_Entrance (ambulance bay)").transform;
            entrance.SetPositionAndRotation(bay, Quaternion.LookRotation(bestN));
            entrance.SetParent(front.transform, true);
            Debug.Log($"[HoE Builder] {DowntownHospital} on {bestRoad}, {Vector3.Distance(bestWall.XZ(), talaatHarb.XZ()):0} m from Talaat Harb Square (bay {bay}).");
        }

        /// <summary>District and place names for the full map (M). The airport and helipads add their own.</summary>
        static void AddMapLabels(Vector3 talaatHarb, Vector3 alHussein, Vector3 campus)
        {
            var root = new GameObject("MapLabels").transform;
            void Label(string text, Vector3 at, HeroesOfEgypt.UI.MapLabel.Kind kind)
            {
                var g = new GameObject("MapLabel " + text);
                g.transform.SetParent(root, false);
                g.transform.position = at;
                var l = g.AddComponent<HeroesOfEgypt.UI.MapLabel>();
                l.label = text; l.kind = kind;
            }
            Label("Downtown  -  Talaat Harb", talaatHarb + new Vector3(0f, 0f, 60f), HeroesOfEgypt.UI.MapLabel.Kind.District);
            Label("Islamic Cairo  -  Al-Hussein", alHussein + new Vector3(0f, 0f, 70f), HeroesOfEgypt.UI.MapLabel.Kind.District);
            Label("Tahrir Square", Ground(LatLon(30.0444, 31.2357)), HeroesOfEgypt.UI.MapLabel.Kind.District);
            Label("SUTech campus", campus + new Vector3(0f, 0f, 120f), HeroesOfEgypt.UI.MapLabel.Kind.District);
            Label("The Nile", Ground(LatLon(30.0460, 31.2290)), HeroesOfEgypt.UI.MapLabel.Kind.Place);
            Label("Al-Azhar Park", Ground(LatLon(30.0405, 31.2655)), HeroesOfEgypt.UI.MapLabel.Kind.Place);
            Label("The Citadel", Ground(LatLon(30.0287, 31.2599)), HeroesOfEgypt.UI.MapLabel.Kind.Place);
            Label("Cairo - Ismailia Desert Road", Vector3.Lerp(talaatHarb, campus, 0.55f), HeroesOfEgypt.UI.MapLabel.Kind.District);
            var hospital = GameObject.Find("Al-Hussein University Hospital");
            if (hospital) Label("Hospital", hospital.transform.position, HeroesOfEgypt.UI.MapLabel.Kind.Hospital);
            var downtownHospital = GameObject.Find(DowntownHospital);
            if (downtownHospital) Label("Emergency hospital", downtownHospital.transform.position, HeroesOfEgypt.UI.MapLabel.Kind.Hospital);
        }

        /// <summary>
        /// Street good deeds (StreetDeedsMission): people who need a hand appear near the heroes wherever they walk. The
        /// landmarks are where visitors and new students ask to be shown, each with a short true fact told on arrival.
        /// </summary>
        static void BuildGoodDeeds(GameObject[] people, Vector3 talaatHarb, Vector3 alHussein, Vector3 campus)
        {
            var go = new GameObject("GoodDeeds (people who need a hand)");
            var m = go.AddComponent<StreetDeedsMission>();
            m.missionId = "street_deeds"; m.title = "A good deed"; m.titleArabic = "فعل خير";
            m.district = "Downtown"; m.reputationReward = 0;
            m.peoplePrefabs = people;
            m.downtown = talaatHarb; m.islamicCairo = alHussein; m.campus = campus;
            var lit = Shader.Find("Universal Render Pipeline/Lit");
            var unlit = Shader.Find("Universal Render Pipeline/Unlit") ?? lit;
            Material Mat(Shader sh, string n, Color c, float smooth)
            {
                var mat = new Material(sh) { name = n };
                mat.SetColor("_BaseColor", c);
                if (mat.HasProperty("_Smoothness")) mat.SetFloat("_Smoothness", smooth);
                return Persist(mat, $"{GenDir}/Materials/{n}.mat");
            }
            m.markerMaterial = Mat(unlit, "QuestGem", new Color(1f, 0.8f, 0.28f), 0f);
            m.bagModel = AssetDatabase.LoadAssetAtPath<GameObject>(Root + "/ThirdParty/Kenney/FoodKit/bag.fbx");
            m.crateModel = AssetDatabase.LoadAssetAtPath<GameObject>(Root + "/ThirdParty/PolyHaven/Models/plastic_crate_01/plastic_crate_01_1k.fbx");
            m.fruitModel = AssetDatabase.LoadAssetAtPath<GameObject>(Root + "/ThirdParty/Kenney/FoodKit/orange.fbx");
            m.fruitMaterial = Mat(lit, "Fruit_Orange", new Color(1f, 0.52f, 0.06f), 0.55f);
            m.bagMaterial = Mat(lit, "Shopping_Bags", new Color(0.93f, 0.91f, 0.85f), 0.2f);

            StreetDeedsMission.Landmark L(string n, double lat, double lon, string fact) =>
                new StreetDeedsMission.Landmark { name = n, position = Ground(LatLon(lat, lon)), fact = fact };
            var list = new List<StreetDeedsMission.Landmark>
            {
                L("Koshary Abou Tarek", 30.05060, 31.23960, "Abou Tarek has served koshari since 1950: rice, lentils, pasta, crispy onions and spicy tomato sauce."),
                L("Talaat Harb statue", 30.04769, 31.23861, "Talaat Harb founded Banque Misr in 1920 and Studio Misr in 1935 - the start of Egypt's film industry. The square carries his name."),
                L("Groppi café", 30.04787, 31.23890, "Groppi opened here on the square in 1925 and became famous across Cairo for its chocolates and pastries."),
                L("Café Riche", 30.04705, 31.23807, "Café Riche opened in 1908. Naguib Mahfouz, Egypt's Nobel Prize writer, used to meet his friends here."),
                L("obelisk in Tahrir Square", 30.04440, 31.23570, "This obelisk of Ramesses II came from San el-Hagar in the Delta and was raised here in 2020. Tahrir means 'liberation'."),
                L("Egyptian Museum", 30.04780, 31.23360, "The Egyptian Museum has kept Egypt's antiquities here in Tahrir since 1902."),
                L("square of Al-Hussein Mosque", 30.04780, 31.26260, "Al-Hussein Mosque was first built in 1154. In Ramadan the whole square stays awake until Suhoor."),
                L("Khan el-Khalili bazaar", 30.04770, 31.26150, "Khan el-Khalili has been a market since 1382, when Emir Jaharkas el-Khalili built a caravanserai here."),
                L("El-Fishawy café", 30.04755, 31.26185, "El-Fishawy has been pouring tea in this narrow lane for more than two hundred years."),
                L("Al-Azhar Mosque", 30.04590, 31.26220, "Al-Azhar was founded in 970 and is one of the oldest universities in the world."),
                L("Al-Ghouri complex", 30.04580, 31.25930, "Sultan al-Ghouri built this complex around 1505. Today it hosts the Tanoura whirling shows."),
                L("Bab Zuweila gate", 30.04300, 31.25770, "Bab Zuweila was built in 1092 as a gate of the Fatimid city. You can climb its minarets for a view over old Cairo."),
            };
            // the campus: a first-year student looking for the main building, the gate or the bus
            var campusRoot = GameObject.Find(HeroesOfEgypt.Story.GameScenes.CampusRoot);
            var gate = campusRoot ? campusRoot.transform.Find("SUTech_Gate") : null;
            Vector3 gatePos = gate ? gate.position : campus;
            if (campusRoot)
                foreach (var r in campusRoot.GetComponentsInChildren<Renderer>(true))
                    if (r.gameObject.name == "SUTech_MainBuilding")
                    {
                        list.Add(new StreetDeedsMission.Landmark { name = "Main Building", position = r.bounds.ClosestPoint(gatePos + Vector3.up), campus = true,
                                                                 fact = "The lecture halls and labs are upstairs - good luck this term!" });
                        break;
                    }
            if (gate) list.Add(new StreetDeedsMission.Landmark { name = "campus gate", position = gatePos, campus = true, fact = "The gate! My friends are waiting outside. Thanks a lot!" });
            var stopDowntown = GameObject.Find("BusStop_Downtown");
            if (stopDowntown) list.Add(new StreetDeedsMission.Landmark { name = "SUTech bus stop", position = stopDowntown.transform.position,
                                                                        fact = "This is where the SUTech bus leaves for the Cairo-Ismailia road. Perfect, thank you!" });
            var busStop = GameObject.Find("BusStop_SUTech");
            if (busStop) list.Add(new StreetDeedsMission.Landmark { name = "university bus stop", position = busStop.transform.position, campus = true,
                                                                   fact = "The SUTech bus goes from here to Downtown along the Cairo-Ismailia road." });
            m.landmarks = list.ToArray();
            Debug.Log($"[HoE Builder] Good deeds: {people.Length} kinds of people, {list.Count} landmarks to show visitors.");

            // "My Cairo" photo album: a camera stand with a clear view of each landmark (not the bus stops and gates)
            var photoRoot = new GameObject("PhotoSpots (My Cairo album)").transform;
            var pole = Mat(lit, "PhotoSpot_Pole", new Color(0.12f, 0.12f, 0.13f), 0.4f);
            var gold = Mat(lit, "PhotoSpot_Gold", new Color(0.95f, 0.72f, 0.22f), 0.6f);
            var heights = new Dictionary<string, float>
            {
                { "Talaat Harb statue", 9f }, { "Groppi café", 22f }, { "Café Riche", 12f }, { "Koshary Abou Tarek", 14f },
                { "square of Al-Hussein Mosque", 45f }, { "Khan el-Khalili bazaar", 14f }, { "El-Fishawy café", 10f },
                { "Al-Azhar Mosque", 50f }, { "Al-Ghouri complex", 30f }, { "Bab Zuweila gate", 35f }, { "Main Building", 22f },
                { "obelisk in Tahrir Square", 22f }, { "Egyptian Museum", 25f },
            };
            int spots = 0;
            foreach (var l in list)
            {
                if (!heights.TryGetValue(l.name, out float h)) continue;
                if (BuildPhotoSpot(photoRoot, l, h, pole, gold, m.markerMaterial)) spots++;
            }
            photoRoot.gameObject.AddComponent<PhotoAlbumBook>().total = spots;
            Debug.Log($"[HoE Builder] Photo spots: {spots} landmarks for the album.");
        }

        /// <summary>A camera stand 14-34 m from a landmark, on a walkable spot with a clear line of sight to it.</summary>
        static bool BuildPhotoSpot(Transform root, StreetDeedsMission.Landmark l, float height, Material pole, Material gold, Material glow)
        {
            var subject = l.position + Vector3.up * Mathf.Min(8f, height * 0.4f);
            int mask = NavMesh.AllAreas & ~(1 << Pedestrian.RoadArea);
            Vector3 best = default; float bestScore = float.MaxValue;
            for (int k = 0; k < 36; k++)
            {
                float a = k * Mathf.PI * 2f / 36f;
                foreach (float r in new[] { 16f, 22f, 28f, 34f })
                {
                    var p = l.position + new Vector3(Mathf.Cos(a) * r, 0f, Mathf.Sin(a) * r);
                    if (!NavMesh.SamplePosition(p, out var hit, 2.5f, mask)) continue;
                    var eye = hit.position + Vector3.up * 1.65f;
                    var dir = subject - eye;
                    // something solid in between (not the landmark itself) blocks the view
                    if (Physics.Raycast(eye, dir.normalized, out var block, dir.magnitude, ~0, QueryTriggerInteraction.Ignore)
                        && Vector3.Distance(block.point, subject) > Mathf.Max(14f, height * 0.5f)) continue;
                    // room around the stand
                    if (Physics.CheckSphere(hit.position + Vector3.up * 1.2f, 0.7f, ~0, QueryTriggerInteraction.Ignore)) continue;
                    float score = Mathf.Abs(Vector3.Distance(hit.position, l.position) - 22f);
                    if (score < bestScore) { bestScore = score; best = hit.position; }
                }
            }
            if (bestScore == float.MaxValue) { Debug.Log($"[HoE Builder] Photo spot: no clear view of the {l.name}."); return false; }

            var go = new GameObject("PhotoSpot_" + l.name);
            go.transform.SetParent(root, false);
            go.transform.position = best;
            var look = l.position - best; look.y = 0f;
            go.transform.rotation = Quaternion.LookRotation(look.sqrMagnitude > 0.01f ? look : Vector3.forward);
            GameObject Part(PrimitiveType t, string n, Vector3 pos, Vector3 scale, Material m, Transform parent)
            {
                var g = GameObject.CreatePrimitive(t); g.name = n;
                g.transform.SetParent(parent, false); g.transform.localPosition = pos; g.transform.localScale = scale;
                g.GetComponent<Renderer>().sharedMaterial = m;
                Object.DestroyImmediate(g.GetComponent<Collider>());
                return g;
            }
            Part(PrimitiveType.Cylinder, "Pole", new Vector3(0f, 0.62f, 0f), new Vector3(0.09f, 0.62f, 0.09f), pole, go.transform);
            var board = Part(PrimitiveType.Cube, "Board", new Vector3(0f, 1.35f, 0f), new Vector3(0.78f, 0.42f, 0.04f), gold, go.transform);
            board.transform.localRotation = Quaternion.Euler(-12f, 180f, 0f);                // readable as you walk up to it
            var sign = new GameObject("SignText"); sign.transform.SetParent(go.transform, false);
            sign.transform.localPosition = new Vector3(0f, 1.35f, -0.03f);
            sign.transform.localRotation = Quaternion.Euler(-12f, 180f, 0f);
            var st = sign.AddComponent<SignText>();
            st.arabic = "صورة تذكارية"; st.english = "PHOTO SPOT"; st.size = new Vector2(0.7f, 0.34f); st.color = new Color(0.12f, 0.1f, 0.08f); st.twoSided = true;
            // a little camera turning above the stand, glowing so it is seen from down the street
            var spin = new GameObject("Camera icon").transform;
            spin.SetParent(go.transform, false); spin.localPosition = new Vector3(0f, 2.05f, 0f);
            Part(PrimitiveType.Cube, "Body", Vector3.zero, new Vector3(0.36f, 0.22f, 0.14f), pole, spin);
            var lens = Part(PrimitiveType.Cylinder, "Lens", new Vector3(0f, 0f, 0.1f), new Vector3(0.14f, 0.05f, 0.14f), glow, spin);
            lens.transform.localRotation = Quaternion.Euler(90f, 0f, 0f);
            Part(PrimitiveType.Cube, "Flash", new Vector3(0.11f, 0.13f, 0f), new Vector3(0.09f, 0.05f, 0.08f), glow, spin);
            var lt = new GameObject("Glow").AddComponent<Light>();
            lt.transform.SetParent(spin, false);
            lt.type = LightType.Point; lt.range = 3f; lt.intensity = 1.4f; lt.color = new Color(1f, 0.8f, 0.4f); lt.shadows = LightShadows.None;
            var trigger = go.AddComponent<SphereCollider>();
            trigger.isTrigger = true; trigger.radius = 1.8f; trigger.center = Vector3.up * 1f;
            var spot = go.AddComponent<PhotoSpot>();
            spot.id = l.name.Replace(" ", "_"); spot.landmarkName = l.name; spot.fact = l.fact;
            spot.subjectPoint = subject; spot.subjectHeight = height; spot.spinner = spin;
            return true;
        }

        /// <summary>
        /// The lantern hunt: small glowing fawanees hidden in nooks (alley ends, doorways, corners, behind parked cars) of
        /// every district, at least 24 m apart, each with a warm light. Ids are stable between rebuilds (zone + number).
        /// </summary>
        static void BuildLanternHunt(Vector3 talaatHarb, Vector3 alHussein, Vector3 campus)
        {
            var root = new GameObject("LanternHunt (hidden lanterns)");
            var hunt = root.AddComponent<LanternHunt>();
            int total = PlaceLanterns(root.transform, "Downtown", talaatHarb, 230f, 18, 101)
                      + PlaceLanterns(root.transform, "Islamic", alHussein, 210f, 18, 202)
                      + PlaceLanterns(root.transform, "SUTech", campus, 120f, 9, 303);
            hunt.total = total;
            Debug.Log($"[HoE Builder] Lantern hunt: {total} hidden lanterns.");
        }

        static int PlaceLanterns(Transform root, string zone, Vector3 centre, float radius, int count, int seed)
        {
            var rnd = new System.Random(seed);
            int mask = NavMesh.AllAreas & ~(1 << Pedestrian.RoadArea);
            var candidates = new List<(Vector3 p, float score)>();
            for (int i = 0; i < 2500 && candidates.Count < 500; i++)
            {
                float a = (float)(rnd.NextDouble() * Mathf.PI * 2.0), r = Mathf.Sqrt((float)rnd.NextDouble()) * radius;
                var p = centre + new Vector3(Mathf.Cos(a) * r, 0f, Mathf.Sin(a) * r);
                if (!NavMesh.SamplePosition(p, out var hit, 2f, mask)) continue;
                // a nook: something solid close by on several sides (an alley, a doorway, a corner, a parked car)
                int walls = 0;
                for (int k = 0; k < 8; k++)
                {
                    var dir = Quaternion.Euler(0f, k * 45f, 0f) * Vector3.forward;
                    if (Physics.Raycast(hit.position + Vector3.up * 0.6f, dir, 2.4f, ~0, QueryTriggerInteraction.Ignore)) walls++;
                }
                if (walls >= 7) continue;                                        // boxed in: probably inside something
                candidates.Add((hit.position, Mathf.Min(walls, 4) + (float)rnd.NextDouble() * 1.5f));
            }
            var placed = new List<Vector3>();
            foreach (var c in candidates.OrderByDescending(c => c.score))
            {
                if (placed.Count >= count) break;
                if (placed.Any(q => Vector3.Distance(q, c.p) < 24f)) continue;
                placed.Add(c.p);
                MakeHiddenLantern(root, $"{zone}_{placed.Count:00}", c.p);
            }
            return placed.Count;
        }

        static void MakeHiddenLantern(Transform root, string id, Vector3 at)
        {
            var go = new GameObject("HiddenLantern_" + id);
            go.transform.SetParent(root, false);
            go.transform.position = at;
            var pivot = new GameObject("Pivot").transform;
            pivot.SetParent(go.transform, false);
            pivot.localPosition = Vector3.up * 0.08f;
            var model = InstantiateAsset(Deco + "/Lanterns/Fanous_Small.glb", "Fanous");
            if (model)
            {
                model.transform.SetParent(pivot, false);
                FitHeight(model, 0.55f);
                var b = RendererBounds(model);
                model.transform.position += new Vector3(at.x - b.center.x, at.y + 0.08f - b.min.y, at.z - b.center.z);
                foreach (var c in model.GetComponentsInChildren<Collider>(true)) Object.DestroyImmediate(c);
                foreach (var r in model.GetComponentsInChildren<Renderer>(true)) r.shadowCastingMode = ShadowCastingMode.Off;
            }
            var l = new GameObject("Glow").AddComponent<Light>();
            l.transform.SetParent(pivot, false);
            l.transform.localPosition = Vector3.up * 0.32f;
            l.type = LightType.Point; l.range = 3.5f; l.intensity = 1.8f; l.color = new Color(1f, 0.62f, 0.25f); l.shadows = LightShadows.None;
            var h = go.AddComponent<HiddenLantern>();
            h.id = id; h.model = pivot;
        }

        /// <summary>
        /// Little stalls that make a Cairo pavement feel lived in, built from the Poly Haven props: vegetable crates (onions,
        /// lemons, limes, pomegranates, bananas), tea corners with a tea set and stools you can sit on, a sweet potato cart,
        /// sobia and tamarind sellers with brass jugs, and brass ware laid out by Khan el-Khalili. Each one stands against a
        /// shop front somewhere around the two squares.
        /// </summary>
        static void BuildStreetStalls(Transform parent, Vector3 talaatHarb, Vector3 alHussein)
        {
            const string PH = Root + "/ThirdParty/PolyHaven/Models";
            string M(string id) => $"{PH}/{id}/{id}_1k.fbx";
            var root = new GameObject("StreetStalls").transform; root.SetParent(parent, false);
            var rnd = new System.Random(707);
            int made = 0;
            void Scatter(GameObject on, string[] items, int count)
            {
                var b = RendererBounds(on);
                for (int i = 0; i < count; i++)
                {
                    var it = InstantiateAsset(M(items[rnd.Next(items.Length)]), "Item");
                    if (it == null) continue;
                    it.transform.SetParent(on.transform, true);
                    var ib = RendererBounds(it);
                    float x = b.center.x + (float)(rnd.NextDouble() - 0.5) * b.size.x * 0.65f, z = b.center.z + (float)(rnd.NextDouble() - 0.5) * b.size.z * 0.65f;
                    it.transform.position += new Vector3(x - ib.center.x, b.max.y - ib.min.y + (float)rnd.NextDouble() * 0.04f, z - ib.center.z);
                    it.transform.Rotate(0f, (float)rnd.NextDouble() * 360f, 0f, Space.World);
                    foreach (var c in it.GetComponentsInChildren<Collider>()) Object.DestroyImmediate(c);
                }
            }
            Vector2 Around(Vector3 c, float rMin, float rMax)
            {
                float a = (float)(rnd.NextDouble() * Mathf.PI * 2.0), r = Mathf.Lerp(rMin, rMax, (float)rnd.NextDouble());
                return new Vector2(c.x + Mathf.Cos(a) * r, c.z + Mathf.Sin(a) * r);
            }
            void Stall(string kind, Vector3 centre)
            {
                var at = Around(centre, 20f, 150f);
                GameObject go = null;
                switch (kind)
                {
                    case "Veg":
                        go = PlaceAgainstWall(M("wooden_crate_02"), "Stall (vegetables)", at, root, true, 40f);
                        if (go) Scatter(go, new[] { "yellow_onion", "lemon", "food_lime_01", "food_pomegranate_01", "food_apple_01", "bananas" }, 14);
                        break;
                    case "Tea":
                        go = PlaceAgainstWall(M("small_wooden_table_01"), "Tea corner", at, root, true, 40f);
                        if (go)
                        {
                            Scatter(go, new[] { "tea_set_01" }, 1);
                            var t = go.transform;
                            foreach (float side in new[] { -0.75f, 0.75f })
                            {
                                var stool = InstantiateAsset(M("wooden_stool_01"), "Stool");
                                if (!stool) continue;
                                stool.transform.SetParent(root, true);
                                stool.transform.position = t.position + t.right * side + t.forward * 0.55f;
                                SnapBottom(stool, t.position.y);
                                stool.AddComponent<BoxCollider>();
                                stool.AddComponent<Seat>();
                            }
                        }
                        break;
                    case "SweetPotato":
                        go = PlaceAgainstWall($"{Art}/Props/KebabCartLOWPOLY.glb", "Cart (roasted sweet potatoes)", at, root, true, 40f);
                        if (go) Scatter(go, new[] { "sweet_potato" }, 9);
                        break;
                    case "Sobia":
                        go = PlaceAgainstWall(M("round_wooden_table_01"), "Sobia & tamarind seller", at, root, true, 40f);
                        if (go) Scatter(go, new[] { "metal_jug", "brass_pot_02", "ceramic_vase_02" }, 4);
                        break;
                    case "Brass":
                        go = PlaceAgainstWall(M("round_wooden_table_01"), "Brass ware", at, root, true, 40f);
                        if (go) Scatter(go, new[] { "brass_vase_01", "brass_vase_02", "brass_vase_03", "brass_vase_04", "brass_pot_01", "brass_goblets", "brass_pan_01", "brass_diya_lantern" }, 7);
                        break;
                    case "Baskets":
                        go = PlaceAgainstWall(M("wicker_basket_02"), "Baskets", at, root, true, 40f);
                        if (go) Scatter(go, new[] { "wicker_basket_01", "wooden_bowl_01", "carved_wooden_plate" }, 3);
                        break;
                }
                if (go) made++;
            }
            foreach (var k in new[] { "Veg", "Veg", "Veg", "Tea", "Tea", "Tea", "SweetPotato", "SweetPotato", "Sobia", "Sobia", "Baskets" }) Stall(k, talaatHarb);
            foreach (var k in new[] { "Brass", "Brass", "Brass", "Brass", "Tea", "Tea", "Tea", "Veg", "Veg", "Sobia", "Sobia", "SweetPotato", "Baskets", "Baskets" }) Stall(k, alHussein);
            Debug.Log($"[HoE Builder] Street stalls: {made}.");
        }

        [System.Serializable] class SatTree { public double lat, lon; public float r; }
        [System.Serializable] class SatTrees { public SatTree[] trees; }

        /// <summary>
        /// Trees where the satellite shows them (Tools/satellite_trees.py writes Art/Environment/Trees/sat_trees.json from the
        /// Esri reference images: positions and canopy sizes only). Planted only on open ground with room around the trunk
        /// (so the dark narrow lanes the detector sometimes mistakes for canopy stay empty), never on roofs or in the Nile.
        /// Kenney low-poly trees recoloured to Cairo's dusty dark green, some palms; a trunk collider each.
        /// </summary>
        static void BuildSatelliteTrees()
        {
            string json = System.IO.Path.Combine(Application.dataPath, "_Project/Art/Environment/Trees/sat_trees.json");
            if (!System.IO.File.Exists(json)) { Debug.Log("[HoE Builder] No satellite trees (run Tools/satellite_trees.py)."); return; }
            var data = JsonUtility.FromJson<SatTrees>(System.IO.File.ReadAllText(json));
            if (data?.trees == null) return;
            const string NK = Root + "/ThirdParty/Kenney/NatureKit";
            string[] broad = { "tree_default", "tree_oak", "tree_fat", "tree_detailed", "tree_simple" };
            string[] small = { "tree_small", "tree_simple", "tree_default" };
            string[] palms = { "tree_palmTall", "tree_palmDetailedTall", "tree_palm" };
            var lit = Shader.Find("Universal Render Pipeline/Lit");
            Material Mat(string n, Color c, float sm)
            {
                var m = new Material(lit) { name = n, enableInstancing = true };
                m.SetColor("_BaseColor", c); m.SetFloat("_Smoothness", sm);
                return Persist(m, $"{GenDir}/Materials/{n}.mat");
            }
            var leaves = Mat("Tree_Leaves_Cairo", new Color(0.25f, 0.34f, 0.17f), 0.08f);
            var leaves2 = Mat("Tree_Leaves_Cairo_Dusty", new Color(0.33f, 0.38f, 0.2f), 0.06f);
            var trunk = Mat("Tree_Trunk_Cairo", new Color(0.33f, 0.26f, 0.19f), 0.05f);
            var root = new GameObject("Trees (from the satellite)").transform;
            var rnd = new System.Random(4321);
            int planted = 0, skipped = 0, inRoad = 0;
            // no trunk where cars drive: the satellite sees the canopy, which often hangs over the street, and the trunk used
            // to land in the road (the ambulance kept hitting one by Talaat Harb). Road segments in 25 m cells for speed.
            const float RoadCell = 25f;
            var roadCells = new Dictionary<long, List<(Vector2 a, Vector2 b, float half)>>();
            long CellKey(int x, int z) => ((long)x << 32) ^ (uint)z;
            var roadList = (_roads ?? LoadTrafficRoads())?.roads;
            if (roadList != null)
                foreach (var r in roadList)
                {
                    if (r.xs == null || r.ys == null || r.zone == "Bridge") continue;      // flyover decks are above the street
                    float half = r.w * 0.5f + 0.9f;                                         // the kerb and a bit of room
                    for (int i = 1; i < r.xs.Length; i++)
                    {
                        var sa = new Vector2(r.xs[i - 1], r.ys[i - 1]); var sb = new Vector2(r.xs[i], r.ys[i]);
                        int x0 = Mathf.FloorToInt((Mathf.Min(sa.x, sb.x) - half) / RoadCell), x1 = Mathf.FloorToInt((Mathf.Max(sa.x, sb.x) + half) / RoadCell);
                        int z0 = Mathf.FloorToInt((Mathf.Min(sa.y, sb.y) - half) / RoadCell), z1 = Mathf.FloorToInt((Mathf.Max(sa.y, sb.y) + half) / RoadCell);
                        for (int cx = x0; cx <= x1; cx++)
                            for (int cz = z0; cz <= z1; cz++)
                            {
                                if (!roadCells.TryGetValue(CellKey(cx, cz), out var list)) roadCells[CellKey(cx, cz)] = list = new List<(Vector2, Vector2, float)>();
                                list.Add((sa, sb, half));
                            }
                    }
                }
            bool OnCarriageway(Vector2 q)
            {
                if (!roadCells.TryGetValue(CellKey(Mathf.FloorToInt(q.x / RoadCell), Mathf.FloorToInt(q.y / RoadCell)), out var list)) return false;
                foreach (var (sa, sb, half) in list)
                {
                    var ab = sb - sa; float t = ab.sqrMagnitude > 1e-6f ? Mathf.Clamp01(Vector2.Dot(q - sa, ab) / ab.sqrMagnitude) : 0f;
                    if ((sa + ab * t - q).sqrMagnitude < half * half) return true;
                }
                return false;
            }
            foreach (var t in data.trees)
            {
                if (planted >= 2600) break;
                var xz = LatLon(t.lat, t.lon);
                if (!GroundRay(xz.x, xz.y, out var hit) || hit.point.y > 1.2f || hit.normal.y < 0.9f) { skipped++; continue; }
                if (InNile(xz.x, xz.y, 3f)) { skipped++; continue; }
                if (OnCarriageway(xz)) { skipped++; inRoad++; continue; }
                // room around the trunk: no building, kiosk or car within 2.5 m at head height
                if (Physics.CheckSphere(hit.point + Vector3.up * 3f, 2.5f, ~0, QueryTriggerInteraction.Ignore)) { skipped++; continue; }
                bool palm = rnd.NextDouble() < 0.12;
                string[] set = palm ? palms : t.r < 2.2f ? small : broad;
                string id = set[rnd.Next(set.Length)];
                var model = InstantiateAsset($"{NK}/{id}.fbx", id);
                if (model == null) { skipped++; continue; }
                var go = new GameObject("Tree");
                go.transform.SetParent(root, false);
                go.transform.position = hit.point;
                model.transform.SetParent(go.transform, false);
                model.transform.localRotation = Quaternion.Euler(0f, (float)rnd.NextDouble() * 360f, 0f);
                float h = palm ? Mathf.Clamp(t.r * 2.6f + 4f, 7f, 14f) : Mathf.Clamp(t.r * 2.3f + 2f, 4f, 12f);
                FitHeight(model, h);
                if (!palm)
                {
                    var b = RendererBounds(model);
                    float w = Mathf.Max(0.1f, Mathf.Max(b.size.x, b.size.z));
                    float k = Mathf.Clamp(t.r * 1.9f / w, 0.75f, 1.6f);
                    var sc = model.transform.localScale;
                    model.transform.localScale = new Vector3(sc.x * k, sc.y, sc.z * k);
                }
                SnapBottom(model, hit.point.y);
                foreach (var r in model.GetComponentsInChildren<Renderer>())
                {
                    var mats = r.sharedMaterials;
                    for (int i = 0; i < mats.Length; i++)
                    {
                        string mn = mats[i] ? mats[i].name.ToLowerInvariant() : "";
                        if (mn.Contains("leaf") || mn.Contains("green") || mn.Contains("palm")) mats[i] = rnd.NextDouble() < 0.5 ? leaves : leaves2;
                        else if (mn.Contains("wood") || mn.Contains("bark") || mn.Contains("trunk") || mn.Contains("brown")) mats[i] = trunk;
                    }
                    r.sharedMaterials = mats;
                }
                foreach (var c in model.GetComponentsInChildren<Collider>()) Object.DestroyImmediate(c);
                var cap = go.AddComponent<CapsuleCollider>();
                cap.radius = palm ? 0.3f : 0.35f; cap.height = 3f; cap.center = Vector3.up * 1.5f;
                GameObjectUtility.SetStaticEditorFlags(go, StaticEditorFlags.BatchingStatic | StaticEditorFlags.NavigationStatic);
                planted++;
            }
            Debug.Log($"[HoE Builder] Satellite trees: {planted} planted, {skipped} skipped (roofs, water, narrow lanes; {inRoad} in the road) of {data.trees.Length}.");
        }

        // ---------- aviation: helipads, flyable helicopters, Cairo International Airport ----------

        const string AviationDir = Root + "/Art/Aviation";

        internal static Transform FindDeep(Transform t, string name)
        {
            if (t.name == name) return t;
            foreach (Transform c in t) { var f = FindDeep(c, name); if (f) return f; }
            return null;
        }

        internal static void AddMapLabel(Transform parent, string text, Vector3 at, HeroesOfEgypt.UI.MapLabel.Kind kind)
        {
            var g = new GameObject("MapLabel " + text);
            g.transform.SetParent(parent, false);
            g.transform.position = at;
            var l = g.AddComponent<HeroesOfEgypt.UI.MapLabel>();
            l.label = text; l.kind = kind;
        }

        /// <summary>A 22 m helipad on a free patch of ground near a place (with a collider to land and walk on).</summary>
        static Vector3? PlaceHelipad(Transform parent, string where, Vector2 near, float search)
        {
            var spot = FreeGround(near, new Vector2(13f, 13f), search);
            if (!spot.HasValue) { Debug.Log($"[HoE Builder] No room for a helipad at {where}."); return null; }
            var pad = InstantiateAsset($"{AviationDir}/Helipad.glb", "Helipad (" + where + ")");
            if (pad == null) return null;
            pad.transform.SetParent(parent, true);
            pad.transform.position = spot.Value + Vector3.up * 0.03f;
            var box = pad.AddComponent<BoxCollider>();
            box.center = new Vector3(0f, -0.075f, 0f); box.size = new Vector3(22f, 0.15f, 22f);
            AddMapLabel(parent, "Helipad", pad.transform.position, HeroesOfEgypt.UI.MapLabel.Kind.Helipad);
            return pad.transform.position;
        }

        /// <summary>A flyable helicopter (DrivableCar for seats and camera + Helicopter for the flying).</summary>
        static DrivableCar PlaceHelicopter(Transform parent, Vector3 at, string displayName, float yaw)
        {
            string path = $"{AviationDir}/Helicopter_AirAmbulance.glb";
            var go = InstantiateAsset(path, displayName);
            if (go == null) return null;
            go.transform.SetParent(parent, true);
            go.transform.SetPositionAndRotation(at, Quaternion.Euler(0f, yaw, 0f));
            MarkVehicle(go);
            // a collider round the cabin (not the rotor disc) so a hero can walk up and get in
            var bodyT = FindDeep(go.transform, "Body");
            var bodyR = bodyT ? bodyT.GetComponent<Renderer>() : null;
            var b = bodyR ? bodyR.bounds : RendererBounds(go);
            var box = go.AddComponent<BoxCollider>();
            box.center = go.transform.InverseTransformPoint(b.center);
            box.size = new Vector3(Mathf.Min(b.size.x, 3f), b.size.y, Mathf.Min(b.size.z, 12f));
            var dc = MakeDrivable(go, path, displayName, 40f, 3);
            if (dc == null) return null;
            dc.modelYaw = 0f;                                         // the kit faces +Z
            var h = go.AddComponent<Helicopter>();
            h.mainRotor = FindDeep(go.transform, "MainRotor");
            h.tailRotor = FindDeep(go.transform, "TailRotor");
            h.mainAxis = Vector3.up; h.tailAxis = Vector3.right;
            return dc;
        }

        static void BuildAviation(Vector3 talaatHarb, Vector3 alHussein, Vector3 campus)
        {
            if (AssetDatabase.LoadAssetAtPath<GameObject>($"{AviationDir}/Helipad.glb") == null)
            { Debug.LogWarning("[HoE Builder] Aviation kit missing (run Tools/blender_build_aviation_kit.py)."); return; }
            var root = new GameObject("Aviation (helipads, helicopters, airport)").transform;
            int pads = 0, helis = 0;
            // the air ambulance by the hospital
            var hospital = GameObject.Find("Al-Hussein University Hospital");
            var hp = hospital ? hospital.transform.position : alHussein;
            var hospPad = PlaceHelipad(root, "Al-Hussein University Hospital", new Vector2(hp.x, hp.z), 180f);
            if (hospPad.HasValue) { pads++; if (PlaceHelicopter(root, hospPad.Value, "the air ambulance", 30f)) helis++; }
            // Downtown: a pad near Talaat Harb with a helicopter for getting around fast
            var dtPad = PlaceHelipad(root, "Downtown", new Vector2(talaatHarb.x + 40f, talaatHarb.z - 70f), 280f);
            if (dtPad.HasValue) { pads++; if (PlaceHelicopter(root, dtPad.Value, "the city helicopter", 120f)) helis++; }
            // SUTech campus
            if (PlaceHelipad(root, "SUTech", new Vector2(campus.x + 70f, campus.z + CampusGateZ * 4f), 220f).HasValue) pads++;
            Debug.Log($"[HoE Builder] Aviation: {pads} helipads, {helis} helicopters.");
            BuildAirport(root);
        }

        /// <summary>
        /// Cairo International Airport, north of the Cairo-Ismailia road near its real place (30.1219 N, 31.4056 E), laid out
        /// along the road: a 3.3 km runway with its markings, a taxiway and links, the apron, the terminal (with its Arabic
        /// sign), the control tower, airliners at the jet bridges and one landing / taking off every minute, an access road,
        /// a helipad. Roadside towers and compounds that would stand on the airfield are removed.
        /// </summary>
        static void BuildAirport(Transform parent)
        {
            var pts = DesertRoadPts;
            if (pts == null || pts.Count < 3) { Debug.LogWarning("[HoE Builder] No desert road: no airport."); return; }
            var arp2 = LatLon(30.1219, 31.4056); var arp = new Vector3(arp2.x, 0f, arp2.y);
            int bi = 0; float bd = float.MaxValue;
            for (int i = 0; i < pts.Count; i++) { float d = Vector3.Distance(new Vector3(pts[i].x, 0f, pts[i].z), arp); if (d < bd) { bd = d; bi = i; } }
            var P = new Vector3(pts[bi].x, 0f, pts[bi].z);
            var dir = pts[Mathf.Min(bi + 2, pts.Count - 1)] - pts[Mathf.Max(bi - 2, 0)]; dir.y = 0f; dir.Normalize();
            var n = new Vector3(-dir.z, 0f, dir.x); if (n.z < 0f) n = -n;            // the north side of the road
            var C = P + n * 1100f;                                                   // the runway's middle
            var root = new GameObject("Cairo International Airport").transform; root.SetParent(parent, false);
            var lit = Shader.Find("Universal Render Pipeline/Lit");
            Material Flat(string nm, Color c, float sm) { var m = new Material(lit) { name = nm }; m.SetColor("_BaseColor", c); m.SetFloat("_Smoothness", sm); return Persist(m, $"{GenDir}/Materials/{nm}.mat"); }
            var asphaltSpec = MapMaterialFor("Road_Asphalt");
            var asphalt = asphaltSpec.HasValue ? MakeLitMaterial(lit, "Road_Asphalt", asphaltSpec.Value) : Flat("Airport_Asphalt", new Color(0.22f, 0.22f, 0.23f), 0.15f);
            var white = Flat("Airport_Paint_White", new Color(0.92f, 0.92f, 0.9f), 0.2f);
            var yellow = Flat("Airport_Paint_Yellow", new Color(0.95f, 0.75f, 0.1f), 0.2f);
            var concrete = Flat("Airport_Apron_Concrete", new Color(0.66f, 0.65f, 0.62f), 0.12f);

            // the airfield's ground (just under road level, so the road stays on top)
            var slab = GameObject.CreatePrimitive(PrimitiveType.Cube);
            slab.name = "Airport ground"; slab.transform.SetParent(root, false);
            slab.transform.SetPositionAndRotation(C - n * 300f + Vector3.up * (-0.08f - 0.5f), Quaternion.LookRotation(dir));
            slab.transform.localScale = new Vector3(1900f, 1f, 4300f);
            var sandMat = AssetDatabase.LoadAssetAtPath<Material>($"{GenDir}/Materials/Desert_Sand_Tiled.mat");
            if (sandMat) slab.GetComponent<Renderer>().sharedMaterial = sandMat;

            // runway, taxiway, links, apron and their paint
            var mb = new MeshBuild(4);       // 0 asphalt, 1 white, 2 yellow, 3 concrete
            var right = Quaternion.LookRotation(dir) * Vector3.right;
            void Q(Vector3 c, Vector3 along, float len, float wid, float y, int sub)
            {
                var a = along.normalized * len * 0.5f; var w = Vector3.Cross(Vector3.up, along.normalized) * wid * 0.5f;
                var up = Vector3.up * y;
                mb.QuadFacing(sub, c - a - w + up, c - a + w + up, c + a + w + up, c + a - w + up, Vector3.up);
            }
            Q(C, dir, 3300f, 60f, 0f, 0);
            Q(C + right * 29f, dir, 3300f, 0.9f, 0.012f, 1); Q(C - right * 29f, dir, 3300f, 0.9f, 0.012f, 1);
            for (float sx = -1560f; sx <= 1560f; sx += 60f) Q(C + dir * sx, dir, 30f, 0.9f, 0.012f, 1);          // centre line
            foreach (float end in new[] { -1, 1 })
            {
                var e = C + dir * (end * 1650f);
                for (int k = 0; k < 8; k++)                                                                 // threshold piano keys
                {
                    float off = 4f + k * 3f;
                    Q(e - dir * (end * 25f) + right * off, dir, 30f, 1.8f, 0.012f, 1);
                    Q(e - dir * (end * 25f) - right * off, dir, 30f, 1.8f, 0.012f, 1);
                }
                foreach (float off in new[] { 9f, 13f })                                                   // aiming point / touchdown bars
                {
                    Q(e - dir * (end * 330f) + right * off, dir, 45f, 3f, 0.012f, 1);
                    Q(e - dir * (end * 330f) - right * off, dir, 45f, 3f, 0.012f, 1);
                }
            }
            var taxi = C - n * 190f;
            Q(taxi, dir, 3000f, 23f, 0f, 0);
            Q(taxi, dir, 3000f, 0.4f, 0.012f, 2);
            foreach (float sx in new[] { -1300f, -450f, 450f, 1300f }) { Q(C + dir * sx - n * 95f, n, 190f, 23f, 0.001f, 0); Q(C + dir * sx - n * 95f, n, 190f, 0.4f, 0.013f, 2); }
            var apron = C - n * 420f;
            Q(apron, dir, 620f, 250f, 0.002f, 3);
            Q(apron + n * 140f, n, 40f, 23f, 0.001f, 0);                                                   // apron to taxiway
            var mesh = mb.ToMesh("Airfield");
            MeshObject("Airfield (runway 05/23, taxiway, apron)", SaveMesh(mesh, "Airfield"), new[] { asphalt, white, yellow, concrete }, root, Vector3.zero, false);

            // the terminal: landside (+Z of the model) faces the road, the jet bridges face the apron
            var T = C - n * 600f;
            var term = InstantiateAsset($"{AviationDir}/Terminal_Airport.glb", "Terminal");
            if (term)
            {
                term.transform.SetParent(root, true);
                term.transform.SetPositionAndRotation(T, Quaternion.LookRotation(-n));
                foreach (var mf in term.GetComponentsInChildren<MeshFilter>()) if (!mf.GetComponent<Collider>()) mf.gameObject.AddComponent<MeshCollider>().sharedMesh = mf.sharedMesh;
                var slot = FindDeep(term.transform, "SignSlot_AR");
                if (slot)
                {
                    var sign = new GameObject("SignText"); sign.transform.SetParent(slot, false);
                    sign.transform.localPosition = Vector3.forward * 0.05f;
                    var st = sign.AddComponent<SignText>();
                    st.arabic = "مطار القاهرة الدولي"; st.english = ""; st.size = new Vector2(36f, 2.4f); st.color = Color.white;
                }
                // airliners at two of the three jet bridges (nose in, the bridge at the front left door)
                foreach (var bridge in new[] { "JetBridge_A", "JetBridge_C" })
                {
                    var jb = FindDeep(term.transform, bridge);
                    if (!jb) continue;
                    var f = -n; var planeRight = Vector3.Cross(Vector3.up, f);
                    var at = new Vector3(jb.position.x, 0f, jb.position.z) + n * 11f + planeRight * 2.1f;
                    var pl = InstantiateAsset($"{AviationDir}/Plane_Airliner.glb", "Airliner at " + bridge);
                    if (pl) { pl.transform.SetParent(root, true); pl.transform.SetPositionAndRotation(at, Quaternion.LookRotation(f)); }
                }
            }
            // one more on a remote stand, and the control tower
            var remote = InstantiateAsset($"{AviationDir}/Plane_Airliner.glb", "Airliner (remote stand)");
            if (remote) { remote.transform.SetParent(root, true); remote.transform.SetPositionAndRotation(apron + dir * 230f + n * 40f, Quaternion.LookRotation(dir)); }
            var tower = InstantiateAsset($"{AviationDir}/ControlTower.glb", "Control tower");
            if (tower)
            {
                tower.transform.SetParent(root, true);
                tower.transform.SetPositionAndRotation(T + dir * 330f - n * 20f, Quaternion.LookRotation(n));
                foreach (var mf in tower.GetComponentsInChildren<MeshFilter>()) if (!mf.GetComponent<Collider>()) mf.gameObject.AddComponent<MeshCollider>().sharedMesh = mf.sharedMesh;
            }
            // traffic: one airliner lands, the next takes off
            var flyer = InstantiateAsset($"{AviationDir}/Plane_Airliner.glb", "Airliner (in flight)");
            if (flyer)
            {
                flyer.transform.SetParent(root, true);
                var at = root.gameObject.AddComponent<AirTraffic>();
                at.plane = flyer.transform; at.gear = FindDeep(flyer.transform, "Gear");
                at.runwayStart = C - dir * 1650f; at.runwayEnd = C + dir * 1650f;
            }
            // the access road from the terminal's kerb down to the desert road
            var kerb = T - n * 75f;
            int ri = 0; float rd = float.MaxValue;
            for (int i = 0; i < pts.Count; i++) { float d = Vector3.Distance(new Vector3(pts[i].x, 0f, pts[i].z), kerb); if (d < rd) { rd = d; ri = i; } }
            var roadEnd = new Vector3(pts[ri].x, 0f, pts[ri].z);
            var rb = new MeshBuild(2);
            var v = roadEnd - kerb; float L = v.magnitude; var mid = (kerb + roadEnd) * 0.5f;
            var a2 = v.normalized * L * 0.5f; var w2 = Vector3.Cross(Vector3.up, v.normalized);
            rb.QuadFacing(0, mid - a2 - w2 * 7f + Vector3.up * 0.01f, mid - a2 + w2 * 7f + Vector3.up * 0.01f, mid + a2 + w2 * 7f + Vector3.up * 0.01f, mid + a2 - w2 * 7f + Vector3.up * 0.01f, Vector3.up);
            for (float sx = -L * 0.5f + 5f; sx < L * 0.5f - 5f; sx += 12f)
            { var c2 = mid + v.normalized * sx; rb.QuadFacing(1, c2 - v.normalized * 3f - w2 * 0.12f + Vector3.up * 0.02f, c2 - v.normalized * 3f + w2 * 0.12f + Vector3.up * 0.02f, c2 + v.normalized * 3f + w2 * 0.12f + Vector3.up * 0.02f, c2 + v.normalized * 3f - w2 * 0.12f + Vector3.up * 0.02f, Vector3.up); }
            MeshObject("Airport access road", SaveMesh(rb.ToMesh("AirportRoad"), "AirportRoad"), new[] { asphalt, white }, root, Vector3.zero, false);
            // a helipad on the landside, names for the map
            var padSpot = T - dir * 170f - n * 95f;
            var pad = InstantiateAsset($"{AviationDir}/Helipad.glb", "Helipad (Airport)");
            if (pad)
            {
                pad.transform.SetParent(root, true); pad.transform.position = padSpot + Vector3.up * 0.03f;
                var box = pad.AddComponent<BoxCollider>(); box.center = new Vector3(0f, -0.075f, 0f); box.size = new Vector3(22f, 0.15f, 22f);
                AddMapLabel(root, "Helipad", pad.transform.position, HeroesOfEgypt.UI.MapLabel.Kind.Helipad);
            }
            AddMapLabel(root, "Cairo International Airport", T, HeroesOfEgypt.UI.MapLabel.Kind.Airport);

            // clear the airfield: roadside towers, billboards and compound buildings standing on it
            Physics.SyncTransforms();
            var cols = Physics.OverlapBox(C - n * 300f + Vector3.up * 40f, new Vector3(950f, 38f, 2150f), Quaternion.LookRotation(dir), ~0, QueryTriggerInteraction.Ignore);
            var gone = new HashSet<GameObject>();
            foreach (var col in cols)
            {
                if (!col || col.bounds.max.y < 1.6f || col.transform.IsChildOf(root)) continue;
                var t = col.transform;
                while (t.parent != null && t.parent.parent != null && !t.parent.name.StartsWith("Compound_")) t = t.parent;
                if (t.parent == null) continue;                                         // a whole scene root (the road, the desert): keep
                string rn = t.root.name;
                if (rn.StartsWith("SUTech") || rn.StartsWith("Aviation") || rn.StartsWith("Skyline")) continue;
                gone.Add(t.gameObject);
            }
            foreach (var g in gone) if (g) Object.DestroyImmediate(g);
            Debug.Log($"[HoE Builder] Cairo International Airport at {C} (runway 3.3 km along the road, {gone.Count} roadside objects cleared off the airfield).");
        }


        // ---------- the Nile: Qasr el-Nil Bridge, the jet-car dock, Captain Hamada's tour, feluccas (Art/Boats) ----------

        internal const string BoatsDir = Root + "/Art/Boats";
        internal const float NileWaterY = -0.06f;
        const double DockLat = 30.0442, BridgeLat = 30.0437;
        const float BridgeDeck = 8f, BridgeRamp = 64f;
        static bool _dockDone;
        static Vector3 _dockBank, _dockToWater;

        /// <summary>The Corniche point for the Nile Jet Cars dock: the Downtown bank just north of the Qasr el-Nil Bridge,
        /// at the end of Qasr el-Nil Street from Tahrir (real boat docks line the Corniche there), and the direction out over
        /// the water.</summary>
        internal static bool NileDockSpot(out Vector3 bank, out Vector3 toWater)
        {
            if (!_dockDone)
            {
                _dockDone = true;
                var rows = NileRows();
                float z = LatLon(DockLat, 31.2320).y;
                int r = Mathf.FloorToInt((z - NileZMin) / NileRow);
                float BankX(int row) => rows.TryGetValue(row, out var xs) && xs.Length >= 2 ? xs[xs.Length - 1] : float.NaN;
                float x0 = BankX(r), xa = BankX(r - 6), xb = BankX(r + 6);
                if (!float.IsNaN(x0) && !float.IsNaN(xa) && !float.IsNaN(xb))
                {
                    _dockBank = new Vector3(x0, 0f, NileZMin + r * NileRow + NileRow * 0.5f);
                    var along = new Vector3(xb - xa, 0f, 12f * NileRow).normalized;
                    var n = new Vector3(along.z, 0f, -along.x);
                    if (n.x > 0f) n = -n;                                      // the river lies west of the Downtown bank
                    _dockToWater = n;
                }
            }
            bank = _dockBank; toWater = _dockToWater;
            return _dockToWater != Vector3.zero;
        }

        /// <summary>Where the Qasr el-Nil Bridge meets the Downtown bank (east) and Gezira island (west).</summary>
        static (Vector3 east, Vector3 west)? QasrElNilBridgeLine()
        {
            var rows = NileRows();
            float z = LatLon(BridgeLat, 31.2316).y;
            int r = Mathf.FloorToInt((z - NileZMin) / NileRow);
            if (!rows.TryGetValue(r, out var xs) || xs.Length < 4) return null;
            float zc = NileZMin + r * NileRow + NileRow * 0.5f;
            return (new Vector3(xs[xs.Length - 1], 0f, zc), new Vector3(xs[xs.Length - 2], 0f, zc));
        }

        /// <summary>A point on the Nile's eastern channel (the Downtown side) at z: frac 0 = the island's bank, 1 = Downtown's.</summary>
        internal static Vector3? ChannelPoint(float z, float frac)
        {
            var rows = NileRows();
            if (!rows.TryGetValue(Mathf.FloorToInt((z - NileZMin) / NileRow), out var xs) || xs.Length < 2) return null;
            return new Vector3(Mathf.Lerp(xs[xs.Length - 2], xs[xs.Length - 1], frac), NileWaterY, z);
        }

        static List<Vector3> ChannelRoute(params (float z, float frac)[] pts) =>
            pts.Select(p => ChannelPoint(p.z, p.frac)).Where(p => p.HasValue).Select(p => p.Value).ToList();

        /// <summary>A loop up the channel on the right-hand side and back down the other side.</summary>
        internal static Vector3[] ChannelLoop(float z0, float z1, float fracUp, float fracDown, float step)
        {
            var list = new List<Vector3>();
            for (float z = z0; z <= z1; z += step) { var p = ChannelPoint(z, fracUp); if (p.HasValue) list.Add(p.Value); }
            for (float z = z1; z >= z0; z -= step) { var p = ChannelPoint(z, fracDown); if (p.HasValue) list.Add(p.Value); }
            return list.ToArray();
        }

        /// <summary>The river's outline for the boats (NileWater: x-spans per 8 m row).</summary>
        static NileWater BakeNileWater(Transform parent)
        {
            var rows = NileRows();
            if (rows.Count == 0) return null;
            int first = rows.Keys.Min(), last = rows.Keys.Max();
            var starts = new List<int>(); var spans = new List<float>();
            for (int r = first; r <= last; r++)
            {
                starts.Add(spans.Count);
                if (rows.TryGetValue(r, out var xs)) for (int i = 0; i + 1 < xs.Length; i += 2) { spans.Add(xs[i]); spans.Add(xs[i + 1]); }
            }
            starts.Add(spans.Count);
            var go = new GameObject("NileWater (boats)"); go.transform.SetParent(parent, false);
            var w = go.AddComponent<NileWater>();
            w.surfaceY = NileWaterY; w.zMin = NileZMin; w.rowSize = NileRow; w.firstRow = first;
            w.rowStart = starts.ToArray(); w.spans = spans.ToArray();
            return w;
        }

        /// <summary>Invisible railings along the Corniche at the back of the embankment's walkway (1.2 m in from the water):
        /// heroes and cars stay on the bank. A gap where the dock's gangway lands.</summary>
        static void BuildCornicheRailings(Transform parent, Vector3 gapAt, float gapHalf)
        {
            var rows = NileRows();
            var chunks = new Dictionary<int, MeshBuild>();
            const float Bottom = -1.2f, Top = 2.4f, Back = 1.2f;
            var gap = new Vector3(gapAt.x, 0f, gapAt.z);
            void Wall(MeshBuild wm, Vector3 p, Vector3 q)
            {
                int seg = Vector3.Distance(p, gap) < 14f ? 8 : 1;                        // fine pieces only near the gap
                for (int k = 0; k < seg; k++)
                {
                    var u = Vector3.Lerp(p, q, k / (float)seg); var v = Vector3.Lerp(p, q, (k + 1) / (float)seg);
                    if (gapHalf > 0f && Vector3.Distance((u + v) * 0.5f, gap) < gapHalf) continue;
                    var n = Vector3.Cross(Vector3.up, v - u).normalized;
                    var a = new Vector3(u.x, Bottom, u.z); var b = new Vector3(v.x, Bottom, v.z);
                    var c = new Vector3(v.x, Top, v.z); var d = new Vector3(u.x, Top, u.z);
                    wm.QuadFacing(0, a, b, c, d, n);
                    wm.QuadFacing(0, a, b, c, d, -n);
                }
            }
            foreach (var kv in rows.OrderBy(k => k.Key))
            {
                int r = kv.Key; var xs = kv.Value;
                float z0 = NileZMin + r * NileRow + NileRow * 0.5f, z1 = z0 + NileRow;
                rows.TryGetValue(r + 1, out var next);
                for (int i = 0; i + 1 < xs.Length; i += 2)
                {
                    float a0 = xs[i], b0 = xs[i + 1], a1 = a0, b1 = b0;
                    if (next != null)
                    {
                        float best = 0f;
                        for (int j = 0; j + 1 < next.Length; j += 2)
                        {
                            float ov = Mathf.Min(b0, next[j + 1]) - Mathf.Max(a0, next[j]);
                            if (ov > best) { best = ov; a1 = next[j]; b1 = next[j + 1]; }
                        }
                        if (best <= 0f) { a1 = a0; b1 = b0; }
                    }
                    int key = r / 120;
                    if (!chunks.TryGetValue(key, out var mb)) chunks[key] = mb = new MeshBuild(1);
                    Wall(mb, new Vector3(a0 - Back, 0f, z0), new Vector3(a1 - Back, 0f, z1));
                    Wall(mb, new Vector3(b0 + Back, 0f, z0), new Vector3(b1 + Back, 0f, z1));
                }
            }
            var root = new GameObject("Corniche railings (invisible colliders)").transform; root.SetParent(parent, false);
            foreach (var kv in chunks)
            {
                string nm = "NileRail_" + kv.Key;
                var g = new GameObject(nm); g.transform.SetParent(root, false);
                g.AddComponent<MeshCollider>().sharedMesh = SaveMesh(kv.Value.ToMesh(nm), nm);
            }
        }

        /// <summary>A street lamp with its light (switched on at night by WeatherSystem) at a base point, arm toward the street.</summary>
        static void LampAt(Transform parent, Vector3 basePos, Vector3 toStreet, string name)
        {
            var lamp = PlaceGlb($"{Art}/Props/StreetLamp.glb", name, basePos, 0f, parent, true);
            if (lamp == null) return;
            lamp.transform.rotation = Quaternion.LookRotation(toStreet) * Quaternion.Euler(0f, FrontYaw(lamp), 0f);
            SnapBottom(lamp, basePos.y);
            var lb = RendererBounds(lamp);
            var head = new Vector3(lb.center.x, lb.max.y - 0.35f, lb.center.z);
            var sl = new GameObject("LampLight").AddComponent<Light>();
            sl.transform.SetParent(lamp.transform, true);
            sl.transform.SetPositionAndRotation(head, Quaternion.LookRotation(Vector3.down, toStreet));
            sl.type = LightType.Spot; sl.spotAngle = 130f; sl.innerSpotAngle = 70f; sl.range = 24f;
            float h = head.y - basePos.y;
            sl.intensity = 0.7f * h * h; sl.shadows = LightShadows.None; sl.color = new Color(1f, 0.85f, 0.64f);
        }

        internal static float GroundYAt(Vector3 p, float fallback = -0.1f) =>
            Physics.Raycast(new Vector3(p.x, 40f, p.z), Vector3.down, out var h, 80f, ~0, QueryTriggerInteraction.Ignore) && h.point.y < 3f ? h.point.y : fallback;

        /// <summary>
        /// The Qasr el-Nil Bridge (opened 1933, where Cairo's first Nile bridge stood from 1871) across the eastern channel
        /// from Downtown to Gezira: road deck, raised pavements, green steel side girders and railings, stone piers, stone
        /// pedestals at the ends, ramps to the ground, lamps. Walkable (one mesh collider); boats pass between the piers.
        /// </summary>
        static void BuildQasrElNilBridge(Transform parent)
        {
            var line = QasrElNilBridgeLine();
            if (!line.HasValue) return;
            var (E, W) = line.Value;
            var lit = Shader.Find("Universal Render Pipeline/Lit");
            Material Flat(string nm, Color col, float sm) { var mm = new Material(lit) { name = nm }; mm.SetColor("_BaseColor", col); mm.SetFloat("_Smoothness", sm); return Persist(mm, $"{GenDir}/Materials/{nm}.mat"); }
            var asphaltSpec = MapMaterialFor("Road_Asphalt");
            var asphalt = asphaltSpec.HasValue ? MakeLitMaterial(lit, "Road_Asphalt", asphaltSpec.Value) : Flat("Bridge_Asphalt", new Color(0.22f, 0.22f, 0.23f), 0.15f);
            var pave = Flat("Bridge_Pavement", new Color(0.62f, 0.6f, 0.56f), 0.15f);
            var steel = Flat("Bridge_Steel_Green", new Color(0.19f, 0.27f, 0.25f), 0.35f);
            var stone = Flat("Bridge_Stone", new Color(0.74f, 0.64f, 0.5f), 0.1f);
            var a = (W - E).normalized;                       // along: Downtown -> Gezira
            var sd = Vector3.Cross(Vector3.up, a);            // across
            var up = Vector3.up;
            Vector3 footE = E - a * BridgeRamp, footW = W + a * BridgeRamp;
            footE.y = GroundYAt(footE) + 0.03f; footW.y = GroundYAt(footW) + 0.03f;
            var path = new[] { footE, E + up * BridgeDeck, W + up * BridgeDeck, footW };
            const float Road = 7f, Walk = 10f, Kerb = 0.2f, Girder = 1.6f, Rail = 1.05f;
            var mb = new MeshBuild(4);                         // 0 road, 1 pavement, 2 steel, 3 stone
            for (int i = 0; i + 1 < path.Length; i++)
            {
                var p = path[i]; var q = path[i + 1];
                mb.QuadFacing(0, p - sd * Road, p + sd * Road, q + sd * Road, q - sd * Road, up);
                foreach (float side in new[] { -1f, 1f })
                {
                    var o = sd * side;
                    mb.QuadFacing(1, p + o * Road + up * Kerb, p + o * Walk + up * Kerb, q + o * Walk + up * Kerb, q + o * Road + up * Kerb, up);
                    mb.QuadFacing(1, p + o * Road, q + o * Road, q + o * Road + up * Kerb, p + o * Road + up * Kerb, -o);
                    mb.QuadFacing(2, p + o * Walk - up * Girder, q + o * Walk - up * Girder, q + o * Walk + up * Kerb, p + o * Walk + up * Kerb, o);
                    mb.QuadFacing(2, p + o * (Walk - 0.4f) - up * Girder, q + o * (Walk - 0.4f) - up * Girder, q + o * (Walk - 0.4f), p + o * (Walk - 0.4f), -o);
                    mb.QuadFacing(2, p + o * (Walk - 0.4f) - up * Girder, p + o * Walk - up * Girder, q + o * Walk - up * Girder, q + o * (Walk - 0.4f) - up * Girder, -up);
                    var r0 = p + o * Walk + up * Kerb; var r1 = q + o * Walk + up * Kerb;
                    mb.QuadFacing(2, r0, r1, r1 + up * Rail, r0 + up * Rail, o);
                    mb.QuadFacing(2, r0, r1, r1 + up * Rail, r0 + up * Rail, -o);
                    mb.QuadFacing(2, r0 + up * Rail, r1 + up * Rail, r1 + up * Rail - o * 0.15f, r0 + up * Rail - o * 0.15f, up);   // handrail
                }
                mb.QuadFacing(2, p - sd * (Walk - 0.4f) - up * 0.5f, p + sd * (Walk - 0.4f) - up * 0.5f, q + sd * (Walk - 0.4f) - up * 0.5f, q - sd * (Walk - 0.4f) - up * 0.5f, -up);
            }
            // stone piers in the river (boats run between them) and pedestals at the four ends
            foreach (float f in new[] { 0.2f, 0.4f, 0.6f, 0.8f })
            {
                var c = Vector3.Lerp(E, W, f);
                mb.Block(3, 3, c.x - 1.6f, c.z - 11.2f, c.x + 1.6f, c.z + 11.2f, -1.2f, BridgeDeck - 0.5f + 1.2f);
            }
            foreach (var foot in new[] { footE, footW })
                foreach (float side in new[] { -1f, 1f })
                {
                    var c = foot + sd * side * (Walk + 1.1f);
                    mb.Block(3, 3, c.x - 0.9f, c.z - 0.9f, c.x + 0.9f, c.z + 0.9f, foot.y - 0.2f, 2.8f);
                }
            var root = new GameObject("Qasr el-Nil Bridge").transform; root.SetParent(parent, false);
            var mesh = SaveMesh(mb.ToMesh("QasrElNilBridge"), "QasrElNilBridge");
            var go = MeshObject("Qasr el-Nil Bridge (deck)", mesh, new[] { asphalt, pave, steel, stone }, root, Vector3.zero, true);
            go.AddComponent<MeshCollider>().sharedMesh = mesh;
            // lamps over the piers, both sides, facing the road
            foreach (float f in new[] { 0.2f, 0.4f, 0.6f, 0.8f })
                foreach (float side in new[] { -1f, 1f })
                {
                    var b = Vector3.Lerp(E, W, f) + up * (BridgeDeck + Kerb) + sd * side * (Walk - 0.6f);
                    LampAt(root, b, -sd * side, "StreetLamp (Qasr el-Nil Bridge)");
                }
            AddMapLabel(root, "Qasr el-Nil Bridge", Vector3.Lerp(E, W, 0.5f) + up * BridgeDeck, HeroesOfEgypt.UI.MapLabel.Kind.Place);
            Debug.Log($"[HoE Builder] Qasr el-Nil Bridge from {E} to {W} ({Vector3.Distance(E, W):0} m over the water).");
        }

        internal static GameObject NpcFigure(string who)
        {
            var prefab = AssetDatabase.LoadAssetAtPath<GameObject>($"{GenDir}/People/{who}.prefab");
            if (prefab == null) return null;
            var g = Object.Instantiate(prefab);
            g.name = who;
            foreach (var c in g.GetComponentsInChildren<Pedestrian>(true)) Object.DestroyImmediate(c);
            foreach (var c in g.GetComponentsInChildren<NpcDialogueClient>(true)) Object.DestroyImmediate(c);
            foreach (var c in g.GetComponentsInChildren<NavMeshAgent>(true)) Object.DestroyImmediate(c);
            foreach (var c in g.GetComponentsInChildren<Collider>(true)) Object.DestroyImmediate(c);
            g.SetActive(true);
            return g;
        }

        /// <summary>Someone sitting aboard a boat: hips at a seat point in the boat's model space, facing a direction.</summary>
        internal static GameObject SeatedNpc(string who, Transform boat, Vector3 hipLocal, Vector3 faceLocal)
        {
            var g = NpcFigure(who);
            if (g == null) return null;
            g.name = who + " (aboard)";
            if (!g.TryGetComponent(out SitPose sit)) sit = g.AddComponent<SitPose>();
            sit.sitting = true;
            float hip = 0.9f;
            foreach (var t in g.GetComponentsInChildren<Transform>(true)) if (t.name == "Hips") { hip = Mathf.Max(0.5f, t.position.y - g.transform.position.y); break; }
            g.transform.SetParent(boat, false);
            g.transform.localPosition = hipLocal - Vector3.up * hip;
            g.transform.localRotation = Quaternion.LookRotation(faceLocal);
            return g;
        }

        internal static GameObject StandingNpc(string who, Transform parent, Vector3 feet, Vector3 face)
        {
            var g = NpcFigure(who);
            if (g == null) return null;
            g.transform.SetParent(parent, true);
            face.y = 0f;
            g.transform.SetPositionAndRotation(feet, Quaternion.LookRotation(face.sqrMagnitude > 1e-4f ? face : Vector3.forward));
            return g;
        }

        /// <summary>A boat from the Nile kit: DrivableCar (seats, getting in, the camera) + Boat (riding the water).</summary>
        internal static DrivableCar MakeBoat(Transform parent, string file, string displayName, Vector3 pos, Quaternion rot, float maxSpeed, int passengers, Vector3[] hips, bool collider)
        {
            string path = $"{BoatsDir}/{file}";
            var go = InstantiateAsset(path, displayName);
            if (go == null) return null;
            go.transform.SetParent(parent, true);
            go.transform.SetPositionAndRotation(pos, rot);
            MarkVehicle(go);
            if (collider) AddBoxCollider(go);
            var dc = MakeDrivable(go, path, displayName, maxSpeed, passengers);
            if (dc == null) return null;
            dc.modelYaw = 0f;                                          // the kit's bows face +Z
            dc.seatHips = hips; dc.openTop = hips != null;
            var boat = go.AddComponent<Boat>();
            boat.maxSpeed = maxSpeed;
            return dc;
        }

        internal static readonly Vector3[] JetCarSeats = { new Vector3(-0.34f, 0.40f, -0.26f), new Vector3(0.34f, 0.40f, -0.26f) };
        static readonly Vector3[] SpeedboatSeats = { new Vector3(0.5f, 0.66f, 0.2f), new Vector3(-0.5f, 0.66f, 0.2f),
                                                     new Vector3(0.62f, 0.64f, -1.9f), new Vector3(0f, 0.64f, -1.9f), new Vector3(-0.62f, 0.64f, -1.9f) };

        /// <summary>
        /// The Nile comes alive by Downtown: the Qasr el-Nil Bridge; on the Corniche just north of it the "Nile Jet Cars"
        /// pontoon (gangway, ramp, sign, lamps, palms) where three jet cars can be rented for 8 minutes and Captain Hamada
        /// runs a speedboat tour past Gezira and the Cairo Tower; feluccas sailing and jet cars cruising up and down the
        /// channel. The river's outline (NileWater) keeps boats off the banks and invisible railings keep walkers off the
        /// water. The walk from Tahrir along Qasr el-Nil Street is kept clear of the distant city.
        /// </summary>
        static void BuildNileBoats()
        {
            if (AssetDatabase.LoadAssetAtPath<GameObject>($"{BoatsDir}/NileDock_Rental.glb") == null)
            { Debug.LogWarning("[HoE Builder] Nile boats kit missing (run Tools/blender_build_nile_boats.py)."); return; }
            if (NileRows().Count == 0) return;
            Physics.SyncTransforms();
            var root = new GameObject("Nile boats (bridge, dock, jet cars, tour, feluccas)").transform;
            BakeNileWater(root);
            BuildQasrElNilBridge(root);
            if (!NileDockSpot(out var bank, out var toWater)) { Debug.LogWarning("[HoE Builder] No Corniche bank found for the Nile dock."); return; }
            var rnd = new System.Random(1933);

            // ---- the pontoon: its gangway rests on the embankment's walkway (0.7 m), 0.6 m in from the water ----
            var dockRot = Quaternion.LookRotation(toWater);
            var right = dockRot * Vector3.right;
            const float WalkwayY = 0.7f, DeckY = NileWaterY + 0.4f;
            float rise = WalkwayY - DeckY;
            float slope = Mathf.Asin(Mathf.Clamp(rise / 5f, -1f, 1f));
            float reach = 2.85f + 5f * Mathf.Cos(slope);                        // hinge z -2.85, gangway 5 m long
            var dockPos = bank + toWater * (reach - 0.6f); dockPos.y = NileWaterY;
            var dock = InstantiateAsset($"{BoatsDir}/NileDock_Rental.glb", "Nile Jet Cars dock");
            if (dock == null) return;
            dock.transform.SetParent(root, true);
            dock.transform.SetPositionAndRotation(dockPos, dockRot);
            var gw = FindDeep(dock.transform, "Gangway");
            if (gw) gw.localRotation = gw.localRotation * Quaternion.Euler(slope * Mathf.Rad2Deg - 13.89f, 0f, 0f);
            foreach (var mf in dock.GetComponentsInChildren<MeshFilter>())
                if (!mf.GetComponent<Collider>() && !mf.name.StartsWith("SignFace")) mf.gameObject.AddComponent<MeshCollider>().sharedMesh = mf.sharedMesh;
            var bd = dock.AddComponent<BoatDock>();
            bd.radius = 18f;
            var step = new GameObject("Step (where you land)").transform; step.SetParent(dock.transform, false);
            step.localPosition = new Vector3(-2.8f, 0.45f, 2.1f);
            bd.step = step;
            // the sign over the kiosk, both faces
            foreach (var (z, yaw) in new[] { (-1.754f - 0.03f, 180f), (-1.646f + 0.03f, 0f) })
            {
                var sign = new GameObject("SignText"); sign.transform.SetParent(dock.transform, false);
                sign.transform.localPosition = new Vector3(2.0f, 3.85f, z);
                sign.transform.localRotation = Quaternion.Euler(0f, yaw, 0f);
                var st = sign.AddComponent<SignText>();
                st.arabic = "رحلات النيل - جيت كار"; st.english = "NILE JET CARS - RIDES & RENTALS";
                st.size = new Vector2(3.2f, 0.74f); st.color = new Color(0.114f, 0.247f, 0.478f);
            }
            // two lamps on the pontoon for the evening crowds
            foreach (float x in new[] { -6.5f, 6.5f })
            {
                var l = new GameObject("DockLamp").AddComponent<Light>();
                l.transform.SetParent(dock.transform, false); l.transform.localPosition = new Vector3(x, 3.2f, 0.8f);
                l.type = LightType.Point; l.range = 12f; l.intensity = 3f; l.color = new Color(1f, 0.84f, 0.62f); l.shadows = LightShadows.None;
            }
            // the ramp from the walkway down to the Corniche pavement
            var lit = Shader.Find("Universal Render Pipeline/Lit");
            var quayMat = AssetDatabase.LoadAssetAtPath<Material>($"{GenDir}/Materials/Outer_Quay.mat");
            var gangTop = bank + right * -5.5f - toWater * 0.6f; gangTop.y = WalkwayY;
            var foot = gangTop - toWater * 4.4f; foot.y = GroundYAt(foot);
            var ramp = GameObject.CreatePrimitive(PrimitiveType.Cube);
            ramp.name = "Dock ramp"; ramp.transform.SetParent(dock.transform, true);
            var rrot = Quaternion.LookRotation(foot - gangTop);
            ramp.transform.SetPositionAndRotation((gangTop + foot) * 0.5f - rrot * Vector3.up * 0.15f, rrot);
            ramp.transform.localScale = new Vector3(2.4f, 0.3f, Vector3.Distance(gangTop, foot) + 0.4f);
            if (quayMat) ramp.GetComponent<Renderer>().sharedMaterial = quayMat;
            BuildCornicheRailings(root, gangTop, 1.4f);
            // the walking map does not join across the ramp and the sloping gangway (people walk it fine, but the route trail
            // stopped on the Corniche, 12 m short of the pontoon): a link from the foot of the ramp to the pontoon's deck
            var linkGo = new GameObject("NavMeshLink (Corniche - ramp - gangway - pontoon)");
            linkGo.transform.SetParent(dock.transform, true);
            linkGo.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
            var deckEnd = gangTop + toWater * 7.0f; deckEnd.y = DeckY + 0.05f;
            var link = linkGo.AddComponent<Unity.AI.Navigation.NavMeshLink>();
            link.agentTypeID = 0;
            link.startPoint = linkGo.transform.InverseTransformPoint(foot + Vector3.up * 0.05f);
            link.endPoint = linkGo.transform.InverseTransformPoint(deckEnd);
            link.width = 1.6f; link.bidirectional = true;

            // ---- three rental jet cars at the mooring spots (bow along the pontoon, driver's side to the deck) ----
            var mooredRot = dockRot * Quaternion.Euler(0f, -90f, 0f);
            int rentals = 0;
            foreach (var (x, file, colour) in new[] { (8.4f, "JetCar_Red.glb", "red jet car"), (2.8f, "JetCar_Yellow.glb", "yellow jet car"), (-2.8f, "JetCar_Lime.glb", "green jet car") })
            {
                var at = dock.transform.TransformPoint(new Vector3(x, 0f, 4.22f)); at.y = NileWaterY;
                var jc = MakeBoat(root, file, $"the {colour} (8 min rental)", at, mooredRot, 16f, 1, JetCarSeats, true);
                if (jc == null) continue;
                var rent = jc.gameObject.AddComponent<BoatRental>();
                rent.minutes = 8f; rent.colourName = colour; rent.mooringPosition = at; rent.mooringRotation = mooredRot;
                rentals++;
            }

            // ---- Captain Hamada's speedboat tour ----
            var speedAt = dock.transform.TransformPoint(new Vector3(-9.6f, 0f, 4.4f)); speedAt.y = NileWaterY;
            var sb = MakeBoat(root, "Speedboat_Nile.glb", "Captain Hamada's speedboat", speedAt, mooredRot, 14f, 4, SpeedboatSeats, true);
            if (sb != null)
            {
                sb.passengersOnly = true;
                var captain = StandingNpc("M_Shirt", root, dock.transform.TransformPoint(new Vector3(-6.4f, 0.4f, 1.7f)), -toWater);
                if (captain != null)
                {
                    captain.name = "Captain Hamada";
                    if (!captain.TryGetComponent(out SitPose _)) captain.AddComponent<SitPose>();
                    var cap = captain.AddComponent<CapsuleCollider>(); cap.center = new Vector3(0f, 0.9f, 0f); cap.height = 1.8f; cap.radius = 0.35f;
                    var tour = captain.AddComponent<NileTour>();
                    tour.boat = sb; tour.mooringPosition = speedAt; tour.mooringRotation = mooredRot;
                    tour.helmHip = SpeedboatSeats[0]; tour.cruise = 0.8f;
                    float dz = dockPos.z;
                    var route = ChannelRoute((dz - 20f, 0.7f), (dz - 190f, 0.7f), (dz - 300f, 0.5f), (dz - 200f, 0.3f), (dz + 30f, 0.25f),
                                             (dz + 230f, 0.25f), (dz + 480f, 0.3f), (dz + 590f, 0.5f), (dz + 480f, 0.72f), (dz + 220f, 0.75f));
                    route.Add(speedAt + toWater * 13f);
                    tour.route = route.ToArray();
                    tour.commentary = new[]
                    {
                        new NileTour.Stop { waypoint = 1, line = "That's the Qasr el-Nil Bridge. It opened in 1933, right where Cairo's very first bridge over the Nile stood - that one opened in 1871." },
                        new NileTour.Stop { waypoint = 4, line = "On your left, Gezira island: gardens, the old sports clubs, and the Cairo Opera House right by the bridge." },
                        new NileTour.Stop { waypoint = 5, line = "And there's the Cairo Tower! 187 metres tall, finished in 1961 - its lattice is shaped like a lotus plant, the flower of ancient Egypt." },
                        new NileTour.Stop { waypoint = 6, line = "The north of the island is Zamalek. The Marriott hotel there began as a palace, built to welcome Empress Eugenie for the opening of the Suez Canal in 1869." },
                        new NileTour.Stop { waypoint = 8, line = "Now the Downtown side - the Corniche. In Ramadan, after iftar, families stroll here until suhoor: feluccas, music, grilled corn and sweet potato carts." },
                        new NileTour.Stop { waypoint = 10, line = "Home again! Hold tight while I bring her alongside. Ramadan Kareem!" },
                    };
                }
            }
            // the kiosk attendant and a dock boy by the jet cars
            StandingNpc("M_Casual", dock.transform, dock.transform.TransformPoint(new Vector3(2.0f, 0.4f, -1.3f)), toWater);
            StandingNpc("M_Worker", dock.transform, dock.transform.TransformPoint(new Vector3(5.6f, 0.4f, 2.0f)), toWater);

            // ---- palms and lamps on the Corniche, lamps along Qasr el-Nil St back to Tahrir ----
            var alongBank = Vector3.Cross(toWater, Vector3.up).normalized;
            for (int k = -4; k <= 3; k++)                                         // not under the bridge's ramp (south)
            {
                if (k == 0) continue;
                var p = bank - toWater * 3.6f + alongBank * (k * 12f + 2f);
                if (Vector3.Distance(p.XZ(), gangTop.XZ()) < 6f) continue;
                p.y = GroundYAt(p);
                if (k % 2 == 0) LampAt(root, p, toWater, "StreetLamp (Corniche)");
                else
                {
                    var palm = InstantiateAsset($"{Art}/Nature/DatePalm.glb", "Palm (Corniche)");
                    if (palm == null) continue;
                    palm.transform.SetParent(root, true); palm.transform.position = p;
                    FitHeight(palm, 9f + rnd.Next(3)); SnapBottom(palm, p.y);
                }
            }
            var tahrir2 = LatLon(30.0444, 31.2357); var tahrir = new Vector3(tahrir2.x, 0f, tahrir2.y);
            var walk = bank - tahrir; walk.y = 0f;
            var wdir = walk.normalized; var wside = Vector3.Cross(Vector3.up, wdir);
            int li = 0;
            for (float d = 100f; d < walk.magnitude - 25f; d += 45f, li++)
            {
                float sideSign = li % 2 == 0 ? 1f : -1f;
                var p = tahrir + wdir * d + wside * sideSign * 11f; p.y = GroundYAt(p);
                LampAt(root, p, -wside * sideSign, "StreetLamp (Qasr el-Nil St)");
            }
            AddMapLabel(root, "Nile Jet Cars & Tours", dockPos, HeroesOfEgypt.UI.MapLabel.Kind.Boats);

            // ---- life on the river: feluccas north of the bridge, jet cars cruising the channel ----
            int ambient = 0;
            // two sailing lanes north of the bridge (the masts are taller than the bridge's deck, so they never sail under it)
            var lanes = new[] { ChannelLoop(dockPos.z + 40f, dockPos.z + 1000f, 0.58f, 0.42f, 80f), ChannelLoop(dockPos.z + 110f, dockPos.z + 1350f, 0.74f, 0.27f, 90f) };
            string[][] crews =
            {
                new[] { "W_Abaya_Floral", "M_Casual", "W_Casual" }, new[] { "M_Hoodie", "W_Abaya_Navy" }, new[] { "M_Worker", "W_Casual", "M_Casual" },
                new[] { "W_Abaya_Black", "M_Suit" }, new[] { "M_Casual", "W_Suit", "M_Hoodie" }, new[] { "W_Abaya_Mocha", "M_Suit" },
            };
            float[] sailYaw = { 22f, -18f, 30f, -26f, 14f, -33f };
            float[] cruiseOf = { 0.85f, 0.7f, 0.78f, 0.62f, 0.9f, 0.68f };
            Color[] glowOf = { new Color(1f, 0.75f, 0.45f), new Color(1f, 0.55f, 0.35f), new Color(0.95f, 0.8f, 0.5f), new Color(1f, 0.62f, 0.3f), new Color(0.9f, 0.7f, 1f), new Color(1f, 0.85f, 0.55f) };
            for (int fi = 0; fi < crews.Length; fi++)
            {
                var fLoop = lanes[fi % 2];
                if (fLoop.Length <= 4) continue;
                int start = ((fi / 2) * fLoop.Length / 3 + (fi % 2) * fLoop.Length / 6) % fLoop.Length;
                var at = fLoop[start]; var nx = fLoop[(start + 1) % fLoop.Length];
                var fel = MakeBoat(root, "Felucca.glb", "felucca", at, Quaternion.LookRotation((nx - at).XZ()), 3.2f, 1, null, false);
                if (fel == null) continue;
                fel.passengersOnly = true;
                var fb = fel.GetComponent<Boat>(); fb.spray = false; fb.turnRate = 18f; fb.acceleration = 0.8f; fb.bob = 0.08f;
                var ap = fel.gameObject.AddComponent<BoatAutopilot>(); ap.route = fLoop; ap.next = (start + 1) % fLoop.Length; ap.cruise = cruiseOf[fi];
                var sail = FindDeep(fel.transform, "Sail"); if (sail) sail.localRotation = Quaternion.Euler(0f, sailYaw[fi], 0f) * sail.localRotation;
                SeatedNpc("M_Farmer", fel.transform, new Vector3(0f, 0.62f, -3.95f), Vector3.forward);            // the ra'is at the tiller
                var crew = crews[fi];
                for (int c = 0; c < crew.Length; c++)
                {
                    float sideX = c % 2 == 0 ? 0.9f : -0.9f;
                    SeatedNpc(crew[c], fel.transform, new Vector3(sideX, 0.5f, -2.2f + c * 1.3f), new Vector3(-sideX, 0f, 0f));
                }
                var glow = new GameObject("Felucca lights").AddComponent<Light>();
                glow.transform.SetParent(fel.transform, false); glow.transform.localPosition = new Vector3(0f, 3f, 0f);
                glow.type = LightType.Point; glow.range = 10f; glow.intensity = 2f; glow.color = glowOf[fi]; glow.shadows = LightShadows.None;
                ambient++;
            }
            // three feluccas moored along the Downtown bank north of the pontoon, lit for the evening crowds
            int moored = 0;
            for (int k = 0; k < 3; k++)
            {
                float z = dockPos.z + 70f + k * 38f;
                var p = ChannelPoint(z, 0.9f); var q = ChannelPoint(z + 12f, 0.9f);
                if (!p.HasValue || !q.HasValue) continue;
                var fel = MakeBoat(root, "Felucca.glb", "felucca (moored)", p.Value, Quaternion.LookRotation((q.Value - p.Value).XZ()), 3.2f, 1, null, false);
                if (fel == null) continue;
                fel.passengersOnly = true;
                var fb = fel.GetComponent<Boat>(); fb.spray = false; fb.bob = 0.05f;
                var sail = FindDeep(fel.transform, "Sail"); if (sail) sail.localRotation = Quaternion.Euler(0f, k % 2 == 0 ? 8f : -10f, 0f) * sail.localRotation;
                SeatedNpc("M_Farmer", fel.transform, new Vector3(0f, 0.62f, -3.95f), Vector3.forward);
                SeatedNpc(k == 1 ? "W_Abaya_Beige" : "M_Casual", fel.transform, new Vector3(0.9f, 0.5f, -1.6f), Vector3.left);
                foreach (float lz in new[] { -2.5f, 1.5f })
                {
                    var l = new GameObject("Felucca string lights").AddComponent<Light>();
                    l.transform.SetParent(fel.transform, false); l.transform.localPosition = new Vector3(0f, 2.2f, lz);
                    l.type = LightType.Point; l.range = 8f; l.intensity = 1.6f; l.color = k == 1 ? new Color(0.6f, 0.85f, 1f) : new Color(1f, 0.7f, 0.4f); l.shadows = LightShadows.None;
                }
                moored++;
            }
            ambient += moored;
            var jLoop = ChannelLoop(dockPos.z - 500f, dockPos.z + 1200f, 0.7f, 0.3f, 100f);
            foreach (var (file, frac) in new[] { ("JetCar_Blue.glb", 0.15f), ("JetCar_Gold.glb", 0.65f) })
            {
                if (jLoop.Length < 4) break;
                int start = (int)(frac * jLoop.Length);
                var at = jLoop[start]; var nx = jLoop[(start + 1) % jLoop.Length];
                var jc = MakeBoat(root, file, "jet car", at, Quaternion.LookRotation((nx - at).XZ()), 16f, 1, JetCarSeats, false);
                if (jc == null) continue;
                jc.passengersOnly = true;
                var ap = jc.gameObject.AddComponent<BoatAutopilot>(); ap.route = jLoop; ap.next = (start + 1) % jLoop.Length; ap.cruise = 0.5f;
                SeatedNpc(rnd.Next(2) == 0 ? "M_Casual" : "M_Hoodie", jc.transform, JetCarSeats[0], Vector3.forward);
                SeatedNpc(rnd.Next(2) == 0 ? "W_Casual" : "M_Shirt", jc.transform, JetCarSeats[1], Vector3.forward);
                ambient++;
            }
            Debug.Log($"[HoE Builder] Nile: dock at {dockPos} with {rentals} rental jet cars, Captain Hamada's tour, {ambient} boats on the river.");
        }

        /// <summary>Al-Hussein University Hospital (Al-Azhar University's teaching hospital, by the university east of
        /// Al-Azhar Mosque): Zain's ambulance runs start here.</summary>
        static void PlaceHospital()
        {
            var kit = LoadShopKit();
            var hm = kit?.modules.FirstOrDefault(m => m.name == "Hospital_Building");
            var go = InstantiateAsset($"{ShopDir}/Hospital_Building.glb", "Al-Hussein University Hospital");
            if (go == null) return;
            var spot = FreeGround(new Vector2(1290f, -190f), new Vector2(19f, 10f), 220f);
            if (!spot.HasValue) { Debug.LogWarning("[HoE Builder] No open lot for the hospital near Al-Azhar University."); Object.DestroyImmediate(go); return; }
            go.transform.position = spot.Value;
            // face the nearest street
            if (FrontNear(new Vector2(spot.Value.x, spot.Value.z), 4f, out var wall, out var n, out _)) go.transform.rotation = Quaternion.LookRotation(-n);
            SnapBottom(go, spot.Value.y);
            foreach (var mf in go.GetComponentsInChildren<MeshFilter>())
                if (!mf.GetComponent<Collider>()) mf.gameObject.AddComponent<BoxCollider>();
            if (hm != null)
            {
                var sign = new GameObject("SignText"); sign.transform.SetParent(go.transform, false);
                sign.transform.localPosition = new Vector3(hm.signCenter[0], hm.signCenter[1], hm.signCenter[2] + 0.03f);
                var st = sign.AddComponent<SignText>();
                st.arabic = "مستشفى الحسين الجامعي"; st.english = "Al-Hussein University Hospital";
                st.size = new Vector2(hm.signSize[0], hm.signSize[1]); st.color = Col(hm.textColor, Color.white);
            }
            Physics.SyncTransforms();
            Debug.Log($"[HoE Builder] Hospital placed at {spot.Value}.");
        }

        /// <summary>Tahrir Square's centre: a round garden around the obelisk inside the roundabout road.</summary>
        static void BuildTahrirGarden(Vector2 xz)
        {
            var lit = Shader.Find("Universal Render Pipeline/Lit");
            var root = new GameObject("Tahrir_Roundabout").transform;
            var asphaltSpec = MapMaterialFor("Road_Asphalt");
            var asphalt = asphaltSpec.HasValue ? MakeLitMaterial(lit, "Road_Asphalt", asphaltSpec.Value) : new Material(lit);
            var grass = new Material(lit) { name = "Tahrir_Garden" }; grass.SetColor("_BaseColor", new Color(0.26f, 0.45f, 0.2f));
            grass = Persist(grass, $"{GenDir}/Materials/Tahrir_Garden.mat");
            GameObject Disc(string n, float r, float y, Material m)
            {
                var g = GameObject.CreatePrimitive(PrimitiveType.Cylinder); g.name = n; g.transform.SetParent(root, false);
                g.transform.position = new Vector3(xz.x, y, xz.y); g.transform.localScale = new Vector3(r * 2f, 0.02f, r * 2f);
                g.GetComponent<Renderer>().sharedMaterial = m; Object.DestroyImmediate(g.GetComponent<Collider>());
                return g;
            }
            Disc("Roundabout_Road", 58f, -0.02f, asphalt);
            Disc("Central_Garden", 36f, 0.0f, grass);
            for (int k = 0; k < 10; k++)                                                       // palms around the garden
            {
                float a = k * Mathf.PI * 2f / 10f;
                var palm = InstantiateAsset($"{Art}/Nature/DatePalm.glb", "Palm");
                if (palm == null) break;
                palm.transform.SetParent(root, true);
                palm.transform.position = new Vector3(xz.x + Mathf.Cos(a) * 31f, 0f, xz.y + Mathf.Sin(a) * 31f);
                FitHeight(palm, 9f + (k % 3));
                SnapBottom(palm, 0f);
            }
        }


        /// <summary>The depth-tested sign text material, saved in a Resources folder so it ships with the game.</summary>
        static void EnsureSignTextMaterial()
        {
            const string dir = Root + "/Resources", path = dir + "/HoE_SignText.mat";
            EnsureFolder(dir);
            var sh = Shader.Find("HoE/SignText");
            if (sh == null) { Debug.LogWarning("[HoE Builder] HoE/SignText shader not found"); return; }
            var m = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (m == null) { m = new Material(sh); m = Persist(m, path); }
            m.shader = sh; EditorUtility.SetDirty(m);
        }

        /// <summary>
        /// The Downtown block models come from an American building pack with US shop signs baked into their ground floors.
        /// Cover each hero building's street front with Egyptian shop modules (the shop types of its district).
        /// </summary>
        static void CoverHeroGroundFloors()
        {
            var kit = LoadShopKit();
            if (kit == null) return;
            var mods = kit.modules.Where(m => m.name.StartsWith("Shop_")).ToArray();
            var parent = new GameObject("ShopFronts_OnHeroBuildings").transform;
            var rnd = new System.Random(4242);
            int placed = 0;
            foreach (var (front, toStreet, along, width, zone, building) in HeroFronts)
            {
                // the American pack's storefront awnings and signboards are separate small meshes in the first 5 m: remove them
                if (building != null)
                {
                    foreach (var g in building.GetComponentsInChildren<Transform>(true).Select(t => t.gameObject)
                                              .Where(PrefabUtility.IsOutermostPrefabInstanceRoot).ToList())
                        PrefabUtility.UnpackPrefabInstance(g, PrefabUnpackMode.Completely, InteractionMode.AutomatedAction);   // allow removing parts
                    // (only the US shop fronts - their "Shops" meshes and thin signs: some models' whole ground floor is its
                    // own 5 m mesh, and deleting that left the floors above floating over the street)
                    float baseY = RendererBounds(building.gameObject).min.y;
                    foreach (var r in building.GetComponentsInChildren<MeshRenderer>(true))
                    {
                        var b = r.bounds;
                        bool usShop = r.name.IndexOf("Shops", System.StringComparison.OrdinalIgnoreCase) >= 0;
                        bool smallBit = b.max.y - baseY < 5.5f && b.size.y < 5f && Mathf.Max(b.size.x, b.size.z) < 3f;
                        if (usShop || smallBit) Object.DestroyImmediate(r.gameObject);
                    }
                    Physics.SyncTransforms();
                }
                string[] types = zone == "AlHussein"
                    ? new[] { "Lanterns", "Brass", "Spices", "Perfume", "Textiles", "Coffee", "Juice", "FulTaameya", "Sweets", "Grocery", "Pharmacy", "Cafe", "Clothes" }
                    : new[] { "Cafe", "Koshari", "FulTaameya", "Sweets", "Bakery", "Juice", "Pharmacy", "Mobile", "Electronics", "Grocery", "Coffee", "Clothes", "Shoes", "Books", "Bank", "Restaurant", "Shawarma" };
                // find the real facade plane: look back at the building from the street side
                if (!StreetY(front + toStreet * 4f, out float gy)) gy = 0f;
                if (!Physics.Raycast(new Vector3(front.x, gy + 1.5f, front.z) + toStreet * 8f, -toStreet, out var hit, 16f, ~0, QueryTriggerInteraction.Ignore)) continue;
                var n = new Vector3(hit.normal.x, 0f, hit.normal.z).normalized;
                if (Vector3.Dot(n, toStreet) < 0.8f) continue;
                float used = -width * 0.5f + 0.3f;
                while (used < width * 0.5f - 3f)
                {
                    string type = types[rnd.Next(types.Length)];
                    var choice = mods.Where(m => m.name.StartsWith("Shop_" + ShopModuleFor(type))).ToArray();
                    if (choice.Length == 0) { used += 1f; continue; }
                    var m = choice[rnd.Next(choice.Length)];
                    if (used + m.width > width * 0.5f - 0.2f) { m = mods.Where(x => x.name.StartsWith("Shop_" + ShopModuleFor(type)) && x.width <= 3.1f).FirstOrDefault() ?? m; }
                    if (used + m.width > width * 0.5f - 0.2f) break;
                    var wall = new Vector3(hit.point.x, gy, hit.point.z) + along * (used + m.width * 0.5f - Vector3.Dot(hit.point - front, along));
                    if (ShopFits(wall, n, gy, m.width))
                    {
                        var names = ShopNames.TryGetValue(type, out var ns) ? ns : new[] { ("", type) };
                        var (ar, en) = names[rnd.Next(names.Length)];
                        if (MountShop(m, wall, n, gy, ar, en, parent) != null) { placed++; Physics.SyncTransforms(); }
                    }
                    used += m.width + 0.25f;
                }
            }
            Debug.Log($"[HoE Builder] Shop fronts covering the hero buildings' ground floors: {placed}.");
        }


        // ---------- roadside furniture (Art/Roadside, Tools/blender_build_roadside_kit.py) ----------
        static List<Vector3> DesertRoadPts;
        [System.Serializable] class RoadCurve { public float radius, sagitta; public bool convex; }
        [System.Serializable] class RoadPanel { public string @object; public float[] size, center, normal, textColor; public RoadCurve curved; }
        [System.Serializable] class RoadItem { public string name, file; public float height; public float[] footprint; public RoadPanel[] panels; [System.NonSerialized] public string dir; }
        [System.Serializable] class RoadKit { public RoadItem[] items; }
        static RoadKit _roadKit;
        const string RoadsideDir = Root + "/Art/Roadside";

        /// <summary>The Blender-built kits: (asset folder, manifest). Each kit's manifest lists its items' sizes and writable panels.</summary>
        static readonly (string dir, string manifest)[] KitManifests =
        {
            (Root + "/Art/Roadside", "Art/Roadside/roadside_kit.json"),            // Tools/blender_build_roadside_kit.py
            (Root + "/Art/Roadside", "Art/Roadside/roadside_kit2.json"),           // Tools/blender_build_roadside_kit2.py
            (Root + "/Art/IsmailiaRoad", "Art/IsmailiaRoad/ismailia_road_kit.json"), // Tools/blender_build_ismailia_road_kit.py
            (Root + "/Art/Civic", "Art/Civic/civic_kit.json"),                     // Tools/blender_build_civic_kit.py
        };

        static RoadItem KitItem(string name)
        {
            if (_roadKit == null)
            {
                var all = new List<RoadItem>();
                foreach (var (dir, manifest) in KitManifests)
                {
                    string json = System.IO.Path.Combine(Application.dataPath, "_Project", manifest);
                    if (!System.IO.File.Exists(json)) continue;
                    var kit = JsonUtility.FromJson<RoadKit>(System.IO.File.ReadAllText(json));
                    if (kit?.items == null) continue;
                    foreach (var it in kit.items) { it.dir = dir; all.Add(it); }
                }
                _roadKit = new RoadKit { items = all.ToArray() };
            }
            return _roadKit.items.FirstOrDefault(i => i.name == name);
        }

        /// <summary>Place a roadside kit item (its base on the ground, its front turned to face) and write texts on its panels.</summary>
        static GameObject PlaceKit(string name, Vector3 pos, Vector3 face, Transform parent, Dictionary<string, (string ar, string en)> texts = null)
        {
            var item = KitItem(name);
            if (item == null) return null;                                         // that kit is not built (yet)
            var go = InstantiateAsset($"{item.dir}/{item.file}", name);
            if (go == null) return null;
            go.transform.SetParent(parent, true);
            face.y = 0f; if (face.sqrMagnitude < 1e-4f) face = Vector3.forward;
            go.transform.SetPositionAndRotation(pos, Quaternion.LookRotation(face.normalized));
            SnapBottom(go, pos.y);
            foreach (var mf in go.GetComponentsInChildren<MeshFilter>())
                if (!mf.GetComponent<Collider>()) mf.gameObject.AddComponent<MeshCollider>().sharedMesh = mf.sharedMesh;
            if (texts != null && item?.panels != null)
                foreach (var p in item.panels)
                {
                    if (p.@object == null || !texts.TryGetValue(p.@object, out var t)) continue;
                    var sgo = new GameObject("Text_" + p.@object);
                    sgo.transform.SetParent(go.transform, false);
                    var n = new Vector3(p.normal[0], p.normal[1], p.normal[2]);
                    sgo.transform.localPosition = new Vector3(p.center[0], p.center[1], p.center[2]) + n * 0.03f;
                    sgo.transform.localRotation = Quaternion.LookRotation(n);
                    var st = sgo.AddComponent<SignText>();
                    st.arabic = t.ar; st.english = t.en;
                    st.size = new Vector2(p.size[0] * 0.92f, p.size[1] * 0.85f);
                    if (p.curved != null && p.curved.radius > 0f)                                // text is flat: no more than 25 cm off the arc
                        st.size.x = Mathf.Min(st.size.x, 2f * Mathf.Sqrt(2f * p.curved.radius * 0.25f));
                    st.color = p.textColor != null && p.textColor.Length >= 3 ? new Color(p.textColor[0], p.textColor[1], p.textColor[2]) : Color.white;
                }
            return go;
        }

        static readonly (string ar, string en)[] BillboardAds =
        {
            ("هنا مصر", "Hena Masr - Banque Misr"), ("رمضان كريم", "Ramadan Kareem"), ("فودافون", "Vodafone - Ramadan offers"),
            ("أبطال مصر", "Heroes of Egypt"), ("جامعة السويدي للتكنولوجيا", "SUTech - Polytechnic of Egypt"), ("تحيا مصر", "Tahya Misr"),
        };

        static readonly Dictionary<string, string> ArabicStreet = new Dictionary<string, string>
        {
            ["Talaat Harb"] = "طلعت حرب", ["Kasr El Nil"] = "قصر النيل", ["Qasr El Nil"] = "قصر النيل", ["Mahmoud Bassiouni"] = "محمود بسيوني",
            ["Abdel Khalek Tharwat"] = "عبد الخالق ثروت", ["Mohamed Farid"] = "محمد فريد", ["Sherif"] = "شريف", ["Champollion"] = "شامبليون",
            ["Huda Shaarawi"] = "هدى شعراوي", ["Hoda Shaarawy"] = "هدى شعراوي", ["26th of July"] = "26 يوليو", ["Adly"] = "عدلي",
            ["Al Azhar"] = "الأزهر", ["El Azhar"] = "الأزهر", ["Al Moez"] = "المعز لدين الله", ["Mashhd Al Husseiny"] = "المشهد الحسيني",
            ["Gawhar"] = "جوهر القائد", ["Port Said"] = "بورسعيد", ["Muski"] = "الموسكي", ["Emad El Din"] = "عماد الدين", ["Ramses"] = "رمسيس",
        };

        /// <summary>Roadside furniture as on real Egyptian roads (from the user's reference photos).</summary>
        static void BuildRoadside(Vector3 talaatHarb, Vector3 alHussein)
        {
            if (KitItem("Billboard_Unipole") == null) { Debug.LogWarning("[HoE Builder] Roadside kit not found"); return; }
            var root = new GameObject("Roadside").transform;
            var rnd = new System.Random(321);
            int billboards = 0, gantries = 0, plates = 0, towers = 0, stations = 0;
            var data = _roads ?? LoadTrafficRoads();

            // 1) the flyovers: billboards beside them and gantry signs over the deck
            var dests = new[] { ("التحرير", "Tahrir"), ("رمسيس", "Ramses"), ("صلاح سالم", "Salah Salem"), ("العتبة", "Ataba"), ("الأزهر", "Al-Azhar"), ("المطار", "Airport") };
            if (data != null)
                foreach (var r in data.roads.Where(x => x.zone == "Bridge"))
                {
                    var pts = Resample(RoadPoints(r), 5f);
                    float acc = 60f; int side = 1;
                    for (int i = 1; i + 1 < pts.Count; i++)
                    {
                        acc += 5f;
                        if (acc < 230f) continue;
                        acc = 0f; side = -side;
                        var d = pts[i + 1] - pts[i - 1]; d.y = 0f; d.Normalize();
                        var n = new Vector3(d.z, 0f, -d.x) * side;
                        var at = pts[i] + n * (r.w * 0.5f + 11f);
                        if (!StreetY(at, out float gy) || Physics.CheckBox(new Vector3(at.x, gy + 2f, at.z), new Vector3(2f, 1.5f, 2f), Quaternion.identity, ~0, QueryTriggerInteraction.Ignore)) continue;
                        var ad = BillboardAds[rnd.Next(BillboardAds.Length)];
                        var t = rnd.NextDouble() < 0.6 ? new Dictionary<string, (string, string)> { ["AdFront"] = ad, ["AdBack"] = BillboardAds[rnd.Next(BillboardAds.Length)] } : null;
                        if (PlaceKit(rnd.NextDouble() < 0.75 ? "Billboard_Unipole" : "Billboard_Double", new Vector3(at.x, gy, at.z), side > 0 ? -d : d, root, t) != null) billboards++;
                    }
                    if (r.length > 380f)
                    {
                        int k = pts.Count * 2 / 5;
                        var d = pts[Mathf.Min(k + 1, pts.Count - 1)] - pts[Mathf.Max(k - 1, 0)]; d.y = 0f; d.Normalize();
                        if (GroundRay(pts[k].x, pts[k].z, out var deck) && deck.point.y > 4f)
                        {
                            var three = dests.OrderBy(_ => rnd.Next()).Take(3).ToArray();
                            var t = new Dictionary<string, (string, string)> { ["SignPanel_0"] = three[0], ["SignPanel_1"] = three[1], ["SignPanel_2"] = three[2] };
                            if (PlaceKit("Sign_Gantry", deck.point, -d, root, t) != null) gantries++;
                        }
                    }
                }

            // 2) the Cairo-Ismailia Desert Road
            if (DesertRoadPts != null && DesertRoadPts.Count > 4)
            {
                var pts = DesertRoadPts;
                float total = (pts.Count - 1) * 50f;
                Vector3 Dir(int i) { var d = pts[Mathf.Min(i + 1, pts.Count - 1)] - pts[Mathf.Max(i - 1, 0)]; d.y = 0f; return d.normalized; }
                Vector3 Right(int i) { var d = Dir(i); return new Vector3(d.z, 0f, -d.x); }
                var stationAt = new[] { 60, pts.Count / 2 };
                for (int i = 2; i < pts.Count - 2; i++)
                {
                    float km = i * 50f;
                    var d = Dir(i); var right = Right(i);
                    int every = i < 120 ? 10 : 30;                                   // dense near Cairo, as in the photos
                    if (i % every == 0 && stationAt.All(st => Mathf.Abs(i - st) > 6))
                    {
                        int sd = (i / every) % 2 == 0 ? 1 : -1; var ad = BillboardAds[rnd.Next(BillboardAds.Length)];
                        // face the traffic coming towards it, turned 25 degrees towards the road so drivers can read it
                        var face = (-sd * d * Mathf.Cos(25f * Mathf.Deg2Rad) - sd * right * Mathf.Sin(25f * Mathf.Deg2Rad)).normalized;
                        string kind = rnd.NextDouble() < 0.7 ? "Billboard_Unipole" : "Billboard_Double";
                        var texts = kind == "Billboard_Unipole"
                            ? new Dictionary<string, (string, string)> { ["AdFront"] = ad, ["AdBack"] = BillboardAds[rnd.Next(BillboardAds.Length)] }
                            : new Dictionary<string, (string, string)> { ["AdFront_L"] = ad, ["AdFront_R"] = BillboardAds[rnd.Next(BillboardAds.Length)] };
                        if (PlaceKit(kind, pts[i] + right * sd * (kind == "Billboard_Double" ? 30f : 26f), face, root, texts) != null) billboards++;
                    }
                    if (i % 52 == 7) { if (PlaceKit(i % 156 == 7 ? "PalmCellTower" : i % 156 == 59 ? "PalmCellTower_B" : "Monopole_PalmTower_Dark", pts[i] - right * 19f, d, root) != null) towers++; }
                    if (i % 52 == 9 && PlaceKit("LatticeCellTower", pts[i] - right * 27f, d, root) != null) towers++;   // the old lattice mast beside the palm
                    if (i < 120 && i % 20 == 15 && stationAt.All(st => Mathf.Abs(i - st) > 6))
                    {
                        var ad = BillboardAds[rnd.Next(BillboardAds.Length)];
                        if (PlaceKit("Billboard_Mashrabiya", pts[i] - right * 24f, d, root,
                            new Dictionary<string, (string, string)> { ["AdFront_L"] = ad, ["AdFront_R"] = BillboardAds[rnd.Next(BillboardAds.Length)], ["AdFront"] = ad }) != null) billboards++;
                    }
                    if (i < 120 && i % 40 == 27 && PlaceKit("Billboard_Totem", pts[i] + right * 21f, -right * 0.4f - d, root,
                        new Dictionary<string, (string, string)> { ["AdFront"] = BillboardAds[rnd.Next(BillboardAds.Length)] }) != null) billboards++;
                    if (i % 100 == 12) PlaceKit("Sign_SpeedLimit", pts[i] + right * 14.5f, -d, root);
                    if ((km < 3000f || km > total - 2000f) && i % 2 == 0) PlaceKit("Lamp_FlagBanner", pts[i] + Vector3.up * 0.02f, d, root);
                }
                // gantry leaving Cairo, sign near the university, two fuel stations
                PlaceKit("Sign_Gantry", pts[12], -Dir(12), root, new Dictionary<string, (string, string)>
                    { ["SignPanel_0"] = ("الإسماعيلية", "Ismailia"), ["SignPanel_1"] = ("العاشر من رمضان", "10th of Ramadan"), ["SignPanel_2"] = ("جامعة السويدي", "SUTech") });
                int nearCampus = Mathf.Max(3, pts.Count - 14);
                PlaceKit("Sign_RoadsidePost", pts[nearCampus] + Right(nearCampus) * 14f, -Dir(nearCampus), root,
                    new Dictionary<string, (string, string)> { ["SignPanel_0"] = ("جامعة السويدي للتكنولوجيا", "ElSewedy University of Technology") });
                foreach (int i in stationAt)
                {
                    var right = Right(i);
                    var gs = PlaceKit("GasStation_Egypt", pts[i] + right * 52f, -right, root, new Dictionary<string, (string, string)>
                    {
                        ["CanopySign_Front"] = ("تشيل أوت", "Chillout"), ["CanopySign_Back"] = ("تشيل أوت", "Chillout"),
                        ["PylonPanel_Top"] = ("تشيل أوت", "Chillout"), ["PylonPanel_Top_Back"] = ("تشيل أوت", "Chillout"),
                        ["PylonPanel_Prices"] = ("بنزين وسولار", "95 | 92 | 80 | Diesel"), ["PylonPanel_Prices_Back"] = ("بنزين وسولار", "95 | 92 | 80 | Diesel"),
                        ["ShopSign"] = ("سيركل كيه", "Circle K"),
                    });
                    if (gs != null) stations++;
                }
                BuildDesertBarriers(root, pts);
                BuildRoadCompounds(root, pts, new System.Random(808));
            }

            // 3) the city: blue street-name plates at the squares, bus shelters, palm towers
            if (data != null)
                foreach (var zone in new[] { ("TalaatHarb", talaatHarb), ("AlHussein", alHussein) })
                    foreach (var r in data.roads.Where(x => x.zone == zone.Item1 && !string.IsNullOrEmpty(x.name)))
                    {
                        var pts = Resample(RoadPoints(r), 2f);
                        for (int i = 1; i + 1 < pts.Count; i++)
                        {
                            float dist = Vector3.Distance(XZ(pts[i]), XZ(zone.Item2));
                            if (dist < 24f || dist > 40f) continue;
                            var d = pts[i + 1] - pts[i - 1]; d.y = 0f; d.Normalize();
                            var n = new Vector3(d.z, 0f, -d.x);
                            var at = pts[i] + n * (r.w * 0.5f + 1.1f);
                            if (!StreetY(at, out float gy)) continue;
                            string key = ArabicStreet.Keys.FirstOrDefault(k => r.name.Contains(k));
                            string en = r.name.Replace("Street", "St.").Trim();
                            string ar = key != null ? "شارع " + ArabicStreet[key] : null;
                            if (PlaceKit("StreetNamePlate", new Vector3(at.x, gy, at.z), -n, root,
                                new Dictionary<string, (string, string)> { ["PlateFace"] = (ar, en), ["PlateFace_Back"] = (ar, en) }) != null) plates++;
                            break;
                        }
                    }
            foreach (var (c, off) in new[] { (talaatHarb, new Vector2(45f, -35f)), (alHussein, new Vector2(-60f, -40f)) })
            {
                var spot = FreeGround(new Vector2(c.x + off.x, c.z + off.y), new Vector2(2.6f, 1.2f), 30f);
                if (spot.HasValue && FrontNear(new Vector2(spot.Value.x, spot.Value.z), 3f, out var w, out var wn, out _))
                    PlaceKit("BusShelter_Cairo", spot.Value, wn, root, new Dictionary<string, (string, string)> { ["StopSign"] = ("موقف أتوبيس", "Bus Stop") });
            }
            foreach (var ll in new[] { LatLon(30.0447, 31.2368), LatLon(30.0440, 31.2640) })   // by Tahrir garden, by Al-Azhar Park
            {
                var spot = FreeGround(ll, new Vector2(2f, 2f), 60f);
                if (spot.HasValue && PlaceKit("PalmCellTower", spot.Value, Vector3.forward, root) != null) towers++;
            }
            Physics.SyncTransforms();
            Debug.Log($"[HoE Builder] Roadside: {billboards} billboards, {gantries + 1} gantries, {plates} street plates, {towers} palm cell towers, {stations} fuel stations.");
        }

        /// <summary>The desert road's concrete median barrier (painted yellow/black near both ends) and yellow/black kerbs
        /// along the edges near the city and the university, as one mesh each (not thousands of objects).</summary>
        static void BuildDesertBarriers(Transform parent, List<Vector3> pts)
        {
            var lit = Shader.Find("Universal Render Pipeline/Lit");
            Material M(string n, Color c) { var m = new Material(lit) { name = n }; m.SetColor("_BaseColor", c); m.SetFloat("_Smoothness", 0.2f); m = Persist(m, $"{GenDir}/Materials/{n}.mat"); return m; }
            foreach (var n in new[] { "Barrier_Concrete", "Barrier_Yellow", "Barrier_Black" })
                { }                                                                                   // (Persist updates them in place)
            var mats = new[] { M("Barrier_Concrete", new Color(0.78f, 0.74f, 0.66f)), M("Barrier_Yellow", new Color(0.95f, 0.78f, 0.1f)), M("Barrier_Black", new Color(0.08f, 0.08f, 0.08f)) };
            var mb = new MeshBuild(3);
            var fine = Resample(pts, 3f);
            float total = (fine.Count - 1) * 3f;
            // U-turn openings in the median, as on the real road: 60 m before each fuel station (traffic from Ismailia
            // turns there into it) and every kilometre; the barrier is painted yellow and black on both sides of each
            var openings = new List<float>();
            foreach (int st in new[] { 60, pts.Count / 2 }) openings.Add(st * 50f - 60f);
            for (float o = 1070f; o < (pts.Count - 1) * 50f - 500f; o += 1000f) openings.Add(o);
            for (int i = 0; i + 1 < fine.Count; i++)
            {
                var a = fine[i]; var b = fine[i + 1];
                var d = b - a; d.y = 0f; if (d.sqrMagnitude < 1e-4f) continue; d.Normalize();
                var n = new Vector3(d.z, 0f, -d.x);
                float km = i * 3f;
                bool gap = openings.Any(o => Mathf.Abs(km + 1.5f - o) < 20f);
                bool painted = km < 1200f || km > total - 1200f || openings.Any(o => Mathf.Abs(km + 1.5f - o) < 38f);
                int sub = painted ? (i % 2 == 0 ? 1 : 2) : 0;
                // median barrier: a trapezoid prism 0.6 m wide at the base, 0.18 m at the top, 0.81 m high
                Vector3 P(Vector3 o, float off, float h) => o + n * off + Vector3.up * h;
                if (!gap)
                {
                    mb.QuadFacing(sub, P(a, -0.3f, 0f), P(a, -0.09f, 0.81f), P(b, -0.09f, 0.81f), P(b, -0.3f, 0f), -n);
                    mb.QuadFacing(sub, P(a, 0.3f, 0f), P(a, 0.09f, 0.81f), P(b, 0.09f, 0.81f), P(b, 0.3f, 0f), n);
                    mb.QuadFacing(sub, P(a, -0.09f, 0.81f), P(a, 0.09f, 0.81f), P(b, 0.09f, 0.81f), P(b, -0.09f, 0.81f), Vector3.up);
                    // the barrier's end faces at an opening
                    if (openings.Any(o => Mathf.Abs(km - 1.5f - o) < 20f))
                        mb.QuadFacing(sub, P(a, 0.3f, 0f), P(a, 0.09f, 0.81f), P(a, -0.09f, 0.81f), P(a, -0.3f, 0f), -d);
                    if (openings.Any(o => Mathf.Abs(km + 4.5f - o) < 20f))
                        mb.QuadFacing(sub, P(b, -0.3f, 0f), P(b, -0.09f, 0.81f), P(b, 0.09f, 0.81f), P(b, 0.3f, 0f), d);
                }
                // painted kerbs along both edges near the ends
                if (painted)
                    foreach (float sideOff in new[] { -12.3f, 12.3f })
                    {
                        int ks = i % 2 == 0 ? 1 : 2;
                        float sgn = Mathf.Sign(sideOff);
                        mb.QuadFacing(ks, P(a, sideOff, 0.25f), P(a, sideOff + sgn * 0.17f, 0.25f), P(b, sideOff + sgn * 0.17f, 0.25f), P(b, sideOff, 0.25f), Vector3.up);
                        mb.QuadFacing(ks, P(a, sideOff, 0f), P(a, sideOff, 0.25f), P(b, sideOff, 0.25f), P(b, sideOff, 0f), -n * sgn);
                    }
            }
            var mesh = mb.ToMesh("DesertRoadBarriers");
            var go = MeshObject("Desert road median & kerbs", SaveMesh(mesh, "DesertRoadBarriers"), mats, parent, Vector3.zero, false);
            go.AddComponent<MeshCollider>().sharedMesh = mesh;
            // the objective guide follows the road's lanes here (there is no NavMesh in the desert)
            var guide = go.AddComponent<GuideRoad>();
            guide.points = pts.ToArray();
            guide.openings = openings.ToArray();
        }

        /// <summary>
        /// Many copies of one kit item merged into one mesh (one submesh per material): a 2 km hedge or concrete wall is one
        /// draw call per material instead of hundreds of objects.
        /// </summary>
        static GameObject CombineKitAlong(string itemName, List<(Vector3 pos, Vector3 face)> at, Transform parent, string name, bool collider)
        {
            var item = KitItem(itemName);
            if (item == null || at.Count == 0) return null;
            var src = AssetDatabase.LoadAssetAtPath<GameObject>($"{item.dir}/{item.file}");
            if (src == null) return null;
            var groups = new Dictionary<Material, List<CombineInstance>>();
            var toRoot = src.transform.worldToLocalMatrix;
            foreach (var (pos, face) in at)
            {
                var f = face; f.y = 0f; if (f.sqrMagnitude < 1e-4f) f = Vector3.forward;
                var place = Matrix4x4.TRS(pos, Quaternion.LookRotation(f.normalized), Vector3.one);
                foreach (var mf in src.GetComponentsInChildren<MeshFilter>(true))
                {
                    var mr = mf.GetComponent<MeshRenderer>(); if (mr == null || mf.sharedMesh == null) continue;
                    var mats = mr.sharedMaterials;
                    for (int k = 0; k < mf.sharedMesh.subMeshCount && k < mats.Length; k++)
                    {
                        if (mats[k] == null) continue;
                        if (!groups.TryGetValue(mats[k], out var list)) groups[mats[k]] = list = new List<CombineInstance>();
                        list.Add(new CombineInstance { mesh = mf.sharedMesh, subMeshIndex = k, transform = place * toRoot * mf.transform.localToWorldMatrix });
                    }
                }
            }
            var parts = new List<CombineInstance>(); var partMats = new List<Material>();
            foreach (var g in groups)
            {
                var m = new Mesh { indexFormat = UnityEngine.Rendering.IndexFormat.UInt32 };
                m.CombineMeshes(g.Value.ToArray(), true, true);
                parts.Add(new CombineInstance { mesh = m, transform = Matrix4x4.identity }); partMats.Add(g.Key);
            }
            var mesh = new Mesh { indexFormat = UnityEngine.Rendering.IndexFormat.UInt32, name = name };
            mesh.CombineMeshes(parts.ToArray(), false, false);
            mesh.RecalculateBounds();
            var go = MeshObject(name, SaveMesh(mesh, name.Replace(' ', '_')), partMats.ToArray(), parent, Vector3.zero, false);
            if (collider) go.AddComponent<MeshCollider>().sharedMesh = mesh;
            return go;
        }

        /// <summary>
        /// Gated compounds along the Cairo-Ismailia road, as in the user's photos (El-Salam, Obour, El-Shorouk, Badr):
        /// beige-and-brown towers with terracotta turret roofs behind a tall clipped ficus hedge, a service road with cars
        /// parked nose to tail and lamps, tall precast concrete walls along the highway near Cairo, rubble on the verges,
        /// a glass office block with letters on its roof.
        /// </summary>
        static void BuildRoadCompounds(Transform root, List<Vector3> pts, System.Random rnd)
        {
            if (KitItem("CompoundTower_A") == null) { Debug.LogWarning("[HoE Builder] Ismailia road kit not built (Tools/blender_build_ismailia_road_kit.py): no compounds."); }
            var lit = Shader.Find("Universal Render Pipeline/Lit");
            var asphaltSpec = MapMaterialFor("Road_Asphalt");
            var asphalt = asphaltSpec.HasValue ? MakeLitMaterial(lit, "Road_Asphalt", asphaltSpec.Value) : new Material(lit);
            var walk = new Material(lit) { name = "Service_Sidewalk" }; walk.SetColor("_BaseColor", new Color(0.74f, 0.71f, 0.66f)); walk.SetFloat("_Smoothness", 0.15f);
            walk = Persist(walk, $"{GenDir}/Materials/Service_Sidewalk.mat");
            Vector3 Dir(int i) { var d = pts[Mathf.Min(i + 1, pts.Count - 1)] - pts[Mathf.Max(i - 1, 0)]; d.y = 0f; return d.normalized; }
            Vector3 Right(int i) { var d = Dir(i); return new Vector3(d.z, 0f, -d.x); }
            int last = pts.Count - 3;
            var clusters = new (int from, int to, int side, bool homes)[]
            {
                (4, 44, 1, true), (4, 40, -1, true),           // leaving Cairo (El-Salam / Nozha edge)
                (52, 61, -1, false),                           // the language school
                (66, 74, 1, false),                            // the private hospital
                (75, 86, -1, false),                           // the hypermarket
                (260, 300, 1, true),                           // Obour
                (560, 610, -1, true),                          // El-Shorouk
                (790, 830, 1, true),                           // Badr
            };
            var service = new MeshBuild(2);
            int towers = 0, cars = 0;
            var towerKinds = new[] { "CompoundTower_A", "CompoundTower_B", "CompoundTower_C" };
            foreach (var (from0, to0, sd, homes) in clusters)
            {
                int from = Mathf.Clamp(from0, 2, last), to = Mathf.Clamp(to0, 2, last);
                if (to - from < 4) continue;
                var cl = new GameObject($"Compound_{from}_{(sd > 0 ? "R" : "L")}").transform; cl.SetParent(root, false);
                var hedge = new List<(Vector3, Vector3)>(); var wall = new List<(Vector3, Vector3)>();
                // service road (8 m) + raised pavement (3 m) parallel to the highway
                for (int i = from; i < to; i++)
                {
                    Vector3 a = pts[i], b = pts[i + 1], ra = Right(i) * sd, rb = Right(i + 1) * sd;
                    Vector3 Y(float y) => Vector3.up * y;
                    service.QuadFacing(0, a + ra * 30f + Y(0.03f), a + ra * 38f + Y(0.03f), b + rb * 38f + Y(0.03f), b + rb * 30f + Y(0.03f), Vector3.up);
                    service.QuadFacing(1, a + ra * 38f + Y(0.18f), a + ra * 41f + Y(0.18f), b + rb * 41f + Y(0.18f), b + rb * 38f + Y(0.18f), Vector3.up);
                    service.QuadFacing(1, a + ra * 38f + Y(0.03f), a + ra * 38f + Y(0.18f), b + rb * 38f + Y(0.18f), b + rb * 38f + Y(0.03f), -ra);
                }
                // walk the cluster in metres: hedge every 10 m, walls every block, cars, lamps, towers in compounds of 4
                var fine = Resample(pts.GetRange(from, to - from + 1), 1f);
                float hedgeStep = KitItem("Hedge_Ficus")?.footprint?[0] ?? 10f;
                float wallStep = (KitItem("ConcreteBarrier_Tall")?.footprint?[0] ?? 2.5f) + 0.05f;
                float nextHedge = 0f, nextWall = 0f, nextCar = 0f, nextLamp = 0f, nextTower = 20f, nextRubble = 40f;
                int inBlock = 0;
                bool nearCairo = from < 60;
                for (int k = 1; k + 1 < fine.Count; k++)
                {
                    float m = k;
                    var d = fine[k + 1] - fine[k - 1]; d.y = 0f; d.Normalize();
                    var right = new Vector3(d.z, 0f, -d.x) * sd;                       // points away from the highway
                    var p = fine[k];
                    if (homes && m >= nextHedge) { hedge.Add((p + right * 44f, -right)); nextHedge = m + hedgeStep; }
                    if (nearCairo && m >= nextWall) { wall.Add((p + right * 14.2f, right)); nextWall = m + wallStep; }
                    if (m >= nextLamp) { PlaceKit("Lamp_FlagBanner", p + right * 29.4f, d, cl); nextLamp = m + 42f; }
                    if (m >= nextRubble) { PlaceKit("Rubble_Patch", p + right * (18f + (float)rnd.NextDouble() * 8f), d, cl); nextRubble = m + 90f + (float)rnd.NextDouble() * 120f; }
                    if (m >= nextCar)
                    {
                        nextCar = m + 5.6f + (float)rnd.NextDouble() * 1.2f;
                        if (rnd.NextDouble() < 0.62 && cars < 160)
                        {
                            var (vpath, vlen, _) = PickVehicle(rnd, "TalaatHarb");
                            var car = InstantiateAsset(vpath, "Parked " + System.IO.Path.GetFileNameWithoutExtension(vpath));
                            if (car != null)
                            {
                                MarkVehicle(car);
                                car.transform.SetParent(cl, true);
                                car.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
                                if (vlen > 0f) FitLength(car, vlen);
                                RandomCarPaint(car, vpath, rnd);
                                var b0 = RendererBounds(car); bool alongX = b0.size.x > b0.size.z;
                                var rot = Quaternion.LookRotation(rnd.NextDouble() < 0.5 ? d : -d) * Quaternion.Euler(0f, VehicleYaw(vpath, alongX), 0f);
                                car.transform.rotation = rot;
                                var b = RendererBounds(car);
                                var at = p + right * 36.6f;
                                car.transform.position = new Vector3(at.x - b.center.x, 0.03f - b.min.y, at.z - b.center.z);
                                AddBoxCollider(car);
                                cars++;
                            }
                        }
                    }
                    if (homes && m >= nextTower && KitItem("CompoundTower_A") != null)
                    {
                        string kind = towerKinds[rnd.Next(towerKinds.Length)];
                        var it = KitItem(kind);
                        if (it != null)
                        {
                            float w = it.footprint != null && it.footprint.Length > 1 ? it.footprint[0] : 22f;
                            float deep = it.footprint != null && it.footprint.Length > 1 ? it.footprint[1] : 16f;
                            var pos = p + right * (52f + deep * 0.5f + (float)rnd.NextDouble() * 14f);
                            var t = PlaceKit(kind, pos, -right, cl);
                            if (t != null)
                            {
                                towers++;
                                var lod = t.AddComponent<LODGroup>();
                                lod.SetLODs(new[] { new LOD(0.012f, t.GetComponentsInChildren<Renderer>()) });
                            }
                            inBlock++;
                            nextTower = m + w + 9f + (float)rnd.NextDouble() * 8f;
                            if (inBlock >= 4) { inBlock = 0; nextTower += 160f + (float)rnd.NextDouble() * 120f; }   // open land between compounds
                        }
                    }
                }
                var hg = CombineKitAlong("Hedge_Ficus", hedge, cl, $"Hedge {cl.name}", true);
                if (hg != null) { var lod = hg.AddComponent<LODGroup>(); lod.SetLODs(new[] { new LOD(0.004f, hg.GetComponentsInChildren<Renderer>()) }); }
                CombineKitAlong("ConcreteBarrier_Tall", wall, cl, $"Highway wall {cl.name}", true);
            }
            var sm = service.ToMesh("ServiceRoads");
            var so = MeshObject("Compound service roads", SaveMesh(sm, "ServiceRoads"), new[] { asphalt, walk }, root, Vector3.zero, false);
            so.AddComponent<MeshCollider>().sharedMesh = sm;

            // civic buildings on their service roads (Tools/blender_build_civic_kit.py)
            GameObject Civic(string item, int i, int sd, float offset, Dictionary<string, (string, string)> texts)
            {
                i = Mathf.Clamp(i, 2, last);
                var r = Right(i) * sd;
                return PlaceKit(item, pts[i] + r * offset, -r, root, texts);
            }
            var grounds = Civic("School_Grounds", 56, -1, 42f, null);
            if (grounds != null)
                PlaceKit("School_Block", grounds.transform.TransformPoint(new Vector3(0f, 0f, -11f)), grounds.transform.forward, root,
                    new Dictionary<string, (string, string)> { ["SchoolSign"] = ("مدرسة النيل للغات", "NILE LANGUAGE SCHOOL"), ["SchoolSign_Entrance"] = ("مدرسة النيل للغات", "Nile Language School") });
            Civic("Hospital_Private", 70, 1, 43f, new Dictionary<string, (string, string)>
            {
                ["HospitalSign"] = ("مستشفى النور التخصصي", "AL NOUR HOSPITAL"), ["HospitalSign_Top"] = ("مستشفى النور", "AL NOUR HOSPITAL"),
            });
            Civic("Hypermarket_Mall", 80, -1, 43f, new Dictionary<string, (string, string)>
            {
                ["MallSign"] = ("كارفور", "Carrefour"), ["MallSign_Side"] = ("كارفور", "Carrefour"), ["ScreenPanel"] = BillboardAds[rnd.Next(BillboardAds.Length)],
            });

            // a glass office block leaving Cairo, letters on the roof
            int oi = Mathf.Min(50, last);
            var orr = Right(oi);
            PlaceKit("OfficeGlass_Block", pts[oi] + orr * 62f, -orr, root,
                new Dictionary<string, (string, string)> { ["RoofSign"] = ("الصفوة للتطوير العقاري", "AL SAFWA DEVELOPMENTS") });
            Physics.SyncTransforms();
            Debug.Log($"[HoE Builder] Ismailia road compounds: {towers} towers, {cars} parked cars, {clusters.Length} clusters.");
        }

        static Material Tex(string mapName, string assetName, Shader lit)
        {
            var spec = MapMaterialFor(mapName);
            if (!spec.HasValue) return new Material(lit);
            return MakeLitMaterial(lit, assetName, spec.Value);
        }

        /// <summary>Shortest wall-to-wall crossing through o (5-20 m), with both walls roughly square to the cable.</summary>
        internal static bool TryCrossing(Vector3 o, out Vector3 a, out Vector3 b)
        {
            a = b = default;
            float best = float.MaxValue;
            for (int k = 0; k < 18; k++)
            {
                float ang = k * 10f * Mathf.Deg2Rad;
                var d = new Vector3(Mathf.Cos(ang), 0f, Mathf.Sin(ang));
                if (!Physics.Raycast(o, d, out var h1, 20f, ~0, QueryTriggerInteraction.Ignore) || Mathf.Abs(h1.normal.y) > 0.3f) continue;
                if (!Physics.Raycast(o, -d, out var h2, 20f, ~0, QueryTriggerInteraction.Ignore) || Mathf.Abs(h2.normal.y) > 0.3f) continue;
                float len = h1.distance + h2.distance;
                if (len < 5f || len > 26f || len >= best) continue;          // Downtown streets are wider than the old-city hara
                if (Mathf.Abs(Vector3.Dot(h1.normal, d)) < 0.6f || Mathf.Abs(Vector3.Dot(h2.normal, d)) < 0.6f) continue;
                best = len; a = h2.point; b = h1.point;
            }
            return best < float.MaxValue;
        }

        /// <summary>A cable decoration (modelled with its first anchor at the origin, running along its local X axis)
        /// stretched so its two wall anchors sit exactly on a and b.</summary>
        internal static GameObject SpanStrand(string rel, string name, Vector3 a, Vector3 b, Transform parent)
        {
            var go = InstantiateAsset($"{Deco}/{rel}", name);
            if (go == null) return null;
            go.transform.SetParent(parent, true);
            go.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
            var bb = RendererBounds(go);
            float len = bb.size.x;
            var d = b - a; d.y = 0f;
            float dist = d.magnitude;
            if (len < 0.1f || dist < 0.1f) { go.transform.position = a; return go; }
            d /= dist;
            var x = bb.center.x >= 0f ? d : -d;                     // which way the cable runs from its origin
            var s = go.transform.localScale; s.x *= dist / len; go.transform.localScale = s;
            go.transform.SetPositionAndRotation(a, Quaternion.Euler(0f, -Mathf.Atan2(x.z, x.x) * Mathf.Rad2Deg, 0f));
            return go;
        }

        /// <summary>Hang a decoration whose origin is its hanging point (lanterns, crescent).</summary>
        internal static void HangAt(string rel, string name, Vector3 hook, float yaw, Transform parent)
        {
            var go = InstantiateAsset($"{Deco}/{rel}", name);
            if (go == null) return;
            go.transform.SetParent(parent, true);
            go.transform.SetPositionAndRotation(hook, Quaternion.Euler(0f, yaw, 0f));
        }

        /// <summary>Average world-space mesh normal of a flat model, dotted with dir (which side the visible face points).</summary>
        static float FacingDot(GameObject go, Vector3 dir)
        {
            Vector3 sum = Vector3.zero;
            foreach (var mf in go.GetComponentsInChildren<MeshFilter>())
            {
                if (mf.sharedMesh == null) continue;
                try { foreach (var nn in mf.sharedMesh.normals) sum += mf.transform.TransformDirection(nn); }
                catch { return 1f; }
            }
            return Vector3.Dot(sum, dir);
        }

        internal const string Art = Root + "/Art";

        const string CampusGlb = Root + "/Maps/ElSewedyUniversity/Campus/SUTech_Campus.glb";
        const string CampusScene = Root + "/Scenes/SUTech_Campus.unity";

        /// <summary>
        /// A separate small scene: the SUTech (ElSewedy University of Technology) entrance and plaza, morning light,
        /// Zain and Nour at the gate - for the Orientation Day tutorial and the Graduation Project finale.
        /// Reuses the hero prefabs made by the Ramadan scene builder (run that once first).
        /// </summary>
        [MenuItem("Heroes of Egypt/Build SUTech Campus Scene", priority = 10)]
        public static void BuildCampus()
        {
            if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            SetupURP();
            var zain = AssetDatabase.LoadAssetAtPath<GameObject>(GenDir + "/Hero_Zain.prefab");
            var nour = AssetDatabase.LoadAssetAtPath<GameObject>(GenDir + "/Hero_Nour.prefab");
            if (zain == null || nour == null)
            {
                EditorUtility.DisplayDialog("Heroes of Egypt", "Run 'Build Ramadan Nights Test Scene' once first: it creates the Zain and Nour prefabs this scene uses.", "OK");
                return;
            }
            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);

            var sun = new GameObject("Sun").AddComponent<Light>();
            sun.type = LightType.Directional; sun.shadows = LightShadows.Soft;
            var systems = new GameObject("_GameSystems");
            var clock = systems.AddComponent<GameClock>();
            Set(clock, "sunLight", sun);
            var so = new SerializedObject(clock);                            // a normal university morning: Sunday 9:30
            so.FindProperty("startYear").intValue = 2026; so.FindProperty("startMonth").intValue = 10;
            so.FindProperty("startDay").intValue = 4; so.FindProperty("startHour").floatValue = 9.5f;
            so.ApplyModifiedPropertiesWithoutUndo();
            systems.AddComponent<CityRhythm>();
            var season = systems.AddComponent<SeasonManager>();
            var sso = new SerializedObject(season);
            sso.FindProperty("mode").enumValueIndex = (int)SeasonManager.Mode.ForceNormal;
            sso.ApplyModifiedPropertiesWithoutUndo();
            systems.AddComponent<DebugHud>();
            SetupSky();
            SetupPostProcessing();

            var campus = InstantiateAsset(CampusGlb, "SUTech_Campus");
            if (campus == null) { Debug.LogError("[HoE Builder] Campus model not found: " + CampusGlb); return; }
            foreach (var mf in campus.GetComponentsInChildren<MeshFilter>(true))
            {
                string n = mf.gameObject.name;
                if (n.Contains("Glass") || n.Contains("Flags") || n.Contains("Planting") || n.Contains("Palms")) continue;   // walk past glass/plants; doors are open
                if (!mf.GetComponent<Collider>()) mf.gameObject.AddComponent<MeshCollider>().sharedMesh = mf.sharedMesh;
            }
            Physics.SyncTransforms();

            // interior lights at the markers the Blender script left in the lobby and computer lab
            int lights = 0;
            foreach (var t in campus.GetComponentsInChildren<Transform>(true))
            {
                if (!t.name.StartsWith("SUTech_LightMarker_")) continue;
                var l = new GameObject("Light").AddComponent<Light>();
                l.transform.SetParent(t, false);
                l.type = LightType.Point; l.range = 9f; l.intensity = 1.6f; l.shadows = LightShadows.None;
                l.color = t.name.Contains("_Lab_") ? new Color(0.92f, 0.96f, 1f) : new Color(1f, 0.9f, 0.75f);
                lights++;
            }
            Debug.Log($"[HoE Builder] Campus interior lights: {lights}");

            // the campus faces the plaza; in Unity the building is toward -Z (the glTF import flips both horizontal axes)
            var b = RendererBounds(campus);
            bool buildingTowardMinusZ = true;
            foreach (var r in campus.GetComponentsInChildren<Renderer>(true))
                if (r.gameObject.name == "SUTech_MainBuilding") { buildingTowardMinusZ = r.bounds.center.z < b.center.z; break; }
            float face = buildingTowardMinusZ ? 180f : 0f;
            float gateZ = buildingTowardMinusZ ? 16f : -16f;
            Transform Spawn(string name, float x)
            {
                var t = new GameObject(name).transform;
                var hit = Physics.Raycast(new Vector3(x, 50f, gateZ), Vector3.down, out var h, 100f) ? h.point : new Vector3(x, 0f, gateZ);
                t.SetPositionAndRotation(hit + Vector3.up * 0.2f, Quaternion.Euler(0f, face, 0f));
                return t;
            }
            var join = new GameObject("_HeroJoinManager").AddComponent<HeroJoinManager>();
            join.zainPrefab = zain; join.nourPrefab = nour;
            join.zainSpawn = Spawn("Spawn_Zain (campus gate)", -1.5f);
            join.nourSpawn = Spawn("Spawn_Nour (campus gate)", 1.5f);

            FixMaterialsForURP(scene);
            EditorSceneManager.SaveScene(scene, CampusScene);
            var list = EditorBuildSettings.scenes.Where(s => s.path != CampusScene).ToList();
            list.Add(new EditorBuildSettingsScene(CampusScene, true));
            EditorBuildSettings.scenes = list.ToArray();
            Selection.activeGameObject = join.zainSpawn.gameObject;
            SceneView.lastActiveSceneView?.FrameSelected();
            Debug.Log("[HoE Builder] Done: " + CampusScene + " - Zain and Nour start at the SUTech gate. Press Play.");
        }

        /// <summary>Place a landmark model at a position, scaled uniformly so its total height is <paramref name="height"/> metres.</summary>
        static GameObject PlaceLandmark(string path, string name, Vector3 pos, float height, float yaw, Transform parent)
        {
            var go = InstantiateAsset(path, name);
            if (go == null) { Debug.LogWarning("[HoE Builder] Landmark missing: " + path); return null; }
            go.transform.SetParent(parent, true);
            FitHeight(go, height);
            go.transform.SetPositionAndRotation(pos, Quaternion.Euler(0f, yaw, 0f));
            var b = RendererBounds(go);                                   // sit the model's lowest point on pos.y
            go.transform.position += Vector3.up * (pos.y - b.min.y);
            return go;
        }

        // ---------- streets: kerbs, markings, lamps; props against shop fronts; cars along the kerb ----------

        static TrafficRoadList _roads;
        static TrafficRoadList LoadTrafficRoads()
        {
            string json = System.IO.Path.Combine(Application.dataPath, "_Project/Maps/IslamicCairo/Greybox/traffic_roads.json");
            if (!System.IO.File.Exists(json)) { Debug.LogWarning("[HoE Builder] traffic_roads.json not found (run Tools/export_traffic_roads.py)"); return null; }
            return _roads = JsonUtility.FromJson<TrafficRoadList>(System.IO.File.ReadAllText(json));
        }

        /// <summary>The nearest point on a real street (the OSM traffic roads of Al-Hussein, the bridges and Downtown) at least
        /// <paramref name="minWidth"/> metres wide, at ground level; null if the road data is missing.</summary>
        internal static Vector3? NearestRoadPoint(Vector3 p, float minWidth = 0f)
        {
            var list = _roads ?? LoadTrafficRoads();
            if (list?.roads == null) return null;
            var q = new Vector2(p.x, p.z);
            float best = float.MaxValue; Vector2 bp = default;
            foreach (var r in list.roads)
            {
                if (r?.xs == null || r.ys == null || r.w < minWidth) continue;
                for (int i = 0; i + 1 < r.xs.Length && i + 1 < r.ys.Length; i++)
                {
                    var a = new Vector2(r.xs[i], r.ys[i]); var b = new Vector2(r.xs[i + 1], r.ys[i + 1]);
                    var ab = b - a;
                    float t = ab.sqrMagnitude < 1e-4f ? 0f : Mathf.Clamp01(Vector2.Dot(q - a, ab) / ab.sqrMagnitude);
                    var c = a + ab * t;
                    float d = (c - q).sqrMagnitude;
                    if (d < best) { best = d; bp = c; }
                }
            }
            if (best == float.MaxValue) return null;
            var g = new Vector3(bp.x, 0f, bp.y);
            g.y = GroundYAt(g, 0f);
            return g;
        }

        static List<Vector3> RoadPoints(TrafficRoad r) => Enumerable.Range(0, r.xs.Length).Select(i => new Vector3(r.xs[i], 0f, r.ys[i])).ToList();

        static float DistToSegment(Vector3 p, Vector3 a, Vector3 b)
        {
            var ab = b - a; ab.y = 0f; var ap = p - a; ap.y = 0f;
            float t = ab.sqrMagnitude < 1e-6f ? 0f : Mathf.Clamp01(Vector3.Dot(ap, ab) / ab.sqrMagnitude);
            var q = a + ab * t; q.y = p.y;
            return Vector3.Distance(new Vector3(p.x, 0f, p.z), new Vector3(q.x, 0f, q.z));
        }

        /// <summary>True if p is inside another road's carriageway (+ margin): a junction, where kerbs and markings stop.</summary>
        static bool NearOtherRoad(Vector3 p, TrafficRoad self, IEnumerable<TrafficRoad> roads, float margin)
        {
            foreach (var o in roads)
            {
                if (o == self) continue;
                for (int i = 1; i < o.xs.Length; i++)
                    if (DistToSegment(p, new Vector3(o.xs[i - 1], 0f, o.ys[i - 1]), new Vector3(o.xs[i], 0f, o.ys[i])) < o.w * 0.5f + margin) return true;
            }
            return false;
        }

        // ---------- ground that is really ground, walls that are really walls ----------
        static readonly HashSet<int> VehicleRoots = new HashSet<int>();
        static readonly RaycastHit[] DownHits = new RaycastHit[32];

        /// <summary>Remember a placed vehicle, so later placement never treats its roof as ground.</summary>
        internal static void MarkVehicle(GameObject go) { if (go != null) VehicleRoots.Add(go.GetInstanceID()); }

        static bool IsVehicle(Collider c)
        {
            if (c.GetComponentInParent<TrafficCar>() != null) return true;
            for (var t = c.transform; t != null; t = t.parent)
                if (VehicleRoots.Contains(t.gameObject.GetInstanceID())) return true;
            return false;
        }

        /// <summary>Straight down from the sky at (x, z), skipping vehicles: a car parked or waiting in traffic is not
        /// ground, so nothing is put on its roof (and left floating when it drives away).</summary>
        /// <summary>
        /// Heights for a flyover lane that stay on the deck. At each lane point every up-facing surface of the map's
        /// flyover decks, roads and ground under it is a candidate (never a lamp, a gantry sign, a billboard or a tree),
        /// and the run with the smallest climbs and drops wins, so a car never jumps up to a deck that crosses above it
        /// or onto a sign over the road. False when there is a real step (the lane leaves the deck in mid-air).
        /// </summary>
        static bool DeckProfile(List<Vector3> lane)
        {
            int count = lane.Count;
            if (count < 2) return false;
            var cand = new List<float>[count];
            for (int i = 0; i < count; i++)
            {
                cand[i] = new List<float>();
                int n = Physics.RaycastNonAlloc(new Vector3(lane[i].x, 600f, lane[i].z), Vector3.down, DownHits, 1200f, ~0, QueryTriggerInteraction.Ignore);
                for (int k = 0; k < n; k++)
                {
                    var h = DownHits[k];
                    if (h.normal.y < 0.85f || h.point.y > 30f || !IsMapRoadSurface(h.collider)) continue;
                    if (!cand[i].Any(y => Mathf.Abs(y - h.point.y) < 0.05f)) cand[i].Add(h.point.y);
                }
                if (cand[i].Count == 0) return false;
            }
            // the cheapest run through the candidates: every metre up or down costs, a step over 1.2 m costs a lot
            var cost = new float[count][]; var from = new int[count][];
            cost[0] = new float[cand[0].Count]; from[0] = new int[cand[0].Count];
            for (int i = 1; i < count; i++)
            {
                cost[i] = new float[cand[i].Count]; from[i] = new int[cand[i].Count];
                for (int a = 0; a < cand[i].Count; a++)
                {
                    float best = float.MaxValue; int bi = 0;
                    for (int c = 0; c < cand[i - 1].Count; c++)
                    {
                        float dy = Mathf.Abs(cand[i][a] - cand[i - 1][c]);
                        float total = cost[i - 1][c] + dy + (dy > 1.2f ? 100f : 0f);
                        if (total < best) { best = total; bi = c; }
                    }
                    cost[i][a] = best; from[i][a] = bi;
                }
            }
            int pick = 0;
            for (int a = 1; a < cost[count - 1].Length; a++) if (cost[count - 1][a] < cost[count - 1][pick]) pick = a;
            if (cost[count - 1][pick] >= 100f) return false;
            for (int i = count - 1; i >= 0; i--)
            {
                lane[i] = new Vector3(lane[i].x, cand[i][pick], lane[i].z);
                if (i > 0) pick = from[i][pick];
            }
            return true;
        }

        /// <summary>A surface of the city map that cars drive on: the flyover decks, the roads or the ground.</summary>
        static bool IsMapRoadSurface(Collider c)
        {
            for (var t = c.transform; t != null; t = t.parent)
            {
                var n = t.name;
                if (n.StartsWith("Bridges") || n.StartsWith("Roads") || n.StartsWith("Ground")) return true;
                if (n.StartsWith("Map_Downtown_IslamicCairo")) return false;
            }
            return false;
        }

        internal static bool GroundRay(float x, float z, out RaycastHit hit)
        {
            int n = Physics.RaycastNonAlloc(new Vector3(x, 600f, z), Vector3.down, DownHits, 1200f, ~0, QueryTriggerInteraction.Ignore);
            hit = default; float best = float.MaxValue;
            for (int i = 0; i < n; i++)
                if (DownHits[i].distance < best && !IsVehicle(DownHits[i].collider)) { best = DownHits[i].distance; hit = DownHits[i]; }
            return best < float.MaxValue;
        }

        /// <summary>A building front (or a shop front on one): a near-vertical flat face that continues 1.2 m to either
        /// side and rises well above the probe. A lamp post, sign pole, palm or chair fails the side probes.</summary>
        static readonly string[] NotBuildings = { "Streets", "StreetProps", "Roadside", "Props_", "Ramadan_Decorations", "Traffic", "Parked", "Crowd" };

        internal static bool IsFacade(RaycastHit h, float minHeight = 4f)
        {
            if (Mathf.Abs(h.normal.y) > 0.2f || h.collider.bounds.max.y - h.point.y < minHeight - 1.5f) return false;
            string root = h.collider.transform.root.name;                                  // lamps, signs, carts: not a wall
            foreach (var nb in NotBuildings) if (root.StartsWith(nb)) return false;
            var n = new Vector3(h.normal.x, 0f, h.normal.z).normalized;
            var along = Vector3.Cross(Vector3.up, n);
            foreach (float side in new[] { -1.2f, 1.2f })
            {
                var o = h.point + n * 0.6f + along * side;
                if (!Physics.Raycast(o, -n, out var h2, 1.4f, ~0, QueryTriggerInteraction.Ignore) || Vector3.Dot(h2.normal, n) < 0.8f) return false;
            }
            return true;
        }

        static bool StreetY(Vector3 p, out float y)
        {
            y = 0f;
            if (!GroundRay(p.x, p.z, out var h) || h.point.y > 1.5f) return false;
            y = h.point.y; return true;
        }

        /// <summary>
        /// Real pavements: the map has asphalt right up to the shop fronts, so lay paving from every painted kerb to the
        /// building front (stopping at the shop fronts), with Downtown's grey cement tiles or the old city's interlock
        /// pavers; and pave the pedestrian square in front of Al-Hussein. Visual surfaces 2 cm above the ground (no
        /// colliders: walking, driving and the NavMesh are unchanged), one mesh per district.
        /// </summary>
        static void BuildSidewalks(Transform parent, string zone, Vector3 centre, float radius, string footKey,
                                   Vector3? island = null, float islandRadius = 0f, float ringRadius = 0f, float plazaRadius = 0f, string plazaKey = null)
        {
            var data = _roads ?? LoadTrafficRoads();
            var spec = MapMaterialFor(footKey);
            if (data == null || !spec.HasValue) return;
            var lit = Shader.Find("Universal Render Pipeline/Lit");
            var mat = MakeLitMaterial(lit, footKey, spec.Value);
            var plazaSpec = plazaKey != null ? MapMaterialFor(plazaKey) : null;
            var plazaMat = plazaSpec.HasValue ? MakeLitMaterial(lit, plazaKey, plazaSpec.Value) : null;
            if (plazaMat != null) plazaMat.SetColor("_BaseColor", new Color(0.93f, 0.89f, 0.8f));      // cream limestone

            // 1) the carriageway edges as a distance field on a 0.5 m lattice: < 0 inside a road (up to the middle of the
            //    kerb stone), > 0 on the pavement side. The paving is clipped along it, so it meets the kerb in a smooth
            //    line instead of 0.5 m stair steps of bare asphalt.
            const float C = 0.5f;
            int n = Mathf.CeilToInt(2f * radius / C);
            float ox = centre.x - radius, oz = centre.z - radius;
            var D = new float[n + 1, n + 1];
            for (int i = 0; i <= n; i++) for (int j = 0; j <= n; j++) D[i, j] = float.MaxValue;
            foreach (var r in data.roads)
            {
                if (r.zone == "Bridge") continue;                                       // flyover decks are up in the air
                var pts = RoadPoints(r);
                if (!pts.Any(p => Vector3.Distance(XZ(p), XZ(centre)) < radius + 60f)) continue;
                bool lane = r.type == "residential";
                float edge = r.w * 0.5f + 0.12f, reach = edge + 1.5f;
                for (int k = 1; k < pts.Count; k++)
                {
                    Vector3 a = pts[k - 1], b = pts[k];
                    // the old lanes OSM draws across a pedestrian square are paved like the square
                    if (lane && plazaRadius > 0f && Vector3.Distance(XZ((a + b) * 0.5f), XZ(centre)) < plazaRadius) continue;
                    int x0 = Mathf.Max(0, Mathf.FloorToInt((Mathf.Min(a.x, b.x) - reach - ox) / C)), x1 = Mathf.Min(n, Mathf.CeilToInt((Mathf.Max(a.x, b.x) + reach - ox) / C));
                    int z0 = Mathf.Max(0, Mathf.FloorToInt((Mathf.Min(a.z, b.z) - reach - oz) / C)), z1 = Mathf.Min(n, Mathf.CeilToInt((Mathf.Max(a.z, b.z) + reach - oz) / C));
                    for (int i = x0; i <= x1; i++)
                        for (int j = z0; j <= z1; j++)
                        {
                            float d = DistToSegment(new Vector3(ox + i * C, 0f, oz + j * C), a, b) - edge;
                            if (d < D[i, j]) D[i, j] = d;
                        }
                }
            }
            if (island.HasValue && Mathf.Max(islandRadius, ringRadius) > 0f)              // the statue island and the roundabout ring
            {
                float ringR = Mathf.Max(islandRadius, ringRadius) + 0.12f;
                int ci = Mathf.RoundToInt((island.Value.x - ox) / C), cj = Mathf.RoundToInt((island.Value.z - oz) / C), span = Mathf.CeilToInt((ringR + 2f) / C);
                for (int i = Mathf.Max(0, ci - span); i <= Mathf.Min(n, ci + span); i++)
                    for (int j = Mathf.Max(0, cj - span); j <= Mathf.Min(n, cj + span); j++)
                    {
                        float d = Vector2.Distance(new Vector2(ox + i * C, oz + j * C), new Vector2(island.Value.x, island.Value.z)) - ringR;
                        if (d < D[i, j]) D[i, j] = d;
                    }
            }
            // 2) ground heights on the same lattice, only where needed (open sky, street level, flat)
            var h = new float[n + 1, n + 1];
            var known = new bool[n + 1, n + 1];
            float H(int i, int j)
            {
                if (known[i, j]) return h[i, j];
                known[i, j] = true;
                return h[i, j] = GroundRay(ox + i * C, oz + j * C, out var g) && g.point.y < 0.5f && g.normal.y > 0.97f ? g.point.y : float.NaN;
            }
            var corners = new[] { (0, 0), (1, 0), (1, 1), (0, 1) };
            // a cell's paving height: its highest open-ground corner. A cell that touches open ground at all is paved, so
            // the paving runs on under the edge of every wall and shop front that crosses the grid at an angle (no stair
            // steps of bare asphalt against the buildings either).
            float CellY(int i, int j)
            {
                float y = float.NaN, lo = float.MaxValue;
                foreach (var (a, b) in corners)
                {
                    float c = H(i + a, j + b);
                    if (float.IsNaN(c)) continue;
                    if (float.IsNaN(y) || c > y) y = c;
                    lo = Mathf.Min(lo, c);
                }
                return !float.IsNaN(y) && y - lo < 0.25f ? y : float.NaN;
            }
            // the map's road mesh lies 16 cm above the ground slab with rasterised (stair-step) edges: the paving follows
            // each lattice corner's own height, so it drapes over that edge in a short ramp and hides it
            float CornerY(int i, int j, float fallback) { float c = H(i, j); return float.IsNaN(c) ? fallback : c; }
            bool Level(int i, int j, float y)
            {
                foreach (var (a, b) in corners) if (Mathf.Abs(CornerY(i + a, j + b, y) - y) > 0.01f) return false;
                return true;
            }
            // 0 = not paved, 1 = a whole cell, 2 = a cell cut by a road edge
            int State(int i, int j)
            {
                float d0 = D[i, j], d1 = D[i + 1, j], d2 = D[i + 1, j + 1], d3 = D[i, j + 1];
                if (d0 <= 0f && d1 <= 0f && d2 <= 0f && d3 <= 0f) return 0;
                float cx = ox + (i + 0.5f) * C, cz = oz + (j + 0.5f) * C;
                if ((cx - centre.x) * (cx - centre.x) + (cz - centre.z) * (cz - centre.z) > radius * radius) return 0;
                if (float.IsNaN(CellY(i, j))) return 0;
                return d0 > 0f && d1 > 0f && d2 > 0f && d3 > 0f && Level(i, j, CellY(i, j)) ? 1 : 2;
            }
            // 3) one quad per run of whole level cells along x (few vertices); cells cut by a road edge or draped over a
            //    step as their own polygons
            var v = new List<Vector3>(); var tr = new List<int>(); var trPlaza = new List<int>();
            int cells = 0, cut = 0;
            bool InPlaza(float x, float z) => plazaMat != null && (x - centre.x) * (x - centre.x) + (z - centre.z) * (z - centre.z) < plazaRadius * plazaRadius * 0.55f;
            var poly = new List<Vector3>(6);
            void CellPolygon(int i, int j)
            {
                float cy = CellY(i, j);
                poly.Clear();
                for (int e = 0; e < 4; e++)
                {
                    var (ai, aj) = corners[e]; var (bi, bj) = corners[(e + 1) % 4];
                    float da = D[i + ai, j + aj], db = D[i + bi, j + bj];
                    var pa = new Vector3(ox + (i + ai) * C, CornerY(i + ai, j + aj, cy) + 0.02f, oz + (j + aj) * C);
                    var pb = new Vector3(ox + (i + bi) * C, CornerY(i + bi, j + bj, cy) + 0.02f, oz + (j + bj) * C);
                    if (da > 0f) poly.Add(pa);
                    if ((da > 0f) != (db > 0f)) poly.Add(Vector3.Lerp(pa, pb, da / (da - db)));
                }
                if (poly.Count < 3) return;
                int k = v.Count; v.AddRange(poly);
                var list = InPlaza(ox + (i + 0.5f) * C, oz + (j + 0.5f) * C) ? trPlaza : tr;
                for (int t = 1; t + 1 < poly.Count; t++) list.AddRange(new[] { k, k + t + 1, k + t });
                cut++;
            }
            for (int j = 0; j < n; j++)
            {
                int i = 0;
                while (i < n)
                {
                    int st = State(i, j);
                    if (st == 0) { i++; continue; }
                    if (st == 2) { CellPolygon(i, j); i++; continue; }
                    int s0 = i; float y = CellY(i, j);
                    i++; cells++;
                    while (i < n && State(i, j) == 1 && Mathf.Abs(CellY(i, j) - y) < 0.03f) { y = Mathf.Max(y, CellY(i, j)); i++; cells++; }
                    float yy = y + 0.02f;
                    int k = v.Count;
                    v.Add(new Vector3(ox + s0 * C, yy, oz + j * C)); v.Add(new Vector3(ox + i * C, yy, oz + j * C));
                    v.Add(new Vector3(ox + i * C, yy, oz + (j + 1) * C)); v.Add(new Vector3(ox + s0 * C, yy, oz + (j + 1) * C));
                    (InPlaza(ox + (s0 + i) * 0.5f * C, oz + (j + 0.5f) * C) ? trPlaza : tr).AddRange(new[] { k, k + 2, k + 1, k, k + 3, k + 2 });
                }
            }
            if (cells == 0) { Debug.LogWarning($"[HoE Builder] Pavements {zone}: nothing to pave."); return; }
            var mesh = new Mesh { name = "Sidewalks_" + zone, indexFormat = UnityEngine.Rendering.IndexFormat.UInt32 };
            mesh.SetVertices(v);
            mesh.SetUVs(0, v.Select(p => new Vector2(p.x, p.z)).ToList());                    // metres: the material tiles by size
            mesh.SetNormals(v.Select(_ => Vector3.up).ToList());
            mesh.subMeshCount = trPlaza.Count > 0 ? 2 : 1;
            mesh.SetTriangles(tr, 0);
            if (trPlaza.Count > 0) mesh.SetTriangles(trPlaza, 1);
            mesh.RecalculateTangents(); mesh.RecalculateBounds();
            var go = MeshObject("Pavements " + zone, SaveMesh(mesh, "Sidewalks_" + zone), trPlaza.Count > 0 ? new[] { mat, plazaMat } : new[] { mat }, parent, Vector3.zero, false);
            var mr = go.GetComponent<MeshRenderer>();
            if (mr) mr.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            Debug.Log($"[HoE Builder] Pavements {zone}: {cells * C * C:0} m2 of whole cells + {cut} cells cut along the kerbs or draped over steps, {v.Count} vertices ({footKey}).");
        }

        [System.Serializable] class DecalCell { public string name; public float[] uv_rect, world_size_m; }
        [System.Serializable] class DecalAtlas { public string atlas, normal; public DecalCell[] cells; }
        [System.Serializable] class StreetManifest { public DecalAtlas decals; }

        /// <summary>
        /// What makes a Cairo street look used: repair patches, cracks, oil and water stains and tyre marks in the lanes,
        /// manhole covers on the lane centres, drain grates and wind-blown sand against the kerbs, litter, leaves and broken
        /// pavers on the pavements. All decals of a district are one mesh with one transparent material (the atlas from
        /// Tools/make_street_textures.py), lying 1-2 cm above the surface.
        /// </summary>
        static void BuildStreetDecals(Transform parent, string zone, Vector3 centre, float radius)
        {
            string dir = Root + "/Art/Environment/Street";
            string json = System.IO.Path.Combine(Application.dataPath, "_Project/Art/Environment/Street/street_textures.json");
            var data = _roads ?? LoadTrafficRoads();
            if (!System.IO.File.Exists(json) || data == null) return;
            var man = JsonUtility.FromJson<StreetManifest>(System.IO.File.ReadAllText(json));
            if (man?.decals?.cells == null || man.decals.cells.Length == 0) return;
            DecalCell Cell(params string[] keys) =>
                man.decals.cells.FirstOrDefault(c => keys.Any(k => c.name.ToLowerInvariant().Contains(k)));

            // the atlas: clamp (no bleeding between cells), alpha is transparency
            string atlasPath = $"{dir}/{man.decals.atlas}", normalPath = $"{dir}/{man.decals.normal}";
            if (AssetImporter.GetAtPath(atlasPath) is TextureImporter ai && (!ai.alphaIsTransparency || ai.wrapMode != TextureWrapMode.Clamp))
            { ai.alphaIsTransparency = true; ai.wrapMode = TextureWrapMode.Clamp; ai.SaveAndReimport(); }
            if (AssetImporter.GetAtPath(normalPath) is TextureImporter ni && (ni.textureType != TextureImporterType.NormalMap || ni.wrapMode != TextureWrapMode.Clamp))
            { ni.textureType = TextureImporterType.NormalMap; ni.wrapMode = TextureWrapMode.Clamp; ni.SaveAndReimport(); }
            var lit = Shader.Find("Universal Render Pipeline/Lit");
            var mat = new Material(lit) { name = "Street_Decals" };
            mat.SetTexture("_BaseMap", AssetDatabase.LoadAssetAtPath<Texture2D>(atlasPath));
            var nrm = AssetDatabase.LoadAssetAtPath<Texture2D>(normalPath);
            if (nrm) { mat.SetTexture("_BumpMap", nrm); mat.EnableKeyword("_NORMALMAP"); }
            mat.SetFloat("_Surface", 1f); mat.SetFloat("_Blend", 0f);
            mat.SetOverrideTag("RenderType", "Transparent");
            mat.SetInt("_SrcBlend", (int)UnityEngine.Rendering.BlendMode.SrcAlpha);
            mat.SetInt("_DstBlend", (int)UnityEngine.Rendering.BlendMode.OneMinusSrcAlpha);
            mat.SetInt("_SrcBlendAlpha", (int)UnityEngine.Rendering.BlendMode.One);
            mat.SetInt("_DstBlendAlpha", (int)UnityEngine.Rendering.BlendMode.OneMinusSrcAlpha);
            mat.SetInt("_ZWrite", 0);
            mat.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
            mat.renderQueue = (int)UnityEngine.Rendering.RenderQueue.Transparent - 100;     // before glass, lights, people's hair
            mat.SetFloat("_Smoothness", 0.25f);
            mat = Persist(mat, $"{GenDir}/Materials/Street_Decals.mat");

            var v = new List<Vector3>(); var uv = new List<Vector2>(); var nl = new List<Vector3>(); var tr = new List<int>();
            var rnd = new System.Random(zone.GetHashCode());
            float R(float a, float b) => a + (float)rnd.NextDouble() * (b - a);
            int count = 0;
            float rise = zone == "Bridge" ? 40f : 0.6f;                                    // flyover decks are high up
            float extraLift = 0f;                                                          // pavement decals sit on the paving (+2 cm)
            bool Put(DecalCell c, Vector3 at, Vector3 along, float scale)
            {
                if (c == null || c.uv_rect == null || c.uv_rect.Length < 4) return false;
                if (!GroundRay(at.x, at.z, out var g) || g.normal.y < 0.97f || g.point.y > at.y + rise) return false;
                float sx = (c.world_size_m != null && c.world_size_m.Length > 0 ? c.world_size_m[0] : 1f) * scale;
                float sz = (c.world_size_m != null && c.world_size_m.Length > 1 ? c.world_size_m[1] : sx) * scale;
                along.y = 0f; along.Normalize();
                var across = Vector3.Cross(Vector3.up, along);                              // cell U along `along`, V across
                var p = g.point + Vector3.up * (0.012f + 0.004f * (count % 3) + extraLift);  // stacked decals don't fight
                int b = v.Count;
                v.Add(p - along * sx * 0.5f - across * sz * 0.5f); v.Add(p + along * sx * 0.5f - across * sz * 0.5f);
                v.Add(p + along * sx * 0.5f + across * sz * 0.5f); v.Add(p - along * sx * 0.5f + across * sz * 0.5f);
                float u0 = c.uv_rect[0], v0 = c.uv_rect[1], u1 = c.uv_rect[2], v1 = c.uv_rect[3];
                float inset = 0.004f;                                                       // no bleeding from the next cell
                uv.Add(new Vector2(u0 + inset, v0 + inset)); uv.Add(new Vector2(u1 - inset, v0 + inset));
                uv.Add(new Vector2(u1 - inset, v1 - inset)); uv.Add(new Vector2(u0 + inset, v1 - inset));
                for (int k = 0; k < 4; k++) nl.Add(Vector3.up);
                tr.AddRange(new[] { b, b + 2, b + 1, b, b + 3, b + 2 });
                count++;
                return true;
            }
            var lane = new[] { Cell("repair"), Cell("crack"), Cell("oilstain", "oil_stain", "oil"), Cell("large", "water"), Cell("skid", "tyre", "tire") };
            float[] laneW = { 0.3f, 0.25f, 0.25f, 0.08f, 0.12f };
            DecalCell manhole = Cell("manhole"), grate = Cell("drain", "grate"), drift = Cell("sanddrift", "drift"), dust = Cell("dust");
            var walk = new[] { Cell("litter", "paper"), Cell("leaves", "leaf"), Cell("broken", "paving"), Cell("utility") };
            foreach (var road in data.roads.Where(x => x.zone == zone))
            {
                var pts = Resample(RoadPoints(road), 1f);
                if (pts.Count < 3) continue;
                float half = road.w * 0.5f;
                float nextLane = R(5f, 25f), nextHole = R(10f, 30f), nextGrate = R(6f, 18f), nextDrift = 0f, nextWalk = R(3f, 12f);
                for (int i = 1; i + 1 < pts.Count; i++)
                {
                    float m = i;
                    if (Vector3.Distance(XZ(pts[i]), XZ(centre)) > radius) continue;
                    var d = pts[i + 1] - pts[i - 1]; d.y = 0f; d.Normalize();
                    var right = new Vector3(d.z, 0f, -d.x);
                    var c0 = pts[i];
                    if (m >= nextLane)
                    {
                        nextLane = m + R(14f, 34f);
                        float pick = (float)rnd.NextDouble(); int k = 0;
                        for (float acc = laneW[0]; k < laneW.Length - 1 && pick > acc; acc += laneW[++k]) { }
                        float off = R(-half + 1f, half - 1f);
                        float ang = lane[k] != null && (lane[k].name.ToLowerInvariant().Contains("repair") || lane[k].name.ToLowerInvariant().Contains("skid")) ? R(-6f, 6f) : R(0f, 360f);
                        Put(lane[k], c0 + right * off, Quaternion.Euler(0f, ang, 0f) * d, R(0.8f, 1.3f));
                    }
                    if (m >= nextHole && road.w >= 7f)
                    {
                        nextHole = m + R(28f, 48f);
                        Put(manhole, c0 + right * (rnd.Next(2) == 0 ? 1f : -1f) * Mathf.Max(1.2f, road.w * 0.2f), d, 1f);
                    }
                    if (m >= nextGrate)
                    {
                        nextGrate = m + R(14f, 26f);
                        if (rnd.NextDouble() < 0.6) Put(grate, c0 + right * (rnd.Next(2) == 0 ? 1f : -1f) * (half - 0.4f), d, 1f);
                    }
                    if (m >= nextDrift)
                    {
                        nextDrift = m + R(2.4f, 3.4f);
                        foreach (float sd in new[] { 1f, -1f })
                            if (rnd.NextDouble() < 0.55)                                        // +V edge against the kerb
                                Put(drift, c0 + right * sd * (half - 0.3f), sd > 0 ? -d : d, R(0.9f, 1.15f));
                        if (dust != null && rnd.NextDouble() < 0.04) Put(dust, c0 + right * R(-half, half), d, R(0.8f, 1.4f));
                    }
                    if (m >= nextWalk && zone != "Bridge")
                    {
                        nextWalk = m + R(6f, 14f);
                        float sd = rnd.Next(2) == 0 ? 1f : -1f;
                        var w = walk[rnd.Next(walk.Length)];
                        extraLift = 0.022f;
                        Put(w, c0 + right * sd * (half + R(1.0f, 3.2f)), Quaternion.Euler(0f, R(0f, 360f), 0f) * d, R(0.8f, 1.2f));
                        extraLift = 0f;
                    }
                }
            }
            if (count == 0) return;
            var mesh = new Mesh { name = "StreetDecals_" + zone, indexFormat = UnityEngine.Rendering.IndexFormat.UInt32 };
            mesh.SetVertices(v); mesh.SetUVs(0, uv); mesh.SetNormals(nl); mesh.SetTriangles(tr, 0);
            mesh.RecalculateTangents(); mesh.RecalculateBounds();
            var go = MeshObject("Street decals " + zone, SaveMesh(mesh, "StreetDecals_" + zone), new[] { mat }, parent, Vector3.zero, false);
            var mr = go.GetComponent<MeshRenderer>();
            if (mr) { mr.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off; mr.receiveShadows = true; }
            Debug.Log($"[HoE Builder] Street decals {zone}: {count}.");
        }

        /// <summary>
        /// The street furniture that makes a Cairo street read as a street: black-and-white painted kerbs along every
        /// road edge (with gaps at junctions), dashed centre lines on the wider roads, zebra crossings around the square,
        /// and street lamps along the pavements.
        /// </summary>
        static void BuildStreetDetails(Transform parent, Vector3 centre, string zone, float radius)
        {
            var data = _roads ?? LoadTrafficRoads();
            if (data == null) return;
            var roads = data.roads.Where(r => r.zone == zone).ToList();
            var lit = Shader.Find("Universal Render Pipeline/Lit");
            Material Paint(string n, Color c, float sm)
            {
                string p = $"{GenDir}/Materials/{n}.mat";
                var m = AssetDatabase.LoadAssetAtPath<Material>(p);
                if (m == null) { m = new Material(lit); m = Persist(m, p); }
                m.shader = lit; m.SetColor("_BaseColor", c); m.SetFloat("_Smoothness", sm); EditorUtility.SetDirty(m); return m;
            }
            var kerb = new MeshBuild(2);       // 0 black, 1 white: painted kerbs
            var marks = new MeshBuild(1);
            var root = new GameObject("Streets_" + zone).transform;
            root.SetParent(parent, false);
            int lamps = 0;
            const float KerbH = 0.18f, KerbW = 0.3f;
            foreach (var r in roads)
            {
                if (r.w < 6f) continue;
                var pts = Resample(RoadPoints(r), 1f);
                // kerbs on both edges, in 1 m painted blocks
                for (int i = 0; i + 1 < pts.Count; i++)
                {
                    var a0 = pts[i]; var b0 = pts[i + 1];
                    if (Vector3.Distance(a0, centre.XZ()) > radius) continue;
                    var d = (b0 - a0); d.y = 0f; if (d.sqrMagnitude < 1e-4f) continue; d.Normalize();
                    var right = new Vector3(d.z, 0f, -d.x);
                    foreach (float side in new[] { 1f, -1f })
                    {
                        var n = right * side;                                     // from the road towards the pavement
                        var a = a0 + n * (r.w * 0.5f); var b = b0 + n * (r.w * 0.5f);
                        var mid = (a + b) * 0.5f;
                        if (NearOtherRoad(mid, r, roads, 1.5f) || !StreetY(mid, out float gy)) continue;
                        if (!Physics.Raycast(new Vector3(mid.x, gy + 1.5f, mid.z) + n * 0.4f, n, out var kb, 14f, ~0, QueryTriggerInteraction.Ignore)
                            || !IsFacade(kb)) continue;
                        a.y = b.y = gy - 0.05f;
                        var at = a + Vector3.up * (KerbH + 0.05f); var bt = b + Vector3.up * (KerbH + 0.05f);
                        int sub = i % 2;
                        kerb.QuadFacing(sub, a, at, bt, b, -n);                                   // face towards the road
                        kerb.QuadFacing(sub, at, at + n * KerbW, bt + n * KerbW, bt, Vector3.up); // top
                        kerb.QuadFacing(0, a + n * KerbW, b + n * KerbW, bt + n * KerbW, at + n * KerbW, n);
                    }
                    // dashed centre line on wider roads: 3 m paint, 3 m gap
                    if (r.w >= 8f && (i % 6) < 3 && !NearOtherRoad(a0, r, roads, 3f) && StreetY(a0, out float ry))
                    {
                        var l = right * 0.08f; var y = Vector3.up * (ry + 0.025f);
                        marks.QuadFacing(0, a0 - l + y, a0 + l + y, b0 + l + y, b0 - l + y, Vector3.up);
                    }
                }
                // zebra crossing where the road meets the square (~22 m from the centre)
                for (int i = 1; i + 1 < pts.Count; i++)
                {
                    float dist = Vector3.Distance(pts[i].XZ(), centre.XZ());
                    if (Mathf.Abs(dist - 22f) > 0.6f || !StreetY(pts[i], out float zy)) continue;
                    var d = pts[i + 1] - pts[i - 1]; d.y = 0f; d.Normalize();
                    var right = new Vector3(d.z, 0f, -d.x);
                    for (float s = -r.w * 0.5f + 0.6f; s <= r.w * 0.5f - 0.6f; s += 1.1f)
                    {
                        var c = pts[i] + right * s + Vector3.up * (zy + 0.03f);
                        var hw = right * 0.28f; var hl = d * 1.6f;
                        marks.QuadFacing(0, c - hw - hl, c + hw - hl, c + hw + hl, c - hw + hl, Vector3.up);
                    }
                    break;
                }
                // street lamps along the pavement every ~28 m, alternating sides, arm over the road
                float acc = 14f; int alt = 0;
                for (int i = 1; i < pts.Count; i++)
                {
                    acc += Vector3.Distance(pts[i], pts[i - 1]);
                    if (acc < 28f) continue;
                    acc = 0f; alt++;
                    if (Vector3.Distance(pts[i].XZ(), centre.XZ()) > radius * 0.85f) continue;
                    var d = pts[i] - pts[i - 1]; d.y = 0f; d.Normalize();
                    var n = new Vector3(d.z, 0f, -d.x) * (alt % 2 == 0 ? 1f : -1f);
                    var p = pts[i] + n * (r.w * 0.5f + 0.6f);
                    if (NearOtherRoad(p, r, roads, 2f) || !StreetY(p, out float ly)) continue;
                    if (Physics.CheckBox(new Vector3(p.x, ly + 1.5f, p.z), new Vector3(0.3f, 1f, 0.3f), Quaternion.identity, ~0, QueryTriggerInteraction.Ignore)) continue;
                    var lamp = r.w >= 10f && AssetDatabase.LoadAssetAtPath<GameObject>($"{Art}/Roadside/Lamp_FlagBanner.glb") != null
                        ? PlaceGlb($"{Art}/Roadside/Lamp_FlagBanner.glb", "Lamp (Tahya Misr banners)", new Vector3(p.x, ly, p.z), 0f, root, true)
                        : PlaceGlb($"{Art}/Props/StreetLamp.glb", "StreetLamp", new Vector3(p.x, ly, p.z), 0f, root, true);
                    if (lamp != null)
                    {
                        lamp.transform.rotation = Quaternion.LookRotation(-n) * Quaternion.Euler(0f, FrontYaw(lamp), 0f); SnapBottom(lamp, ly); lamps++;
                        // the lamp head (top of the model, at the end of its arm over the road) shines down on the street;
                        // WeatherSystem switches it on after sunset. URP light falls off with distance squared, so a head
                        // ~8.5 m up needs an intensity in the tens to leave a pool of light on the ground.
                        var lb = RendererBounds(lamp);
                        float reach = 0f;
                        for (int c = 0; c < 8; c++)
                        {
                            var corner = new Vector3((c & 1) == 0 ? lb.min.x : lb.max.x, 0f, (c & 2) == 0 ? lb.min.z : lb.max.z);
                            reach = Mathf.Max(reach, Vector3.Dot(corner - new Vector3(p.x, 0f, p.z), -n));
                        }
                        var head = new Vector3(p.x, lb.max.y - 0.35f, p.z) - n * Mathf.Max(0f, reach - 0.35f);
                        var sl = new GameObject("LampLight").AddComponent<Light>();
                        sl.transform.SetParent(lamp.transform, true);
                        sl.transform.SetPositionAndRotation(head, Quaternion.LookRotation(Vector3.down, -n));
                        sl.type = LightType.Spot; sl.spotAngle = 130f; sl.innerSpotAngle = 70f; sl.range = 24f;
                        sl.intensity = 0.7f * (head.y - ly) * (head.y - ly); sl.shadows = LightShadows.None;
                        sl.color = new Color(1f, 0.85f, 0.64f);
                    }
                }
            }
            if (kerb.v.Count > 0)
            {
                var kmesh = kerb.ToMesh("Kerbs_" + zone); kmesh.RecalculateBounds();
                var k = MeshObject("Kerbs_" + zone, SaveMesh(kmesh, "Kerbs_" + zone),
                    new[] { Paint("Kerb_Black", new Color(0.06f, 0.06f, 0.06f), 0.25f), Paint("Kerb_White", new Color(0.85f, 0.85f, 0.82f), 0.25f) }, root, Vector3.zero, true);
                k.AddComponent<MeshCollider>().sharedMesh = kmesh;
            }
            if (marks.v.Count > 0)
            {
                var mmesh = marks.ToMesh("Markings_" + zone);
                var mk = MeshObject("Markings_" + zone, SaveMesh(mmesh, "Markings_" + zone), new[] { Paint("Road_Paint", new Color(0.92f, 0.92f, 0.88f), 0.35f) }, root, Vector3.zero, false);
                mk.GetComponent<MeshRenderer>().receiveShadows = true;
            }
            Physics.SyncTransforms();
            Debug.Log($"[HoE Builder] Streets at {zone}: kerbs, markings, {lamps} lamps.");
        }

        /// <summary>How many triangles face +X, -X, +Z, -Z (walls only): the detailed side is the model's front.</summary>
        static (float px, float nx, float pz, float nz) SideCounts(GameObject go)
        {
            float px = 0, nx = 0, pz = 0, nz = 0;
            try
            {
                foreach (var mf in go.GetComponentsInChildren<MeshFilter>())
                {
                    var m = mf.sharedMesh; if (m == null) continue;
                    var v = m.vertices; var t = m.triangles;
                    for (int i = 0; i + 2 < t.Length; i += 3)
                    {
                        var a = mf.transform.TransformPoint(v[t[i]]); var b = mf.transform.TransformPoint(v[t[i + 1]]); var c = mf.transform.TransformPoint(v[t[i + 2]]);
                        var nrm = Vector3.Cross(b - a, c - a);
                        if (nrm.sqrMagnitude < 1e-10f) continue;
                        nrm.Normalize();
                        if (Mathf.Abs(nrm.y) > 0.5f) continue;
                        if (Mathf.Abs(nrm.x) > Mathf.Abs(nrm.z)) { if (nrm.x > 0) px++; else nx++; } else { if (nrm.z > 0) pz++; else nz++; }
                    }
                }
            }
            catch { }
            return (px, nx, pz, nz);
        }

        /// <summary>
        /// Stand a prop on the pavement with its back to the nearest building front, the way shops put out carts,
        /// stalls, crates and cafe tables: long side along the wall, detailed side facing the street.
        /// </summary>
        internal static bool AgainstWall(GameObject go, Vector2 near, float radius = 30f, bool addColliders = true, float gap = 0.3f, float? forceYaw = null)
        {
            var t = go.transform;
            var own = go.GetComponentsInChildren<Collider>();
            foreach (var c in own) c.enabled = false;
            t.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
            var b0 = RendererBounds(go);
            var (px, nx, pz, nz) = SideCounts(go);
            float ratio = Mathf.Max(b0.size.x, b0.size.z) / Mathf.Max(0.05f, Mathf.Min(b0.size.x, b0.size.z));
            // local yaw that puts the front on +Z (and, for long props, the long side along the wall)
            float yaw;
            if (forceYaw.HasValue) yaw = forceYaw.Value;                       // e.g. chairs: back to the wall, seat to the street
            else if (ratio > 1.4f)
                yaw = b0.size.x >= b0.size.z ? (pz >= nz ? 0f : 180f) : (px >= nx ? -90f : 90f);
            else
                yaw = FrontYaw(go);
            bool turned = Mathf.Abs(Mathf.Abs(yaw) - 90f) < 1f;
            float halfAlong = turned ? b0.extents.z : b0.extents.x, halfDeep = turned ? b0.extents.x : b0.extents.z;

            bool Down(float x, float z, out RaycastHit h) => GroundRay(x, z, out h);
            for (float r = 0f; r <= radius; r += 1.5f)
            {
                int steps = r == 0f ? 1 : Mathf.CeilToInt(r * 1.2f);
                for (int s = 0; s < steps; s++)
                {
                    float a = s * Mathf.PI * 2f / steps;
                    float x = near.x + Mathf.Cos(a) * r, z = near.y + Mathf.Sin(a) * r;
                    if (!Down(x, z, out var g) || g.point.y > 1.5f || g.normal.y < 0.95f) continue;
                    float gy = g.point.y;
                    // nearest building front around this street point
                    RaycastHit wall = default; float best = 9f; bool found = false;
                    for (int k = 0; k < 16; k++)
                    {
                        float ang = k * Mathf.PI / 8f;
                        if (Physics.Raycast(new Vector3(x, gy + 5.5f, z), new Vector3(Mathf.Cos(ang), 0f, Mathf.Sin(ang)), out var w, best, ~0, QueryTriggerInteraction.Ignore)
                            && IsFacade(w, 2f))
                        { best = w.distance; wall = w; found = true; }
                    }
                    if (!found) continue;
                    var n = new Vector3(wall.normal.x, 0f, wall.normal.z).normalized;
                    var along = Vector3.Cross(Vector3.up, n);
                    var c0 = new Vector3(wall.point.x, gy, wall.point.z) + n * (halfDeep + gap);
                    // the whole footprint on flat open ground, nothing in the way
                    bool ok = true;
                    foreach (var sa in new[] { -1f, 1f })
                        foreach (var sd in new[] { -1f, 1f })
                        {
                            var q = c0 + along * sa * halfAlong + n * sd * halfDeep;
                            if (!Down(q.x, q.z, out var hq) || Mathf.Abs(hq.point.y - gy) > 0.25f) ok = false;
                        }
                    if (!ok) continue;
                    var rot = Quaternion.LookRotation(n);
                    // shop fronts, steps and stalls stick out of the facade at street level: step out until the footprint is free
                    float outBy = 0f;
                    while (outBy <= 3.6f && Physics.CheckBox(c0 + n * outBy + Vector3.up * 1.3f, new Vector3(halfAlong + 0.1f, 1f, halfDeep + 0.1f), rot, ~0, QueryTriggerInteraction.Ignore)) outBy += 0.4f;
                    if (outBy > 3.6f) continue;
                    c0 += n * outBy;
                    t.SetPositionAndRotation(Vector3.zero, rot * Quaternion.Euler(0f, yaw, 0f));
                    var b = RendererBounds(go);
                    t.position = new Vector3(c0.x - b.center.x, gy - b.min.y, c0.z - b.center.z);
                    foreach (var c in own) c.enabled = true;
                    if (addColliders)
                        foreach (var mf in go.GetComponentsInChildren<MeshFilter>())
                            if (!mf.GetComponent<Collider>()) mf.gameObject.AddComponent<BoxCollider>();
                    Physics.SyncTransforms();
                    Debug.Log($"[HoE Builder] Prop {go.name}: against '{wall.collider.transform.root.name}/{wall.collider.name}' {Vector3.Distance(XZ(wall.point), XZ(go.transform.position)):0.0} m out (stepped {outBy:0.0} m) at {go.transform.position}{(radius >= 60f ? " (second search)" : "")}.");
                    return true;
                }
            }
            foreach (var c in own) c.enabled = true;
            if (radius < 60f) return AgainstWall(go, near, 70f, addColliders, gap, forceYaw);   // look further before giving up
            Debug.Log($"[HoE Builder] No free wall for {go.name} near {near}: placed in the open.");
            Settle(go, near, 0f, 30f, addColliders);             // no wall nearby: at least a clear spot
            return false;
        }

        internal static GameObject PlaceAgainstWall(string path, string name, Vector2 near, Transform parent, bool collider = true, float radius = 30f, float? forceYaw = null)
        {
            var go = InstantiateAsset(path, name);
            if (go == null) { Debug.LogWarning("[HoE Builder] Missing: " + path); return null; }
            if (parent) go.transform.SetParent(parent, true);
            AgainstWall(go, near, radius, collider, 0.3f, forceYaw);
            return go;
        }

        /// <summary>Park a vehicle along the kerb of a real street near a point: parallel to the road, in the outer
        /// strip next to the pavement, facing the traffic direction of its side, never in a junction.</summary>
        internal static GameObject ParkAlongKerb(string path, string name, Vector3 near, string zone, Transform parent, float targetLength = 0f, float maxDist = 90f, bool fallback = true)
        {
            var car = InstantiateAsset(path, name);
            if (car == null) { Debug.LogWarning("[HoE Builder] Vehicle missing: " + path); return null; }
            MarkVehicle(car);
            if (parent) car.transform.SetParent(parent, true);
            car.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
            if (targetLength > 0f) FitLength(car, targetLength);
            var b0 = RendererBounds(car);
            bool alongX = b0.size.x > b0.size.z;
            float halfL = Mathf.Max(b0.extents.x, b0.extents.z), halfW = Mathf.Min(b0.extents.x, b0.extents.z);
            var data = _roads ?? LoadTrafficRoads();
            var roads = data?.roads.Where(r => r.zone == zone).ToList();
            if (roads != null)
            {
                var spots = new List<(float score, Vector3 p, Vector3 dir)>();
                foreach (var r in roads.Where(r => r.w >= 10f))
                {
                    var pts = Resample(RoadPoints(r), 3f);
                    for (int i = 1; i + 1 < pts.Count; i++)
                    {
                        if (Vector3.Distance(pts[i], near.XZ()) > maxDist) continue;
                        var d = pts[i + 1] - pts[i - 1]; d.y = 0f; d.Normalize();
                        var right = new Vector3(d.z, 0f, -d.x);
                        foreach (float side in new[] { 1f, -1f })
                        {
                            var p = pts[i] + right * side * (r.w * 0.5f - halfW - 0.15f);
                            spots.Add((Vector3.Distance(p, XZ(near)), p, side > 0f ? d : -d));
                        }
                    }
                }
                foreach (var (_, p, dir) in spots.OrderBy(sp => sp.score))
                {
                    if (NearOtherRoad(p, null, roads.Where(r => DistToRoad(p, r) > r.w * 0.5f - 0.01f), 6f)) continue;   // keep junctions clear
                    if (!StreetY(p, out float gy)) continue;
                    var rot = Quaternion.LookRotation(dir);
                    if (Physics.CheckBox(new Vector3(p.x, gy + 1.2f, p.z), new Vector3(halfW + 0.2f, 0.9f, halfL + 0.4f), rot, ~0, QueryTriggerInteraction.Ignore)) continue;
                    car.transform.SetPositionAndRotation(Vector3.zero, rot * Quaternion.Euler(0f, VehicleYaw(path, alongX), 0f));
                    var b = RendererBounds(car);
                    car.transform.position = new Vector3(p.x - b.center.x, gy - b.min.y, p.z - b.center.z);
                    AddBoxCollider(car);
                    Physics.SyncTransforms();
                    return car;
                }
            }
            if (!fallback) { Object.DestroyImmediate(car); return null; }
            Settle(car, new Vector2(near.x, near.z), 0f, 30f);
            return car;
        }

        /// <summary>
        /// Zain's paramedic side job: the ambulance gets red and blue roof lights, the hospital a street-side entrance
        /// marker, and the city a set of call spots on pavements next to drivable streets (AmbulanceCallMission).
        /// </summary>
        static void BuildAmbulanceCalls(DrivableCar ambulance, GameObject[] people, Vector3 talaatHarb, Vector3 alHussein)
        {
            if (ambulance == null) { Debug.LogWarning("[HoE Builder] No ambulance: no ambulance calls."); return; }
            // siren lights on the roof
            var rot = ambulance.transform.rotation; var pos = ambulance.transform.position;
            ambulance.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
            var b = RendererBounds(ambulance.gameObject);
            ambulance.transform.SetPositionAndRotation(pos, rot);
            var sirenGo = new GameObject("SirenLights");
            sirenGo.transform.SetParent(ambulance.transform, false);
            var siren = sirenGo.AddComponent<SirenLights>();
            var sc = ambulance.transform.lossyScale;
            Light Lamp(string n, float side, Color c)
            {
                var l = new GameObject(n).AddComponent<Light>();
                l.transform.SetParent(sirenGo.transform, false);
                l.transform.localPosition = new Vector3((b.center.x + side * b.extents.x * 0.5f) / sc.x, (b.max.y + 0.25f) / sc.y, b.center.z / sc.z);
                l.type = LightType.Point; l.color = c; l.range = 14f; l.intensity = 0f; l.shadows = LightShadows.None; l.enabled = false;
                return l;
            }
            siren.red = Lamp("Siren_Red", -1f, new Color(1f, 0.1f, 0.08f));
            siren.blue = Lamp("Siren_Blue", 1f, new Color(0.15f, 0.3f, 1f));

            // the hospital: the Downtown Emergency Hospital on a wide street (PlaceDowntownHospital); without it, the side
            // of Al-Hussein University Hospital that opens onto open street
            var downtownHospital = GameObject.Find(DowntownHospital);
            Transform entrance = downtownHospital ? downtownHospital.transform.Find("Hospital_Entrance (ambulance bay)") : null;
            string hospitalName = entrance ? "the " + DowntownHospital : "Al-Hussein University Hospital";
            var hospital = entrance ? null : GameObject.Find("Al-Hussein University Hospital");
            if (hospital != null)
            {
                var hb = RendererBounds(hospital);
                Vector3 best = Vector3.zero; float bestScore = float.MaxValue;
                var data = _roads ?? LoadTrafficRoads();
                Vector3 bestDir = Vector3.forward;
                foreach (var dir in new[] { hospital.transform.forward, -hospital.transform.forward, hospital.transform.right, -hospital.transform.right })
                {
                    var d = dir; d.y = 0f; d.Normalize();
                    float reach = Mathf.Abs(Vector3.Dot(hb.extents, new Vector3(Mathf.Abs(d.x), 0f, Mathf.Abs(d.z)))) + 6f;
                    var p = hb.center + d * reach;
                    if (!GroundRay(p.x, p.z, out var g) || g.point.y > 0.5f) continue;
                    float road = data == null ? 0f : data.roads.Min(r => DistToRoad(p, r) - r.w * 0.5f);
                    if (road < bestScore) { bestScore = road; best = g.point; bestDir = d; }
                }
                if (bestScore < float.MaxValue)
                {
                    entrance = new GameObject("Hospital_Entrance (ambulance bay)").transform;
                    entrance.SetPositionAndRotation(best, Quaternion.LookRotation(bestDir));          // facing out of the building
                    entrance.SetParent(hospital.transform, true);
                }
            }
            if (entrance == null) { Debug.LogWarning("[HoE Builder] Hospital entrance not found: no ambulance calls."); return; }

            // call spots: on the pavement of Downtown's wide streets (9-11 m: Talaat Harb, Kasr El Nil, Mahmoud Bassiouni,
            // Champollion, Abd Al Salam Aref, Mohamed Sabry Abou Alam), never by a 6 m lane - the ambulance pulls up at the
            // kerb instead of squeezing between buildings
            var spots = new List<Vector3>();
            var roads = (_roads ?? LoadTrafficRoads())?.roads.Where(r => r.zone != "Bridge").ToList();
            var wideRoads = roads.Where(r => r.zone == "TalaatHarb" && r.w >= 9f).ToList();
            var rnd = new System.Random(4242);
            int noGround = 0, notPavement = 0, blocked = 0, close = 0;
            foreach (var (c, rad) in new[] { (talaatHarb, 300f) })
                for (int tries = 0; tries < 2400 && spots.Count < 16; tries++)
                {
                    float a = (float)(rnd.NextDouble() * Mathf.PI * 2), r = 30f + (float)rnd.NextDouble() * (rad - 30f);
                    var p = new Vector3(c.x + Mathf.Cos(a) * r, 0f, c.z + Mathf.Sin(a) * r);
                    if (!GroundRay(p.x, p.z, out var g) || g.point.y > 0.5f || g.normal.y < 0.97f) { noGround++; continue; }
                    float wideEdge = wideRoads.Min(rr => DistToRoad(p, rr) - rr.w * 0.5f);
                    if (wideEdge < 1.0f || wideEdge > 6f) { notPavement++; continue; }      // on the pavement of a wide street
                    float edge = roads.Min(rr => DistToRoad(p, rr) - rr.w * 0.5f);
                    if (edge < wideEdge - 0.5f) { notPavement++; continue; }                 // a lane is nearer: round a corner
                    if (Physics.CheckCapsule(g.point + Vector3.up * 0.5f, g.point + Vector3.up * 1.6f, 0.45f, ~0, QueryTriggerInteraction.Ignore)) { blocked++; continue; }
                    if (spots.Any(sp => Vector3.Distance(sp, g.point) < 35f)) { close++; continue; }
                    if (entrance && Vector3.Distance(entrance.position, g.point) < 60f) { close++; continue; }   // not at the hospital door
                    spots.Add(g.point);
                }

            var go = new GameObject("Mission_AmbulanceCall");
            var m = go.AddComponent<AmbulanceCallMission>();
            m.missionId = "ambulance_call"; m.title = "Ambulance Call"; m.titleArabic = "نداء إسعاف";
            m.briefing = "Zain volunteers as a paramedic: answer the call, help the patient aboard, drive them to the hospital.";
            m.district = "Downtown Cairo"; m.reputationReward = 60;
            m.ambulance = ambulance; m.siren = siren; m.hospitalEntrance = entrance; m.hospitalName = hospitalName;
            m.maxCallDistance = 600f;
            m.callSpots = spots.ToArray();
            m.patientPrefabs = people;
            m.cases = new[]
            {
                new AmbulanceCallMission.Case { patient = "Amm Fathy", patientArabic = "عم فتحي", what = "fainted outside a café",
                    dispatch = "Ambulance 12, a man fainted outside a café. He has been fasting all day in the heat." },
                new AmbulanceCallMission.Case { patient = "little Youssef", patientArabic = "يوسف", what = "fell off his bicycle",
                    dispatch = "Ambulance 12, a boy fell off his bicycle. His knee is cut and his mother is worried." },
                new AmbulanceCallMission.Case { patient = "Hagga Samia", patientArabic = "الحاجة سامية", what = "twisted her ankle on the kerb",
                    dispatch = "Ambulance 12, an elderly lady twisted her ankle coming down from the pavement." },
                new AmbulanceCallMission.Case { patient = "a tourist", patientArabic = "سائحة", what = "has heatstroke",
                    dispatch = "Ambulance 12, a tourist is dizzy from the sun. Shopkeepers gave her water." },
                new AmbulanceCallMission.Case { patient = "Ostaz Medhat", patientArabic = "الأستاذ مدحت", what = "has chest pain",
                    dispatch = "Ambulance 12, a teacher has chest pain. A pharmacist is with him. Please hurry, carefully." },
                new AmbulanceCallMission.Case { patient = "Mariam", patientArabic = "مريم", what = "burnt her hand making kunafa",
                    dispatch = "Ambulance 12, a girl burnt her hand helping with the Ramadan sweets. Cool water is on it." },
                new AmbulanceCallMission.Case { patient = "Amm Ragab", patientArabic = "عم رجب", what = "cut his hand at the workshop",
                    dispatch = "Ambulance 12, a lantern maker cut his hand on tin. Bleeding is under control." },
                new AmbulanceCallMission.Case { patient = "a delivery rider", patientArabic = "طيار ديليفري", what = "slipped off his scooter",
                    dispatch = "Ambulance 12, a delivery rider slipped off his scooter before Iftar. He is sitting on the kerb." },
            };
            Debug.Log($"[HoE Builder] Ambulance calls: {spots.Count} call spots (rejected: {noGround} not open ground, {notPavement} not by a street, {blocked} blocked, {close} too close), entrance at {entrance.position}.");
        }

        /// <summary>Let the heroes drive this vehicle (DrivableCar), with crowds steering round it (NavMeshObstacle).</summary>
        internal static DrivableCar MakeDrivable(GameObject car, string path, string displayName, float maxSpeed, int passengers, float accel = 5.5f)
        {
            if (car == null) return null;
            var rot = car.transform.rotation; var pos = car.transform.position;
            car.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
            var b = RendererBounds(car);
            car.transform.SetPositionAndRotation(pos, rot);
            if (!car.TryGetComponent(out Rigidbody rb)) rb = car.AddComponent<Rigidbody>();
            rb.isKinematic = true; rb.useGravity = false; rb.interpolation = RigidbodyInterpolation.Interpolate;
            var dc = car.AddComponent<DrivableCar>();
            dc.displayName = displayName; dc.maxSpeed = maxSpeed; dc.passengerSeats = passengers; dc.acceleration = accel;
            dc.modelYaw = VehicleYaw(path, b.size.x > b.size.z);
            var ob = car.AddComponent<NavMeshObstacle>();
            var sc = car.transform.lossyScale;
            ob.shape = NavMeshObstacleShape.Box;
            ob.center = new Vector3(b.center.x / sc.x, b.center.y / sc.y, b.center.z / sc.z);
            ob.size = new Vector3(b.size.x / sc.x, b.size.y / sc.y, b.size.z / sc.z);
            ob.carving = false;
            Debug.Log($"[HoE Builder] Drivable: {displayName} ({car.name}) at {pos}.");
            return dc;
        }

        static float DistToRoad(Vector3 p, TrafficRoad r)
        {
            float best = float.MaxValue;
            for (int i = 1; i < r.xs.Length; i++)
                best = Mathf.Min(best, DistToSegment(p, new Vector3(r.xs[i - 1], 0f, r.ys[i - 1]), new Vector3(r.xs[i], 0f, r.ys[i])));
            return best;
        }

        static void AddBoxCollider(GameObject go)
        {
            var rot = go.transform.rotation; var pos = go.transform.position;
            go.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
            var b = RendererBounds(go); var sc = go.transform.lossyScale;
            if (!go.TryGetComponent(out BoxCollider box)) box = go.AddComponent<BoxCollider>();   // GetComponent returns a fake null in the editor
            box.center = new Vector3(b.center.x / sc.x, b.center.y / sc.y, b.center.z / sc.z);
            box.size = new Vector3(b.size.x / sc.x, b.size.y / sc.y, b.size.z / sc.z);
            go.transform.SetPositionAndRotation(pos, rot);
        }

        internal static Vector3 XZ(this Vector3 v) => new Vector3(v.x, 0f, v.z);


        // ---------- SUTech in the same world ----------
        internal const double SutechLat = 30.2332, SutechLon = 31.7061;      // Plus Code 8G2H6PM4+7C, Cairo-Ismailia Desert Road
        static float CampusGateZ = 16f;

        /// <summary>
        /// SUTech (ElSewedy University of Technology) at its real coordinates, ~48 km north-east of Downtown: the campus
        /// model with colliders and lights on solid desert ground, the gate marker the story uses ("SUTech_Gate"), and the
        /// Cairo-Ismailia Desert Road from the edge of the city to the campus. Returns the campus centre.
        /// </summary>
        static Vector3 PlaceCampusInWorld()
        {
            var ll = LatLon(SutechLat, SutechLon);
            var centre = new Vector3(ll.x, 0f, ll.y);
            var lit = Shader.Find("Universal Render Pipeline/Lit");
            var sandSpec = MapMaterialFor("Ground_Sand");
            var sand = sandSpec.HasValue ? MakeLitMaterial(lit, "Desert_Sand", sandSpec.Value) : new Material(lit);
            sand.SetColor("_BaseColor", new Color(1f, 0.9f, 0.72f)); EditorUtility.SetDirty(sand);

            var root = new GameObject("SUTech_World").transform;
            var desert = GameObject.CreatePrimitive(PrimitiveType.Cube);                 // solid desert around the campus
            desert.name = "Desert_Ground (SUTech)"; desert.transform.SetParent(root, false);
            desert.transform.position = centre + Vector3.down * 0.6f;
            desert.transform.localScale = new Vector3(9000f, 1f, 9000f);
            desert.GetComponent<Renderer>().sharedMaterial = sand;
            var tiled = new Material(sand) { name = "Desert_Sand_Tiled" };
            tiled.SetTextureScale("_BaseMap", new Vector2(1500f, 1500f));
            tiled = Persist(tiled, $"{GenDir}/Materials/Desert_Sand_Tiled.mat");
            desert.GetComponent<Renderer>().sharedMaterial = tiled;

            var campus = InstantiateAsset(CampusGlb, HeroesOfEgypt.Story.GameScenes.CampusRoot);
            if (campus == null) { Debug.LogError("[HoE Builder] Campus model not found: " + CampusGlb); return centre; }
            campus.transform.position = centre;
            foreach (var mf in campus.GetComponentsInChildren<MeshFilter>(true))
            {
                string n = mf.gameObject.name;
                if (n.Contains("Glass") || n.Contains("Flags") || n.Contains("Planting") || n.Contains("Palms")) continue;
                if (!mf.GetComponent<Collider>()) mf.gameObject.AddComponent<MeshCollider>().sharedMesh = mf.sharedMesh;
            }
            Physics.SyncTransforms();
            foreach (var t in campus.GetComponentsInChildren<Transform>(true))
            {
                if (!t.name.StartsWith("SUTech_LightMarker_")) continue;
                var l = new GameObject("Light").AddComponent<Light>();
                l.transform.SetParent(t, false);
                l.type = LightType.Point; l.range = 9f; l.intensity = 1.6f; l.shadows = LightShadows.None;
                l.color = t.name.Contains("_Lab_") ? new Color(0.92f, 0.96f, 1f) : new Color(1f, 0.9f, 0.75f);
            }
            // the gate: in front of the main building, facing it
            var b = RendererBounds(campus);
            bool buildingTowardMinusZ = true;
            foreach (var r in campus.GetComponentsInChildren<Renderer>(true))
                if (r.gameObject.name == "SUTech_MainBuilding") { buildingTowardMinusZ = r.bounds.center.z < b.center.z; break; }
            CampusGateZ = buildingTowardMinusZ ? 16f : -16f;
            var gate = new GameObject("SUTech_Gate").transform;
            gate.SetParent(campus.transform, false);
            var gp = centre + new Vector3(0f, 0f, CampusGateZ);
            if (Physics.Raycast(gp + Vector3.up * 50f, Vector3.down, out var gh, 100f)) gp = gh.point;
            gate.SetPositionAndRotation(gp + Vector3.up * 0.1f, Quaternion.Euler(0f, buildingTowardMinusZ ? 180f : 0f, 0f));

            BuildDesertRoad(root, centre, sand);
            Debug.Log($"[HoE Builder] SUTech campus placed at its real location ({SutechLat} N, {SutechLon} E) = Unity {centre}.");
            return centre;
        }

        /// <summary>The Cairo-Ismailia Desert Road (dual carriageway) from the edge of the city to SUTech, on a strip of desert,
        /// through approximate real waypoints (Heliopolis, El-Shorouk / Obour, Badr), with highway traffic.</summary>
        static void BuildDesertRoad(Transform parent, Vector3 campus, Material sand)
        {
            var way = new List<Vector3> { new Vector3(3800f, 0f, 2600f) };
            foreach (var (lat, lon) in new[] { (30.0800, 31.3300), (30.1120, 31.3900), (30.1550, 31.4700), (30.1950, 31.5600), (30.2250, 31.6500) })
            { var p = LatLon(lat, lon); way.Add(new Vector3(p.x, 0f, p.y)); }
            way.Add(campus + new Vector3(60f, 0f, CampusGateZ * 3f));
            var pts = Resample(way, 50f);
            DesertRoadPts = pts;
            var road = new MeshBuild(2);                 // 0 asphalt, 1 paint
            var ground = new MeshBuild(1);
            const float Half = 12f, Strip = 160f;
            for (int i = 0; i + 1 < pts.Count; i++)
            {
                var a = pts[i]; var c = pts[i + 1];
                var d = c - a; d.y = 0f; d.Normalize();
                var n = new Vector3(-d.z, 0f, d.x);
                Vector3 Y(float y) => Vector3.up * y;
                road.QuadFacing(0, a - n * Half + Y(0.02f), a + n * Half + Y(0.02f), c + n * Half + Y(0.02f), c - n * Half + Y(0.02f), Vector3.up);
                foreach (float o in new[] { -Half + 0.6f, -0.4f, 0.4f, Half - 0.6f })          // edge lines and the median lines
                    road.QuadFacing(1, a + n * (o - 0.08f) + Y(0.04f), a + n * (o + 0.08f) + Y(0.04f), c + n * (o + 0.08f) + Y(0.04f), c - (-n) * (o - 0.08f) + Y(0.04f), Vector3.up);
                ground.QuadFacing(0, a - n * Strip + Y(-0.04f), a + n * Strip + Y(-0.04f), c + n * Strip + Y(-0.04f), c - n * Strip + Y(-0.04f), Vector3.up);
            }
            var lit = Shader.Find("Universal Render Pipeline/Lit");
            var asphaltSpec = MapMaterialFor("Road_Asphalt_Desert");
            var asphalt = asphaltSpec.HasValue ? MakeLitMaterial(lit, "Road_Asphalt_Desert", asphaltSpec.Value) : new Material(lit);
            var paint = AssetDatabase.LoadAssetAtPath<Material>($"{GenDir}/Materials/Road_Paint.mat") ?? asphalt;
            var rm = road.ToMesh("CairoIsmailiaRoad");
            var ro = MeshObject("Cairo-Ismailia Desert Road", SaveMesh(rm, "CairoIsmailiaRoad"), new[] { asphalt, paint }, parent, Vector3.zero, false);
            ro.AddComponent<MeshCollider>().sharedMesh = rm;
            var gm = ground.ToMesh("DesertRoadGround");
            var go = MeshObject("Desert along the road", SaveMesh(gm, "DesertRoadGround"), new[] { sand }, parent, Vector3.zero, false);
            go.AddComponent<MeshCollider>().sharedMesh = gm;
            // the open desert out to the horizon under the whole corridor (no edge of the world beside the road);
            // the city's own ground and the campus desert sit just above it
            var from = way[0]; var to = way[way.Count - 1];
            var axis = to - from; axis.y = 0f;
            float corridorL = axis.magnitude + 8000f, corridorW = 12000f;
            var wide = GameObject.CreatePrimitive(PrimitiveType.Cube);
            wide.name = "Desert_Ground (Cairo-Ismailia corridor)";
            wide.transform.SetParent(parent, false);
            wide.transform.SetPositionAndRotation(new Vector3((from.x + to.x) * 0.5f, -0.85f, (from.z + to.z) * 0.5f), Quaternion.LookRotation(axis.normalized));
            wide.transform.localScale = new Vector3(corridorW, 1f, corridorL);
            var wideMat = new Material(sand) { name = "Desert_Sand_Wide" };
            wideMat.SetTextureScale("_BaseMap", new Vector2(corridorW / 9f, corridorL / 9f));
            wideMat = Persist(wideMat, $"{GenDir}/Materials/Desert_Sand_Wide.mat");
            wide.GetComponent<Renderer>().sharedMaterial = wideMat;
            Physics.SyncTransforms();

            // highway traffic both ways (fast, spaced out)
            var traffic = new GameObject("Traffic_DesertRoad").transform;
            traffic.SetParent(parent, false);
            var lane = new List<Vector3>();
            for (int pass = 0; pass < 2; pass++)
            {
                var seq = pass == 0 ? pts : Enumerable.Reverse(pts).ToList();
                for (int i = 0; i < seq.Count; i++)
                {
                    var d = seq[Mathf.Min(i + 1, seq.Count - 1)] - seq[Mathf.Max(i - 1, 0)]; d.y = 0f; d.Normalize();
                    lane.Add(seq[i] + new Vector3(d.z, 0f, -d.x) * 5f + Vector3.up * 0.02f);
                }
            }
            var rnd = new System.Random(77);
            for (int k = 0; k < 14; k++)
            {
                var (vpath, vlen, vspeed) = PickVehicle(rnd, "Bridge");
                var car = InstantiateAsset(vpath, "Highway_" + System.IO.Path.GetFileNameWithoutExtension(vpath));
                if (car == null) continue;
                car.transform.SetParent(traffic, true);
                car.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
                if (vlen > 0f) FitLength(car, vlen);
                RandomCarPaint(car, vpath, rnd);
                var bb = RendererBounds(car);
                bool alongX = bb.size.x > bb.size.z;
                AddBoxCollider(car);
                var body = car.AddComponent<Rigidbody>(); body.isKinematic = true;
                var tc = car.AddComponent<TrafficCar>();
                tc.path = lane.ToArray();
                tc.index = (k * lane.Count / 14) % lane.Count;
                tc.maxSpeed = Mathf.Max(vspeed, 8f) * 2.4f;                       // ~80-100 km/h on the desert road
                tc.modelYaw = VehicleYaw(vpath, alongX);
                tc.length = Mathf.Max(bb.size.x, bb.size.z); tc.width = Mathf.Min(bb.size.x, bb.size.z);
                tc.groundOffset = -bb.min.y;
                var start = tc.path[tc.index];
                var nxt = tc.path[(tc.index + 1) % tc.path.Length] - start; nxt.y = 0f;
                car.transform.SetPositionAndRotation(start + Vector3.up * tc.groundOffset,
                    Quaternion.LookRotation(nxt.sqrMagnitude > 0.01f ? nxt : Vector3.forward) * Quaternion.Euler(0f, tc.modelYaw, 0f));
                tc.index = (tc.index + 1) % tc.path.Length;
            }
            Debug.Log($"[HoE Builder] Cairo-Ismailia Desert Road: {Mathf.RoundToInt(pts.Count * 50f / 1000f)} km to SUTech.");
        }

        /// <summary>A university bus stop: shelter, bench (a Seat), sign, and the SUTech microbus waiting at the kerb.</summary>
        /// <summary>Ride the SUTech bus between the two stops (BusTravel on the shelter and on the campus bus).</summary>
        static void LinkBusStops(Transform downtown, Transform campus)
        {
            if (downtown == null || campus == null) return;
            Transform Arrival(Transform stop)
            {
                var a = new GameObject("Arrival").transform;
                a.SetParent(stop, false);
                a.localPosition = new Vector3(0f, 0f, 2.2f);                                // in front of the shelter
                if (GroundRay(a.position.x, a.position.z, out var g) && g.point.y < stop.position.y + 1f) a.position = g.point;
                return a;
            }
            var toCampus = downtown.gameObject.AddComponent<BusTravel>();
            toCampus.destination = Arrival(campus); toCampus.destinationName = "SUTech (Cairo-Ismailia Road)";
            var toCity = campus.gameObject.AddComponent<BusTravel>();
            toCity.destination = Arrival(downtown); toCity.destinationName = "Downtown (Talaat Harb)";
            foreach (var stop in new[] { downtown, campus })
            {
                var t = stop.gameObject.AddComponent<BoxCollider>();                        // what Interact finds
                t.isTrigger = true; t.center = new Vector3(0f, 1.2f, 0f); t.size = new Vector3(4f, 2.4f, 3f);
            }
            // the campus bus itself (not drivable: the bus driver drives it) takes you to town too
            var bus = campus.Cast<Transform>().FirstOrDefault(c => c.name.StartsWith("SUTech university bus"));
            if (bus != null)
            {
                var bt = bus.gameObject.AddComponent<BusTravel>();
                bt.destination = toCity.destination; bt.destinationName = toCity.destinationName;
            }
            Debug.Log("[HoE Builder] SUTech bus linked: Downtown <-> campus.");
        }

        /// <summary>Students' and staff cars in the campus car park, near the bus stop.</summary>
        static void ParkOnCampus(Transform stop, int count)
        {
            if (stop == null) return;
            var rnd = new System.Random(808);
            int ok = 0;
            for (int i = 0; i < count; i++)
            {
                var (path, len, _) = PickVehicle(rnd, "TalaatHarb");
                if (path.Contains("Bus_") || path.Contains("TukTuk") || path.Contains("Tricycle") || path.Contains("Scooter")) { i--; continue; }
                var car = InstantiateAsset(path, "Campus car park " + System.IO.Path.GetFileNameWithoutExtension(path));
                if (car == null) continue;
                MarkVehicle(car);
                car.transform.SetParent(stop, true);
                if (len > 0f) FitLength(car, len);
                RandomCarPaint(car, path, rnd);
                var b0 = RendererBounds(car);
                var near = stop.position + stop.right * (14f + i * 3.2f) + stop.forward * 6f;
                if (Settle(car, new Vector2(near.x, near.z), stop.eulerAngles.y + 90f + VehicleYaw(path, b0.size.x > b0.size.z), 25f)) ok++;
            }
            Debug.Log($"[HoE Builder] Campus car park: {ok} cars.");
        }

        static Transform BuildBusStop(string name, Vector3 pos, string signText, string zone)
        {
            var root = new GameObject(name).transform;
            root.position = pos;
            var lit = Shader.Find("Universal Render Pipeline/Lit");
            Material M(string n, Color c) { var m = new Material(lit) { name = n }; m.SetColor("_BaseColor", c); return m; }
            var steel = M("BusStop_Steel", new Color(0.35f, 0.37f, 0.4f));
            var purple = M("BusStop_SUTechPurple", new Color(0.42f, 0.2f, 0.55f));     // the university's purple and teal
            var teal = M("BusStop_SUTechTeal", new Color(0.1f, 0.55f, 0.55f));
            GameObject Part(PrimitiveType t, string n, Vector3 lp, Vector3 sc, Material m, bool col = true)
            {
                var g = GameObject.CreatePrimitive(t); g.name = n; g.transform.SetParent(root, false);
                g.transform.localPosition = lp; g.transform.localScale = sc; g.GetComponent<Renderer>().sharedMaterial = m;
                if (!col) Object.DestroyImmediate(g.GetComponent<Collider>());
                return g;
            }
            foreach (float x in new[] { -1.8f, 1.8f }) Part(PrimitiveType.Cube, "Post", new Vector3(x, 1.25f, -0.6f), new Vector3(0.1f, 2.5f, 0.1f), steel);
            Part(PrimitiveType.Cube, "Roof", new Vector3(0f, 2.55f, 0f), new Vector3(4.2f, 0.12f, 1.8f), purple);
            Part(PrimitiveType.Cube, "BackPanel", new Vector3(0f, 1.4f, -0.75f), new Vector3(3.8f, 1.8f, 0.06f), teal);
            var bench = Part(PrimitiveType.Cube, "Bench", new Vector3(0f, 0.45f, -0.4f), new Vector3(2.6f, 0.08f, 0.45f), steel);
            var seat = bench.AddComponent<Seat>(); seat.seatHeight = 0.04f;
            var sign = new GameObject("Sign").AddComponent<TextMesh>();
            sign.transform.SetParent(root, false);
            sign.transform.localPosition = new Vector3(0f, 2.9f, 0.1f);
            sign.text = signText; sign.anchor = TextAnchor.MiddleCenter; sign.alignment = TextAlignment.Center;
            sign.fontSize = 64; sign.characterSize = 0.04f; sign.color = new Color(1f, 0.95f, 0.8f);
            var font = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
            if (font != null) { sign.font = font; sign.GetComponent<MeshRenderer>().sharedMaterial = font.material; }
            sign.transform.localRotation = Quaternion.Euler(0f, 180f, 0f);              // readable from the street side
            AddLight(root, new Vector3(0f, 2.4f, 0f), new Color(1f, 0.9f, 0.75f), 8f, 1.8f);
            // the shelter faces the nearest street
            if (Physics.Raycast(pos + Vector3.up * 1.2f, Vector3.forward, out var hw, 6f)) root.rotation = Quaternion.LookRotation(-hw.normal);
            // the university microbus waiting at the stop
            bool coach = AssetDatabase.LoadAssetAtPath<GameObject>($"{VehDir}/Bus_Coach33_White.glb") != null;
            string busPath = coach ? $"{VehDir}/Bus_Coach33_White.glb" : $"{VehDir}/Microbus_ToyotaHiace.glb";
            // a 10 m coach needs a long free stretch of kerb on a wide street: look further, never park it across a lane
            if (zone != null) MakeDrivable(ParkAlongKerb(busPath, "SUTech university bus", pos, zone, root, coach ? 0f : 5.0f, coach ? 160f : 40f), busPath, "the SUTech bus", 22f, 29, 3.2f);
            else
            {
                var bus = InstantiateAsset(busPath, "SUTech university bus");
                if (bus != null)
                {
                    MarkVehicle(bus);
                    bus.transform.SetParent(root, true);
                    if (!coach) FitLength(bus, 5.0f);
                    Settle(bus, new Vector2(pos.x + 6f, pos.z + 3f), 90f, 25f);
                }
            }
            Physics.SyncTransforms();
            return root;
        }

        // ---------- living city: navmesh, people, traffic ----------

        /// <summary>Bake where people can walk around a square (streets, pavements, the square itself; not roofs).</summary>
        static void BakeNavMesh(Vector3 centre, string label, Vector2 sizeXZ = default)
        {
            if (sizeXZ == default) sizeXZ = new Vector2(480f, 480f);
            var go = new GameObject("NavMesh_" + label);
            go.transform.position = centre;
            var s = go.AddComponent<NavMeshSurface>();
            s.collectObjects = CollectObjects.Volume;
            s.size = new Vector3(sizeXZ.x, 6f, sizeXZ.y);                         // street level only: no roofs
            s.center = new Vector3(0f, 1f, 0f);
            s.useGeometry = NavMeshCollectGeometry.PhysicsColliders;
            // building shells are hollow: the ground inside each one would bake as a walkable island, cut off from the
            // street - a route starting there leads into the wall. Islands under 150 m2 are dropped (a street never is one).
            s.minRegionArea = 150f;
            var t0 = System.DateTime.Now;
            s.BuildNavMesh();
            if (s.navMeshData != null)
            {
                string path = $"{GenDir}/NavMesh_{label}.asset";
                if (AssetDatabase.LoadAssetAtPath<Object>(path) != null) AssetDatabase.DeleteAsset(path);
                s.navMeshData = Persist(s.navMeshData, path);
            }
            Debug.Log($"[HoE Builder] NavMesh baked for {label} ({sizeXZ.x:0} x {sizeXZ.y:0} m) in {(float)(System.DateTime.Now - t0).TotalSeconds:0.0} s.");

            // the same streets for a car: a NavMesh only where a car body fits (1.2 m from any wall, kerb climbs only),
            // so a driving route never squeezes through a gap between two buildings that a person could walk through
            int carAgent = CarAgentType();
            if (carAgent == 0) { Debug.LogWarning("[HoE Builder] no Car agent type: driving routes use the walking NavMesh"); return; }
            var cs = go.AddComponent<NavMeshSurface>();
            cs.agentTypeID = carAgent;
            cs.collectObjects = CollectObjects.Volume;
            cs.size = s.size; cs.center = s.center;
            cs.useGeometry = NavMeshCollectGeometry.PhysicsColliders;
            cs.minRegionArea = 150f;
            t0 = System.DateTime.Now;
            cs.BuildNavMesh();
            if (cs.navMeshData != null)
            {
                string path = $"{GenDir}/NavMesh_{label}_Car.asset";
                if (AssetDatabase.LoadAssetAtPath<Object>(path) != null) AssetDatabase.DeleteAsset(path);
                cs.navMeshData = Persist(cs.navMeshData, path);
            }
            Debug.Log($"[HoE Builder] Car NavMesh baked for {label} in {(float)(System.DateTime.Now - t0).TotalSeconds:0.0} s.");
        }

        /// <summary>The "Car" agent type in the project's navigation settings (made the first time): radius 1.2 m (half a
        /// car's width and a little room), 3.2 m tall (an ambulance fits under what it routes beneath), climbs a kerb (0.3 m) but not onto a raised pavement.</summary>
        static int CarAgentType()
        {
            var assets = AssetDatabase.LoadAllAssetsAtPath("ProjectSettings/NavMeshAreas.asset");
            if (assets == null || assets.Length == 0) return 0;
            var so = new SerializedObject(assets[0]);
            var names = so.FindProperty("m_SettingNames");
            var list = so.FindProperty("m_Settings");
            if (names == null || list == null) return 0;
            int index = -1;
            for (int i = 0; i < names.arraySize && i < list.arraySize; i++)
                if (names.GetArrayElementAtIndex(i).stringValue == "Car") index = i;
            if (index < 0)
            {
                var made = UnityEngine.AI.NavMesh.CreateSettings();
                so.Update();
                for (int i = 0; i < list.arraySize; i++)
                    if (list.GetArrayElementAtIndex(i).FindPropertyRelative("agentTypeID").intValue == made.agentTypeID) index = i;
                if (index < 0) return 0;
                while (names.arraySize <= index) names.InsertArrayElementAtIndex(names.arraySize);
                names.GetArrayElementAtIndex(index).stringValue = "Car";
            }
            var e = list.GetArrayElementAtIndex(index);
            e.FindPropertyRelative("agentRadius").floatValue = 1.2f;
            e.FindPropertyRelative("agentHeight").floatValue = 3.2f;       // an ambulance or a midibus: never under a low flyover ramp
            e.FindPropertyRelative("agentSlope").floatValue = 25f;
            e.FindPropertyRelative("agentClimb").floatValue = 0.3f;
            so.ApplyModifiedPropertiesWithoutUndo();
            AssetDatabase.SaveAssets();
            return e.FindPropertyRelative("agentTypeID").intValue;
        }

        /// <summary>Street people from the Quaternius packs (everyday clothes only). Saved inactive; the spawner wakes them.</summary>
        static GameObject[] BuildPedestrianPrefabs()
        {
            const string Men = Root + "/ThirdParty/Quaternius/UltimateModularMen/Animated";
            const string Women = Root + "/ThirdParty/Quaternius/UltimateModularWomen/Animated";
            var list = new (string path, string name, float h)[]
            {
                ($"{Men}/Casual_2.fbx", "M_Casual", 1.75f), ($"{Men}/Suit.fbx", "M_Suit", 1.78f), ($"{Men}/Worker.fbx", "M_Worker", 1.72f),
                ($"{Men}/Farmer.fbx", "M_Farmer", 1.70f), ($"{Men}/Casual_Hoodie.fbx", "M_Hoodie", 1.74f), ($"{Men}/Beach.fbx", "M_Shirt", 1.76f),
                ($"{Women}/Casual.fbx", "W_Casual", 1.64f), ($"{Women}/Formal.fbx", "W_Formal", 1.66f), ($"{Women}/Suit.fbx", "W_Suit", 1.65f),
                ($"{Women}/Worker.fbx", "W_Worker", 1.62f), ($"{Women}/Adventurer.fbx", "W_Jacket", 1.63f),
            };
            EnsureFolder(GenDir + "/People");
            var crowd = new List<GameObject>();
            var controllers = new Dictionary<string, AnimatorController>();
            foreach (var (path, name, h) in list)
            {
                var p = MakePedestrian(path, name, h, "Ped_" + name, null, controllers);
                // the crowds wear everyday modest clothes: the jeans / overalls / shorts women and the man in a vest, shorts
                // and slippers (M_Shirt) only sit in boats and cars, where nobody sees their legs; the sleeveless knee-length
                // dress (W_Formal) stays out of the streets and the campus too
                if (p != null && name != "W_Casual" && name != "W_Worker" && name != "W_Jacket" && name != "M_Shirt" && name != "W_Formal") crowd.Add(p);
            }
            // women in a hijab and a long abaya (Tools/build_hijabi_women.py) in five colours, as most women in Cairo's streets
            if (WomenLookBuilder.HasAbaya)
                foreach (var v in WomenLookBuilder.Street)
                {
                    var look = v;
                    var p = MakePedestrian(WomenLookBuilder.AbayaModel, v.name, v.height, "Ped_W_Abaya", m => WomenLookBuilder.DressAbaya(m, look), controllers);
                    if (p != null) crowd.Add(p);
                }
            return crowd.ToArray();
        }

        /// <summary>One street person: NavMesh agent, collider, sitting and talking, the model with its walk cycle.
        /// Saved inactive to Generated/People/name.prefab; the spawner wakes them. Controllers are shared per key.</summary>
        static GameObject MakePedestrian(string path, string name, float h, string ctrlKey, System.Action<GameObject> dress,
                                         Dictionary<string, AnimatorController> controllers)
        {
            {
                if (AssetDatabase.LoadAssetAtPath<GameObject>(path) == null) return null;
                var root = new GameObject(name);
                root.SetActive(false);                                             // no NavMeshAgent warnings while building
                var agent = root.AddComponent<NavMeshAgent>();
                agent.radius = 0.3f; agent.height = 1.8f; agent.speed = 1.3f; agent.angularSpeed = 360f; agent.acceleration = 6f;
                agent.stoppingDistance = 0.3f; agent.obstacleAvoidanceType = ObstacleAvoidanceType.LowQualityObstacleAvoidance;
                var rb = root.AddComponent<Rigidbody>(); rb.isKinematic = true;        // moving collider: kinematic body
                var cap = root.AddComponent<CapsuleCollider>();
                cap.height = 1.75f; cap.radius = 0.28f; cap.center = new Vector3(0f, 0.88f, 0f);
                root.AddComponent<SitPose>();
                var ped = root.AddComponent<Pedestrian>();
                root.AddComponent<NpcDialogueClient>();
                var model = InstantiateAsset(path, "Model");
                if (model != null)
                {
                    model.transform.SetParent(root.transform, false);
                    FitHeight(model, h * Random.Range(0.96f, 1.04f));
                    var anim = model.GetComponentInChildren<Animator>();
                    if (anim == null) anim = model.AddComponent<Animator>();
                    anim.applyRootMotion = false;
                    anim.cullingMode = AnimatorCullingMode.CullUpdateTransforms;
                    if (!controllers.TryGetValue(ctrlKey, out var ctrl) || ctrl == null)
                        controllers[ctrlKey] = ctrl = BuildLocomotionController(path, ctrlKey);
                    anim.runtimeAnimatorController = ctrl;
                    ped.animator = anim;
                    dress?.Invoke(model);
                }
                var saved = PrefabUtility.SaveAsPrefabAsset(root, $"{GenDir}/People/{name}.prefab");
                Object.DestroyImmediate(root);
                return saved;
            }
        }

        static void AddCrowd(string name, Vector3 centre, GameObject[] prefabs, int count, float radius, int seed, string context)
        {
            var go = new GameObject(name);
            go.transform.position = centre;
            var c = go.AddComponent<CrowdSpawner>();
            c.prefabs = prefabs; c.count = count; c.radius = radius; c.seed = seed; c.placeContext = context;
        }

        // ---------- Cairo's vehicles ----------
        const string VehDir = Root + "/Art/Vehicles", KitDir = Root + "/ThirdParty/Kenney/CarKit";
        /// <summary>Everyday Cairo traffic: model, length (m, 0 = already real size), top speed (m/s),
        /// how common in Downtown / the old city / on the flyovers.</summary>
        static readonly (string path, float len, float speed, float wDown, float wOld, float wBridge)[] Fleet =
        {
            // the Cairo classics
            ($"{VehDir}/Taxi_Lada.glb", 4.2f, 10f, 3f, 2f, 2.5f),
            ($"{VehDir}/Microbus_ToyotaHiace.glb", 5.0f, 9f, 2.5f, 1.5f, 3f),
            ($"{VehDir}/TukTuk.glb", 2.7f, 6.5f, 0.2f, 2.5f, 0f),
            ($"{VehDir}/Bus_CairoMidibus.glb", 0f, 8f, 0.7f, 0.15f, 1.0f),                 // blue public-transport midibus
            ($"{VehDir}/Bus_Coach33.glb", 0f, 9f, 0.12f, 0.03f, 0.5f),                     // tourist / company coach
            ($"{VehDir}/Scooter_Old.glb", 1.9f, 8f, 1f, 1.5f, 0.6f),
            // private cars (downloaded models, real size)
            ($"{VehDir}/2024VolkswagenJetta.glb", 0f, 10f, 1.6f, 0.8f, 1.8f),
            ($"{VehDir}/VolkswagenJettaGLI2025.glb", 0f, 10.5f, 0.8f, 0.4f, 1f),
            ($"{VehDir}/2025VolkswagenGolfRVariant.glb", 0f, 10f, 0.6f, 0.3f, 0.8f),
            ($"{VehDir}/2016VolkswagenGolfGTIClubsportPandem.glb", 0f, 11f, 0.2f, 0.1f, 0.3f),
            ($"{VehDir}/2026ChevroletSparkEUV.glb", 0f, 9.5f, 0.7f, 0.4f, 0.6f),
            ($"{VehDir}/2026ChevroletSparkEUV2.glb", 0f, 9.5f, 0.4f, 0.2f, 0.4f),
            ($"{VehDir}/2025ChevroletTraverseLT.glb", 0f, 9.5f, 0.8f, 0.3f, 1.0f),
            ($"{VehDir}/HondaFreed.glb", 0f, 9f, 0.9f, 0.6f, 0.8f),
            ($"{VehDir}/HondaN6001970.glb", 0f, 7f, 0.1f, 0.15f, 0f),
            ($"{VehDir}/VolkswagenIDBuzz.glb", 0f, 9f, 0.2f, 0.1f, 0.3f),
            ($"{VehDir}/VolkswagenCrafter.glb", 0f, 8.5f, 0.9f, 0.6f, 1.3f),           // white delivery / work van
            ($"{VehDir}/2011ChevroletCruzePolice.glb", 0f, 10f, 0.15f, 0.15f, 0.2f),
            ($"{VehDir}/FREEUk3DModel.glb", 0f, 7.5f, 0.15f, 0.3f, 0.1f),                  // FSO Zuk van, an old-timer
            // more downloaded models (Tools/convert_vehicles.py): a modern compact SUV, a big estate, a 1970s family
            // estate that has seen every summer since, a pickup, and the odd roadster on the bridges
            ($"{VehDir}/HyundaiKona2024.glb", 0f, 9.5f, 1.4f, 0.6f, 1.3f),
            ($"{VehDir}/SportWagon_SHC.glb", 0f, 10.5f, 0.4f, 0.15f, 0.6f),
            ($"{VehDir}/OldWagon_1970s.glb", 0f, 8f, 1.0f, 1.6f, 0.5f),
            ($"{VehDir}/2022VolkswagenSaveiro16Robust.glb", 4.5f, 9f, 0.6f, 0.6f, 0.8f),   // pickup (the file is tiny: scaled to 4.5 m)
            ($"{VehDir}/MercedesSLK55.glb", 0f, 11f, 0.1f, 0.02f, 0.2f),
            ($"{VehDir}/Scooter_Delivery.glb", 0f, 8f, 1.2f, 1.4f, 0.5f),                    // food-delivery e-scooter
            // (no CarPack cars: their candy colours and soft toy shapes did not sit with the real models)
            // (no toy-style Kenney vehicles and no supercar: every vehicle in the city shares one realistic look)
        };

        static Dictionary<string, float> _vehicleYaw;
        /// <summary>The yaw that turns a vehicle model's front to +Z, from Art/Vehicles/vehicle_fronts.json
        /// (Tools/blender_vehicle_fronts.py); models not listed: sideways ones are turned by -90.</summary>
        static float VehicleYaw(string path, bool alongX)
        {
            if (_vehicleYaw == null)
            {
                _vehicleYaw = new Dictionary<string, float>();
                string json = System.IO.Path.Combine(Application.dataPath, "_Project/Art/Vehicles/vehicle_fronts.json");
                if (System.IO.File.Exists(json))
                    foreach (System.Text.RegularExpressions.Match m in System.Text.RegularExpressions.Regex.Matches(
                        System.IO.File.ReadAllText(json), "\"([^\"]+\\.glb)\":\\s*\\{\\s*\"modelYaw\":\\s*(-?[0-9.]+)"))
                        _vehicleYaw[m.Groups[1].Value] = float.Parse(m.Groups[2].Value, System.Globalization.CultureInfo.InvariantCulture);
            }
            return _vehicleYaw.TryGetValue(System.IO.Path.GetFileName(path), out float y) ? y : (alongX ? -90f : 0f);
        }

        static (string path, float len, float speed) PickVehicle(System.Random rnd, string zone)
        {
            float W((string, float, float, float wDown, float wOld, float wBridge) f) =>
                zone == "Bridge" ? f.wBridge : zone == "AlHussein" ? f.wOld : f.wDown;
            float total = Fleet.Sum(f => W(f));
            double x = rnd.NextDouble() * total;
            foreach (var f in Fleet)
            {
                x -= W(f);
                if (x <= 0) return (f.path, f.len, f.speed);
            }
            return (Fleet[0].path, Fleet[0].len, Fleet[0].speed);
        }

        /// <summary>What Cairo's cars are really painted (mostly white and silver, then black, grey, beige, dark blue, maroon).</summary>
        static readonly (Color c, float w)[] CairoPaints =
        {
            (new Color(0.93f, 0.93f, 0.92f), 30f), (new Color(0.70f, 0.71f, 0.73f), 22f), (new Color(0.07f, 0.07f, 0.08f), 14f),
            (new Color(0.33f, 0.34f, 0.36f), 12f), (new Color(0.80f, 0.74f, 0.60f), 8f), (new Color(0.14f, 0.20f, 0.36f), 8f),
            (new Color(0.40f, 0.08f, 0.10f), 6f),
        };
        static readonly Dictionary<string, Material> _carPaint = new Dictionary<string, Material>();

        /// <summary>Real Cairo car colours. CarPack cars come in candy colours baked into their texture: their body gets a
        /// grey copy of that texture tinted with a real paint colour. (Kenney cars: one shared palette, tinted.)</summary>
        internal static void RandomCarPaint(GameObject car, string path, System.Random rnd)
        {
            if (car == null) return;
            if (path.Contains("/CarPack/"))
            {
                double x = rnd.NextDouble() * CairoPaints.Sum(c => c.w);
                int pi = 0;
                for (; pi < CairoPaints.Length - 1; pi++) { x -= CairoPaints[pi].w; if (x <= 0) break; }
                string model = System.IO.Path.GetFileNameWithoutExtension(path);
                foreach (var r in car.GetComponentsInChildren<Renderer>())
                {
                    var mats = r.sharedMaterials; bool changed = false;
                    for (int i = 0; i < mats.Length; i++)
                        if (mats[i] != null && mats[i].name.StartsWith("Body"))
                        {
                            var pm = CarPaint(mats[i], model, pi);
                            if (pm != null) { mats[i] = pm; changed = true; }
                        }
                    if (changed) r.sharedMaterials = mats;
                }
                return;
            }
            // downloaded models: their body-paint material (whatever each artist called it) gets a real Cairo colour
            if (!path.Contains("/Kenney/"))
            {
                if (path.Contains("Police")) return;                                   // keep the livery
                double y = rnd.NextDouble() * CairoPaints.Sum(c => c.w);
                int pj = 0;
                for (; pj < CairoPaints.Length - 1; pj++) { y -= CairoPaints[pj].w; if (y <= 0) break; }
                foreach (var r in car.GetComponentsInChildren<Renderer>())
                {
                    var mats = r.sharedMaterials; bool changed = false;
                    for (int i = 0; i < mats.Length; i++)
                        if (mats[i] != null && BodyPaintName.IsMatch(mats[i].name)) { mats[i] = RealCarPaint(pj); changed = true; }
                    if (changed) r.sharedMaterials = mats;
                }
                return;
            }
            Color[] paints = { Color.white, new Color(0.8f, 0.82f, 0.86f), new Color(0.3f, 0.3f, 0.32f), new Color(1f, 0.55f, 0.52f),
                               new Color(0.62f, 0.72f, 1f), new Color(1f, 0.95f, 0.8f), Color.white, new Color(0.8f, 0.82f, 0.86f) };
            var mpb = new MaterialPropertyBlock();
            mpb.SetColor("_BaseColor", paints[rnd.Next(paints.Length)]);
            foreach (var r in car.GetComponentsInChildren<Renderer>()) r.SetPropertyBlock(mpb);
        }

        /// <summary>Body-paint materials of the downloaded cars (Tools/convert_vehicles.py names its own "Body_Paint").</summary>
        static readonly System.Text.RegularExpressions.Regex BodyPaintName = new System.Text.RegularExpressions.Regex(
            @"^(Body_Paint\w*|CarPaint|EXT_CarPaint|EXT_COLORBODY(\.\d+)?|SF_carpaint|Car_Paint)( \(Instance\))?$",
            System.Text.RegularExpressions.RegexOptions.IgnoreCase);

        /// <summary>One shared glossy paint per Cairo colour (shared, so cars of a colour batch together).</summary>
        static Material RealCarPaint(int paint)
        {
            string key = "Real_" + paint;
            if (_carPaint.TryGetValue(key, out var cached) && cached != null) return cached;
            string dir = GenDir + "/CarPaint";
            EnsureFolder(dir);
            var lit = Shader.Find("Universal Render Pipeline/Lit");
            string matPath = $"{dir}/{key}.mat";
            var m = AssetDatabase.LoadAssetAtPath<Material>(matPath);
            if (m == null) { m = new Material(lit); m = Persist(m, matPath); }
            m.shader = lit;
            m.SetColor("_BaseColor", CairoPaints[paint].c);
            m.SetFloat("_Smoothness", 0.78f);
            m.SetFloat("_Metallic", paint == 0 ? 0.1f : 0.4f);
            m.EnableKeyword("_ENVIRONMENTREFLECTIONS_ON");
            EditorUtility.SetDirty(m);
            return _carPaint[key] = m;
        }

        static Material CarPaint(Material body, string model, int paint)
        {
            string key = model + "_" + paint;
            if (_carPaint.TryGetValue(key, out var cached) && cached != null) return cached;
            string dir = GenDir + "/CarPaint";
            EnsureFolder(dir);
            var grey = CarPaintGrey(body, model, dir);
            if (grey == null) return null;
            var lit = Shader.Find("Universal Render Pipeline/Lit");
            string matPath = $"{dir}/{key}.mat";
            var m = AssetDatabase.LoadAssetAtPath<Material>(matPath);
            if (m == null) { m = new Material(lit); m = Persist(m, matPath); }
            m.shader = lit;
            m.SetTexture("_BaseMap", grey);
            m.SetColor("_BaseColor", CairoPaints[paint].c);
            m.SetFloat("_Smoothness", 0.7f);
            m.SetFloat("_Metallic", paint == 0 ? 0.08f : 0.35f);
            EditorUtility.SetDirty(m);
            return _carPaint[key] = m;
        }

        /// <summary>A grey copy of a body texture, the paint brought to ~92 % so a white car looks white.</summary>
        static Texture2D CarPaintGrey(Material body, string model, string dir)
        {
            string texPath = $"{dir}/{model}_BodyGrey.png";
            var have = AssetDatabase.LoadAssetAtPath<Texture2D>(texPath);
            if (have != null) return have;
            Texture src = null;
            foreach (var prop in new[] { "baseColorTexture", "_BaseMap", "_MainTex" })
                if (body.HasProperty(prop) && body.GetTexture(prop) != null) { src = body.GetTexture(prop); break; }
            if (src == null) { Debug.LogWarning($"[HoE Builder] {model}: no body texture to repaint"); return null; }
            var rt = RenderTexture.GetTemporary(src.width, src.height, 0, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB);
            Graphics.Blit(src, rt);
            var prev = RenderTexture.active; RenderTexture.active = rt;
            var t = new Texture2D(src.width, src.height, TextureFormat.RGBA32, false);
            t.ReadPixels(new Rect(0, 0, src.width, src.height), 0, 0); t.Apply();
            RenderTexture.active = prev; RenderTexture.ReleaseTemporary(rt);
            var px = t.GetPixels();
            var lum = new float[px.Length];
            for (int i = 0; i < px.Length; i++) lum[i] = px[i].r * 0.299f + px[i].g * 0.587f + px[i].b * 0.114f;
            var sorted = (float[])lum.Clone(); System.Array.Sort(sorted);
            float paintLum = Mathf.Max(0.05f, sorted[(int)(sorted.Length * 0.7f)]);
            for (int i = 0; i < px.Length; i++) { float v = Mathf.Clamp01(lum[i] / paintLum * 0.92f); px[i] = new Color(v, v, v, px[i].a); }
            t.SetPixels(px); t.Apply();
            System.IO.File.WriteAllBytes(Application.dataPath + texPath.Substring("Assets".Length), t.EncodeToPNG());
            Object.DestroyImmediate(t);
            AssetDatabase.ImportAsset(texPath);
            return AssetDatabase.LoadAssetAtPath<Texture2D>(texPath);
        }

        /// <summary>Fill the kerbs around a square with everyday parked cars of every kind.</summary>
        static void FillParking(Vector3 centre, string zone, Transform parent, int count, float radius, int seed)
        {
            var rnd = new System.Random(seed);
            int ok = 0;
            for (int i = 0; i < count; i++)
            {
                var (path, len, _) = PickVehicle(rnd, zone);
                float a = (float)(rnd.NextDouble() * Mathf.PI * 2), r = Mathf.Sqrt((float)rnd.NextDouble()) * radius;
                var near = centre + new Vector3(Mathf.Cos(a) * r, 0f, Mathf.Sin(a) * r);
                var car = ParkAlongKerb(path, "Parked " + System.IO.Path.GetFileNameWithoutExtension(path), near, zone, parent, len, 40f, false);
                if (car != null) { RandomCarPaint(car, path, rnd); ok++; }
            }
            Debug.Log($"[HoE Builder] Parked cars at {zone}: {ok}.");
        }

        [System.Serializable] class TrafficRoad { public string zone, name, type; public float w, length; public float[] xs, ys; }
        [System.Serializable] class TrafficRoadList { public TrafficRoad[] roads; }

        /// <summary>
        /// Cars on real streets: each OSM road near a square becomes a loop (out on the right-hand lane, U-turn, back on
        /// the other lane). Lanes bend around the Talaat Harb island like a roundabout.
        /// </summary>
        static void BuildTraffic(Vector2 roundabout)
        {
            string json = System.IO.Path.Combine(Application.dataPath, "_Project/Maps/IslamicCairo/Greybox/traffic_roads.json");
            if (!System.IO.File.Exists(json)) { Debug.LogWarning("[HoE Builder] traffic_roads.json not found (run Tools/export_traffic_roads.py)"); return; }
            var data = JsonUtility.FromJson<TrafficRoadList>(System.IO.File.ReadAllText(json));
            const string Veh = Root + "/Art/Vehicles", Kit = Root + "/ThirdParty/Kenney/CarKit";
            var root = new GameObject("Traffic").transform;
            var rnd = new System.Random(55);
            int cars = 0, routes = 0;
            var rb = new Vector3(roundabout.x, 0f, roundabout.y);
            foreach (var zone in data.roads.GroupBy(r => r.zone))
            {
                foreach (var road in zone.OrderByDescending(r => r.length).Take(22))
                {
                    var pts = Resample(Enumerable.Range(0, road.xs.Length).Select(i => new Vector3(road.xs[i], 0f, road.ys[i])).ToList(), 5f);
                    if (pts.Count < 4) continue;
                    float off = Mathf.Max(1.5f, road.w * 0.18f);                       // leaves the kerb strip for parked cars
                    var lane = new List<Vector3>();
                    for (int pass = 0; pass < 2; pass++)
                    {
                        var seq = pass == 0 ? pts : Enumerable.Reverse(pts).ToList();
                        for (int i = 0; i < seq.Count; i++)
                        {
                            var d = seq[Mathf.Min(i + 1, seq.Count - 1)] - seq[Mathf.Max(i - 1, 0)]; d.y = 0f;
                            if (d.sqrMagnitude < 1e-4f) continue;
                            d.Normalize();
                            var right = new Vector3(d.z, 0f, -d.x);                       // drive on the right, as in Egypt
                            var p = seq[i] + right * off;
                            var fromRb = p - rb; fromRb.y = 0f;
                            if (fromRb.magnitude < 12.5f) p = rb + fromRb.normalized * 12.5f;   // round the statue island
                            lane.Add(p);
                        }
                    }
                    // every lane point must be on open street (or on the flyover deck for bridges)
                    bool bridge = road.zone == "Bridge", ok = true;
                    if (bridge) ok = DeckProfile(lane);
                    for (int i = 0; i < lane.Count && ok && !bridge; i++)
                    {
                        if (GroundRay(lane[i].x, lane[i].z, out var h)
                            && h.point.y < (bridge ? 25f : 1.5f))
                            lane[i] = new Vector3(lane[i].x, bridge ? h.point.y : Mathf.Min(h.point.y, 0.3f), lane[i].z);
                        else ok = false;
                    }
                    if (!ok) continue;
                    routes++;
                    int n = Mathf.Clamp(Mathf.RoundToInt(road.length / 110f), 1, 4);          // busy Cairo streets
                    for (int k = 0; k < n; k++)
                    {
                        var (vpath, vlen, vspeed) = PickVehicle(rnd, road.zone);
                        var car = InstantiateAsset(vpath, System.IO.Path.GetFileNameWithoutExtension(vpath) + "_" + cars);
                        if (car == null) continue;
                        car.transform.SetParent(root, true);
                        car.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
                        if (vlen > 0f) FitLength(car, vlen);
                        RandomCarPaint(car, vpath, rnd);
                        var b = RendererBounds(car);
                        bool alongX = b.size.x > b.size.z;
                        if (vpath.Contains("Scooter") || vpath.Contains("TukTuk") || vpath.Contains("Tricycle"))
                            AddRider(car, vpath, b, VehicleYaw(vpath, alongX), rnd);
                        var sc = car.transform.lossyScale;
                        var box = car.AddComponent<BoxCollider>();
                        box.center = new Vector3(b.center.x / sc.x, b.center.y / sc.y, b.center.z / sc.z);
                        box.size = new Vector3(b.size.x / sc.x, b.size.y / sc.y, b.size.z / sc.z);
                        var body = car.AddComponent<Rigidbody>(); body.isKinematic = true; body.interpolation = RigidbodyInterpolation.None;   // moving collider
                        var tc = car.AddComponent<TrafficCar>();
                        tc.path = lane.ToArray();
                        tc.index = (k * lane.Count / n + rnd.Next(lane.Count / (n + 1) + 1)) % lane.Count;
                        tc.maxSpeed = vspeed * (0.85f + (float)rnd.NextDouble() * 0.3f);
                        tc.modelYaw = VehicleYaw(vpath, alongX);
                        tc.length = Mathf.Max(b.size.x, b.size.z); tc.width = Mathf.Min(b.size.x, b.size.z);
                        tc.groundOffset = -b.min.y;
                        var start = tc.path[tc.index];
                        var nxt = tc.path[(tc.index + 1) % tc.path.Length] - start; nxt.y = 0f;
                        car.transform.SetPositionAndRotation(start + Vector3.up * tc.groundOffset,
                            Quaternion.LookRotation(nxt.sqrMagnitude > 0.01f ? nxt : Vector3.forward) * Quaternion.Euler(0f, tc.modelYaw, 0f));
                        tc.index = (tc.index + 1) % tc.path.Length;
                        cars++;
                    }
                }
            }
            Debug.Log($"[HoE Builder] Traffic: {cars} vehicles on {routes} street loops.");
        }

/// <summary>A seated rider (one of the crowd's men, legs bent by SitPose) on a scooter, tuk-tuk or delivery tricycle,
        /// so no two- or three-wheeler drives itself. The car is at the origin, unrotated, when this is called.</summary>
        static void AddRider(GameObject car, string vpath, Bounds b, float modelYaw, System.Random rnd)
        {
            string[] who = { "M_Worker", "M_Casual", "M_Hoodie", "M_Farmer" };
            var prefab = AssetDatabase.LoadAssetAtPath<GameObject>($"{GenDir}/People/{who[rnd.Next(who.Length)]}.prefab");
            if (prefab == null) return;
            var rider = Object.Instantiate(prefab);
            rider.name = "Rider";
            foreach (var c in rider.GetComponentsInChildren<Pedestrian>(true)) Object.DestroyImmediate(c);
            foreach (var c in rider.GetComponentsInChildren<NpcDialogueClient>(true)) Object.DestroyImmediate(c);
            foreach (var c in rider.GetComponentsInChildren<UnityEngine.AI.NavMeshAgent>(true)) Object.DestroyImmediate(c);
            foreach (var c in rider.GetComponentsInChildren<Collider>(true)) Object.DestroyImmediate(c);
            if (!rider.TryGetComponent(out SitPose sit)) sit = rider.AddComponent<SitPose>();
            sit.sitting = true;
            // where the rider sits, in the vehicle's own frame (its model forward = -modelYaw)
            var fwd = Quaternion.Euler(0f, -modelYaw, 0f) * Vector3.forward;
            float len = Mathf.Max(b.size.x, b.size.z), h = b.size.y;
            float along, seat;
            if (vpath.Contains("TukTuk")) { along = 0.2f; seat = 0.34f; }        // the driver up front
            else if (vpath.Contains("Tricycle")) { along = -0.22f; seat = 0.46f; } // pedalling behind the cargo box
            else if (vpath.Contains("Scooter_Delivery")) { along = -0.13f; seat = 0.6f; }  // the delivery scooter's saddle, rack behind
            else { along = -0.1f; seat = 0.56f; }                               // on the scooter's saddle
            var seatPoint = new Vector3(b.center.x, b.min.y + h * seat, b.center.z) + fwd * (len * along);
            // hips on the saddle: the rig's hips stand about 0.9 m above its feet
            float hip = 0.9f;
            foreach (var t in rider.GetComponentsInChildren<Transform>(true)) if (t.name == "Hips") { hip = Mathf.Max(0.5f, t.position.y - rider.transform.position.y); break; }
            rider.transform.SetPositionAndRotation(seatPoint - Vector3.up * hip, Quaternion.LookRotation(fwd));
            rider.transform.SetParent(car.transform, true);                    // keeps its real size under the scaled car
            rider.SetActive(true);
        }

        static List<Vector3> Resample(List<Vector3> pts, float step)
        {
            var outPts = new List<Vector3> { pts[0] };
            float carry = 0f;
            for (int i = 1; i < pts.Count; i++)
            {
                var a = pts[i - 1]; var b = pts[i];
                float L = Vector3.Distance(a, b);
                float t = step - carry;
                while (t <= L) { outPts.Add(Vector3.Lerp(a, b, t / L)); t += step; }
                carry = L - (t - step);
            }
            if (Vector3.Distance(outPts[outPts.Count - 1], pts[pts.Count - 1]) > 1f) outPts.Add(pts[pts.Count - 1]);
            return outPts;
        }

        // ---------- the city around the playable map ----------

        /// <summary>Vertices/normals/UVs with several submeshes (one per material).</summary>
        class MeshBuild
        {
            public readonly List<Vector3> v = new List<Vector3>();
            public readonly List<Vector3> n = new List<Vector3>();
            public readonly List<Vector2> uv = new List<Vector2>();
            public readonly List<int>[] sub;
            public MeshBuild(int subs) { sub = Enumerable.Range(0, subs).Select(_ => new List<int>()).ToArray(); }

            /// <summary>Quad given clockwise as seen from its front (Unity's front-face winding).</summary>
            public void Quad(int s, Vector3 p0, Vector3 p1, Vector3 p2, Vector3 p3, Vector3 nrm, Vector2 u0, Vector2 u1, Vector2 u2, Vector2 u3)
            {
                int i = v.Count;
                v.Add(p0); v.Add(p1); v.Add(p2); v.Add(p3);
                n.Add(nrm); n.Add(nrm); n.Add(nrm); n.Add(nrm);
                uv.Add(u0); uv.Add(u1); uv.Add(u2); uv.Add(u3);
                sub[s].Add(i); sub[s].Add(i + 1); sub[s].Add(i + 2);
                sub[s].Add(i); sub[s].Add(i + 2); sub[s].Add(i + 3);
            }

            /// <summary>Quad in any winding: flipped if needed so its front faces <paramref name="facing"/>.</summary>
            public void QuadFacing(int s, Vector3 p0, Vector3 p1, Vector3 p2, Vector3 p3, Vector3 facing)
            {
                if (Vector3.Dot(Vector3.Cross(p1 - p0, p2 - p0), facing) < 0f) { var t = p1; p1 = p3; p3 = t; }
                float w = Vector3.Distance(p0, p1), h = Vector3.Distance(p1, p2);
                Quad(s, p0, p1, p2, p3, facing.normalized, new Vector2(0f, 0f), new Vector2(0f, w), new Vector2(h, w), new Vector2(h, 0f));
            }

            /// <summary>A flat-roofed block: 4 walls (UVs in metres, facade textures tile 12 x 24 m) + roof.</summary>
            public void Block(int wallSub, int roofSub, float x0, float z0, float x1, float z1, float y0, float h)
            {
                float y1 = y0 + h;
                void Wall(Vector3 l, Vector3 r, Vector3 nrm)
                {
                    float w = Vector3.Distance(l, r);
                    Quad(wallSub, l + Vector3.up * y0, l + Vector3.up * y1, r + Vector3.up * y1, r + Vector3.up * y0, nrm,
                         new Vector2(0f, 0f), new Vector2(0f, h), new Vector2(w, h), new Vector2(w, 0f));
                }
                Wall(new Vector3(x0, 0f, z0), new Vector3(x1, 0f, z0), Vector3.back);       // south
                Wall(new Vector3(x1, 0f, z0), new Vector3(x1, 0f, z1), Vector3.right);      // east
                Wall(new Vector3(x1, 0f, z1), new Vector3(x0, 0f, z1), Vector3.forward);    // north
                Wall(new Vector3(x0, 0f, z1), new Vector3(x0, 0f, z0), Vector3.left);       // west
                Quad(roofSub, new Vector3(x0, y1, z0), new Vector3(x0, y1, z1), new Vector3(x1, y1, z1), new Vector3(x1, y1, z0), Vector3.up,
                     new Vector2(x0, z0), new Vector2(x0, z1), new Vector2(x1, z1), new Vector2(x1, z0));
            }

            public Mesh ToMesh(string name)
            {
                var m = new Mesh { name = name, indexFormat = IndexFormat.UInt32 };
                m.SetVertices(v); m.SetNormals(n); m.SetUVs(0, uv);
                m.subMeshCount = sub.Length;
                for (int s = 0; s < sub.Length; s++) m.SetTriangles(sub[s], s);
                m.RecalculateBounds();
                return m;
            }
        }

        /// <summary>A hill with a flat top (the Citadel spur, the Moqattam): elliptical rings with a little noise.
        /// profile = (radius factor, height) from the centre outwards.</summary>
        static Mesh MesaMesh(string name, float rx, float rz, (float r, float y)[] profile, int seed, float uvMetres)
        {
            const int Seg = 48;
            var rnd = new System.Random(seed);
            float p1 = (float)rnd.NextDouble() * 6f, p2 = (float)rnd.NextDouble() * 6f;
            var verts = new List<Vector3> { new Vector3(0f, profile[0].y, 0f) };
            var tris = new List<int>();
            for (int ring = 0; ring < profile.Length; ring++)
                for (int j = 0; j < Seg; j++)
                {
                    float a = j * Mathf.PI * 2f / Seg;
                    float wobble = ring == 0 ? 1f : 1f + 0.07f * Mathf.Sin(3f * a + p1) + 0.04f * Mathf.Sin(7f * a + p2) + 0.02f * (float)(rnd.NextDouble() - 0.5);
                    float r = profile[ring].r * wobble;
                    verts.Add(new Vector3(Mathf.Cos(a) * rx * r, profile[ring].y, Mathf.Sin(a) * rz * r));
                }
            int V(int ring, int j) => 1 + ring * Seg + (j % Seg);
            for (int j = 0; j < Seg; j++) { tris.Add(0); tris.Add(V(0, j + 1)); tris.Add(V(0, j)); }
            for (int ring = 0; ring < profile.Length - 1; ring++)
                for (int j = 0; j < Seg; j++)
                {
                    tris.Add(V(ring, j)); tris.Add(V(ring, j + 1)); tris.Add(V(ring + 1, j + 1));
                    tris.Add(V(ring, j)); tris.Add(V(ring + 1, j + 1)); tris.Add(V(ring + 1, j));
                }
            var m = new Mesh { name = name };
            m.SetVertices(verts);
            m.SetUVs(0, verts.Select(p => new Vector2(p.x / uvMetres, p.z / uvMetres)).ToList());
            m.SetTriangles(tris, 0);
            m.RecalculateNormals(); m.RecalculateBounds();
            return m;
        }


        static Dictionary<int, float[]> _nile;
        const float NileRow = 8f, NileZMin = -6000f;

        static Dictionary<int, float[]> NileRows()
        {
            if (_nile != null) return _nile;
            _nile = new Dictionary<int, float[]>();
            string json = System.IO.Path.Combine(Application.dataPath, "_Project/Maps/IslamicCairo/Greybox/nile_rows.json");
            if (!System.IO.File.Exists(json)) { Debug.LogWarning("[HoE Builder] nile_rows.json missing (run Tools/nile_from_osm.py)"); return _nile; }
            foreach (System.Text.RegularExpressions.Match m in System.Text.RegularExpressions.Regex.Matches(System.IO.File.ReadAllText(json),
                "\\{\"z\": (-?[0-9.]+), \"x\": \\[([^\\]]*)\\]\\}"))
            {
                float z = float.Parse(m.Groups[1].Value, System.Globalization.CultureInfo.InvariantCulture);
                var xs = m.Groups[2].Value.Split(',').Select(t => float.Parse(t.Trim(), System.Globalization.CultureInfo.InvariantCulture)).ToArray();
                _nile[Mathf.FloorToInt((z - NileZMin) / NileRow)] = xs;
            }
            return _nile;
        }

        /// <summary>Is (x, z) on the Nile, or within margin metres of it?</summary>
        static bool InNile(float x, float z, float margin)
        {
            var rows = NileRows();
            int r0 = Mathf.FloorToInt((z - margin - NileZMin) / NileRow), r1 = Mathf.FloorToInt((z + margin - NileZMin) / NileRow);
            for (int r = r0; r <= r1; r++)
                if (rows.TryGetValue(r, out var xs))
                    for (int i = 0; i + 1 < xs.Length; i += 2)
                        if (x > xs[i] - margin && x < xs[i + 1] + margin) return true;
            return false;
        }

        /// <summary>The Nile as a smooth water surface (each row's span joined to the overlapping span of the next row)
        /// with Corniche walls along the banks.</summary>
        static void BuildNile(Transform parent, Material water, Material quay)
        {
            var rows = NileRows();
            if (rows.Count == 0) return;
            var chunks = new Dictionary<int, MeshBuild>();
            MeshBuild Chunk(int r) { int k = r / 120; if (!chunks.TryGetValue(k, out var mb)) chunks[k] = mb = new MeshBuild(2); return mb; }
            const float WaterY = -0.06f, WallTop = 0.7f, WallBottom = -1.2f;
            foreach (var kv in rows.OrderBy(k => k.Key))
            {
                int r = kv.Key; var xs = kv.Value;
                float z0 = NileZMin + r * NileRow + NileRow * 0.5f, z1 = z0 + NileRow;
                rows.TryGetValue(r + 1, out var next);
                for (int i = 0; i + 1 < xs.Length; i += 2)
                {
                    float a0 = xs[i], b0 = xs[i + 1], a1 = a0, b1 = b0;
                    if (next != null)
                    {
                        float best = 0f;
                        for (int j = 0; j + 1 < next.Length; j += 2)
                        {
                            float ov = Mathf.Min(b0, next[j + 1]) - Mathf.Max(a0, next[j]);
                            if (ov > best) { best = ov; a1 = next[j]; b1 = next[j + 1]; }
                        }
                        if (best <= 0f) { a1 = a0; b1 = b0; }
                    }
                    var mb = Chunk(r);
                    Vector3 P(float x, float z, float y) => new Vector3(x, y, z);
                    mb.QuadFacing(0, P(a0, z0, WaterY), P(b0, z0, WaterY), P(b1, z1, WaterY), P(a1, z1, WaterY), Vector3.up);
                    // embankment walls on both banks, facing the water, with a walkway top
                    mb.QuadFacing(1, P(a0, z0, WallBottom), P(a1, z1, WallBottom), P(a1, z1, WallTop), P(a0, z0, WallTop), Vector3.right);
                    mb.QuadFacing(1, P(b0, z0, WallBottom), P(b1, z1, WallBottom), P(b1, z1, WallTop), P(b0, z0, WallTop), Vector3.left);
                    mb.QuadFacing(1, P(a0 - 1.2f, z0, WallTop), P(a0, z0, WallTop), P(a1, z1, WallTop), P(a1 - 1.2f, z1, WallTop), Vector3.up);
                    mb.QuadFacing(1, P(b0, z0, WallTop), P(b0 + 1.2f, z0, WallTop), P(b1 + 1.2f, z1, WallTop), P(b1, z1, WallTop), Vector3.up);
                }
            }
            var nile = new GameObject("Nile (OpenStreetMap)").transform;
            nile.SetParent(parent, false);
            foreach (var kv in chunks)
            {
                string nm = $"Nile_{kv.Key}";
                MeshObject(nm, SaveMesh(kv.Value.ToMesh(nm), nm), new[] { water, quay }, nile, Vector3.zero, false);
            }
            Debug.Log($"[HoE Builder] Nile built from OpenStreetMap: {rows.Count} rows in {chunks.Count} chunks.");
        }

        static Mesh SaveMesh(Mesh m, string file)
        {
            string dir = GenDir + "/OuterCairo";
            EnsureFolder(dir);
            string path = $"{dir}/{file}.asset";
            return Persist(m, path);
        }

        static GameObject MeshObject(string name, Mesh mesh, Material[] mats, Transform parent, Vector3 pos, bool shadows)
        {
            var go = new GameObject(name);
            go.transform.SetParent(parent, false);
            go.transform.position = pos;
            go.AddComponent<MeshFilter>().sharedMesh = mesh;
            var mr = go.AddComponent<MeshRenderer>();
            mr.sharedMaterials = mats;
            mr.shadowCastingMode = shadows ? ShadowCastingMode.On : ShadowCastingMode.Off;
            GameObjectUtility.SetStaticEditorFlags(go, StaticEditorFlags.BatchingStatic | StaticEditorFlags.OccluderStatic | StaticEditorFlags.OccludeeStatic);
            return go;
        }

        /// <summary>
        /// Everything outside the playable map, so the skyline landmarks stand in a city and not in empty space:
        /// a solid street-level ground (with a collider, so nobody can fall off the world), the Nile's two branches
        /// around Gezira island, the Citadel on its flat-topped spur with walls and towers, the Moqattam ridge behind
        /// it, Al-Azhar Park, the Cairo Tower in its garden, and ~20,000 simple textured blocks of distant city.
        /// </summary>
        static void BuildOuterCairo(Transform skyline, Bounds mapB)
        {
            EnsureFolder(GenDir + "/Materials");
            var lit = Shader.Find("Universal Render Pipeline/Lit");
            Material Flat(string name, Color c, float smooth)
            {
                string p = $"{GenDir}/Materials/{name}.mat";
                var m = AssetDatabase.LoadAssetAtPath<Material>(p);
                if (m == null) { m = new Material(lit); m = Persist(m, p); }
                m.shader = lit;
                m.SetColor("_BaseColor", c); m.SetFloat("_Smoothness", smooth);
                EditorUtility.SetDirty(m);
                return m;
            }
            Material Tex(string mapName, string assetName, Vector2? tiling = null)
            {
                var spec = MapMaterialFor(mapName);
                if (!spec.HasValue) return Flat(assetName, Color.gray, 0.1f);
                var m = MakeLitMaterial(lit, assetName, spec.Value);
                if (tiling.HasValue) { m.SetTextureScale("_BaseMap", tiling.Value); EditorUtility.SetDirty(m); }
                return m;
            }
            GameObject Slab(string name, Vector3 pos, Vector3 scale, Material m, bool collider, PrimitiveType type = PrimitiveType.Cube)
            {
                var g = GameObject.CreatePrimitive(type);
                g.name = name; g.transform.SetParent(skyline, false);
                g.transform.position = pos; g.transform.localScale = scale;
                if (!collider) Object.DestroyImmediate(g.GetComponent<Collider>());
                g.GetComponent<Renderer>().sharedMaterial = m;
                return g;
            }
            float LonX(double lon) => (float)((lon - OriginLon) * MPerDegLon);
            const float Extent = 4200f;

            // ground: asphalt city streets all around, solid (top at y = -0.1, just under the map's own ground)
            Slab("OuterCairo_Ground (solid)", new Vector3(0f, -0.6f, 0f), new Vector3(2f * Extent + 300f, 1f, 2f * Extent + 300f),
                 Tex("Road_Asphalt", "Outer_Streets", new Vector2((2f * Extent + 300f) / 8f, (2f * Extent + 300f) / 8f)), true);
            // beyond the last buildings: desert to the horizon (the Ismailia road corridor adds its own on top)
            Slab("Desert_Ground (around Cairo)", new Vector3(0f, -1f, 0f), new Vector3(26000f, 1f, 26000f),
                 Tex("Ground_Sand", "Outer_Desert", new Vector2(26000f / 9f, 26000f / 9f)), true);

            // the Nile: its real outline from OpenStreetMap (Tools/nile_from_osm.py), with Gezira/Zamalek and Roda islands,
            // and stone Corniche embankment walls along every bank
            var water = Flat("Nile_Water", new Color(0.1f, 0.25f, 0.29f), 0.93f);
            var quay = Tex("Bridge_Concrete", "Outer_Quay");
            BuildNile(skyline, water, quay);

            // Gezira: the Cairo Tower in its garden
            var tower = LatLon(30.0459, 31.2243);
            var green = Flat("Outer_Garden", new Color(0.24f, 0.38f, 0.18f), 0.08f);
            Slab("CairoTower_Garden", new Vector3(tower.x, -0.05f, tower.y), new Vector3(360f, 0.1f, 360f), green, false, PrimitiveType.Cylinder);
            PlaceLandmark($"{Art}/Landmarks/CairoTower.glb", "Cairo Tower (Zamalek)", new Vector3(tower.x, 0f, tower.y), 187f, 0f, skyline);

            // Al-Azhar Park (east of Islamic Cairo)
            Vector2 parkMin = LatLon(30.0365, 31.2625), parkMax = LatLon(30.0445, 31.2685);
            Slab("AlAzharPark", new Vector3((parkMin.x + parkMax.x) / 2f, -0.07f, (parkMin.y + parkMax.y) / 2f),
                 new Vector3(parkMax.x - parkMin.x, 0.1f, parkMax.y - parkMin.y), green, false);

            // the Citadel: a flat-topped spur ~45 m above the old city, walls and round towers on the rim, the mosque on top
            var citadel = LatLon(30.0287, 31.2599);
            const float Top = 45f, Crx = 150f, Crz = 185f;
            var hillMat = Tex("Ground_Sand", "Outer_Rock");
            hillMat.SetColor("_BaseColor", new Color(1f, 0.83f, 0.62f));         // warm Moqattam limestone, not grey
            EditorUtility.SetDirty(hillMat);
            var citadelMesh = SaveMesh(MesaMesh("CitadelSpur", Crx, Crz,
                new[] { (0f, Top), (1f, Top), (1.05f, Top - 12f), (1.22f, Top * 0.4f), (1.42f, -0.3f) }, 11, 1f), "CitadelSpur");
            MeshObject("Citadel_Spur", citadelMesh, new[] { hillMat }, skyline, new Vector3(citadel.x, 0f, citadel.y), true);
            var stone = Tex("Mosque_Stone", "Outer_CitadelStone", new Vector2(6f, 3f));
            const int WallSeg = 20;
            for (int k = 0; k < WallSeg; k++)
            {
                float a0 = k * Mathf.PI * 2f / WallSeg, a1 = (k + 1) * Mathf.PI * 2f / WallSeg;
                var p0 = new Vector3(citadel.x + Mathf.Cos(a0) * Crx * 0.95f, Top, citadel.y + Mathf.Sin(a0) * Crz * 0.95f);
                var p1 = new Vector3(citadel.x + Mathf.Cos(a1) * Crx * 0.95f, Top, citadel.y + Mathf.Sin(a1) * Crz * 0.95f);
                var d = p1 - p0;
                var wall = Slab("Citadel_Wall", (p0 + p1) / 2f + Vector3.up * 4.5f, new Vector3(d.magnitude + 1f, 10f, 3f), stone, false);
                wall.transform.rotation = Quaternion.Euler(0f, -Mathf.Atan2(d.z, d.x) * Mathf.Rad2Deg, 0f);
                if (k % 2 == 0) Slab("Citadel_Tower", p0 + Vector3.up * 6f, new Vector3(9f, 7f, 9f), stone, false, PrimitiveType.Cylinder);
            }
            PlaceLandmark($"{Art}/Landmarks/MuhammadAliMosque.glb", "Muhammad Ali Mosque (Citadel)", new Vector3(citadel.x - 20f, Top, citadel.y - 30f), 82f, 0f, skyline);
            // the plateau is paved courtyards with the Citadel's other buildings, not bare earth
            var paveSpec = MapMaterialFor("Road_Pedestrian");
            var pave = paveSpec.HasValue ? MakeLitMaterial(Shader.Find("Universal Render Pipeline/Lit"), "Citadel_Paving", paveSpec.Value) : stone;
            pave.SetTextureScale("_BaseMap", new Vector2(60f, 60f)); EditorUtility.SetDirty(pave);
            Slab("Citadel_Courtyards", new Vector3(citadel.x, Top + 0.05f, citadel.y), new Vector3(Crx * 1.85f, 0.1f, Crz * 1.85f), pave, false, PrimitiveType.Cylinder);
            foreach (var (dx, dz, w, d, h, n) in new[] { (70f, 55f, 70f, 26f, 14f, "Military Museum (Harem Palace)"), (60f, -80f, 44f, 30f, 12f, "Al-Gawhara Palace"),
                                                        (-75f, -70f, 46f, 36f, 13f, "Mosque of Al-Nasir Muhammad"), (-70f, 80f, 38f, 24f, 10f, "Police Museum") })
                Slab(n, new Vector3(citadel.x + dx, Top + h / 2f, citadel.y + dz), new Vector3(w, h, d), stone, false);
            Slab("Al-Nasir Muhammad minaret", new Vector3(citadel.x - 92f, Top + 18f, citadel.y - 52f), new Vector3(3.2f, 18f, 3.2f), stone, false, PrimitiveType.Cylinder);

            // the Moqattam ridge: the long cliff that closes Cairo's view to the east
            var moqattam = new Vector3(citadel.x + 1250f, 0f, citadel.y + 300f);
            var ridge = SaveMesh(MesaMesh("MoqattamRidge", 520f, 1900f,
                new[] { (0f, 150f), (0.8f, 150f), (0.92f, 120f), (1.05f, 40f), (1.25f, -0.3f) }, 23, 1f), "MoqattamRidge");
            MeshObject("Moqattam_Ridge", ridge, new[] { hillMat }, skyline, moqattam, false);

            // distant city blocks
            var wallMats = new[]
            {
                Tex("Bld_Downtown_0", "Bld_Downtown_0"), Tex("Bld_Downtown_1", "Bld_Downtown_1"), Tex("Bld_Old_1", "Bld_Old_1"),
                Tex("Bld_Old_0", "Bld_Old_0"), Tex("Bld_Modern_1", "Bld_Modern_1"), Tex("Bld_Modern_2", "Bld_Modern_2"), Tex("Bld_Modern_0", "Bld_Modern_0"),
            };
            const int Glass = 6;
            var roofMat = Tex("Roof_Concrete", "Roof_Concrete");
            int roofSub = wallMats.Length;
            var mats = wallMats.Concat(new[] { roofMat }).ToArray();

            var map = new Rect(mapB.min.x + 50f, mapB.min.z + 50f, mapB.size.x - 100f, mapB.size.z - 100f);
            // Tahrir Square and the buildings that frame it (real places, simple massing; see BuildTahrirFrame)
            var tahrir = LatLon(30.0444, 31.2357);
            var reserved = BuildTahrirFrame(skyline);
            bool dockOk = NileDockSpot(out var dockBank3, out _);
            var tahrir3 = new Vector3(tahrir.x, 0f, tahrir.y);
            var bridgeLine = QasrElNilBridgeLine();
            bool InEllipse(Vector2 p, Vector2 c, float rx, float rz) => Mathf.Pow((p.x - c.x) / rx, 2) + Mathf.Pow((p.y - c.y) / rz, 2) < 1f;
            var roadB2 = LatLon(30.0800, 31.3300);
            Vector3 roadA = new Vector3(3800f, 0f, 2600f), roadB = new Vector3(roadB2.x, 0f, roadB2.y);   // first leg of the Ismailia road
            bool Blocked(float x0, float z0, float x1, float z1)
            {
                var r = new Rect(x0, z0, x1 - x0, z1 - z0);
                if (r.Overlaps(map)) return true;
                foreach (var (px, pz) in new[] { (x0, z0), (x1, z0), (x0, z1), (x1, z1), ((x0 + x1) / 2f, (z0 + z1) / 2f) })
                    if (InNile(px, pz, 20f)) return true;                                          // river + Corniche
                var c = r.center;
                var c3 = new Vector3(c.x, 0f, c.y);
                if (dockOk && DistToSegment(c3, tahrir3, dockBank3) < 46f) return true;         // Qasr el-Nil St: the walk from Tahrir to the Nile dock
                if (bridgeLine.HasValue && DistToSegment(c3, bridgeLine.Value.east - (bridgeLine.Value.west - bridgeLine.Value.east).normalized * BridgeRamp,
                                                         bridgeLine.Value.west + (bridgeLine.Value.west - bridgeLine.Value.east).normalized * BridgeRamp) < 42f) return true;
                if ((c - tower).magnitude < 200f) return true;
                if (c.x > parkMin.x - 10f && c.x < parkMax.x + 10f && c.y > parkMin.y - 10f && c.y < parkMax.y + 10f) return true;
                if (InEllipse(c, citadel, Crx * 1.5f, Crz * 1.5f)) return true;
                if ((c - tahrir).magnitude < 95f) return true;                                   // Tahrir Square stays open
                foreach (var res in reserved) if (r.Overlaps(res)) return true;                   // Egyptian Museum, Mogamma, Ritz
                if (InEllipse(c, new Vector2(moqattam.x, moqattam.z), 520f * 1.3f, 1900f * 1.3f)) return true;
                if (c.x > moqattam.x && c.y < moqattam.z + 1900f * 1.15f) return true;            // nothing on/behind the cliff (Nasr City, Heliopolis to its north stay)
                if (DistToSegment(new Vector3(c.x, 0f, c.y), roadA, roadB) < 140f) return true;   // the Cairo-Ismailia road, its service roads and compounds
                return false;
            }
            float DistOutside(Vector2 c) =>
                Mathf.Max(0f, Mathf.Max(map.xMin - c.x, c.x - map.xMax, Mathf.Max(map.yMin - c.y, c.y - map.yMax)));

            var rnd = new System.Random(1969);
            var chunks = new Dictionary<(int, int), MeshBuild>();
            const float Pitch = 64f, ChunkSize = 800f;
            int count = 0;
            void AddBuilding(float x0, float z0, float x1, float z1, bool nearNile, bool far)
            {
                int floors = far ? rnd.Next(4, 10) : rnd.Next(4, 12);
                int wall;
                if (nearNile && rnd.NextDouble() < 0.35) { floors = rnd.Next(16, 34); wall = rnd.Next(2) == 0 ? Glass : 5; }
                else if (rnd.NextDouble() < 0.06) { floors = rnd.Next(12, 20); wall = 4 + rnd.Next(2); }
                else wall = rnd.Next(0, 5);
                var key = (Mathf.FloorToInt(x0 / ChunkSize), Mathf.FloorToInt(z0 / ChunkSize));
                if (!chunks.TryGetValue(key, out var mb)) chunks[key] = mb = new MeshBuild(mats.Length);
                mb.Block(wall, roofSub, x0, z0, x1, z1, -0.1f, floors * 3.2f);
                float top = -0.1f + floors * 3.2f;
                if (!far && rnd.NextDouble() < 0.7)
                {
                    float rw = Mathf.Min(5f, (x1 - x0) * 0.4f), rd = Mathf.Min(4f, (z1 - z0) * 0.4f);
                    float rx = Mathf.Lerp(x0 + 1f, x1 - 1f - rw, (float)rnd.NextDouble()), rz = Mathf.Lerp(z0 + 1f, z1 - 1f - rd, (float)rnd.NextDouble());
                    mb.Block(wall, roofSub, rx, rz, rx + rw, rz + rd, top, 2.6f);                       // rooftop room
                }
                if (!far)
                    for (int t = rnd.Next(0, 3); t > 0; t--)
                    {
                        float tx = Mathf.Lerp(x0 + 1f, x1 - 2.5f, (float)rnd.NextDouble()), tz = Mathf.Lerp(z0 + 1f, z1 - 2.5f, (float)rnd.NextDouble());
                        mb.Block(0, roofSub, tx, tz, tx + 1.3f, tz + 1.3f, top, 1.5f);                     // water tank
                    }
                count++;
            }
            for (float x = -Extent; x < Extent; x += Pitch)
                for (float z = -Extent; z < Extent; z += Pitch)
                {
                    float j = (float)rnd.NextDouble() * 6f - 3f, k2 = (float)rnd.NextDouble() * 6f - 3f;   // break the perfect grid
                    float bx0 = x + 6f + j, bz0 = z + 6f + k2, bx1 = x + Pitch - 6f + j - (float)rnd.NextDouble() * 6f, bz1 = z + Pitch - 6f + k2 - (float)rnd.NextDouble() * 6f;
                    if (Blocked(bx0, bz0, bx1, bz1)) continue;
                    var c = new Vector2((bx0 + bx1) / 2f, (bz0 + bz1) / 2f);
                    bool far = DistOutside(c) > 1400f;
                    bool nearNile = InNile(c.x, c.y, 110f);                                        // Corniche towers: the first row only
                    if (far)
                    {
                        if (rnd.NextDouble() < 0.12) continue;
                        AddBuilding(bx0, bz0, bx1, bz1, nearNile, true);
                        continue;
                    }
                    // 2 x 2 buildings with a narrow lane between, some lots left empty
                    float mx = (bx0 + bx1) / 2f, mz = (bz0 + bz1) / 2f;
                    foreach (var (lx0, lz0, lx1, lz1) in new[] { (bx0, bz0, mx - 1f, mz - 1f), (mx + 1f, bz0, bx1, mz - 1f), (bx0, mz + 1f, mx - 1f, bz1), (mx + 1f, mz + 1f, bx1, bz1) })
                        if (rnd.NextDouble() > 0.08) AddBuilding(lx0, lz0, lx1, lz1, nearNile, false);
                }
            var city = new GameObject("OuterCairo_City").transform;
            city.SetParent(skyline, false);
            foreach (var kv in chunks)
            {
                string nm = $"City_{kv.Key.Item1}_{kv.Key.Item2}";
                MeshObject(nm, SaveMesh(kv.Value.ToMesh(nm), nm), mats, city, Vector3.zero, false);
            }
            Debug.Log($"[HoE Builder] Outer Cairo: {count} distant buildings in {chunks.Count} chunks, Nile, Citadel spur, Moqattam, Al-Azhar Park.");
        }

        [System.Serializable] class HeroSlot { public string zone; public float x, y, yaw, front, depth, h; public bool osm; }
        [System.Serializable] class HeroSlotList { public HeroSlot[] slots; }

        /// <summary>If the buildings turn out to face away from the street, change this to 180.</summary>
        const float BuildingFrontYawOffset = 0f;

        /// <summary>
        /// Put real 3D building models (Sketchfab, CC BY) on the plots written by Tools/osm_to_layout.py (hero_slots.json).
        /// Each plot is a real OpenStreetMap footprint: models stand side by side along its street front, stretched a little
        /// to close the gaps, and a facade-textured block fills the deep part of the plot behind them, so a Downtown
        /// block reads as one continuous built-up block with no empty land or blank walls.
        /// </summary>
        static readonly List<(Vector3 front, Vector3 toStreet, Vector3 along, float width, string zone, Transform building)> HeroFronts =
            new List<(Vector3, Vector3, Vector3, float, string, Transform)>();

        /// <summary>
        /// Downtown Cairo is rendered and painted (cream, ochre, sand, dusty pink), not New-York brick: swap the block
        /// models' brick facade and side-wall materials for the repainted ones (Tools/cairo_plaster_facades.py). In the
        /// old city about one building in four keeps its bare brick, as there.
        /// </summary>
        static void PlasterHeroBuildings()
        {
            string json = System.IO.Path.Combine(Application.dataPath, "_Project/Art/Buildings/DowntownBlocks/Cairo/cairo_facades.json");
            var root = GameObject.Find("HeroBuildings");
            if (!System.IO.File.Exists(json) || root == null) { Debug.LogWarning("[HoE Builder] Cairo facades not generated (Tools/cairo_plaster_facades.py)."); return; }
            var map = new Dictionary<string, string>();
            foreach (System.Text.RegularExpressions.Match m in System.Text.RegularExpressions.Regex.Matches(
                         System.IO.File.ReadAllText(json), "\"([^\"]+)\":\\s*\\{\\s*\"texture\":\\s*\"([^\"]+)\""))
                map[m.Groups[1].Value] = m.Groups[2].Value;
            var lit = Shader.Find("Universal Render Pipeline/Lit");
            var made = new Dictionary<string, Material>();
            Material Cairo(Material src, string key)
            {
                if (made.TryGetValue(key, out var mm)) return mm;
                var tex = AssetDatabase.LoadAssetAtPath<Texture2D>($"{Art}/Buildings/DowntownBlocks/Cairo/{map[key]}");
                if (tex == null) return null;
                string path = $"{GenDir}/Materials/Cairo_{key}.mat";
                var nm = new Material(lit) { name = "Cairo_" + key };
                nm.SetTexture("_BaseMap", tex); nm.SetColor("_BaseColor", Color.white); nm.SetFloat("_Smoothness", 0.12f);
                string prop = src.HasProperty("_BaseMap") ? "_BaseMap" : src.HasProperty("baseColorTexture") ? "baseColorTexture" : null;
                if (prop != null) { nm.SetTextureScale("_BaseMap", src.GetTextureScale(prop)); nm.SetTextureOffset("_BaseMap", src.GetTextureOffset(prop)); }
                nm = Persist(nm, path);
                made[key] = nm;
                return nm;
            }
            var rnd = new System.Random(311);
            int swapped = 0, keptBrick = 0, roofs = 0;
            Material roofMat = null;
            foreach (Transform b in root.transform)
            {
                bool oldCity = b.position.x > 0f;                                   // Al-Hussein side of the map
                if (oldCity && rnd.Next(4) == 0) { keptBrick++; continue; }
                foreach (var r in b.GetComponentsInChildren<Renderer>(true))
                {
                    var mats = r.sharedMaterials; bool changed = false;
                    for (int i = 0; i < mats.Length; i++)
                    {
                        if (mats[i] == null) continue;
                        string key = mats[i].name.Replace(" (Instance)", "");
                        if (key.StartsWith("Roof_tiles") || key.StartsWith("ConcreteBare"))
                        {
                            if (roofMat == null) { var rs = MapMaterialFor("Roof_Concrete"); if (rs.HasValue) roofMat = MakeLitMaterial(lit, "Roof_Concrete", rs.Value); }
                            if (roofMat != null) { mats[i] = roofMat; changed = true; roofs++; }
                            continue;
                        }
                        if (!map.ContainsKey(key)) continue;
                        var nm = Cairo(mats[i], key);
                        if (nm != null) { mats[i] = nm; changed = true; swapped++; }
                    }
                    if (changed) r.sharedMaterials = mats;
                }
            }
            Debug.Log($"[HoE Builder] Cairo plaster facades: {swapped} material slots repainted, {roofs} roofs dusty beige, {keptBrick} old-city buildings keep bare brick.");
        }

        static void PlaceHeroBuildings()
        {
            HeroFronts.Clear();
            string json = System.IO.Path.Combine(Application.dataPath, "_Project/Maps/IslamicCairo/Greybox/hero_slots.json");
            if (!System.IO.File.Exists(json)) { Debug.LogWarning("[HoE Builder] hero_slots.json not found"); return; }
            var data = JsonUtility.FromJson<HeroSlotList>(System.IO.File.ReadAllText(json));
            var downtown = Enumerable.Range(1, 10).Select(i => $"{Art}/Buildings/DowntownBlocks/DowntownBlock_{i:00}.glb")
                                     .Where(p => AssetDatabase.LoadAssetAtPath<GameObject>(p) != null).ToList();
            string asia = $"{Art}/Buildings/AsiaBuilding.glb", tower = $"{Art}/Buildings/Building06.glb";
            if (downtown.Count == 0) { Debug.LogWarning("[HoE Builder] DowntownBlocks not found"); return; }

            var lit = Shader.Find("Universal Render Pipeline/Lit");
            Material Facade(string mapName) { var sp = MapMaterialFor(mapName); return sp.HasValue ? MakeLitMaterial(lit, mapName, sp.Value) : null; }
            var backMats = new[] { Facade("Bld_Downtown_0"), Facade("Bld_Downtown_1"), Facade("Bld_Downtown_2"), Facade("Bld_Old_1"), Facade("Roof_Concrete") };
            var oldMats = new[] { Facade("Bld_Old_0"), Facade("Bld_Old_1"), Facade("Bld_Old_2"), Facade("Bld_Old_3"), Facade("Roof_Concrete") };

            var rnd = new System.Random(2027);
            var root = new GameObject("HeroBuildings").transform;
            bool towerUsed = false;
            int placed = 0, backfills = 0;
            foreach (var s in data.slots)
            {
                var rot = Quaternion.Euler(0f, s.yaw + BuildingFrontYawOffset, 0f);
                Vector3 alongRoad = rot * Vector3.right, toStreet = rot * Vector3.forward;
                Vector3 centre = new Vector3(s.x, 0f, s.y);
                if (GroundRay(centre.x, centre.z, out var gh)) centre.y = Mathf.Min(gh.point.y, 0.3f);
                int n = Mathf.Clamp(Mathf.RoundToInt(s.front / 22f), 1, 4);           // long frontages: several buildings in a row
                float subW = s.front / n;
                float frontDepth = s.depth;                                            // how deep the shallowest model reaches into the plot
                for (int k = 0; k < n; k++)
                {
                    string path;
                    if (!towerUsed && s.zone == "TalaatHarb" && subW >= 18f && s.depth >= 20f) { path = tower; towerUsed = true; }
                    else if (s.zone == "AlHussein" && rnd.Next(3) == 0) path = asia;
                    else path = downtown[rnd.Next(downtown.Count)];
                    var go = InstantiateAsset(path, $"Building_{s.zone}_{placed:000}");
                    if (go == null) continue;
                    go.transform.SetParent(root, true);
                    // turn the model so its detailed facade is its +Z (the side the plot expects to face the street)
                    float fix = FrontYaw(go);
                    go.transform.SetPositionAndRotation(Vector3.zero, Quaternion.Euler(0f, fix, 0f));
                    var size = RendererBounds(go).size;                                 // width = x, depth = z after the fix
                    // uniform scale from the width, then a gentle extra stretch so neighbours touch
                    float u = Mathf.Clamp(subW / Mathf.Max(0.1f, size.x), 0.7f, 1.8f);
                    float sx = Mathf.Clamp(subW / Mathf.Max(0.1f, size.x * u), 0.8f, 1.25f);
                    float sz = Mathf.Min(1f, s.depth / Mathf.Max(0.1f, size.z * u));    // never deeper than the plot
                    var child = new GameObject(go.name).transform;                       // parent carries plot rotation, model keeps its fix
                    child.SetParent(root, false);
                    go.transform.SetParent(child, true);
                    go.name = "Model";
                    child.localScale = new Vector3(u * sx, u, u * sz);
                    float offset = (k - (n - 1) / 2f) * subW;
                    float depthUsed = size.z * u * sz;
                    frontDepth = Mathf.Min(frontDepth, depthUsed);
                    child.SetPositionAndRotation(centre + alongRoad * offset + toStreet * (s.depth / 2f - depthUsed / 2f), rot);
                    HeroFronts.Add((centre + alongRoad * offset + toStreet * (s.depth / 2f), toStreet, alongRoad, subW, s.zone, child));
                    // re-centre the model on its own footprint inside the parent
                    var b = RendererBounds(child.gameObject);
                    var want = centre + alongRoad * offset + toStreet * (s.depth / 2f - depthUsed / 2f);
                    child.position += new Vector3(want.x - b.center.x, 0f, want.z - b.center.z);
                    SnapBottom(child.gameObject, centre.y - 0.05f);                     // sit on the street, a hair below so no gap shows
                    foreach (var mf in child.GetComponentsInChildren<MeshFilter>())
                        if (!mf.GetComponent<Collider>()) mf.gameObject.AddComponent<BoxCollider>();
                    placed++;
                }
                // the rest of the plot behind the models: a plain Cairo block with real facade textures
                float backDepth = s.depth - frontDepth;
                if (backDepth > 3f)
                {
                    var mats = s.zone == "AlHussein" ? oldMats : backMats;
                    int wall = rnd.Next(0, 4);
                    float h = Mathf.Clamp(s.h > 0f ? s.h : 18f, 12f, 32f);
                    var mb = new MeshBuild(5);
                    mb.Block(wall, 4, -s.front / 2f, -s.depth / 2f, s.front / 2f, -s.depth / 2f + backDepth + 0.5f, 0f, h);
                    var mesh = mb.ToMesh($"Backfill_{s.zone}_{backfills}");
                    var bf = MeshObject($"Backfill_{s.zone}_{backfills:00}", mesh, mats, root, centre + Vector3.down * 0.05f, true);
                    bf.transform.rotation = rot;
                    bf.AddComponent<BoxCollider>();
                    backfills++;
                }
            }
            Physics.SyncTransforms();
            Debug.Log($"[HoE Builder] Hero buildings placed: {placed} models + {backfills} backfill blocks on {data.slots.Length} plots.");
        }

        /// <summary>
        /// Which way a building model's main facade points, as the yaw that turns it to +Z. The facade is the side with
        /// the most geometry (windows, balconies, shop fronts); plain party walls and backs have few triangles.
        /// </summary>
        static float FrontYaw(GameObject go)
        {
            float px = 0, nx = 0, pz = 0, nz = 0;
            try
            {
                foreach (var mf in go.GetComponentsInChildren<MeshFilter>())
                {
                    var m = mf.sharedMesh;
                    if (m == null) continue;
                    var v = m.vertices; var t = m.triangles;
                    for (int i = 0; i + 2 < t.Length; i += 3)
                    {
                        var a = mf.transform.TransformPoint(v[t[i]]); var b = mf.transform.TransformPoint(v[t[i + 1]]); var c = mf.transform.TransformPoint(v[t[i + 2]]);
                        var nrm = Vector3.Cross(b - a, c - a);
                        if (nrm.sqrMagnitude < 1e-10f) continue;
                        nrm.Normalize();
                        if (Mathf.Abs(nrm.y) > 0.5f) continue;                              // floors, roofs, sills
                        if (Mathf.Abs(nrm.x) > Mathf.Abs(nrm.z)) { if (nrm.x > 0) px++; else nx++; }
                        else { if (nrm.z > 0) pz++; else nz++; }
                    }
                }
            }
            catch { return 0f; }                                                            // mesh not readable: keep as modelled
            float best = Mathf.Max(Mathf.Max(px, nx), Mathf.Max(pz, nz));
            if (best <= 0f || best == pz) return 0f;
            if (best == nz) return 180f;
            return best == px ? -90f : 90f;                                                // Euler(0,-90) turns +X to +Z
        }

        static bool IsUrpShader(Shader s) =>
            s != null && s.isSupported &&
            (s.name.StartsWith("Universal Render Pipeline/") || s.name.StartsWith("Shader Graphs/") || s.name.StartsWith("Skybox/")
             || s.name.StartsWith("Hidden/") || s.name.StartsWith("Sprites/") || s.name.StartsWith("UI/") || s.name.StartsWith("GUI/") || s.name.StartsWith("HoE/"));

        static Texture FirstTex(Material m, params string[] names)
        {
            foreach (var n in names) if (m.HasProperty(n) && m.GetTexture(n) != null) return m.GetTexture(n);
            return null;
        }

        static Color FirstCol(Material m, Color fallback, params string[] names)
        {
            foreach (var n in names) if (m.HasProperty(n)) return m.GetColor(n);
            return fallback;
        }

        static float FirstFloat(Material m, float fallback, params string[] names)
        {
            foreach (var n in names) if (m.HasProperty(n)) return m.GetFloat(n);
            return fallback;
        }

        /// <summary>
        /// Convert every material in the scene that is not a URP shader (e.g. glTF/FBX materials created while the
        /// project was still on the built-in renderer -> magenta) into a URP/Lit material with the same colour,
        /// texture, normal map, metal/roughness, emission and transparency. Converted materials are saved as assets.
        /// </summary>
        [MenuItem("Heroes of Egypt/Fix Pink Materials In Open Scene", priority = 3)]
        public static void FixMaterialsInOpenScene()
        {
            var s = SceneManager.GetActiveScene();
            FixMaterialsForURP(s);
            EditorSceneManager.MarkSceneDirty(s);
        }

        internal static void FixMaterialsForURP(Scene scene)
        {
            var lit = Shader.Find("Universal Render Pipeline/Lit");
            if (lit == null) return;
            EnsureFolder(GenDir + "/Materials/URP");
            var cache = new Dictionary<Material, Material>();
            int fixedSlots = 0;
            foreach (var root in scene.GetRootGameObjects())
            foreach (var r in root.GetComponentsInChildren<Renderer>(true))
            {
                if (r is ParticleSystemRenderer) continue;
                var mats = r.sharedMaterials;
                bool changed = false;
                for (int i = 0; i < mats.Length; i++)
                {
                    var m = mats[i];
                    if (m == null || IsUrpShader(m.shader)) continue;
                    if (!cache.TryGetValue(m, out var u))
                    {
                        u = ConvertToUrp(m, lit);
                        cache[m] = u;
                    }
                    mats[i] = u; changed = true; fixedSlots++;
                }
                if (changed) r.sharedMaterials = mats;
            }
            AssetDatabase.SaveAssets();
            Debug.Log($"[HoE Builder] URP material fix: {cache.Count} materials converted, {fixedSlots} slots updated.");
        }

        static Material ConvertToUrp(Material src, Shader lit)
        {
            string safe = string.Join("_", src.name.Split(System.IO.Path.GetInvalidFileNameChars()));
            string path = $"{GenDir}/Materials/URP/{safe}_{Mathf.Abs(src.GetInstanceID())}.mat";
            var u = new Material(lit) { name = src.name + "_URP" };

            var albedo = FirstTex(src, "baseColorTexture", "_BaseMap", "_MainTex", "_BaseColorMap");
            var col = FirstCol(src, Color.white, "baseColorFactor", "_BaseColor", "_Color");
            if (albedo != null) u.SetTexture("_BaseMap", albedo);
            u.SetColor("_BaseColor", col);
            if (albedo != null && src.HasProperty("_MainTex")) { u.SetTextureScale("_BaseMap", src.GetTextureScale("_MainTex")); u.SetTextureOffset("_BaseMap", src.GetTextureOffset("_MainTex")); }

            var normal = FirstTex(src, "normalTexture", "_BumpMap", "_NormalMap");
            if (normal != null) { u.SetTexture("_BumpMap", normal); u.EnableKeyword("_NORMALMAP"); }

            float metal = FirstFloat(src, 0f, "metallicFactor", "_Metallic");
            float rough = src.HasProperty("roughnessFactor") ? src.GetFloat("roughnessFactor")
                        : 1f - FirstFloat(src, 0.4f, "_Glossiness", "_Smoothness");
            u.SetFloat("_Metallic", Mathf.Clamp01(metal));
            u.SetFloat("_Smoothness", Mathf.Clamp01(1f - rough));

            var emisTex = FirstTex(src, "emissiveTexture", "_EmissionMap");
            var emis = FirstCol(src, Color.black, "emissiveFactor", "_EmissionColor");
            if (emisTex != null || emis.maxColorComponent > 0.01f)
            {
                u.EnableKeyword("_EMISSION");
                u.globalIlluminationFlags = MaterialGlobalIlluminationFlags.RealtimeEmissive;
                u.SetColor("_EmissionColor", (emis.maxColorComponent > 0.01f ? emis : Color.white) * 2.5f);   // HDR so lanterns bloom
                if (emisTex != null) u.SetTexture("_EmissionMap", emisTex);
            }

            if (col.a < 0.99f || (src.HasProperty("alphaMode") && src.GetFloat("alphaMode") >= 2f) || src.renderQueue >= 2900)
            {
                u.SetFloat("_Surface", 1f); u.SetFloat("_Blend", 0f);
                u.SetOverrideTag("RenderType", "Transparent");
                u.SetFloat("_SrcBlend", (float)UnityEngine.Rendering.BlendMode.SrcAlpha);
                u.SetFloat("_DstBlend", (float)UnityEngine.Rendering.BlendMode.OneMinusSrcAlpha);
                u.SetFloat("_ZWrite", 0f);
                u.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
                u.renderQueue = (int)RenderQueue.Transparent;
            }
            if (src.HasProperty("doubleSided") && src.GetFloat("doubleSided") > 0.5f) u.SetFloat("_Cull", 0f);

            u = Persist(u, path);
            return u;
        }

        internal static GameObject PlaceGlb(string path, string name, Vector3 pos, float yaw, Transform parent, bool collider = true)
        {
            var go = InstantiateAsset(path, name);
            if (go == null) { Debug.LogWarning("[HoE Builder] Missing: " + path); return null; }
            go.transform.SetParent(parent, true);
            go.transform.SetPositionAndRotation(pos, Quaternion.Euler(0f, yaw, 0f));
            SnapBottom(go, pos.y);
            if (collider)
                foreach (var mf in go.GetComponentsInChildren<MeshFilter>())
                    if (!mf.GetComponent<Collider>()) mf.gameObject.AddComponent<BoxCollider>();
            return go;
        }

        /// <summary>Instantiate a model and settle it on open street ground near xz (see Settle).</summary>
        internal static GameObject PlaceOnStreet(string path, string name, Vector2 xz, float yaw, Transform parent, bool collider = true, float searchRadius = 20f)
        {
            var go = InstantiateAsset(path, name);
            if (go == null) { Debug.LogWarning("[HoE Builder] Missing: " + path); return null; }
            go.transform.SetParent(parent, true);
            Settle(go, xz, yaw, searchRadius, collider);
            return go;
        }

        /// <summary>
        /// Move a model to the nearest open street spot around xz where its whole footprint is on flat ground and it
        /// touches no building or other prop, then put its lowest point exactly on the ground.
        /// </summary>
        internal static bool Settle(GameObject go, Vector2 xz, float yaw, float searchRadius = 20f, bool addColliders = true)
        {
            var t = go.transform;
            var own = go.GetComponentsInChildren<Collider>();
            foreach (var c in own) c.enabled = false;                       // don't collide with ourselves while searching
            t.SetPositionAndRotation(Vector3.zero, Quaternion.Euler(0f, yaw, 0f));
            var b = RendererBounds(go);
            var found = FreeGround(xz, new Vector2(b.extents.x, b.extents.z), searchRadius);
            var g = found ?? Ground(xz);
            t.position = new Vector3(g.x - b.center.x, g.y - b.min.y, g.z - b.center.z);
            foreach (var c in own) c.enabled = true;
            if (addColliders)
                foreach (var mf in go.GetComponentsInChildren<MeshFilter>())
                    if (!mf.GetComponent<Collider>()) mf.gameObject.AddComponent<BoxCollider>();
            Physics.SyncTransforms();
            if (!found.HasValue) Debug.LogWarning($"[HoE Builder] No clear spot for {go.name}; placed at the nearest ground.");
            return found.HasValue;
        }

        /// <summary>Nearest street-level point to xz with open sky, flat ground under the whole footprint (half-size)
        /// and nothing in the way from 0.3 m to 2.3 m above the ground.</summary>
        internal static Vector3? FreeGround(Vector2 xz, Vector2 half, float maxRadius)
        {
            bool Down(float x, float z, out RaycastHit h) =>
                GroundRay(x, z, out h);
            for (float radius = 0f; radius <= maxRadius; radius += 1.5f)
            {
                int steps = radius == 0f ? 1 : Mathf.CeilToInt(radius * 1.5f);
                for (int i = 0; i < steps; i++)
                {
                    float a = i * Mathf.PI * 2f / steps;
                    float x = xz.x + Mathf.Cos(a) * radius, z = xz.y + Mathf.Sin(a) * radius;
                    if (!Down(x, z, out var hit) || hit.point.y > 1.5f || hit.normal.y < 0.95f) continue;
                    bool flat = true;
                    for (int cx = -1; cx <= 1 && flat; cx += 2)
                        for (int cz = -1; cz <= 1 && flat; cz += 2)
                            if (!Down(x + cx * half.x, z + cz * half.y, out var hc) || Mathf.Abs(hc.point.y - hit.point.y) > 0.25f) flat = false;
                    if (!flat) continue;
                    var box = new Vector3(half.x + 0.2f, 1f, half.y + 0.2f);
                    if (Physics.CheckBox(new Vector3(x, hit.point.y + 1.3f, z), box, Quaternion.identity, ~0, QueryTriggerInteraction.Ignore)) continue;
                    return hit.point;
                }
            }
            return null;
        }

        /// <summary>Move a model up/down so its lowest rendered point is at height y.</summary>
        internal static void SnapBottom(GameObject go, float y)
        {
            var b = RendererBounds(go);
            go.transform.position += Vector3.up * (y - b.min.y);
        }

        /// <summary>Drop water tanks on real roofs: look straight down at random points; a hit well above street level is a roof.</summary>
        /// <summary>
        /// The Cairo roofscape: clusters of satellite dishes on almost every roof, all aimed the same way (Nilesat, about
        /// south-south-west and 45-50 degrees up), on short poles, with a feed arm. One combined mesh per district.
        /// </summary>
        static void RooftopDishes(Vector3 centre, Transform parent, float radius, int roofs, string label)
        {
            var tmp = GameObject.CreatePrimitive(PrimitiveType.Sphere); var sphere = tmp.GetComponent<MeshFilter>().sharedMesh; Object.DestroyImmediate(tmp);
            tmp = GameObject.CreatePrimitive(PrimitiveType.Cylinder); var cyl = tmp.GetComponent<MeshFilter>().sharedMesh; Object.DestroyImmediate(tmp);
            var parts = new List<CombineInstance>();
            var rnd = new System.Random(Mathf.RoundToInt(centre.x * 3 + centre.z * 5));
            float R(float a, float b) => a + (float)rnd.NextDouble() * (b - a);
            int placed = 0, dishes = 0;
            for (int tries = 0; tries < roofs * 5 && placed < roofs; tries++)
            {
                float a = R(0f, Mathf.PI * 2f), r = Mathf.Sqrt((float)rnd.NextDouble()) * radius;
                var p = new Vector3(centre.x + Mathf.Cos(a) * r, 400f, centre.z + Mathf.Sin(a) * r);
                if (!Physics.Raycast(p, Vector3.down, out var hit, 800f, ~0, QueryTriggerInteraction.Ignore)) continue;
                if (hit.point.y < 6f || hit.normal.y < 0.9f) continue;                  // street, or not a flat roof
                int k = 1 + rnd.Next(5);
                for (int i = 0; i < k; i++)
                {
                    var q = hit.point + new Vector3(R(-3f, 3f), 0f, R(-3f, 3f));
                    if (!Physics.Raycast(q + Vector3.up * 5f, Vector3.down, out var h2, 8f, ~0, QueryTriggerInteraction.Ignore)
                        || Mathf.Abs(h2.point.y - hit.point.y) > 0.3f || h2.normal.y < 0.9f) continue;
                    float size = R(0.6f, 1.2f);
                    var aim = Quaternion.Euler(-R(44f, 50f), 200f + R(-6f, 6f), 0f);    // all dishes on Nilesat
                    var dishCentre = h2.point + Vector3.up * (0.75f + size * 0.3f);
                    parts.Add(new CombineInstance { mesh = cyl, transform = Matrix4x4.TRS(h2.point + Vector3.up * 0.4f, Quaternion.identity, new Vector3(0.05f, 0.4f, 0.05f)) });
                    parts.Add(new CombineInstance { mesh = sphere, transform = Matrix4x4.TRS(dishCentre, aim, new Vector3(size, size, size * 0.2f)) });
                    var armMid = dishCentre + aim * Vector3.forward * (size * 0.3f);
                    parts.Add(new CombineInstance { mesh = cyl, transform = Matrix4x4.TRS(armMid, aim * Quaternion.Euler(90f, 0f, 0f), new Vector3(0.025f, size * 0.3f, 0.025f)) });
                    dishes++;
                }
                placed++;
            }
            if (parts.Count == 0) return;
            var mesh = new Mesh { name = "RoofDishes_" + label, indexFormat = UnityEngine.Rendering.IndexFormat.UInt32 };
            mesh.CombineMeshes(parts.ToArray(), true, true);
            var lit = Shader.Find("Universal Render Pipeline/Lit");
            var mat = new Material(lit) { name = "SatelliteDish" };
            mat.SetColor("_BaseColor", new Color(0.86f, 0.86f, 0.84f)); mat.SetFloat("_Smoothness", 0.35f); mat.SetFloat("_Metallic", 0.2f);
            mat = Persist(mat, $"{GenDir}/Materials/SatelliteDish.mat");
            MeshObject("Satellite dishes " + label, SaveMesh(mesh, "RoofDishes_" + label), new[] { mat }, parent, Vector3.zero, true);
            Debug.Log($"[HoE Builder] Satellite dishes {label}: {dishes} on {placed} roofs.");
        }

        /// <summary>
        /// Real Cairo roofs: a waist-high parapet round every flat roof, a stair-head room with a dark door, and washing
        /// hung out on lines between the parapets. Built in each building's own frame (they are turned to their street)
        /// and merged into one mesh per district.
        /// </summary>
        static void RooftopDetails(Vector3 centre, Transform parent, float radius, string label)
        {
            var root = GameObject.Find("HeroBuildings");
            if (root == null) return;
            var lit = Shader.Find("Universal Render Pipeline/Lit");
            Material Flat(string n, Color c, float sm)
            {
                var m = new Material(lit) { name = n }; m.SetColor("_BaseColor", c); m.SetFloat("_Smoothness", sm);
                return Persist(m, $"{GenDir}/Materials/{n}.mat");
            }
            var mats = new[]
            {
                Flat("Roof_Parapet", new Color(0.82f, 0.76f, 0.66f), 0.1f), Flat("Roof_Door", new Color(0.18f, 0.13f, 0.1f), 0.2f),
                Flat("Laundry_Line", new Color(0.15f, 0.15f, 0.15f), 0.2f), Flat("Laundry_Red", new Color(0.75f, 0.18f, 0.16f), 0.05f),
                Flat("Laundry_Blue", new Color(0.2f, 0.35f, 0.7f), 0.05f), Flat("Laundry_White", new Color(0.92f, 0.92f, 0.88f), 0.05f),
                Flat("Laundry_Yellow", new Color(0.92f, 0.76f, 0.25f), 0.05f),
            };
            var mb = new MeshBuild(mats.Length);
            var rnd = new System.Random(label.GetHashCode());
            int roofs = 0;
            foreach (Transform b in root.transform)
            {
                if (Vector3.Distance(XZ(b.position), XZ(centre)) > radius) continue;
                var mfs = b.GetComponentsInChildren<MeshFilter>();
                if (mfs.Length == 0) continue;
                Vector3 o = b.position, R = b.right, F = b.forward; R.y = 0f; F.y = 0f; R.Normalize(); F.Normalize();
                float x0 = float.MaxValue, x1 = float.MinValue, z0 = float.MaxValue, z1 = float.MinValue, top = float.MinValue;
                foreach (var mf in mfs)
                {
                    if (mf.sharedMesh == null) continue;
                    var mbds = mf.sharedMesh.bounds;
                    for (int c = 0; c < 8; c++)
                    {
                        var lp = new Vector3((c & 1) == 0 ? mbds.min.x : mbds.max.x, (c & 2) == 0 ? mbds.min.y : mbds.max.y, (c & 4) == 0 ? mbds.min.z : mbds.max.z);
                        var w = mf.transform.TransformPoint(lp) - o;
                        float lx = Vector3.Dot(w, R), lz = Vector3.Dot(w, F);
                        x0 = Mathf.Min(x0, lx); x1 = Mathf.Max(x1, lx); z0 = Mathf.Min(z0, lz); z1 = Mathf.Max(z1, lz); top = Mathf.Max(top, w.y + o.y);
                    }
                }
                float wx = x1 - x0, wz = z1 - z0;
                if (wx < 6f || wz < 6f || top < 8f) continue;
                Vector3 P(float x, float z, float y) => o + R * x + F * z + Vector3.up * y;
                // a flat roof at the top: the centre and four points near the corners all hit it
                bool flat = true; float roofY = top;
                foreach (var (fx, fz) in new[] { (0.5f, 0.5f), (0.12f, 0.12f), (0.88f, 0.12f), (0.12f, 0.88f), (0.88f, 0.88f) })
                {
                    var q = P(x0 + wx * fx, z0 + wz * fz, top + 3f);
                    if (!Physics.Raycast(q, Vector3.down, out var h, 6f, ~0, QueryTriggerInteraction.Ignore) || h.normal.y < 0.95f || Mathf.Abs(h.point.y - top) > 0.6f) { flat = false; break; }
                    roofY = Mathf.Min(roofY, h.point.y);
                }
                if (!flat) continue;
                roofs++;
                void Box(int sub, float cx, float cz, float sx, float sz, float y0, float sy)
                {
                    float ax = cx - sx / 2, bx = cx + sx / 2, az = cz - sz / 2, bz = cz + sz / 2, y1 = y0 + sy;
                    mb.QuadFacing(sub, P(ax, az, y0), P(bx, az, y0), P(bx, az, y1), P(ax, az, y1), -F);
                    mb.QuadFacing(sub, P(bx, bz, y0), P(ax, bz, y0), P(ax, bz, y1), P(bx, bz, y1), F);
                    mb.QuadFacing(sub, P(ax, bz, y0), P(ax, az, y0), P(ax, az, y1), P(ax, bz, y1), -R);
                    mb.QuadFacing(sub, P(bx, az, y0), P(bx, bz, y0), P(bx, bz, y1), P(bx, az, y1), R);
                    mb.QuadFacing(sub, P(ax, az, y1), P(bx, az, y1), P(bx, bz, y1), P(ax, bz, y1), Vector3.up);
                }
                // parapet (1 m, 20 cm thick) just inside the roof edge
                const float T = 0.2f, Hp = 1.0f; float i0 = 0.05f;
                Box(0, (x0 + x1) / 2, z0 + i0 + T / 2, wx - 2 * i0, T, roofY - 0.05f, Hp);
                Box(0, (x0 + x1) / 2, z1 - i0 - T / 2, wx - 2 * i0, T, roofY - 0.05f, Hp);
                Box(0, x0 + i0 + T / 2, (z0 + z1) / 2, T, wz - 2 * i0 - 2 * T, roofY - 0.05f, Hp);
                Box(0, x1 - i0 - T / 2, (z0 + z1) / 2, T, wz - 2 * i0 - 2 * T, roofY - 0.05f, Hp);
                // stair-head room in a back corner, door towards the roof
                float rw = 3.2f, rd = 3.0f;
                float rcx = rnd.Next(2) == 0 ? x0 + 1.2f + rw / 2 : x1 - 1.2f - rw / 2, rcz = z0 + 1.2f + rd / 2;   // back = -F side (street is +F)
                Box(0, rcx, rcz, rw, rd, roofY - 0.05f, 2.7f);
                mb.QuadFacing(1, P(rcx - 0.45f, rcz + rd / 2 + 0.01f, roofY), P(rcx + 0.45f, rcz + rd / 2 + 0.01f, roofY),
                              P(rcx + 0.45f, rcz + rd / 2 + 0.01f, roofY + 2.0f), P(rcx - 0.45f, rcz + rd / 2 + 0.01f, roofY + 2.0f), F);
                // washing lines across the roof, with clothes pegged on
                int lines = wx * wz > 200f ? 2 : 1;
                for (int l = 0; l < lines; l++)
                {
                    float lz = z0 + wz * (0.55f + 0.18f * l), la = x0 + 0.6f, lb = x1 - 0.6f, ly = roofY + 1.75f;
                    if (Mathf.Abs(lz - rcz) < rd / 2 + 0.6f) continue;                         // not through the stair room
                    Box(2, (la + lb) / 2, lz, lb - la, 0.025f, ly, 0.025f);
                    for (float x = la + 0.6f; x < lb - 0.6f; x += 0.55f + (float)rnd.NextDouble() * 0.5f)
                    {
                        if (rnd.NextDouble() < 0.25) continue;
                        int col = 3 + rnd.Next(4);
                        float cw = 0.35f + (float)rnd.NextDouble() * 0.3f, ch = 0.45f + (float)rnd.NextDouble() * 0.45f;
                        var a0 = P(x - cw / 2, lz, ly - ch); var a1 = P(x + cw / 2, lz, ly - ch); var a2 = P(x + cw / 2, lz, ly); var a3 = P(x - cw / 2, lz, ly);
                        mb.QuadFacing(col, a0, a1, a2, a3, F);
                        mb.QuadFacing(col, a1, a0, a3, a2, -F);                                   // seen from both sides
                    }
                }
            }
            if (roofs == 0) return;
            var mesh = mb.ToMesh("RoofDetails_" + label);
            MeshObject("Roof details " + label, SaveMesh(mesh, "RoofDetails_" + label), mats, parent, Vector3.zero, true);
            Debug.Log($"[HoE Builder] Roof details {label}: {roofs} roofs with parapets, stair rooms and washing.");
        }

        static void RooftopTanks(Vector3 centre, Transform parent, float radius, int count)
        {
            var rnd = new System.Random(Mathf.RoundToInt(centre.x * 7 + centre.z));
            int placed = 0;
            for (int tries = 0; tries < count * 6 && placed < count; tries++)
            {
                float a = (float)(rnd.NextDouble() * Mathf.PI * 2), r = 12f + (float)rnd.NextDouble() * radius;
                var p = new Vector3(centre.x + Mathf.Cos(a) * r, 400f, centre.z + Mathf.Sin(a) * r);
                if (!Physics.Raycast(p, Vector3.down, out var hit, 800f, ~0, QueryTriggerInteraction.Ignore)) continue;
                if (hit.point.y < 6f || hit.normal.y < 0.9f) continue;              // street, or not a flat roof
                string tank = rnd.Next(2) == 0 ? "WaterTank" : "WaterTank2";
                for (int k = 0; k < 1 + rnd.Next(2); k++)                          // 1-2 tanks side by side
                    PlaceGlb($"{Art}/Props/{tank}.glb", "RoofTank", hit.point + new Vector3(k * 1.3f, 0f, 0f), (float)rnd.NextDouble() * 360f, parent, false);
                placed++;
            }
        }

        /// <summary>
        /// Split-unit air conditioners the Cairo way: on each building front, flat by flat and floor by floor, about a
        /// third of the flats have one outdoor unit hung beside their window. Real 3D units (AcAirConditionerPack has 3
        /// models; each placement keeps one), never piled on top of each other.
        /// </summary>
        static void FacadeACs(Vector3 centre, Transform parent, float radius, int max)
        {
            const string Pack = Root + "/Art/Props/AcAirConditionerPack.glb";
            if (AssetDatabase.LoadAssetAtPath<GameObject>(Pack) == null) { Debug.LogWarning("[HoE Builder] AC pack missing: " + Pack); return; }
            var rnd = new System.Random(Mathf.RoundToInt(centre.z * 13 + centre.x));
            var placed = new List<Vector3>();
            var walls = new List<(Vector3 p, Vector3 n)>();
            // 1) building fronts seen from the street
            for (int tries = 0; tries < 160 && walls.Count < 40; tries++)
            {
                float a = (float)(rnd.NextDouble() * Mathf.PI * 2), r = (float)rnd.NextDouble() * radius;
                var s = new Vector3(centre.x + Mathf.Cos(a) * r, 0f, centre.z + Mathf.Sin(a) * r);
                if (!StreetY(s, out float gy)) continue;
                float da = (float)(rnd.NextDouble() * Mathf.PI * 2);
                if (!Physics.Raycast(new Vector3(s.x, gy + 4.5f, s.z), new Vector3(Mathf.Cos(da), 0f, Mathf.Sin(da)), out var w, 25f, ~0, QueryTriggerInteraction.Ignore)) continue;
                if (!IsFacade(w, 6f)) continue;
                var n = new Vector3(w.normal.x, 0f, w.normal.z).normalized;
                if (walls.Any(o => Vector3.Distance(o.p, w.point) < 12f && Vector3.Dot(o.n, n) > 0.9f)) continue;   // same front already
                walls.Add((new Vector3(w.point.x, gy, w.point.z), n));
            }
            // 2) walk each front: one bay per flat (~4.5 m), one row per floor (3.3 m), first floor up
            int count = 0;
            foreach (var (p0, n) in walls)
            {
                var along = Vector3.Cross(Vector3.up, n);
                for (float s = -13.5f; s <= 13.5f && count < max; s += 4.5f)
                    for (int floor = 1; floor <= 10 && count < max; floor++)
                    {
                        if (rnd.NextDouble() > 0.33) continue;
                        float side = rnd.NextDouble() < 0.5 ? -1.3f : 1.3f;                  // beside the window, not over it
                        var probe = p0 + along * (s + side) + Vector3.up * (floor * 3.3f + 0.9f);
                        if (!Physics.Raycast(probe + n * 1.5f, -n, out var h, 2.5f, ~0, QueryTriggerInteraction.Ignore)) break;   // above the roof
                        if (Vector3.Dot(h.normal, n) < 0.9f) continue;                          // a corner or a balcony edge
                        if (placed.Any(q => Vector3.Distance(q, h.point) < 2.2f)) continue;
                        var unit = InstantiateAsset(Pack, "AC_Unit");
                        if (unit == null) return;
                        // keep one of the pack's models
                        var parts = unit.GetComponentsInChildren<MeshRenderer>();
                        int keep = rnd.Next(parts.Length);
                        for (int i = 0; i < parts.Length; i++) if (i != keep) Object.DestroyImmediate(parts[i].gameObject);
                        unit.transform.SetParent(parent, true);
                        unit.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
                        var b0 = RendererBounds(unit);
                        float halfDepth = Mathf.Min(b0.extents.x, b0.extents.z);
                        unit.transform.rotation = Quaternion.LookRotation(n);                  // fan grille (+Z) to the street
                        var b = RendererBounds(unit);
                        var c = h.point + n * (halfDepth + 0.08f);
                        unit.transform.position += new Vector3(c.x - b.center.x, c.y - b.center.y, c.z - b.center.z);
                        placed.Add(h.point);
                        count++;
                    }
            }
            Debug.Log($"[HoE Builder] AC units: {count} on {walls.Count} building fronts.");
        }

        internal const string Cafe = Root + "/Art/Props/Cafe";

        /// <summary>A reusable ahwa corner (about 6 m x 3 m): 2 tables, 4-5 chairs, tea, tawla, shisha, chair stack, lantern.
        /// Each chair is turned to face its table.</summary>
        static GameObject BuildCafeCornerPrefab()
        {
            if (AssetDatabase.LoadAssetAtPath<GameObject>(Cafe + "/AhwaChair.glb") == null)
            {
                Debug.LogWarning("[HoE Builder] Cafe props not found in " + Cafe);
                return null;
            }
            var root = new GameObject("AhwaCafeCorner");
            GameObject Put(string file, Vector3 pos, float yaw, string name = null)
            {
                var go = InstantiateAsset($"{Cafe}/{file}.glb", name ?? file);
                if (go == null) return null;
                go.transform.SetParent(root.transform, false);
                go.transform.localPosition = pos;
                go.transform.localRotation = Quaternion.Euler(0f, yaw, 0f);
                foreach (var mf in go.GetComponentsInChildren<MeshFilter>())       // simple box colliders so heroes bump into them
                    if (!mf.GetComponent<Collider>()) mf.gameObject.AddComponent<BoxCollider>();
                return go;
            }
            void ChairFacing(string file, Vector3 pos, Vector3 table)
            {
                Vector3 d = table - pos; d.y = 0f;
                // modelled facing Blender -Y, which the glTF import turns into Unity +Z (the map check showed
                // both horizontal axes flip): rotate so that +Z points at the table
                float yaw = Mathf.Atan2(d.x, d.z) * Mathf.Rad2Deg;
                var chair = Put(file, pos, yaw + Random.Range(-12f, 12f));
                if (chair != null) chair.AddComponent<Seat>();                 // heroes and passers-by can sit here
            }

            Random.InitState(7);
            // round marble table with tea for two
            var t1 = new Vector3(-1.4f, 0f, 0f);
            Put("AhwaTable", t1, 0f);
            Put("TeaTray", t1 + new Vector3(0f, 0.703f, 0f), 30f);
            ChairFacing("AhwaChair", t1 + new Vector3(-0.75f, 0f, 0.1f), t1);
            ChairFacing("AhwaChair", t1 + new Vector3(0.75f, 0f, -0.1f), t1);
            Put("Shisha", t1 + new Vector3(0.2f, 0f, 0.85f), 0f);

            // square table with a tawla game
            var t2 = new Vector3(1.4f, 0f, 0f);
            Put("AhwaTable_Square", t2, 0f);
            Put("TawlaBoard", t2 + new Vector3(0f, 0.70f, 0f), 0f);
            ChairFacing("AhwaChair_Green", t2 + new Vector3(0f, 0f, 0.8f), t2);
            ChairFacing("AhwaChair_Green", t2 + new Vector3(0f, 0f, -0.8f), t2);
            ChairFacing("AhwaChair", t2 + new Vector3(0.85f, 0f, 0.2f), t2);

            // stacked chairs against the wall, lantern overhead, warm light
            Put("CafeChairStack", new Vector3(3.0f, 0f, 1.2f), 0f);
            var lantern = InstantiateAsset(Deco + "/Lanterns/Fanous_Medium.glb", "Lantern");
            if (lantern != null)
            {
                lantern.transform.SetParent(root.transform, false);
                lantern.transform.localPosition = new Vector3(0f, 3.2f, 0.6f);
            }
            AddLight(root.transform, new Vector3(0f, 2.8f, 0.4f), new Color(1f, 0.72f, 0.42f), 9f, 2.5f);

            string path = GenDir + "/AhwaCafeCorner.prefab";
            var prefab = PrefabUtility.SaveAsPrefabAsset(root, path);
            Object.DestroyImmediate(root);
            return prefab;
        }

        static void PlaceCafe(GameObject prefab, string name, Vector2 xz)
        {
            var go = (GameObject)PrefabUtility.InstantiatePrefab(prefab);
            go.name = name;
            // tables out on the pavement in front of a real cafe (or restaurant) front near the square
            Transform shop = null; float bestD = 70f;
            foreach (var t in Object.FindObjectsByType<Transform>(FindObjectsSortMode.None))
            {
                if (!t.name.StartsWith("Shop_Cafe") && !t.name.StartsWith("Shop_Restaurant")) continue;
                float d = Vector2.Distance(new Vector2(t.position.x, t.position.z), xz);
                if (d < bestD) { bestD = d; shop = t; }
            }
            if (shop == null) { AgainstWall(go, xz, 35f); return; }
            var fwd = shop.forward; fwd.y = 0f; fwd.Normalize();
            var tr = go.transform;
            tr.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
            var b0 = RendererBounds(go);
            float yaw = b0.size.x >= b0.size.z ? 0f : 90f;                              // long side along the shop front
            float halfDeep = yaw == 0f ? b0.extents.z : b0.extents.x;
            var c = shop.position + fwd * (0.9f + halfDeep);
            tr.rotation = Quaternion.LookRotation(fwd) * Quaternion.Euler(0f, yaw, 0f);
            var b = RendererBounds(go);
            float gy = StreetY(c, out float y) ? y : shop.position.y;
            tr.position = new Vector3(c.x - b.center.x, gy - b.min.y, c.z - b.center.z);
            foreach (var mf in go.GetComponentsInChildren<MeshFilter>()) if (!mf.GetComponent<Collider>()) mf.gameObject.AddComponent<BoxCollider>();
            // a car parked across the ahwa's pavement drives off
            foreach (var col in Physics.OverlapBox(tr.position + Vector3.up * 1.2f, new Vector3(b.extents.x, 0.8f, b.extents.z), Quaternion.identity, ~0, QueryTriggerInteraction.Ignore))
                if (col != null && col.transform.root.name.StartsWith("Parked")) Object.DestroyImmediate(col.transform.root.gameObject);
            Physics.SyncTransforms();
            Debug.Log($"[HoE Builder] {name}: tables in front of '{shop.name}'.");
        }

        internal static void AddLight(Transform parent, Vector3 localPos, Color color, float range, float intensity)
        {
            var l = new GameObject("Glow").AddComponent<Light>();
            l.transform.SetParent(parent, false);
            l.transform.localPosition = localPos;
            l.type = LightType.Point; l.color = color; l.range = range; l.intensity = intensity; l.shadows = LightShadows.None;
        }

        static void SetupSky()
        {
            var tex = AssetDatabase.LoadAssetAtPath<Texture>(SkyHdr);
            var shader = Shader.Find("Skybox/Panoramic");
            if (tex == null || shader == null) { Debug.LogWarning("[HoE Builder] Sky HDRI or panoramic shader missing; keeping default sky."); return; }
            string path = GenDir + "/Sky_CairoDusk.mat";
            var mat = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (mat == null) { mat = new Material(shader); mat = Persist(mat, path); }
            mat.shader = shader;
            mat.SetTexture("_MainTex", tex);
            if (mat.HasProperty("_Mapping")) mat.SetFloat("_Mapping", 1f);       // latitude-longitude
            if (mat.HasProperty("_Exposure")) mat.SetFloat("_Exposure", 0.85f);
            EditorUtility.SetDirty(mat);
            RenderSettings.skybox = mat;
            RenderSettings.ambientMode = AmbientMode.Skybox;
            RenderSettings.fog = true; RenderSettings.fogMode = FogMode.Linear;
            RenderSettings.fogStartDistance = 500f; RenderSettings.fogEndDistance = 6500f;   // Cairo haze: far landmarks stay visible as soft silhouettes
            RenderSettings.fogColor = new Color(0.58f, 0.55f, 0.52f);
            DynamicGI.UpdateEnvironment();
        }

        static void SetupPostProcessing()
        {
            string path = GenDir + "/PostFX_RamadanNights.asset";
            var profile = AssetDatabase.LoadAssetAtPath<VolumeProfile>(path);
            if (profile == null) { profile = ScriptableObject.CreateInstance<VolumeProfile>(); profile = Persist(profile, path); }
            if (!profile.TryGet(out Bloom bloom)) bloom = profile.Add<Bloom>(true);
            bloom.intensity.Override(0.8f); bloom.threshold.Override(1.0f); bloom.scatter.Override(0.7f);
            if (!profile.TryGet(out Tonemapping tone)) tone = profile.Add<Tonemapping>(true);
            tone.mode.Override(TonemappingMode.ACES);
            if (!profile.TryGet(out ColorAdjustments ca)) ca = profile.Add<ColorAdjustments>(true);
            ca.postExposure.Override(0.2f); ca.saturation.Override(10f);
            EditorUtility.SetDirty(profile);
            var vol = new GameObject("PostProcessing").AddComponent<Volume>();
            vol.isGlobal = true; vol.sharedProfile = profile;
        }

        // ---------- textures for the greybox map ----------
        const string PH = Root + "/ThirdParty/PolyHaven/Textures";
        const string Facades = Root + "/Art/Environment/Facades";

        /// <summary>Material name from Blender -> (albedo, normal, metres covered by one texture tile, smoothness).</summary>
        internal static (string albedo, string normal, Vector2 size, float smooth)? MapMaterialFor(string gltfName)
        {
            string n = gltfName.Replace(" (Instance)", "");
            (string, string, Vector2, float) PolyHaven(string id, float metres, float smooth) =>
                ($"{PH}/{id}/{id}_diff_2k.jpg", $"{PH}/{id}/{id}_nor_gl_2k.jpg", new Vector2(metres, metres), smooth);
            int Index(string prefix) => int.TryParse(n.Substring(prefix.Length).Split(' ', '.', '_')[0], out int i) ? i : 0;

            string[] oldStyles = { "OldCairo_Ochre", "OldCairo_Beige", "OldCairo_RedBrick", "OldCairo_Pink", "OldCairo_PaleBlue" };
            string[] dtStyles = { "Downtown_Cream", "Downtown_Ochre", "Downtown_GreyStone", "Downtown_White" };
            string[] modernStyles = { "Modern_Glass", "Modern_Apartment", "Modern_Commercial" };
            if (n.StartsWith("Bld_Old_"))
                return ($"{Facades}/Facade_{oldStyles[Index("Bld_Old_") % oldStyles.Length]}.png", (string)null, new Vector2(12f, 24f), 0.15f);
            if (n.StartsWith("Bld_Downtown_"))
                return ($"{Facades}/Facade_{dtStyles[Index("Bld_Downtown_") % dtStyles.Length]}.png", (string)null, new Vector2(12f, 24f), 0.2f);
            if (n.StartsWith("Bld_Modern_"))
            {
                int i = Index("Bld_Modern_") % modernStyles.Length;
                return ($"{Facades}/Facade_{modernStyles[i]}.png", (string)null, new Vector2(12f, 24f), i == 0 ? 0.75f : 0.25f);
            }
            if (n.StartsWith("Mosque_Dome")) return ((string)null, (string)null, new Vector2(1f, 1f), 0.5f);
            if (n.StartsWith("Park_Green")) return ((string)null, (string)null, new Vector2(1f, 1f), 0.05f);
            if (n.StartsWith("Roof_Concrete")) return PolyHaven("white_rough_plaster", 5f, 0.1f);   // sun-bleached sandy roofs (satellite)
            if (n.StartsWith("Bridge_Concrete")) return PolyHaven("white_rough_plaster", 4f, 0.2f);       // light sand concrete like the new flyovers
            if (n.StartsWith("Bridge_Frieze")) return ($"{Facades}/Bridge_Frieze.png", (string)null, new Vector2(2f, 1f), 0.25f);
            if (n.StartsWith("Ground_Sand")) return PolyHaven("dry_ground_01", 6f, 0.05f);
            if (n.StartsWith("Mosque_Stone")) return PolyHaven("sandstone_blocks_08", 3f, 0.15f);
            (string, string, Vector2, float)? Street(string id, float metres, float smooth) =>
                System.IO.File.Exists(System.IO.Path.Combine(Application.dataPath, $"_Project/Art/Environment/Street/{id}_Albedo.png"))
                    ? ($"{Root}/Art/Environment/Street/{id}_Albedo.png", $"{Root}/Art/Environment/Street/{id}_Normal.png", new Vector2(metres, metres), smooth)
                    : ((string, string, Vector2, float)?)null;
            if (n.StartsWith("Road_Asphalt_Desert")) return Street("Asphalt_Cairo_Dusty", 3.5f, 0.14f) ?? PolyHaven("asphalt_04", 5f, 0.3f);
            if (n.StartsWith("Road_Asphalt")) return Street("Asphalt_Cairo", 3.5f, 0.16f) ?? PolyHaven("asphalt_04", 5f, 0.3f);
            if (n.StartsWith("Road_Pedestrian")) return PolyHaven("patterned_cobblestone", 3f, 0.25f);
            if (n.StartsWith("Plaza_Stone")) return PolyHaven("marble_01", 2.4f, 0.3f);
            if (n.StartsWith("Road_Footway_Downtown")) return Street("Sidewalk_CementTiles", 3.2f, 0.14f) ?? PolyHaven("patterned_concrete_pavers", 2.5f, 0.25f);
            if (n.StartsWith("Road_Footway")) return Street("Sidewalk_Interlock", 3.2f, 0.14f) ?? PolyHaven("patterned_concrete_pavers", 2.5f, 0.25f);
            return null;   // domes, parks: keep the Blender colour
        }

        static void ApplyMapMaterials(GameObject map)
        {
            EnsureFolder(GenDir + "/Materials");
            var lit = Shader.Find("Universal Render Pipeline/Lit");
            if (lit == null) { Debug.LogWarning("[HoE Builder] URP Lit shader not found; map stays untextured."); return; }
            var cache = new Dictionary<string, Material>();
            int replaced = 0;
            foreach (var r in map.GetComponentsInChildren<Renderer>(true))
            {
                var mats = r.sharedMaterials;
                bool changed = false;
                for (int i = 0; i < mats.Length; i++)
                {
                    if (mats[i] == null) continue;
                    string key = mats[i].name;
                    // Downtown pavements are the classic grey cement tiles; the old city has interlock pavers
                    if (key.StartsWith("Road_Footway") && r.bounds.center.x < 0f) key = "Road_Footway_Downtown";
                    if (!cache.TryGetValue(key, out var m))
                    {
                        var spec = MapMaterialFor(key);
                        m = spec.HasValue ? MakeLitMaterial(lit, key, spec.Value) : null;
                        cache[key] = m;
                    }
                    if (m != null) { mats[i] = m; changed = true; replaced++; }
                }
                if (changed) r.sharedMaterials = mats;
            }
            Debug.Log($"[HoE Builder] Map textured: {replaced} material slots replaced ({cache.Count(kv => kv.Value != null)} materials).");
        }

        internal static Material MakeLitMaterial(Shader lit, string name, (string albedo, string normal, Vector2 size, float smooth) s)
        {
            string path = $"{GenDir}/Materials/Map_{name}.mat";
            var mat = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (mat == null) { mat = new Material(lit); mat = Persist(mat, path); }
            mat.shader = lit;
            var albedo = s.albedo != null ? LoadTexture(s.albedo, false) : null;
            if (albedo != null) mat.SetTexture("_BaseMap", albedo);
            bool streetTex = s.albedo != null && s.albedo.Contains("/Environment/Street/");
            mat.SetColor("_BaseColor", albedo != null ? (streetTex ? Color.white : name.StartsWith("Roof_Concrete") ? new Color(1f, 0.9f, 0.76f)
                                                     : name.StartsWith("Road_Asphalt") || name.StartsWith("Outer_Streets") ? new Color(0.62f, 0.62f, 0.64f)
                                                     : name.StartsWith("Bridge_Concrete") ? new Color(1f, 0.87f, 0.68f) : Color.white)
                : name.StartsWith("Mosque_Dome") ? new Color(0.32f, 0.55f, 0.45f)      // green-copper domes
                : name.StartsWith("Park_Green") ? new Color(0.22f, 0.4f, 0.18f) : Color.white);
            mat.SetTextureScale("_BaseMap", new Vector2(1f / s.size.x, 1f / s.size.y));
            mat.SetFloat("_Smoothness", s.smooth);
            if (streetTex && albedo != null)
            {
                // the street textures carry per-pixel smoothness in alpha: oil stains and polished wheel tracks shine
                mat.SetFloat("_SmoothnessTextureChannel", 1f);
                mat.EnableKeyword("_SMOOTHNESS_TEXTURE_ALBEDO_CHANNEL_A");
                mat.SetFloat("_Smoothness", 1f);
            }
            else { mat.SetFloat("_SmoothnessTextureChannel", 0f); mat.DisableKeyword("_SMOOTHNESS_TEXTURE_ALBEDO_CHANNEL_A"); }
            var normal = s.normal != null ? LoadTexture(s.normal, true) : null;
            if (normal != null) { mat.SetTexture("_BumpMap", normal); mat.SetFloat("_BumpScale", 1f); mat.EnableKeyword("_NORMALMAP"); }
            else mat.DisableKeyword("_NORMALMAP");
            EditorUtility.SetDirty(mat);
            return mat;
        }

        static Texture2D LoadTexture(string path, bool isNormal)
        {
            if (AssetImporter.GetAtPath(path) is TextureImporter ti)
            {
                bool dirty = false;
                if (isNormal && ti.textureType != TextureImporterType.NormalMap) { ti.textureType = TextureImporterType.NormalMap; dirty = true; }
                if (ti.wrapMode != TextureWrapMode.Repeat) { ti.wrapMode = TextureWrapMode.Repeat; dirty = true; }
                if (ti.anisoLevel < 4) { ti.anisoLevel = 4; dirty = true; }   // sharper at grazing angles (walls along streets)
                if (dirty) ti.SaveAndReimport();
            }
            var t = AssetDatabase.LoadAssetAtPath<Texture2D>(path);
            if (t == null) Debug.LogWarning("[HoE Builder] Texture not found: " + path);
            return t;
        }

        /// <summary>The map tiles are named Bld_*_{tileX}_{tileY} from Blender (tile 0,0 = north-east of origin).
        /// Rotate the map if the importer flipped the axes so east stays +X and north stays +Z.</summary>
        static void FixMapOrientation(GameObject map)
        {
            int agreeX = 0, flipX = 0, agreeZ = 0, flipZ = 0;
            foreach (var r in map.GetComponentsInChildren<Renderer>(true))
            {
                var parts = r.gameObject.name.Split('_');
                if (parts.Length < 4 || parts[0] != "Bld") continue;
                if (!int.TryParse(parts[parts.Length - 2], out int tx) || !int.TryParse(parts[parts.Length - 1], out int ty)) continue;
                if (tx == 0 || tx == -1 || ty == 0 || ty == -1) continue; // near the origin: ambiguous
                var c = r.bounds.center;
                if (Mathf.Sign(c.x) == Mathf.Sign(tx + 0.5f)) agreeX++; else flipX++;
                if (Mathf.Sign(c.z) == Mathf.Sign(ty + 0.5f)) agreeZ++; else flipZ++;
            }
            bool fx = flipX > agreeX, fz = flipZ > agreeZ;
            if (fx && fz) map.transform.rotation = Quaternion.Euler(0f, 180f, 0f);
            else if (fx || fz) Debug.LogWarning($"[HoE Builder] Map looks mirrored on one axis (x flipped={fx}, z flipped={fz}); check orientation.");
            Debug.Log($"[HoE Builder] Map orientation check: x {agreeX}/{flipX}, z {agreeZ}/{flipZ} -> {(fx && fz ? "rotated 180°" : "as imported")}");
        }

        /// <summary>Street-level point near (x,z) that is open to the sky (not inside a building).</summary>
        internal static Vector3 Ground(Vector2 xz)
        {
            for (float radius = 0f; radius <= 60f; radius += 3f)
            {
                int steps = radius == 0f ? 1 : Mathf.CeilToInt(radius * 0.8f);
                for (int i = 0; i < steps; i++)
                {
                    float a = i * Mathf.PI * 2f / steps;
                    var p = new Vector3(xz.x + Mathf.Cos(a) * radius, 600f, xz.y + Mathf.Sin(a) * radius);
                    if (Physics.Raycast(p, Vector3.down, out RaycastHit hit, 1200f, ~0, QueryTriggerInteraction.Ignore) && hit.point.y < 1.5f)
                        return hit.point;
                }
            }
            return new Vector3(xz.x, 0.5f, xz.y);
        }

        internal static Transform Marker(string name, Vector3 pos)
        {
            var t = new GameObject(name).transform; t.position = pos; return t;
        }

        internal static GameObject InstantiateAsset(string path, string name)
        {
            var asset = AssetDatabase.LoadAssetAtPath<GameObject>(path);
            if (asset == null) return null;
            var go = PrefabUtility.InstantiatePrefab(asset) as GameObject;
            if (go == null) go = Object.Instantiate(asset);
            go.name = name;
            if (path.Contains("/Vehicles/")) StripDisplayPlate(go, System.IO.Path.GetFileNameWithoutExtension(path));
            return go;
        }

        // source mesh -> its plate-free copy (null: nothing to cut), with the vertex count and bounds it was made from, so a
        // re-imported model (Unity keeps the same Mesh object) is cut again instead of getting the old copy
        static readonly Dictionary<Mesh, (int verts, Bounds b, Mesh clean)> Unplated = new Dictionary<Mesh, (int, Bounds, Mesh)>();

        /// <summary>
        /// Some downloaded vehicle models stand on a flat display plate built into the same mesh (the old scooter has a white
        /// one): it sits exactly at street level and flickers against the road. Cut away the large flat triangles in the
        /// bottom few centimetres (tyres touch the ground with small triangles and stay); the cleaned mesh is saved once.
        /// </summary>
        static void StripDisplayPlate(GameObject go, string model)
        {
            foreach (var mf in go.GetComponentsInChildren<MeshFilter>(true))
            {
                var src = mf.sharedMesh;
                if (src == null) continue;
                var b = src.bounds;
                if (Unplated.TryGetValue(src, out var done) && done.verts == src.vertexCount && done.b == b)
                { if (done.clean) mf.sharedMesh = done.clean; continue; }
                float slab = Mathf.Max(0.02f, b.size.y * 0.045f), big = Mathf.Max(b.size.x, b.size.z) * 0.12f;
                Vector3[] verts;
                try { verts = src.vertices; } catch { Unplated[src] = (src.vertexCount, b, null); continue; }      // mesh data not readable
                bool any = false;
                var clean = Object.Instantiate(src);
                clean.name = src.name + "_noplate";
                for (int sm = 0; sm < src.subMeshCount; sm++)
                {
                    var tris = src.GetTriangles(sm);
                    var keep = new List<int>(tris.Length);
                    for (int i = 0; i + 2 < tris.Length; i += 3)
                    {
                        Vector3 a = verts[tris[i]], c = verts[tris[i + 1]], d = verts[tris[i + 2]];
                        bool low = a.y < b.min.y + slab && c.y < b.min.y + slab && d.y < b.min.y + slab;
                        float span = Mathf.Max(Vector3.Distance(new Vector3(a.x, 0f, a.z), new Vector3(c.x, 0f, c.z)),
                                               Mathf.Max(Vector3.Distance(new Vector3(c.x, 0f, c.z), new Vector3(d.x, 0f, d.z)),
                                                         Vector3.Distance(new Vector3(d.x, 0f, d.z), new Vector3(a.x, 0f, a.z))));
                        if (low && span > big) { any = true; continue; }
                        keep.Add(tris[i]); keep.Add(tris[i + 1]); keep.Add(tris[i + 2]);
                    }
                    clean.SetTriangles(keep, sm);
                }
                if (!any) { Object.DestroyImmediate(clean); Unplated[src] = (src.vertexCount, b, null); continue; }
                clean.RecalculateBounds();
                // named after the model as well: two downloads can both call their mesh "Object_0" (the taxi and the old
                // scooter did), and one saved file would then give both vehicles the same shape
                clean = SaveMesh(clean, $"{model}_{src.name}_noplate");
                Unplated[src] = (src.vertexCount, b, clean);
                mf.sharedMesh = clean;
                Debug.Log($"[HoE Builder] Removed a display plate under {go.name} ({src.name}).");
            }
        }

        internal static Bounds RendererBounds(GameObject go)
        {
            var rs = go.GetComponentsInChildren<Renderer>(true);
            if (rs.Length == 0) return new Bounds(go.transform.position, Vector3.one);
            var b = rs[0].bounds; foreach (var r in rs) b.Encapsulate(r.bounds); return b;
        }

        internal static void FitHeight(GameObject go, float height)
        {
            float h = RendererBounds(go).size.y;
            if (h > 0.01f) go.transform.localScale *= height / h;
        }

        internal static void FitLength(GameObject go, float length)
        {
            var s = RendererBounds(go).size;
            float l = Mathf.Max(s.x, s.z);
            if (l > 0.01f) go.transform.localScale *= length / l;
        }

        internal static void Set(Object target, string field, Object value)
        {
            var so = new SerializedObject(target);
            var p = so.FindProperty(field);
            if (p == null) { Debug.LogWarning($"[HoE Builder] Field {field} not found on {target.GetType().Name}"); return; }
            p.objectReferenceValue = value; so.ApplyModifiedPropertiesWithoutUndo();
        }

        internal static void Set(Object target, string field, Object[] values)
        {
            var so = new SerializedObject(target);
            var p = so.FindProperty(field);
            if (p == null || !p.isArray) { Debug.LogWarning($"[HoE Builder] Array {field} not found on {target.GetType().Name}"); return; }
            p.arraySize = values.Length;
            for (int i = 0; i < values.Length; i++) p.GetArrayElementAtIndex(i).objectReferenceValue = values[i];
            so.ApplyModifiedPropertiesWithoutUndo();
        }

        internal static void EnsureFolder(string path)
        {
            if (AssetDatabase.IsValidFolder(path)) return;
            string parent = System.IO.Path.GetDirectoryName(path).Replace('\\', '/');
            EnsureFolder(parent);
            AssetDatabase.CreateFolder(parent, System.IO.Path.GetFileName(path));
        }
    }
}
