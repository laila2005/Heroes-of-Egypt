using System.Collections;
using HeroesOfEgypt.Core;
using HeroesOfEgypt.Story;
using HeroesOfEgypt.World;
using UnityEngine;

namespace HeroesOfEgypt.Missions
{
    /// <summary>
    /// KHAMASEEN RESCUE (إنقاذ في الخماسين) - 3 Ramadan, Saturday 20 February 2027, about 21:00, the Cairo-Ismailia Desert
    /// Road. A khamaseen sandstorm at night: a microbus broke down about 3 km towards Ismailia and its passengers are
    /// stranded in the sand. From the Chillout fuel station the heroes take the Civil Defence rescue van, find the microbus
    /// (its hazard lights blink in the dust), weave past stalled cars and concrete barriers, help the three passengers aboard
    /// one by one (Interact, with the van close by) and drive them back to the station before the clock runs out.
    /// The storm thickens the fog for this level only (restored when the story leaves it). Stars by time.
    /// </summary>
    [DefaultExecutionOrder(200)]          // after the WeatherSystem (100): the storm fog wins
    public class KhamaseenRescueMission : StoryMission
    {
        [Header("Vehicles and places")]
        public DrivableCar vehicle;
        [Tooltip("Where the rescue van waits at the start (by the fuel station).")]
        public Transform vehicleSpot;
        [Tooltip("The fuel station: bring the passengers back here.")]
        public Transform safePoint;
        public string safeName = "the Chillout station";
        public Transform microbus;
        public string driverName = "Amm Saeed (microbus driver)";

        [Header("Passengers (Interact to help them aboard)")]
        public StoryInteractable[] passengers;
        public string[] passengerNames;
        [TextArea] public string[] passengerLines;
        [Tooltip("The van must be this close to the microbus to help someone aboard (metres).")]
        public float boardDistance = 22f;

        [Header("On the way")]
        [Tooltip("An optional good deed on the way: someone by a stalled car (Interact).")]
        public StoryInteractable sideHelper;
        public string sideName = "Amm Reda (taxi driver)";
        public int sideBonus = 40;
        [Tooltip("Camels across the road: slow down or sound the horn.")]
        public CamelCrossing camels;
        [Tooltip("Seconds between storm gusts while the van drives (random in this range).")]
        public Vector2 gustEvery = new Vector2(14f, 24f);
        [Tooltip("How hard a gust shoves the van sideways (m/s).")]
        public float gustStrength = 3.2f;

        [Header("Time")]
        [Tooltip("Real minutes from leaving the station until the passengers must be back.")]
        public float minutes = 8f;

        [Header("The storm")]
        public Weather weather = Weather.Khamaseen;
        [Tooltip("Fog for this level: no further than this (metres) - a thick night sandstorm.")]
        public float stormFogStart = 5f;
        public float stormFogEnd = 240f;
        public Color stormFogColor = new Color(0.33f, 0.25f, 0.16f);
        [Tooltip("Lights that only shine during the level (the van's headlights and roof lights, the hazard lights).")]
        public Light[] levelLights;
        public SirenLights[] blinkers;

        Vector3[] _passengerHome; Quaternion[] _passengerRot;
        bool[] _aboard;
        int _count;
        float _left;
        bool _running, _storm, _warned;
        bool _sideDone, _sideCalled, _saidNear;
        float _nextGust, _gustAt, _sandWall;
        int _gustSide, _chat;
        bool _savedFog, _fogWas; float _fogStartWas, _fogEndWas; Color _fogColorWas; FogMode _fogModeWas;
        readonly WeatherHold _weather = new WeatherHold();

        protected override bool Urgent => true;

        void Reset()
        {
            missionId = "khamaseen_rescue"; title = "Khamaseen Rescue"; titleArabic = "إنقاذ في الخماسين";
            briefing = "A microbus broke down in a sandstorm on the Cairo-Ismailia road: reach it and bring the passengers to safety.";
            district = "Cairo-Ismailia Road"; reputationReward = 140;
            twoStarSeconds = 420f; threeStarSeconds = 330f;
        }

        void Awake()
        {
            int n = passengers != null ? passengers.Length : 0;
            _passengerHome = new Vector3[n]; _passengerRot = new Quaternion[n]; _aboard = new bool[n];
            for (int i = 0; i < n; i++)
                if (passengers[i]) { _passengerHome[i] = passengers[i].transform.position; _passengerRot[i] = passengers[i].transform.rotation; }
        }

        string NameOf(int i) => passengerNames != null && i < passengerNames.Length && !string.IsNullOrEmpty(passengerNames[i]) ? passengerNames[i] : "the passenger";
        bool VanClose => vehicle != null && microbus != null && StoryHeroes.Flat(vehicle.transform.position, microbus.position) <= boardDistance;
        static string Km(float metres) => metres >= 1000f ? $"{metres / 1000f:0.0} km" : $"{Mathf.RoundToInt(metres / 10f) * 10} m";
        string TimeLeft => StoryLevels.Clock(Mathf.Max(1f, _left)) + " left";

        public override void ResetScene()
        {
            _running = false; _warned = false; _count = 0;
            _sideDone = false; _sideCalled = false; _saidNear = false; _gustAt = 0f; _sandWall = 0f; _chat = 0;
            if (sideHelper) { sideHelper.ResetUses(); sideHelper.usable = false; }
            if (camels) camels.ResetHerd();
            int n = passengers != null ? passengers.Length : 0;
            if (_aboard == null || _aboard.Length != n) Awake();
            for (int i = 0; i < n; i++)
            {
                _aboard[i] = false;
                var p = passengers[i];
                if (p == null) continue;
                p.gameObject.SetActive(true);
                p.transform.SetPositionAndRotation(_passengerHome[i], _passengerRot[i]);
                p.ResetUses(); p.usable = false;
            }
            ParkVehicle(vehicle, vehicleSpot);
            _weather.Set(weather);
            StartStorm(true);
        }

        public override void OnChapterExit()
        {
            if (RestartingThisLevel) return;
            StartStorm(false);
            _weather.Restore();
        }

        void OnDisable() { StartStorm(false, false); ClipCameras(false); }

        // ---------------- the night sandstorm: thicker fog than the weather's own khamaseen ----------------

        GameObject _highway;

        /// <summary>The road is closed to traffic while the storm blows (the police close the desert road in a khamaseen).</summary>
        void SetHighwayTraffic(bool on)
        {
            if (_highway == null) _highway = GameObject.Find("Traffic_DesertRoad");
            if (_highway != null && _highway.activeSelf != on) _highway.SetActive(on);
        }

        void StartStorm(bool on, bool traffic = true)
        {
            if (traffic) SetHighwayTraffic(!on);
            if (on == _storm) { SetLevelLights(on); return; }
            _storm = on;
            if (on && !_savedFog)
            {
                _savedFog = true;
                _fogWas = RenderSettings.fog; _fogModeWas = RenderSettings.fogMode;
                _fogStartWas = RenderSettings.fogStartDistance; _fogEndWas = RenderSettings.fogEndDistance; _fogColorWas = RenderSettings.fogColor;
            }
            else if (!on && _savedFog)
            {
                // the WeatherSystem sets the fog again every frame; without one, put back what was there
                _savedFog = false;
                RenderSettings.fog = _fogWas; RenderSettings.fogMode = _fogModeWas;
                RenderSettings.fogStartDistance = _fogStartWas; RenderSettings.fogEndDistance = _fogEndWas; RenderSettings.fogColor = _fogColorWas;
            }
            SetLevelLights(on);
        }

        void SetLevelLights(bool on)
        {
            if (levelLights != null) foreach (var l in levelLights) if (l) l.enabled = on;
            if (blinkers != null) foreach (var b in blinkers) if (b) b.on = on;
        }

        readonly System.Collections.Generic.Dictionary<Camera, float> _farWas = new System.Collections.Generic.Dictionary<Camera, float>();

        /// <summary>In the storm the cameras draw only as far as the sand lets anyone see.</summary>
        void ClipCameras(bool on)
        {
            if (!on)
            {
                foreach (var kv in _farWas) if (kv.Key) kv.Key.farClipPlane = kv.Value;
                _farWas.Clear();
                return;
            }
            float far = stormFogEnd + 80f;
            foreach (var cam in Camera.allCameras)
            {
                if (!cam || cam.orthographic || cam.farClipPlane <= far) continue;
                if (!_farWas.ContainsKey(cam)) _farWas[cam] = cam.farClipPlane;
                cam.farClipPlane = far;
            }
        }

        void LateUpdate()
        {
            if (!_storm) { if (_farWas.Count > 0) ClipCameras(false); return; }
            ClipCameras(true);
            RenderSettings.fog = true;
            RenderSettings.fogMode = FogMode.Linear;
            RenderSettings.fogStartDistance = Mathf.Min(RenderSettings.fogStartDistance, stormFogStart);
            RenderSettings.fogEndDistance = Mathf.Min(RenderSettings.fogEndDistance, stormFogEnd * (1f - 0.5f * _sandWall));   // a gust: a wall of sand
            RenderSettings.fogColor = Color.Lerp(RenderSettings.fogColor, stormFogColor, 0.75f);
        }

        // ---------------- the rescue ----------------

        protected override IEnumerator Run()
        {
            if (vehicle == null || microbus == null || safePoint == null)
            {
                SetStep("The desert road is not in this scene"); yield return Wait(2f); yield break;
            }

            // 1) the radio call at the fuel station
            SetStep("Get in the Civil Defence rescue van", vehicle.transform);
            yield return Say("Civil Defence (radio)", "Unit 7: a microbus broke down about 2 km towards Ismailia, in the middle of the khamaseen. Three passengers are stranded in the sand. Bring them back to the station!", 6f);
            yield return Say(Nour, StoryHeroes.NourPlaying ? "I can't see past the bonnet... Slowly, Zain. Watch for hazard lights."
                                                          : "Zain, the radio says visibility is under 300 metres. Slowly - and call me when they're safe!", 4f);

            // 2) the clock starts: find the microbus
            _left = minutes * 60f; _running = true; _count = 0;
            if (sideHelper) { sideHelper.ResetUses(); sideHelper.usable = true; }
            _nextGust = Time.time + 12f;
            StoryEvents.Toast($"Bring the passengers back within {Mathf.RoundToInt(minutes)} minutes");
            SetStep("Find the broken-down microbus towards Ismailia", microbus);
            while (!VanClose && !StoryHeroes.AnyWithin(microbus.position, 14f))
            {
                if (TimeUp()) yield break;
                float dm = StoryHeroes.Flat(vehicle.transform.position, microbus.position);
                if (!_saidNear && dm < 700f) { _saidNear = true; StoryEvents.Subtitle("Civil Defence (radio)", "Unit 7, Amm Saeed lit a red flare behind the microbus. Look for it on the right.", 5f); }
                SetStepText($"{TimeLeft}: find the broken-down microbus, {Km(dm)} towards Ismailia");
                yield return null;
            }
            StoryEvents.Subtitle(driverName, "Al-hamdu lillah, you came! The engine choked on the sand. Take them - I'll wait here with the hazard lights for the tow truck.", 5f);

            // 3) help the passengers aboard, one by one, with the van close by
            int n = passengers != null ? passengers.Length : 0;
            for (int i = 0; i < n; i++) if (passengers[i]) { passengers[i].ResetUses(); passengers[i].usable = true; }
            SetStep("Help the passengers into the van", n > 0 && passengers[0] ? passengers[0].transform : microbus);
            while (_count < n)
            {
                if (TimeUp()) yield break;
                Transform next = null;
                for (int i = 0; i < n; i++)
                {
                    var p = passengers[i];
                    if (p == null || _aboard[i]) continue;
                    if (next == null) next = p.transform;
                    p.prompt = VanClose ? $"Help {NameOf(i)} into the van" : $"{NameOf(i)}: bring the van closer first";
                    if (p.UseCount == 0) continue;
                    p.ResetUses();
                    if (!VanClose) { StoryEvents.Toast("Bring the van closer first - nobody can walk far in this storm"); continue; }
                    _aboard[i] = true; _count++;
                    p.usable = false;
                    p.gameObject.SetActive(false);
                    string line = passengerLines != null && i < passengerLines.Length ? passengerLines[i] : "Shokran ya ibni, Allah yekhallik!";
                    if (!string.IsNullOrEmpty(line)) StoryEvents.Subtitle(NameOf(i), line, 4f);
                    StoryEvents.Toast($"{NameOf(i)} is aboard ({_count}/{n})");
                }
                SetStep($"{TimeLeft}: help the passengers into the van ({_count}/{n})" + (VanClose ? "" : " - bring the van close to the microbus"),
                        VanClose ? next : vehicle.transform);
                yield return null;
            }

            // 4) back to the fuel station
            SetStep("Drive the passengers back to " + safeName, safePoint);
            StoryEvents.Toast("Turn round at the gap in the median just ahead - follow the trail back");
            float back0 = Mathf.Max(1f, StoryHeroes.Flat(vehicle.transform.position, safePoint.position));
            while (!(StoryHeroes.Flat(vehicle.transform.position, safePoint.position) < 25f && Mathf.Abs(vehicle.Speed) < 3f))
            {
                if (TimeUp()) yield break;
                // the passengers talk on the way back
                float p = 1f - StoryHeroes.Flat(vehicle.transform.position, safePoint.position) / back0;
                if (_chat == 0 && p > 0.12f) { _chat = 1; StartCoroutine(Chat(NameOf(1), "Is it always like this out here at night?", DriverName, "Only when the khamaseen blows. Hold on tight, ya Karim!")); }
                else if (_chat == 1 && p > 0.5f) { _chat = 2; StartCoroutine(Chat(NameOf(2), "In 1987 a storm like this closed the road for two days. You young people are braver than we were.", null, null)); }
                else if (_chat == 2 && p > 0.86f) { _chat = 3; StartCoroutine(Chat(NameOf(0), "I can see the station lights! Al-hamdu lillah!", null, null)); }
                string where = vehicle.Driver == null ? "get in the van and drive" : "drive";
                SetStepText($"{TimeLeft}: {where} the passengers back to {safeName}, {Km(StoryHeroes.Flat(vehicle.transform.position, safePoint.position))}");
                yield return null;
            }
            _running = false;
            SetStep("Safe at " + safeName, null);
            yield return Say(n > 0 ? NameOf(0) : "Passenger", "Al-hamdu lillah! I thought we'd spend the night in the sand. Ramadan Kareem, ya abtal!", 4.5f);
        }

        string DriverName => vehicle && vehicle.Driver && vehicle.Driver.name.Contains("Nour") ? Nour : "Zain";

        IEnumerator Chat(string a, string lineA, string b, string lineB)
        {
            StoryEvents.Subtitle(a, lineA, 4.5f);
            if (b == null) yield break;
            yield return new WaitForSeconds(4.6f);
            if (_running) StoryEvents.Subtitle(b, lineB, 4f);
        }

        IEnumerator SideTalk(Players.HeroController hero)
        {
            string me = hero != null && hero.name.Contains("Nour") ? Nour : "Zain";
            StoryEvents.Subtitle(sideName, "The sand choked my engine, and we drank the last of our water at Iftar. Mariam is frightened...", 4.5f);
            yield return new WaitForSeconds(4.6f);
            StoryEvents.Subtitle(me, "Here - water and dates for you both. Keep the hazards on and stay in the car: the tow truck is right behind us.", 5f);
            yield return new WaitForSeconds(5.1f);
            StoryEvents.Toast($"Good deed: {sideName} and Mariam are safe until the tow truck comes (+{sideBonus})");
        }

        void Update()
        {
            if (!_running || vehicle == null) return;
            // the good deed on the way (optional)
            if (sideHelper && !_sideDone)
            {
                if (!_sideCalled && StoryHeroes.Flat(vehicle.transform.position, sideHelper.transform.position) < 140f)
                {
                    _sideCalled = true;
                    StoryEvents.Subtitle(sideName, "Ya basha! Over here, please - my daughter is with me!", 4f);
                    StoryEvents.Toast("Optional: stop and check on the taxi driver (bonus)");
                }
                if (sideHelper.UseCount > 0)
                {
                    _sideDone = true; sideHelper.usable = false;
                    AddBonus(sideBonus);
                    StartCoroutine(SideTalk(sideHelper.LastHero));
                }
            }
            // storm gusts while the van drives (not while pulling up at either end): a warning, then a shove sideways
            bool cruising = vehicle.Driver != null && vehicle.SpeedKmh > 25f
                            && StoryHeroes.Flat(vehicle.transform.position, microbus.position) > 70f
                            && StoryHeroes.Flat(vehicle.transform.position, safePoint.position) > 70f;
            if (_gustAt > 0f && Time.time >= _gustAt)
            {
                _gustAt = 0f;
                if (vehicle.Driver != null)
                {
                    var h = vehicle.Heading; h.y = 0f; h.Normalize();
                    vehicle.Push(new Vector3(h.z, 0f, -h.x) * _gustSide * gustStrength);
                    _sandWall = 1f;
                }
            }
            else if (_gustAt <= 0f && cruising && Time.time >= _nextGust)
            {
                _gustSide = Random.value < 0.5f ? -1 : 1;
                _gustAt = Time.time + 1.3f;
                _nextGust = Time.time + Random.Range(gustEvery.x, gustEvery.y);
                StoryEvents.Toast(_gustSide > 0 ? "A gust from the left - hold the wheel!" : "A gust from the right - hold the wheel!");
            }
            _sandWall = Mathf.MoveTowards(_sandWall, 0f, Time.deltaTime / 2.5f);
        }

        /// <summary>Count the clock down; at zero the level fails (true = stop).</summary>
        bool TimeUp()
        {
            _left -= Time.deltaTime;
            if (_left < 60f && !_warned) { _warned = true; StoryEvents.Toast("One minute left - the storm is getting worse!"); }
            if (_left > 0f) return false;
            _running = false;
            Fail("The storm closed in before everyone was safe - try again!");
            return true;
        }

        protected override void OnVehicleWrecked(DrivableCar car)
        {
            if (car != vehicle) return;
            Fail("The rescue van broke down in the storm - the families are still waiting. Drive carefully and try again!");
        }

        protected override void OnStop()
        {
            _running = false;
            if (passengers != null) foreach (var p in passengers) if (p) p.usable = false;
            if (sideHelper) sideHelper.usable = false;
        }

        public override IEnumerator Outro()
        {
            if (_sideDone) yield return Say("Civil Defence (radio)", "Unit 7, the tow truck also picked up a taxi driver and his little girl - he says a rescue van stopped and gave them water. Well done.", 5f);
            yield return Say("Civil Defence (radio)", "Unit 7, the tow truck has reached the microbus. Good work out there in the khamaseen.", 4.5f);
            yield return Say("Zain", "Three people home for Suhoor instead of stuck in a sandstorm. That's a good night.", 4f);
            yield return Say(Nour, "Tomorrow: the air ambulance training at the hospital helipad. You promised to let me fly!", 4f);
            yield return Wait(1f);
        }
    }
}
