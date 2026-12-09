using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.LowLevel;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace HeroesOfEgypt.EditorTools
{
    /// <summary>
    /// Lets the development assistant check the game visually without anyone clicking: it watches
    /// G:/GTA Egypt/Captures/request.json, optionally rebuilds the scene, optionally enters Play mode for a few seconds
    /// (so crowds and traffic are running), renders the requested camera shots to PNG files in the same folder, writes
    /// the errors seen in the Console to &lt;id&gt;_log.txt, and leaves Play mode again. Does nothing when no request exists.
    /// Menu: Heroes of Egypt/Capture Bridge/Run Pending Request (to trigger it by hand).
    /// </summary>
    [InitializeOnLoad]
    public static class CaptureBridge
    {
        [Serializable] public class Shot
        {
            public string name = "shot";
            public float[] pos;           // world position (or offset from the hero if follow is set)
            public float[] look;          // world point to look at (or offset from the hero)
            public float fov = 60f;
            public string follow = "";    // "Zain" / "Nour": relative to that hero (Play mode); "HeroCamera": the hero's own camera
            public string target = "";    // or the name of a scene object: pos / look are offsets from it
            public bool local;            // with follow / target: pos and look are in its own frame (x right, y up, z forward)
        }
        /// <summary>A scripted input step in Play mode: real keyboard / mouse state fed to the Input System
        /// (the keyboard is Zain's device), so movement, sitting and driving are tested end to end.</summary>
        /// <summary>A video clip for the trailer: a free camera moving from one pose to another (each pose like a Shot: world,
        /// or relative to a hero / object, follow "ZainCar" = the car Zain sits in), Zain's own camera, or the Game view with the HUD.</summary>
        [Serializable] public class Rec
        {
            public string name = "";     // folder name; empty = no clip (JsonUtility always makes this object)
            public float seconds;
            public int fps = 30;
            public bool hud;              // the Game view with the HUD
            public bool heroCam;          // Zain's own camera without the HUD
            public Shot from, to;         // free camera from -> to (to without pos = stays at from; with follow it tracks)
            public float orbit;           // degrees to swing around the look point over the clip
            public float fovTo = -1f;     // zoom to this field of view by the end
            public bool linear;           // no ease in/out
            public bool rise;             // a climb: height changes evenly on a log scale and the pan follows it
            public float padAt = -1f;     // plug the virtual gamepad in this many seconds into the clip: Nour joins on camera
        }

        [Serializable] public class Step
        {
            public float at;              // seconds after Play mode started
            public string hold = null;    // keys held from now on, e.g. "W,LeftShift" ("" = release all; null = unchanged)
            public string follow;         // "on": an autopilot plays like a person following the HUD objective (walk / drive / fly, E at the goal); "off" stops it
            public string level;          // start this story level (StoryChapter name, e.g. "AirAmbulance"); the save is restored after
            public float heliTo = -1f;    // piloting a helicopter: hover this many metres above the current objective
            public bool faceObjective;    // turn Zain and his camera along the walking route to the current objective
            public float pitch = -999f;   // with faceObjective: camera pitch in degrees (e.g. 45 to look down at the route)
            public string press = "";     // keys tapped once, e.g. "E"
            public float[] mouse;         // mouse delta per frame from now on [dx, dy] (null = unchanged)
            public string shot = "";      // capture the hero's own camera to <id>_<shot>.png
            public Shot[] cams;           // free-camera shots right now (no HUD) -> <id>_<name>.png each
            public bool log = true;       // write every hero's state to the log
            public string note = "";
            public string teleport = "";  // test aid: "car:<display name>" (beside its driver door), "seat" (nearest free seat), "x,y,z"
            public string teleportNour = "";
            public string screen = "";    // a real screenshot of the Game view WITH the HUD -> <id>_<screen>.png
            public float hour = -1f;     // set the game clock (e.g. 13.5, 18.2, 22)
            public string weather = "";   // Clear, Hazy, Cloudy, Overcast, Rain, Khamaseen (instant)
            public string deed = "";      // test aid: offer this street deed now near Zain (Groceries, LostChild, Directions, Fruit, Dates)
            public string carTo = "";     // test aid: "<car display name>" -> move that car (and whoever is in it) next to the HUD objective
            public float carDamage;       // test aid: damage the car Zain is in (or last drove) by this much (100 = break it down)
            public float hurt;            // test aid: hurt Zain by this much
            public bool addPad;           // plug in a virtual gamepad: Nour joins as player 2, like with a real pad
            public float[] padStick;      // her left stick from now on [x, y]
            public string padPress = "";  // her buttons tapped once, e.g. "West" (Interact), "South" (Jump)
            public Rec rec;               // record a video clip (JPG frames) -> G:/GTA Egypt/Video/frames/<name>/
            public string talkTo = "";    // test aid: put Zain in front of this story character (name or display name) and open the chat
            public string chat = "";      // type this into the open chat letter by letter, then send it
            public float chatTimeout = 0f; // seconds every NPC chat waits for the dialogue server (the game's own is 12 s)
            public bool routeCheck;       // test aid: log how the route from Zain (or his car) to the objective is found, step by step
            public string routeGoal = ""; // with routeCheck: route to this scene object instead of the objective
            public bool useObjective;     // test aid: use the current objective (as pressing E beside it), wherever Zain is
            public float heroYaw = -999f; // video aid: turn both heroes and their cameras to this compass yaw (180 = toward -Z)
            public bool noCull;           // video aid: stop the DetailCuller and draw everything it hid (high shots)
            public bool noFog;            // video aid: fog off (shots from high above the city)
            public float zainPace = 0f;   // video aid: Zain's keyboard pace in m/s (2.2 = a stroll; the game's own is 4.5)
        }
        [Serializable] public class Request
        {
            public string id = "cap";
            public bool refresh;          // just re-import changed files / recompile scripts
            public bool resolve;          // re-read Packages/manifest.json (a module or package was added), then recompile
            public string[] find;         // object names (prefixes): write where they are (position, size of their renderers) to <id>_log.txt
            public string build = "";     // a folder: build the game for Windows there (GameBuilder), the report goes to <id>_log.txt
            public string[] lineup;       // asset paths: render each model to Captures/<id>_lineup/ (a temporary scene, nothing saved)
            public string[] reimport;     // asset paths: import again now and write every message the import logs to <id>_log.txt
            public bool rebuild;
            public bool menu;             // build the title-screen scene (MainMenu.unity), then reopen the world scene
            public string scene = "";     // "MainMenu": Play starts from this scene (the world scene is reopened afterwards)
            public string hero = "";      // "Nour" / "Zain": who player 1 plays in this test (the saved choice is put back after)
            public bool play;
            public float playSeconds = 8f;
            public float hour = -1f;      // set the game clock (Play mode)
            public int width = 1600, height = 900;
            public float[] probe;         // debug: [x0, z0, x1, z1, samples] -> log what a ray straight down hits along that line
            public float[] navpath;       // debug: [x0, z0, x1, z1, ...] -> the driving route between each pair: its corners, how
                                          // much runs on road / pavement, and every building or solid thing a leg passes through
            public Shot[] shots = new Shot[0];
            public Step[] steps = new Step[0];
        }

        static readonly string Dir = Path.GetFullPath(Path.Combine(Application.dataPath, "../../Captures"));
        static string RequestPath => Path.Combine(Dir, "request.json");
        const string PendingKey = "HoE_CaptureBridge_Pending", StartKey = "HoE_CaptureBridge_PlayStart", LogKey = "HoE_CaptureBridge_Log",
                     AskedKey = "HoE_CaptureBridge_PlayAsked", PendingSinceKey = "HoE_CaptureBridge_PendingSince",
                     ReturnSceneKey = "HoE_CaptureBridge_ReturnScene", HeroSaveKey = "HoE_CaptureBridge_HeroSave";
        static double _nextPoll, _lastTickReal;

        static CaptureBridge()
        {
            EditorApplication.update += Poll;
            EditorApplication.update += PlayTick;
            InputSystem.onBeforeUpdate += FeedInput;
            Application.logMessageReceived += OnLog;
            // level timing for play tests: one line whenever the story moves to another chapter
            Story.StoryProgress.ChapterChanged += c =>
            {
                if (EditorApplication.isPlaying) Debug.Log($"[HoE Test] chapter now {c} at game t={Time.time:0.0}s");
            };
            Story.StoryLevels.LevelCompleted += (c, stars, seconds, best) =>
                Debug.Log($"[HoE Test] LEVEL DONE {c}: {stars} star(s) in {seconds:0} s (game t={Time.time:0.0}s){(best ? ", new best" : "")}");
        }

        // ---------- scripted input (Play mode) ----------
        const string StepKey = "HoE_CaptureBridge_Step";
        static readonly HashSet<Key> _held = new HashSet<Key>();
        static readonly Dictionary<Key, int> _tap = new Dictionary<Key, int>();
        static Vector2 _mouse, _padStick;
        static Gamepad _pad;
        static float _padAtTime = -1f;   // game time at which a clip plugs the virtual gamepad in
        static readonly Dictionary<GamepadButton, int> _padTap = new Dictionary<GamepadButton, int>();
        static bool _feeding;
        static string _cachedJson; static Request _cached;
        static InputSettings.EditorInputBehaviorInPlayMode _prevEditorBehaviour;
        static InputSettings.BackgroundBehavior _prevBackground;

        static Request Pending()
        {
            string json = SessionState.GetString(PendingKey, "");
            if (string.IsNullOrEmpty(json)) return null;
            if (json != _cachedJson) { _cachedJson = json; _cached = JsonUtility.FromJson<Request>(json); }
            return _cached;
        }

        static void PlayTick()
        {
            if (!EditorApplication.isPlaying) return;
            var req = Pending();
            if (req == null || req.steps == null || req.steps.Length == 0) return;
            double start = SessionState.GetFloat(StartKey, 0f);
            if (start <= 0) return;
            double nowReal = EditorApplication.timeSinceStartup;
            if (Core.FrameRecorder.Active && _lastTickReal > 0)
            {
                // recording runs the game at a fixed step, slower than real time: the step clock waits for it
                start += nowReal - _lastTickReal;
                SessionState.SetFloat(StartKey, (float)start);
            }
            _lastTickReal = nowReal;
            if (_padAtTime > 0f && Time.time >= _padAtTime)
            {
                _padAtTime = -1f;
                if (_pad == null) { _pad = InputSystem.AddDevice<Gamepad>("HoE_TestPad"); Debug.Log($"[HoE Test] virtual gamepad plugged in during the clip (game t={Time.time:0.0}s)"); }
            }
            if (!_feeding)
            {
                _feeding = true;
                _prevEditorBehaviour = InputSystem.settings.editorInputBehaviorInPlayMode;
                _prevBackground = InputSystem.settings.backgroundBehavior;
                InputSystem.settings.editorInputBehaviorInPlayMode = InputSettings.EditorInputBehaviorInPlayMode.AllDeviceInputAlwaysGoesToGameView;
                InputSystem.settings.backgroundBehavior = InputSettings.BackgroundBehavior.IgnoreFocus;
                Debug.Log("[HoE Test] keyboards and mice fed: " + string.Join(", ", InputSystem.devices.Where(d => d is Keyboard || d is Mouse)
                    .Select(d => $"{d.name}{(d.enabled ? "" : " (off)")}{(d == Keyboard.current || d == Mouse.current ? " (current)" : "")}")));
                // with Unity in the background the input system had already switched the keyboard and mouse off:
                // the new setting does not switch them back on by itself
                foreach (var d in InputSystem.devices) if (!d.enabled) InputSystem.EnableDevice(d);
                Gameplay.HeroReputation.Sandbox = true;                                // a test never changes the player's save
                _storySave = new int[3];
                _storySave[0] = PlayerPrefs.HasKey("HoE_StoryChapter") ? PlayerPrefs.GetInt("HoE_StoryChapter") : -1;
                _storySave[1] = PlayerPrefs.HasKey("HoE_LevelReached") ? PlayerPrefs.GetInt("HoE_LevelReached") : -1;
                _storySave[2] = PlayerPrefs.HasKey("HoE_StoryReached") ? PlayerPrefs.GetInt("HoE_StoryReached") : -1;
            }
            float t = (float)(EditorApplication.timeSinceStartup - start);
            FollowTick();
            int next = SessionState.GetInt(StepKey, 0);
            while (next < req.steps.Length && t >= req.steps[next].at)
            {
                // after a stall several steps fall due at once: a key tap waits until the previous tap reached the game
                var st = req.steps[next];
                bool taps = !string.IsNullOrEmpty(st.press) || !string.IsNullOrEmpty(st.padPress);
                if (taps && (_tap.Values.Any(v => v > 0) || _padTap.Values.Any(v => v > 0))) break;
                ApplyStep(req.steps[next], req, t);
                next++;
                SessionState.SetInt(StepKey, next);
            }
        }

        static IEnumerable<Key> Keys(string list)
        {
            if (string.IsNullOrEmpty(list)) yield break;
            foreach (var k in list.Split(','))
                if (Enum.TryParse(k.Trim(), true, out Key key)) yield return key;
                else Debug.LogWarning("[HoE Test] Unknown key: " + k);
        }

        static void ApplyStep(Step st, Request req, float t)
        {
            if (st.addPad && _pad == null) { _pad = InputSystem.AddDevice<Gamepad>("HoE_TestPad"); Debug.Log("[HoE Test] virtual gamepad plugged in"); }
            if (st.padStick != null && st.padStick.Length >= 2) _padStick = new Vector2(st.padStick[0], st.padStick[1]);
            if (!string.IsNullOrEmpty(st.padPress))
                foreach (var b in st.padPress.Split(','))
                    if (Enum.TryParse(b.Trim(), true, out GamepadButton gb)) _padTap[gb] = 3; else Debug.LogWarning("[HoE Test] Unknown pad button: " + b);
            if (st.hour >= 0f && Core.GameClock.Instance) Core.GameClock.Instance.SetHour(st.hour);
            if (!string.IsNullOrEmpty(st.weather) && Core.WeatherSystem.Instance && Enum.TryParse(st.weather, true, out Core.Weather wx))
            { Core.WeatherSystem.Instance.autoChange = false; Core.WeatherSystem.Instance.SetWeather(wx, true); }
            if (!string.IsNullOrEmpty(st.deed))
            {
                var dm = UnityEngine.Object.FindAnyObjectByType<Missions.StreetDeedsMission>();
                Debug.Log($"[HoE Test] offer deed {st.deed}: " + (dm && dm.DebugOffer(st.deed) ? "offered" : "could not offer"));
            }
            if (!string.IsNullOrEmpty(st.carTo)) MoveCarToObjective(st.carTo);
            if (st.carDamage > 0f || st.hurt > 0f)
            {
                var z = Hero("Zain"); var zc = z ? z.GetComponent<Players.HeroController>() : null;
                var dc = zc && zc.CurrentVehicle ? zc.CurrentVehicle : _lastCar;
                if (st.carDamage > 0f && dc) { dc.Damage(st.carDamage, "Test damage"); Debug.Log($"[HoE Test] damaged {dc.displayName} by {st.carDamage:0} -> {dc.condition:0}%"); }
                if (st.hurt > 0f && zc) zc.Hurt(st.hurt, "test");
            }
            if (!string.IsNullOrEmpty(st.teleport)) TeleportZain(st.teleport);
            if (!string.IsNullOrEmpty(st.teleportNour)) TeleportZain(st.teleportNour, "Hero_Nour");
            if (!string.IsNullOrEmpty(st.level))
            {
                if (Enum.TryParse(st.level, true, out Story.StoryChapter ch)) { Story.StoryProgress.Play(ch); Debug.Log("[HoE Test] level started: " + ch); }
                else Debug.LogWarning("[HoE Test] Unknown level: " + st.level);
            }
            if (st.heliTo >= 0f) HeliToObjective(st.heliTo);
            if (st.follow == "on")
            {
                _follow = true; _stuckPos = Vector3.positiveInfinity;
                // its timers run on game time, which starts at 0 in every Play session
                _followNextPath = _followNextE = _stuckSince = _reverseUntil = _sidestepUntil = _lastLogAt = _uiSince = _nextTutorialKey = 0f; _lastStuckAt = -100f;
                Debug.Log("[HoE Follow] on");
            }
            else if (st.follow == "off") { _follow = false; foreach (var k in FollowKeys) _held.Remove(k); Debug.Log("[HoE Follow] off"); }
            if (st.faceObjective) FaceObjective(st.pitch);
            if (st.hold != null) { _held.Clear(); foreach (var k in Keys(st.hold)) _held.Add(k); }
            foreach (var k in Keys(st.press)) _tap[k] = 3;               // down for 3 input updates, then up
            if (st.mouse != null && st.mouse.Length >= 2) _mouse = new Vector2(st.mouse[0], st.mouse[1]);
            if (st.log) Debug.Log($"[HoE Test] t={t:0.0}s {st.note} | {HeroStates()}");
            if (!string.IsNullOrEmpty(st.screen)) ScreenCapture.CaptureScreenshot(Path.Combine(Dir, $"{req.id}_{st.screen}.png"));
            if (!string.IsNullOrEmpty(st.shot))
                Capture(new Request { id = req.id, width = req.width, height = req.height, shots = new[] { new Shot { name = st.shot, follow = "HeroCamera" } } });
            if (!string.IsNullOrEmpty(st.talkTo)) TalkTo(st.talkTo);
            if (st.routeCheck) RouteCheck(st.routeGoal);
            if (st.useObjective) UseObjective();
            if (st.noCull)
            {
                var dc = UnityEngine.Object.FindFirstObjectByType<World.DetailCuller>();
                int shown = 0;
                if (dc)
                {
                    dc.enabled = false;
                    var lf = typeof(World.DetailCuller).GetField("_list", System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic);
                    if (lf?.GetValue(dc) is List<MeshRenderer> list)
                        foreach (var mr in list) if (mr && mr.forceRenderingOff) { mr.forceRenderingOff = false; shown++; }
                }
                Debug.Log($"[HoE Test] detail culler {(dc ? "off" : "not found")}, {shown} hidden things drawn again");
            }
            if (st.noFog) { RenderSettings.fog = false; Debug.Log("[HoE Test] fog off"); }
            if (st.heroYaw > -900f)
                foreach (var hy in UnityEngine.Object.FindObjectsByType<Players.HeroController>(FindObjectsSortMode.None))
                {
                    hy.transform.rotation = Quaternion.Euler(0f, st.heroYaw, 0f);
                    var hcam = hy.cameraTransform ? hy.cameraTransform.GetComponent<Players.ThirdPersonCamera>() : null;
                    if (hcam) hcam.LookYaw(st.heroYaw);
                }
            if (st.zainPace > 0f) { var zp = Hero("Zain")?.GetComponent<Players.HeroController>(); if (zp) zp.runSpeed = st.zainPace; }
            if (st.chatTimeout > 0f)
                foreach (var dc in UnityEngine.Object.FindObjectsByType<AI.NpcDialogueClient>(FindObjectsInactive.Include, FindObjectsSortMode.None))
                    dc.timeoutSeconds = st.chatTimeout;
            if (!string.IsNullOrEmpty(st.chat)) AI.DialogueUI.TypeAndSend(st.chat);
            if (st.rec != null && !string.IsNullOrEmpty(st.rec.name) && st.rec.seconds > 0f) StartRec(st.rec);
            if (st.cams != null && st.cams.Length > 0)
                Capture(new Request { id = req.id, width = req.width, height = req.height, shots = st.cams });
        }

        static void TeleportZain(string where, string who = "Hero_Zain")
        {
            var hero = UnityEngine.Object.FindObjectsByType<Players.HeroController>(FindObjectsSortMode.None).FirstOrDefault(h => h.name.StartsWith(who));
            if (hero == null) { Debug.LogWarning($"[HoE Test] {who} not found"); return; }
            if (hero.CurrentVehicle) hero.ExitVehicle();
            if (hero.CurrentSeat) hero.StandUp();
            Vector3 target, face;
            if (where.StartsWith("car:"))
            {
                string n = where.Substring(4);
                var car = UnityEngine.Object.FindObjectsByType<World.DrivableCar>(FindObjectsSortMode.None).FirstOrDefault(c => c.displayName == n);
                if (car == null) { Debug.LogWarning("[HoE Test] No drivable car called " + n); return; }
                target = car.ExitPoint(true); face = car.transform.position - target;
            }
            else if (where.StartsWith("go:"))
            {
                var g = GameObject.Find(where.Substring(3));
                if (g == null) { Debug.LogWarning("[HoE Test] No object " + where.Substring(3)); return; }
                var arrival = g.transform.Find("Arrival");
                target = arrival ? arrival.position : g.transform.position + g.transform.forward * 2f;
                face = g.transform.position - target;
            }
            else if (where == "objective")
            {
                var m = Missions.MissionManager.Active.OrderByDescending(x => x.HudPriority).FirstOrDefault();
                var ot = m ? m.ObjectiveTarget : null;
                if (ot == null) { Debug.LogWarning("[HoE Test] No objective target"); return; }
                target = ot.position + Vector3.right * 1.8f; face = ot.position - target;
            }
            else if (where.StartsWith("near:"))
            {
                string n = where.Substring(5);
                var g = UnityEngine.Object.FindObjectsByType<Transform>(FindObjectsSortMode.None).Where(t => t.name.StartsWith(n) && t.gameObject.activeInHierarchy)
                    .OrderBy(t => Vector3.Distance(t.position, hero.transform.position)).FirstOrDefault();
                if (g == null) { Debug.LogWarning("[HoE Test] Nothing called " + n); return; }
                target = g.position + Vector3.right * 0.3f; face = g.position - target;
            }
            else if (where == "deed")
            {
                var dm = UnityEngine.Object.FindAnyObjectByType<Missions.StreetDeedsMission>();
                var gp = dm ? dm.GiverPosition : null;
                if (gp == null) { Debug.LogWarning("[HoE Test] No deed giver"); return; }
                target = gp.Value + (hero.transform.position - gp.Value).normalized * 1.3f; face = gp.Value - target;
            }
            else if (where == "lantern")
            {
                var l = UnityEngine.Object.FindObjectsByType<Gameplay.HiddenLantern>(FindObjectsSortMode.None)
                    .OrderBy(x => Vector3.Distance(x.transform.position, hero.transform.position)).FirstOrDefault();
                if (l == null) { Debug.LogWarning("[HoE Test] No hidden lantern"); return; }
                target = l.transform.position + Vector3.right * 3f; face = l.transform.position - target;
            }
            else if (where == "seat")
            {
                var seat = UnityEngine.Object.FindObjectsByType<World.Seat>(FindObjectsSortMode.None).Where(x => x.Free)
                    .OrderBy(x => Vector3.Distance(x.transform.position, hero.transform.position)).FirstOrDefault();
                if (seat == null) { Debug.LogWarning("[HoE Test] No free seat"); return; }
                target = seat.StandPoint; face = seat.transform.position - target;
            }
            else
            {
                var v = where.Split(',').Select(x => float.Parse(x, System.Globalization.CultureInfo.InvariantCulture)).ToArray();
                target = new Vector3(v[0], v[1], v[2]); face = hero.transform.forward;
            }
            face.y = 0f;
            hero.Teleport(target);
            if (face.sqrMagnitude > 1e-4f) hero.transform.rotation = Quaternion.LookRotation(face.normalized);
            var deeds = UnityEngine.Object.FindAnyObjectByType<Missions.StreetDeedsMission>();
            if (deeds && who == "Hero_Zain") deeds.DebugBringFollower(target);       // the child / visitor holding on comes along
            Debug.Log($"[HoE Test] teleported {who} ({where}) to {target}");
        }

        static void UseObjective()
        {
            var hero = Hero("Zain") ? Hero("Zain").GetComponent<Players.HeroController>() : null;
            var m = HudMission(); var ot = m ? m.ObjectiveTarget : null;
            if (hero == null || ot == null) { Debug.LogWarning("[HoE Test] useObjective: no hero or objective"); return; }
            var it = ot.GetComponentInParent<Players.IInteractable>() ?? ot.GetComponentInChildren<Players.IInteractable>();
            if (it == null) { Debug.LogWarning($"[HoE Test] useObjective: {ot.name} has nothing to use"); return; }
            bool ok = it.Interact(hero);
            Debug.Log($"[HoE Test] used the objective {ot.name}: {ok}");
        }

        static Missions.Mission HudMission() => Missions.MissionManager.Active.OrderByDescending(x => x.HudPriority).FirstOrDefault();

        static void MoveCarToObjective(string carName)
        {
            var m = HudMission();
            var ot = m ? m.ObjectiveTarget : null;
            var car = UnityEngine.Object.FindObjectsByType<World.DrivableCar>(FindObjectsSortMode.None).FirstOrDefault(c => c.displayName == carName);
            if (ot == null || car == null) { Debug.LogWarning($"[HoE Test] carTo: objective {(ot ? "ok" : "missing")}, car {(car ? "ok" : "missing")}"); return; }
            // a free spot 6-10 m away on open ground
            for (float r = 6f; r <= 14f; r += 2f)
                for (int k = 0; k < 16; k++)
                {
                    var dir = Quaternion.Euler(0f, k * 22.5f, 0f) * Vector3.forward;
                    var p = ot.position + dir * r;
                    if (!Physics.Raycast(p + Vector3.up * 30f, Vector3.down, out var g, 60f, ~0, QueryTriggerInteraction.Ignore) || g.point.y > ot.position.y + 0.6f || g.normal.y < 0.95f) continue;
                    var rot = Quaternion.LookRotation(Vector3.Cross(Vector3.up, dir)) * Quaternion.Euler(0f, car.modelYaw, 0f);
                    if (Physics.CheckBox(g.point + Vector3.up * 1.2f, new Vector3(1.2f, 0.8f, 3f), rot, ~0, QueryTriggerInteraction.Ignore)) continue;
                    var rb = car.GetComponent<Rigidbody>();
                    car.transform.SetPositionAndRotation(g.point, rot);
                    if (rb) { rb.position = g.point; rb.rotation = rot; }
                    Physics.SyncTransforms();
                    Debug.Log($"[HoE Test] moved {carName} next to the objective ({Vector3.Distance(g.point, ot.position):0.0} m) at {g.point}");
                    return;
                }
            Debug.LogWarning("[HoE Test] carTo: no free spot near the objective");
        }

        static void FeedInput()
        {
            if (!_feeding || !EditorApplication.isPlaying) return;
            bool gameFrame = InputState.currentUpdateType == InputUpdateType.Dynamic || InputState.currentUpdateType == InputUpdateType.Fixed;
            // every keyboard and mouse, not only Keyboard.current: with two keyboards attached, "current" follows the one
            // used last, while Zain's PlayerInput stays paired with the one he joined with (the autopilot then held keys
            // that never reached him)
            var keys = new List<Key>(_held);
            foreach (var k in _tap.Keys.ToList()) { if (_tap[k] > 0) { keys.Add(k); if (gameFrame) _tap[k]--; } }   // taps last 3 game frames
            var ks = new KeyboardState(keys.ToArray());
            foreach (var kb in InputSystem.devices.OfType<Keyboard>()) if (kb.enabled) InputSystem.QueueStateEvent(kb, ks);
            foreach (var mouse in InputSystem.devices.OfType<Mouse>()) if (mouse.enabled) InputSystem.QueueStateEvent(mouse, new MouseState { delta = _mouse });
            if (_pad != null)
            {
                var gs = new GamepadState { leftStick = _padStick };
                foreach (var b in _padTap.Keys.ToList()) { if (_padTap[b] > 0) { gs = gs.WithButton(b); if (gameFrame) _padTap[b]--; } }
                InputSystem.QueueStateEvent(_pad, gs);
            }
        }

        static int[] _storySave;

        static void StopFeeding()
        {
            _held.Clear(); _tap.Clear(); _mouse = Vector2.zero; _padStick = Vector2.zero; _padTap.Clear(); _padAtTime = -1f;
            _follow = false;
            if (_pad != null) { InputSystem.RemoveDevice(_pad); _pad = null; }
            if (Gameplay.HeroReputation.Sandbox) { Gameplay.HeroReputation.Sandbox = false; Gameplay.HeroReputation.ReloadFromSave(); Gameplay.Kindness.ReloadFromSave(); }
            if (_feeding && _storySave != null)
            {
                // put the story progress back the way the player left it (a test may have started another level)
                string[] keys = { "HoE_StoryChapter", "HoE_LevelReached", "HoE_StoryReached" };
                for (int i = 0; i < keys.Length; i++)
                    if (_storySave[i] < 0) PlayerPrefs.DeleteKey(keys[i]); else PlayerPrefs.SetInt(keys[i], _storySave[i]);
                PlayerPrefs.Save();
                _storySave = null;
            }
            if (_feeding)
            {
                InputSystem.settings.editorInputBehaviorInPlayMode = _prevEditorBehaviour;
                InputSystem.settings.backgroundBehavior = _prevBackground;
            }
            _feeding = false;
            SessionState.EraseInt(StepKey);
        }

        static string HeroStates()
        {
            var parts = new List<string>();
            foreach (var h in UnityEngine.Object.FindObjectsByType<Players.HeroController>(FindObjectsSortMode.None))
            {
                var p = h.transform.position;
                string where = h.CurrentVehicle ? $"in {h.CurrentVehicle.displayName} ({(h.IsDriving ? "driving" : "passenger")}, {h.CurrentVehicle.SpeedKmh:0} km/h, car at {h.CurrentVehicle.transform.position.x:0.0},{h.CurrentVehicle.transform.position.y:0.00},{h.CurrentVehicle.transform.position.z:0.0})"
                             : h.CurrentSeat ? $"sitting on {h.CurrentSeat.name}" : $"on foot {h.CurrentSpeed:0.0} m/s";
                var hs = h.GetComponent<Gameplay.HeroStats>();
                if (hs) where += $", health {hs.health:0}";
                if (h.InputLocked) where += ", INPUT LOCKED";
                var hcc = h.GetComponent<CharacterController>();
                if (hcc && !hcc.enabled) where += ", controller off";
                if (!h.enabled) where += ", hero script off";
                if (h.CurrentVehicle && h.CurrentVehicle.CanBeDamaged) where += $", car {h.CurrentVehicle.condition:0}%";
                if (h.CurrentVehicle && h.cameraTransform)
                {
                    var cv = h.CurrentVehicle; var rel = h.cameraTransform.position - cv.transform.position;
                    where += $", body {cv.Length:0.0}x{cv.Height:0.0} m, camera {new Vector2(rel.x, rel.z).magnitude:0.0} m back {rel.y:0.0} m up";
                }
                parts.Add($"{h.name.Replace("(Clone)", "")} at ({p.x:0.0},{p.y:0.00},{p.z:0.0}) yaw {h.transform.eulerAngles.y:0} {where}, prompt '{h.NearestPrompt()}'" + (h.CurrentVehicle ? "" : $" near [{h.DebugNearby()}]") + (UI.ObjectiveGuide.Instance ? " | " + UI.ObjectiveGuide.Instance.DebugLine() : ""));
            }
            var hm = HudMission();
            string obj = hm ? $" | objective: '{hm.Objective}' ({hm.State})" : "";
            var deeds = UnityEngine.Object.FindAnyObjectByType<Missions.StreetDeedsMission>();
            string extra = deeds ? $" | deeds: {deeds.DebugState} | rep {Gameplay.HeroReputation.Reputation}, streak {Gameplay.Kindness.Streak}, lanterns {Gameplay.Kindness.LanternsFound}/{Gameplay.Kindness.LanternsTotal}, photos {Gameplay.PhotoAlbum.Count}/{Gameplay.PhotoAlbum.Total} (stands {UnityEngine.Object.FindObjectsByType<Gameplay.PhotoSpot>(FindObjectsInactive.Include, FindObjectsSortMode.None).Length})" : "";
            return $"[game t={Time.time:0.0}s frame {Time.frameCount}, {1f / Mathf.Max(1e-4f, Time.smoothDeltaTime):0} fps] " + string.Join(" || ", parts) + obj + extra + ProfLine();
        }

        static readonly string[] ProfNames =
        {
            "PlayerLoop", "BehaviourUpdate", "LateBehaviourUpdate", "FixedBehaviourUpdate", "Physics.Simulate", "Physics.Processing",
            "Director.ProcessFrame", "ParticleSystem.Update", "NavMeshManager", "Camera.Render", "Inl_RenderCameraStack",
            "RenderPipelineManager.DoRenderLoop_Internal()", "Gfx.WaitForPresentOnGfxThread", "Gfx.WaitForRenderThread",
            "Gfx.WaitForGfxCommandsFromMainThread", "Shadows.RenderShadowMap", "Culling", "UpdateRendererBoundingVolumes",
            "Application.UpdateScene", "EditorLoop", "GUIView.RepaintAll.PlayerLoopController",
            "Draw Opaque Objects", "Draw Transparent Objects", "Main Light Shadowmap", "Additional Lights Shadowmap", "DrawOpaqueObjects",
            "DrawTransparentObjects", "UGUI.Rendering.RenderOverlays", "Canvas.SendWillRenderCanvases", "ParticleSystem.Draw",
            "Render.TransparentGeometry", "Render.OpaqueGeometry", "Shadows.Draw", "RenderLoop.Draw", "Volumetric", "Uber Post",
        };
        static UnityEngine.Profiling.Recorder[] _prof;
        static MeshRenderer[] _rends;

        /// <summary>Milliseconds of the last frame in the main parts of the player loop (0 = not seen).</summary>
        static string ProfLine()
        {
            if (_prof == null)
            {
                _prof = new UnityEngine.Profiling.Recorder[ProfNames.Length];
                for (int i = 0; i < ProfNames.Length; i++) { _prof[i] = UnityEngine.Profiling.Recorder.Get(ProfNames[i]); if (_prof[i].isValid) _prof[i].enabled = true; }
            }
            var sb = new System.Text.StringBuilder($" | cams {Camera.allCamerasCount}:");
            foreach (var cam in Camera.allCameras) sb.Append($" {cam.name}({cam.rect.width:0.##}x{cam.rect.height:0.##},far {cam.farClipPlane:0},d{cam.depth:0}{(cam.targetTexture ? ",RT" : "")})");
            sb.Append($" | lights {UnityEngine.Object.FindObjectsByType<Light>(FindObjectsSortMode.None).Length}, particles {UnityEngine.Object.FindObjectsByType<ParticleSystem>(FindObjectsSortMode.None).Length}");
            if (_rends == null || _rends.Length == 0 || !_rends[0])
            {
                _rends = UnityEngine.Object.FindObjectsByType<MeshRenderer>(FindObjectsSortMode.None);
                int st = 0, lg = 0; var mats = new HashSet<Material>();
                foreach (var r in _rends) { if (r.gameObject.isStatic) st++; if (r.GetComponentInParent<LODGroup>()) lg++; foreach (var mm in r.sharedMaterials) if (mm) mats.Add(mm); }
                Debug.Log($"[HoE Test] scene: {_rends.Length} mesh renderers ({st} static, {lg} under a LODGroup), {mats.Count} materials, {UnityEngine.Object.FindObjectsByType<SkinnedMeshRenderer>(FindObjectsSortMode.None).Length} skinned");
            }
            int[] vis = new int[4], all = new int[4];
            foreach (var r in _rends)
            {
                if (!r || !r.enabled || !r.gameObject.activeInHierarchy) continue;
                var e = r.bounds.size; float m = Mathf.Max(e.x, Mathf.Max(e.y, e.z));
                int k = m < 2f ? 0 : m < 6f ? 1 : m < 20f ? 2 : 3;
                all[k]++; if (r.isVisible) vis[k]++;
            }
            sb.Append($" | visible <2m {vis[0]}/{all[0]}, <6m {vis[1]}/{all[1]}, <20m {vis[2]}/{all[2]}, big {vis[3]}/{all[3]}");
            sb.Append($" | text re-measures {UI.TextLayoutFix.Fixes}, details undrawn {World.DetailCuller.Culled}/{World.DetailCuller.Watched}");
            sb.Append(" | prof ms:");
            for (int i = 0; i < ProfNames.Length; i++)
            {
                var r = _prof[i];
                if (r == null || !r.isValid) continue;
                if (!r.enabled) r.enabled = true;
                float ms = r.elapsedNanoseconds / 1e6f;
                if (ms >= 0.3f) sb.Append($" {ProfNames[i]}={ms:0.0}");
            }
            return sb.ToString();
        }

        static void OnLog(string msg, string stack, LogType type)
        {
            if (string.IsNullOrEmpty(SessionState.GetString(PendingKey, ""))) return;
            if (type == LogType.Log && !msg.StartsWith("[HoE") && !msg.StartsWith("[Crowd")) return;
            // the same warning every frame would bury the test lines (and the growing string costs FPS): keep 3 of each
            _seenLog.TryGetValue(msg, out int seen); _seenLog[msg] = seen + 1;
            if (seen >= 3) return;
            string line = $"{type}: {msg}" + (type == LogType.Exception || type == LogType.Error || type == LogType.Warning ? "\n   " + FirstGameFrame(stack) : "");
            if (seen == 2) line += "\n   (repeats: further copies not logged)";
            string log = SessionState.GetString(LogKey, "");
            if (log.Length > 400000) return;
            SessionState.SetString(LogKey, log + line + "\n");
        }

        static readonly Dictionary<string, int> _seenLog = new Dictionary<string, int>();

        /// <summary>The first stack frame in the game's own code (not UnityEngine's logging frames).</summary>
        static string FirstGameFrame(string stack)
        {
            var lines = (stack ?? "").Split('\n');
            return lines.FirstOrDefault(l => l.Contains("Assets/")) ?? lines.FirstOrDefault() ?? "";
        }

        [MenuItem("Heroes of Egypt/Capture Bridge/Run Pending Request", priority = 90)]
        static void RunNow() { _nextPoll = 0; Poll(); }

        static void Poll()
        {
            if (EditorApplication.timeSinceStartup < _nextPoll) return;
            _nextPoll = EditorApplication.timeSinceStartup + 1.0;
            try
            {
                string pending = SessionState.GetString(PendingKey, "");
                if (!string.IsNullOrEmpty(pending))
                {
                    var req = JsonUtility.FromJson<Request>(pending);
                    // never wait forever: a request older than its play time + 15 minutes is given up (with its log)
                    float since = SessionState.GetFloat(PendingSinceKey, 0f);
                    if (since <= 0f && !EditorApplication.isPlayingOrWillChangePlaymode)
                    {
                        SessionState.SetString(LogKey, SessionState.GetString(LogKey, "") + "Bridge: dropped a stale request left over from an earlier editor session\n");
                        Finish(req);
                        return;
                    }
                    if (since > 0f &&EditorApplication.timeSinceStartup - since > Mathf.Max(60f, req.playSeconds) + 900f)
                    {
                        SessionState.SetString(LogKey, SessionState.GetString(LogKey, "") + "Bridge: gave up waiting (timeout)\n");
                        Finish(req);
                        if (EditorApplication.isPlaying) EditorApplication.ExitPlaymode();
                        return;
                    }
                    if (EditorApplication.isPlaying && EditorApplication.isPaused)
                    {
                        EditorApplication.isPaused = false;                        // "Error Pause" stopped the game on an error
                        SessionState.SetString(LogKey, SessionState.GetString(LogKey, "") + "Bridge: the editor paused the game (Error Pause?) - resumed\n");
                    }
                    if (EditorApplication.isPlaying)
                    {
                        if (!Application.runInBackground) Application.runInBackground = true;   // a test keeps running with Unity behind other windows
                        TestInputIgnoresFocus(true);                                // ...and minimised: the fed keys still reach the game
                        double start = SessionState.GetFloat(StartKey, 0f);
                        if (start <= 0)
                        {
                            // the step clock starts only once the game really runs: after a rebuild the first frames can
                            // take 20 s (loading, shader compiles) and steps applied then never reach the game's Update
                            if (Time.frameCount < 30 || Time.time < 1f) return;
                            SessionState.SetFloat(StartKey, (float)EditorApplication.timeSinceStartup);
                            Debug.Log($"[HoE Test] game running (frame {Time.frameCount}, game t={Time.time:0.0}s): step clock starts");
                            return;
                        }
                        float lastStep = req.steps != null && req.steps.Length > 0 ? req.steps.Max(x => x.at) + 1f : 0f;
                        if (EditorApplication.timeSinceStartup - start < Mathf.Max(2f, req.playSeconds, lastStep)) return;
                        if (req.hour >= 0f && Core.GameClock.Instance != null) Core.GameClock.Instance.SetHour(req.hour);
                        Capture(req);
                        Finish(req);
                        EditorApplication.ExitPlaymode();
                    }
                    else if (!EditorApplication.isPlayingOrWillChangePlaymode && !EditorApplication.isCompiling
                             && (SessionState.GetFloat(StartKey, 0f) > 0f || SessionState.GetBool(AskedKey, false)))
                    {
                        SessionState.SetString(LogKey, SessionState.GetString(LogKey, "") + "Bridge: play mode ended before the capture\n");
                        // came back from Play mode without capturing (stopped by hand): give up cleanly
                        Finish(req);
                    }
                    return;
                }
                if (EditorApplication.isPlayingOrWillChangePlaymode || EditorApplication.isCompiling) return;
                string back = SessionState.GetString(ReturnSceneKey, "");
                if (!string.IsNullOrEmpty(back))
                {
                    SessionState.EraseString(ReturnSceneKey);
                    if (File.Exists(back) && !UnityEditor.SceneManagement.EditorSceneManager.GetActiveScene().isDirty)
                        UnityEditor.SceneManagement.EditorSceneManager.OpenScene(back);
                }
                if (!File.Exists(RequestPath)) return;

                string json = File.ReadAllText(RequestPath);
                File.Delete(RequestPath);
                var r = JsonUtility.FromJson<Request>(json);
                if (r.refresh)
                {
                    File.WriteAllText(Path.Combine(Dir, r.id + "_log.txt"), "REFRESH " + DateTime.Now.ToString("HH:mm:ss") + Environment.NewLine);
                    AssetDatabase.Refresh();
                    return;
                }
                if (r.find != null && r.find.Length > 0)
                {
                    var sb = new System.Text.StringBuilder();
                    var all = UnityEngine.Object.FindObjectsByType<Transform>(FindObjectsInactive.Include, FindObjectsSortMode.None);
                    foreach (var n in r.find)
                    {
                        int shown = 0;
                        foreach (var x in all.Where(x => x.name.StartsWith(n)).OrderBy(x => x.name))
                        {
                            if (shown++ >= 6) { sb.AppendLine("  ..."); break; }
                            var rs = x.GetComponentsInChildren<Renderer>(true);
                            var b = rs.Length > 0 ? rs[0].bounds : new Bounds(x.position, Vector3.zero);
                            foreach (var rr in rs) b.Encapsulate(rr.bounds);
                            sb.AppendLine($"{x.name} ({(x.gameObject.activeInHierarchy ? "on" : "off")}) pos ({x.position.x:0.0},{x.position.y:0.0},{x.position.z:0.0}) yaw {x.eulerAngles.y:0} "
                                + $"bounds centre ({b.center.x:0},{b.center.y:0},{b.center.z:0}) size ({b.size.x:0},{b.size.y:0},{b.size.z:0}) parent {x.parent?.name}");
                        }
                        if (shown == 0) sb.AppendLine(n + ": none");
                    }
                    File.WriteAllText(Path.Combine(Dir, r.id + "_log.txt"), sb.ToString() + "DONE" + Environment.NewLine);
                    return;
                }
                if (r.resolve)
                {
                    UnityEditor.PackageManager.Client.Resolve();
                    File.WriteAllText(Path.Combine(Dir, r.id + "_log.txt"), "RESOLVE requested " + DateTime.Now.ToString("HH:mm:ss") + Environment.NewLine);
                    return;
                }
                if (!string.IsNullOrEmpty(r.build))
                {
                    string id = r.id, folder = r.build;
                    File.WriteAllText(Path.Combine(Dir, id + "_log.txt"), "BUILDING " + DateTime.Now.ToString("HH:mm:ss") + Environment.NewLine);
                    // right away (a delayCall was lost when the scripts reloaded just after the request was read)
                    var errors = new System.Text.StringBuilder();
                    int nErr = 0;
                    Application.LogCallback grab = (msg, trace, type) =>
                    { if ((type == LogType.Error || type == LogType.Exception) && nErr++ < 30) errors.AppendLine("  log " + type + ": " + msg); };
                    Application.logMessageReceived += grab;
                    string rep;
                    try { rep = GameBuilder.BuildWindows(folder); }
                    catch (Exception e) { rep = "BUILD EXCEPTION " + e; }
                    finally { Application.logMessageReceived -= grab; }
                    File.WriteAllText(Path.Combine(Dir, id + "_log.txt"), rep + errors + Environment.NewLine + "DONE " + DateTime.Now.ToString("HH:mm:ss") + Environment.NewLine);
                    return;
                }
                if (r.reimport != null && r.reimport.Length > 0)
                {
                    var sb = new System.Text.StringBuilder();
                    Application.LogCallback grab = (msg, trace, type) => sb.AppendLine($"{type}: {msg}");
                    Application.logMessageReceived += grab;
                    try
                    {
                        foreach (var path in r.reimport)
                        {
                            sb.AppendLine("IMPORT " + path);
                            AssetDatabase.ImportAsset(path, ImportAssetOptions.ForceUpdate | ImportAssetOptions.ForceSynchronousImport);
                            var main = AssetDatabase.LoadMainAssetAtPath(path);
                            sb.AppendLine(main != null ? $"OK {path} -> {main.GetType().Name}" : $"FAILED {path} (no main asset)");
                            // the glTF importer keeps its own problem list (what the Inspector shows)
                            var imp = AssetImporter.GetAtPath(path);
                            var items = imp?.GetType().GetField("reportItems", System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Public)?.GetValue(imp) as System.Collections.IEnumerable;
                            if (items != null) foreach (var it in items) sb.AppendLine("  report: " + JsonUtility.ToJson(it) + " " + it);
                        }
                    }
                    finally { Application.logMessageReceived -= grab; }
                    File.WriteAllText(Path.Combine(Dir, r.id + "_log.txt"), sb + Environment.NewLine + "DONE " + DateTime.Now.ToString("HH:mm:ss") + Environment.NewLine);
                    return;
                }
                if (r.lineup != null && r.lineup.Length > 0)
                {
                    string done = Lineup(r);
                    File.WriteAllText(Path.Combine(Dir, r.id + "_log.txt"), done + "\nDONE " + DateTime.Now.ToString("HH:mm:ss") + "\n");
                    return;
                }
                SessionState.SetString(PendingKey, json);
                SessionState.SetString(LogKey, "");
                SessionState.SetFloat(StartKey, 0f);
                SessionState.SetInt(StepKey, 0);
                SessionState.SetBool(AskedKey, false);
                SessionState.SetFloat(PendingSinceKey, (float)EditorApplication.timeSinceStartup);
                if (r.rebuild)
                {
                    RamadanSceneBuilder.Unattended = true;
                    try { RamadanSceneBuilder.Build(); } finally { RamadanSceneBuilder.Unattended = false; }
                }
                if (r.menu)
                {
                    if (UnityEditor.SceneManagement.EditorSceneManager.GetActiveScene().isDirty)
                        SessionState.SetString(LogKey, SessionState.GetString(LogKey, "") + "Bridge: the open scene has unsaved changes - main menu not built\n");
                    else
                    {
                        UiBuilder.BuildMainMenuScene();
                        Debug.Log("[HoE Test] main menu scene built: " + UiBuilder.MenuScenePath);
                        if (!r.play || string.IsNullOrEmpty(r.scene)) UnityEditor.SceneManagement.EditorSceneManager.OpenScene(UiBuilder.WorldScenePath);
                    }
                }
                if (r.probe != null && r.probe.Length >= 5) Probe(r.probe);
                if (r.navpath != null && r.navpath.Length >= 4) NavPathProbe(r.navpath);
                if (r.play && !string.IsNullOrEmpty(r.hero)) SetTestHero(r.hero);
                if (r.play && !string.IsNullOrEmpty(r.scene))
                {
                    string path = r.scene == "MainMenu" ? UiBuilder.MenuScenePath : r.scene;
                    var active = UnityEditor.SceneManagement.EditorSceneManager.GetActiveScene();
                    if (active.path != path && File.Exists(path) && !active.isDirty)
                    {
                        SessionState.SetString(ReturnSceneKey, active.path);
                        UnityEditor.SceneManagement.EditorSceneManager.OpenScene(path);
                    }
                }
                if (r.play) { SessionState.SetBool(AskedKey, true); EditorApplication.EnterPlaymode(); return; }
                Capture(r);
                Finish(r);
            }
            catch (Exception e)
            {
                Debug.LogException(e);
                var r = new Request { id = "error" };
                try { r = JsonUtility.FromJson<Request>(SessionState.GetString(PendingKey, "{}")); } catch { }
                SessionState.SetString(LogKey, SessionState.GetString(LogKey, "") + "Bridge exception: " + e + "\n");
                Finish(r);
                if (EditorApplication.isPlaying) EditorApplication.ExitPlaymode();
            }
        }

        /// <summary>Debug aid: what a ray straight down hits at evenly spaced points along a line (nearest 4 hits each).</summary>
        static void Probe(float[] p)
        {
            Physics.SyncTransforms();
            int n = Mathf.Max(2, (int)p[4]);
            var hits = new RaycastHit[16];
            for (int s = 0; s < n; s++)
            {
                float t = s / (float)(n - 1);
                float x = Mathf.Lerp(p[0], p[2], t), z = Mathf.Lerp(p[1], p[3], t);
                int c = Physics.RaycastNonAlloc(new Vector3(x, 600f, z), Vector3.down, hits, 1200f, ~0, QueryTriggerInteraction.Ignore);
                var parts = hits.Take(c).OrderBy(h => h.distance).Take(4)
                                .Select(h => $"{ColliderPath(h.collider.transform)} y={h.point.y:0.00} ny={h.normal.y:0.000}");
                Debug.Log($"[HoE Probe] ({x:0.0}, {z:0.0}): " + (c == 0 ? "nothing" : string.Join(" | ", parts)));
            }
        }

        static string ColliderPath(Transform t) => t.parent ? t.root.name + "/" + t.name : t.name;

        /// <summary>Test aid: player 1 plays this hero during the run; Finish puts the player's own choice back.</summary>
        static void SetTestHero(string hero)
        {
            const string key = "HoE_Set_PlayerHero";
            if (!SessionState.GetBool(HeroSaveKey + "_set", false))
            {
                SessionState.SetInt(HeroSaveKey, PlayerPrefs.HasKey(key) ? PlayerPrefs.GetInt(key) : -1);
                SessionState.SetInt(HeroSaveKey + "_hijab", PlayerPrefs.HasKey("HoE_Set_HijabColour") ? PlayerPrefs.GetInt("HoE_Set_HijabColour") : -1);
                SessionState.SetBool(HeroSaveKey + "_set", true);
            }
            PlayerPrefs.SetInt(key, hero == "Nour" ? 1 : 0);
            PlayerPrefs.Save();
            Debug.Log($"[HoE Test] player 1 plays {hero} in this test");
        }

        static void RestoreHero()
        {
            if (!SessionState.GetBool(HeroSaveKey + "_set", false)) return;
            int v = SessionState.GetInt(HeroSaveKey, -1);
            if (v < 0) PlayerPrefs.DeleteKey("HoE_Set_PlayerHero"); else PlayerPrefs.SetInt("HoE_Set_PlayerHero", v);
            int hj = SessionState.GetInt(HeroSaveKey + "_hijab", -1);              // the hero page test may pick a hijab colour too
            if (hj < 0) PlayerPrefs.DeleteKey("HoE_Set_HijabColour"); else PlayerPrefs.SetInt("HoE_Set_HijabColour", hj);
            PlayerPrefs.Save();
            SessionState.EraseBool(HeroSaveKey + "_set");
            SessionState.EraseInt(HeroSaveKey);
        }

        /// <summary>With Unity minimised or behind other windows the Input System resets and disables the keyboard, so the
        /// keys a test feeds never reach the heroes (they just stand there). During a test the keyboard ignores focus;
        /// afterwards the defaults come back, so a person playing by hand gets normal focus behaviour.</summary>
        static void TestInputIgnoresFocus(bool on)
        {
            var s = InputSystem.settings;
            if (s == null) return;
            var bg = on ? InputSettings.BackgroundBehavior.IgnoreFocus : InputSettings.BackgroundBehavior.ResetAndDisableNonBackgroundDevices;
            var ed = on ? InputSettings.EditorInputBehaviorInPlayMode.AllDeviceInputAlwaysGoesToGameView
                        : InputSettings.EditorInputBehaviorInPlayMode.PointersAndKeyboardsRespectGameViewFocus;
            if (s.backgroundBehavior != bg) s.backgroundBehavior = bg;
            if (s.editorInputBehaviorInPlayMode != ed) s.editorInputBehaviorInPlayMode = ed;
            if (on)
                foreach (var d in InputSystem.devices)
                    if (!d.enabled && (d is Keyboard || d is Mouse || d is Gamepad)) InputSystem.EnableDevice(d);
        }

        static void Finish(Request r)
        {
            TestInputIgnoresFocus(false);
            StopFeeding();
            RestoreHero();
            Directory.CreateDirectory(Dir);
            File.WriteAllText(Path.Combine(Dir, r.id + "_log.txt"), SessionState.GetString(LogKey, "") + "\nDONE " + DateTime.Now.ToString("HH:mm:ss") + "\n");
            SessionState.EraseString(PendingKey);
            SessionState.EraseFloat(StartKey);
            SessionState.EraseBool(AskedKey);
            SessionState.EraseFloat(PendingSinceKey);
        }

        static void HeliToObjective(float height)
        {
            var hero = Hero("Zain")?.GetComponent<Players.HeroController>();
            var m = Missions.MissionManager.Active.OrderByDescending(x => x.HudPriority).FirstOrDefault();
            var ot = m ? m.ObjectiveTarget : null;
            var heli = hero && hero.CurrentVehicle ? hero.CurrentVehicle.Heli : null;
            if (heli == null || ot == null) { Debug.LogWarning("[HoE Test] heliTo: not flying a helicopter, or no objective"); return; }
            heli.PlaceInAir(ot.position + Vector3.up * height);
            Physics.SyncTransforms();
            Debug.Log($"[HoE Test] helicopter placed {height:0} m above the objective ({ot.name})");
        }

        static void FaceObjective(float pitch)
        {
            var hero = Hero("Zain");
            var m = Missions.MissionManager.Active.OrderByDescending(x => x.HudPriority).FirstOrDefault();
            var ot = m ? m.ObjectiveTarget : null;
            if (hero == null || ot == null) { Debug.LogWarning("[HoE Test] faceObjective: no hero or objective"); return; }
            var hc = hero.GetComponent<Players.HeroController>();
            if (hc && hc.CurrentVehicle && hc.CurrentVehicle.Heli)
            {
                hc.CurrentVehicle.Heli.FaceTowards(ot.position);
                var d = ot.position - hero.position; d.y = 0f;
                var hcam = hc.cameraTransform ? hc.cameraTransform.GetComponent<Players.ThirdPersonCamera>() : null;
                if (hcam && d.sqrMagnitude > 0.01f) hcam.LookYaw(Quaternion.LookRotation(d).eulerAngles.y, pitch);
                Debug.Log("[HoE Test] helicopter turned towards the objective");
                return;
            }
            Vector3 to = ot.position - hero.position;
            var path = new UnityEngine.AI.NavMeshPath();
            if (UnityEngine.AI.NavMesh.SamplePosition(hero.position, out var a, 3f, UnityEngine.AI.NavMesh.AllAreas)
                && UnityEngine.AI.NavMesh.SamplePosition(ot.position, out var b, 10f, UnityEngine.AI.NavMesh.AllAreas)
                && UnityEngine.AI.NavMesh.CalculatePath(a.position, b.position, new UnityEngine.AI.NavMeshQueryFilter { agentTypeID = 0, areaMask = UnityEngine.AI.NavMesh.AllAreas }, path) && path.corners.Length > 1)
                to = path.corners[1] - path.corners[0];
            to.y = 0f;
            if (to.sqrMagnitude < 0.01f) return;
            float yaw = Quaternion.LookRotation(to).eulerAngles.y;
            hero.rotation = Quaternion.Euler(0f, yaw, 0f);
            var cam = hero.GetComponent<Players.HeroController>()?.cameraTransform?.GetComponent<Players.ThirdPersonCamera>();
            if (cam) cam.LookYaw(yaw, pitch);
            Debug.Log($"[HoE Test] facing the route (yaw {yaw:0})");
        }

        /// <summary>Render each model alone (3/4 front view, plain light) in a temporary additive scene that is closed
        /// unsaved afterwards: a way to compare art styles side by side.</summary>
        static string Lineup(Request r)
        {
            var dir = Path.Combine(Dir, r.id + "_lineup");
            Directory.CreateDirectory(dir);
            var log = new System.Text.StringBuilder();
            var active = UnityEngine.SceneManagement.SceneManager.GetActiveScene();
            var tmp = UnityEditor.SceneManagement.EditorSceneManager.NewScene(UnityEditor.SceneManagement.NewSceneSetup.EmptyScene, UnityEditor.SceneManagement.NewSceneMode.Additive);
            UnityEngine.SceneManagement.SceneManager.SetActiveScene(tmp);
            var rt = new RenderTexture(640, 400, 24, RenderTextureFormat.ARGB32);
            try
            {
                RenderSettings.fog = false;
                RenderSettings.ambientMode = AmbientMode.Flat;
                RenderSettings.ambientLight = new Color(0.62f, 0.64f, 0.68f);
                var origin = new Vector3(0f, 2800f, 0f);         // near the origin (float precision), high above the city
                var sun = new GameObject("Lineup sun").AddComponent<Light>();
                sun.type = LightType.Directional; sun.intensity = 1.25f; sun.shadows = LightShadows.Soft;
                sun.transform.rotation = Quaternion.Euler(48f, 35f, 0f);
                var ground = GameObject.CreatePrimitive(PrimitiveType.Plane);
                ground.transform.position = origin; ground.transform.localScale = Vector3.one * 4f;
                var cam = new GameObject("Lineup camera").AddComponent<Camera>();
                cam.clearFlags = CameraClearFlags.SolidColor; cam.backgroundColor = new Color(0.47f, 0.5f, 0.56f);
                cam.fieldOfView = 30f; cam.nearClipPlane = 0.1f; cam.farClipPlane = 300f; cam.targetTexture = rt;
                cam.gameObject.AddComponent<UniversalAdditionalCameraData>().renderPostProcessing = false;
                var tex = new Texture2D(640, 400, TextureFormat.RGB24, false);
                foreach (var path in r.lineup)
                {
                    var go = RamadanSceneBuilder.InstantiateAsset(path, "Lineup model");
                    if (go == null) { log.AppendLine("MISSING " + path); continue; }
                    if (go.scene != tmp) UnityEngine.SceneManagement.SceneManager.MoveGameObjectToScene(go, tmp);
                    go.transform.SetPositionAndRotation(origin, Quaternion.identity);
                    // as in the game: vehicles in a real Cairo paint, and every material on URP (glTF ones import pink)
                    if (path.Contains("/Vehicles/")) RamadanSceneBuilder.RandomCarPaint(go, path, new System.Random(path.Length * 31 + r.lineup.Length));
                    RamadanSceneBuilder.FixMaterialsForURP(tmp);
                    var rs = go.GetComponentsInChildren<Renderer>();
                    if (rs.Length == 0) { UnityEngine.Object.DestroyImmediate(go); continue; }
                    var b = rs[0].bounds; foreach (var x in rs) b.Encapsulate(x.bounds);
                    go.transform.position += new Vector3(origin.x - b.center.x, origin.y - b.min.y, origin.z - b.center.z);
                    b = rs[0].bounds; foreach (var x in rs) b.Encapsulate(x.bounds);
                    float size = Mathf.Max(b.size.magnitude, 0.5f);
                    // view the long side from a 3/4 angle
                    var along = b.size.x > b.size.z ? Vector3.right : Vector3.forward;
                    var side = Vector3.Cross(Vector3.up, along);
                    cam.transform.position = b.center + (side * 1.1f + along * 0.9f + Vector3.up * 0.55f).normalized * size * 1.55f;
                    cam.transform.LookAt(b.center);
                    var req = new UniversalRenderPipeline.SingleCameraRequest { destination = rt };
                    if (RenderPipeline.SupportsRenderRequest(cam, req)) RenderPipeline.SubmitRenderRequest(cam, req); else cam.Render();
                    var prev = RenderTexture.active; RenderTexture.active = rt;
                    tex.ReadPixels(new Rect(0, 0, 640, 400), 0, 0); tex.Apply();
                    RenderTexture.active = prev;
                    string name = Path.GetFileNameWithoutExtension(path);
                    File.WriteAllBytes(Path.Combine(dir, name + ".png"), tex.EncodeToPNG());
                    log.AppendLine($"OK {name} {b.size.x:0.00} x {b.size.y:0.00} x {b.size.z:0.00}");
                    UnityEngine.Object.DestroyImmediate(go);
                }
                UnityEngine.Object.DestroyImmediate(tex);
            }
            catch (Exception e) { log.AppendLine("Lineup exception: " + e); }
            finally
            {
                rt.Release(); UnityEngine.Object.DestroyImmediate(rt);
                UnityEngine.SceneManagement.SceneManager.SetActiveScene(active);
                UnityEditor.SceneManagement.EditorSceneManager.CloseScene(tmp, true);
            }
            return log.ToString();
        }

        // ---------------- the autopilot: a player who follows the objective marker ----------------

        static readonly Key[] FollowKeys = { Key.W, Key.A, Key.S, Key.D, Key.LeftShift, Key.Space };
        static bool _follow;
        static float _followNextPath, _followNextE, _stuckSince, _reverseUntil, _sidestepUntil, _lastLogAt, _uiSince, _nextTutorialKey;
        static int _stuckCount;
        static string _uiKind, _partialKey;
        static Vector3 _stuckPos = Vector3.positiveInfinity;
        static Vector3[] _corners = new Vector3[0];
        static int _corner;
        static readonly float[] TurnRun = new float[64], TurnAng = new float[64];
        static Transform _followTarget;
        static UnityEngine.AI.NavMeshPath _followPath;
        static bool _routeOnRoad;      // the route follows a guide road's lanes (corners are lane points, not bends)
        static bool _noRoute;          // no map here (the desert road): heading straight for the goal, sliding along kerbs
        static bool _routeComplete;    // the route reaches the goal (a car's route stops where the car can park)
        // the car the hero last drove (not a boat or an aircraft) and the level it belongs to: on foot with a far goal,
        // walk back to it first, as a player would; in a car with a door to reach on foot, park near it and get out
        static World.DrivableCar _lastCar;
        static Missions.Mission _lastCarMission;
        static bool _exitCar;
        static Vector3? _roadEnd;           // where the driving route leaves the road for good (the door is down a lane)
        static float _lastStuckAt = -100f;

        static float FlatDist(Vector3 a, Vector3 b) { a.y = 0f; b.y = 0f; return Vector3.Distance(a, b); }

        /// <summary>How far from the goal (its collider surface when it has one: a car, a person).</summary>
        static float GoalDistance(Vector3 from, Transform target)
        {
            float best = FlatDist(from, target.position);
            foreach (var c in target.GetComponentsInChildren<Collider>())
            {
                if (!c.enabled || c.isTrigger) continue;
                best = Mathf.Min(best, FlatDist(from, c.ClosestPoint(from)));
            }
            return best;
        }

        static void FollowTick()
        {
            if (!_follow) return;
            foreach (var k in FollowKeys) _held.Remove(k);
            var heroT = Hero("Zain");
            var hero = heroT ? heroT.GetComponent<Players.HeroController>() : null;
            var m = HudMission();
            var target = m ? m.ObjectiveTarget : null;
            float now = Time.time;                                  // game time: a recording runs slower than real time
            // panels a player answers: read a conversation for a few seconds then leave it (Esc), confirm a choice
            string ui = AI.DialogueUI.IsOpen ? "dialogue" : Story.StoryChoiceUI.IsOpen ? "choice" : null;
            if (ui != _uiKind) { _uiKind = ui; _uiSince = now; }
            string obj0 = HudMission() ? (HudMission().Objective ?? "") : "";
            if (ui == "dialogue" && obj0.Contains("type your answer, or pick one"))
            {
                // a panel question: answer it with one of the quick replies (as a player clicking one), never walk away -
                // unless the chat is with someone else (a student by the table): leave that one and talk to the examiner
                var hm = HudMission();
                var want = hm && hm.ObjectiveTarget ? hm.ObjectiveTarget.GetComponentInParent<AI.ITalkable>() : null;
                if (want != null && !Story.StoryDialogue.IsTalkingTo(want))
                {
                    if (now - _uiSince > 2f) { _tap[Key.Escape] = 3; _uiSince = now; Debug.Log("[HoE Follow] not the examiner: leaves the conversation (Esc)"); }
                    return;
                }
                if (now - _uiSince > 4.5f) { _uiSince = now; ClickQuickReply(); }
                return;
            }
            if (ui == "dialogue" && now - _uiSince > 3f) { _tap[Key.Escape] = 3; _uiSince = now; Debug.Log("[HoE Follow] leaves the conversation (Esc)"); return; }
            if (ui == "choice" && now - _uiSince > 1f) { _tap[Key.Enter] = 3; _uiSince = now; Debug.Log("[HoE Follow] picks the highlighted choice (Enter)"); return; }
            if (hero == null || UI.UiBlockers.AnyOpen || UI.PauseMenu.IsPaused) { _stuckSince = now; return; }
            // the tutorial's run / jump steps (no marker to follow)
            string objective = m ? (m.Objective ?? "") : "";
            if (objective.Contains("hold Left Shift")) { _held.Add(Key.W); _held.Add(Key.LeftShift); _stuckSince = now; return; }
            if (objective.Contains("Jump: Space")) { if (now >= _nextTutorialKey) { _tap[Key.Space] = 3; _nextTutorialKey = now + 1.5f; } _stuckSince = now; return; }
            if (target == null) { _stuckSince = now; return; }
            if (m != _lastCarMission) { _lastCar = null; _lastCarMission = m; }
            if (hero.CurrentVehicle && hero.IsDriving && !hero.CurrentVehicle.IsBoat) _lastCar = hero.CurrentVehicle;
            if (!hero.CurrentVehicle) _exitCar = false;
            // on foot, the goal far away and the car close by: drive there
            if (_lastCar && _lastCar.Wrecked) _lastCar = null;                                     // broken down: walk on
            if (!hero.CurrentVehicle && _lastCar && _lastCar.isActiveAndEnabled && _lastCar.Driver == null
                && FlatDist(heroT.position, target.position) > 120f && FlatDist(heroT.position, _lastCar.transform.position) < 70f)
                target = _lastCar.transform;
            if (target != _followTarget) { _followTarget = target; _followNextPath = 0f; Debug.Log($"[HoE Follow] new goal: {target.name} ({FlatDist(heroT.position, target.position):0} m)"); }
            var car = hero.CurrentVehicle;
            if (car != null && !hero.IsDriving) { _stuckSince = now; return; }                   // a passenger just rides
            Vector3 from = car ? car.transform.position : heroT.position;

            // flying: climb, point at the goal, cruise, land near it
            if (car != null && car.IsAircraft)
            {
                var heli = car.Heli;
                float dg = FlatDist(from, target.position);
                if (target == car.transform || target.IsChildOf(car.transform))                  // "Take off": the marker is on the aircraft
                {
                    if (heli.Altitude < 25f) _held.Add(Key.Space);
                    _stuckSince = now;
                    return;
                }
                if (dg > 70f)
                {
                    heli.FaceTowards(target.position);
                    if (heli.Altitude < 40f) _held.Add(Key.Space);
                    if (heli.Altitude > 15f) _held.Add(Key.W);
                }
                else if (heli.Landed == false)
                {
                    if (dg > 1f) heli.FaceTowards(target.position);
                    float vT = Mathf.Clamp(dg * 4f, 0f, 45f) + (dg > 1.5f ? heli.wind.magnitude * 3.6f : 0f);   // km/h, beating the wind
                    if (heli.SpeedKmh < vT) _held.Add(Key.W); else if (heli.SpeedKmh > vT + 8f) _held.Add(Key.S);
                    if ((dg < 5f && heli.SpeedKmh < 22f) || heli.Altitude > 26f) _held.Add(Key.LeftShift);           // down over the H
                    if (dg < 5f && now >= _followNextE) { _followNextE = now + 4f; Debug.Log($"[HoE Follow] landing ({dg:0.0} m off, {heli.Altitude:0} m up)"); }
                }
                else if (dg > 7f && !OnFootGoal(target))
                {
                    _held.Add(Key.Space);                                                         // down beside the H: lift off and try again
                    if (now >= _followNextE) { _followNextE = now + 4f; Debug.Log($"[HoE Follow] landed {dg:0} m off the mark: lifts off again"); }
                }
                else if (OnFootGoal(target) && now >= _followNextE)
                {
                    _tap[Key.E] = 3; _followNextE = now + 3f;
                    Debug.Log($"[HoE Follow] landed: gets out to go to {target.name}");
                }
                _stuckSince = now;
                return;
            }

            // the route: the walkable path (also used for driving), refreshed twice a second
            if (now >= _followNextPath)
            {
                _followNextPath = now + 0.5f;
                if (_followPath == null) _followPath = new UnityEngine.AI.NavMeshPath();
                // the same route as the on-screen guide (a car: only streets a car fits through, to where it parks)
                bool ok = UI.ObjectiveGuide.Route(from, target.position, car, _followPath, out _, out var raw, out bool complete);
                ok &= raw != null && raw.Length > 1;
                _noRoute = !ok;
                _routeComplete = ok && complete;
                _routeOnRoad = ok && UI.ObjectiveGuide.LastRouteOnRoad;
                _corners = ok ? (car && !UI.ObjectiveGuide.LastRouteOnRoad ? UI.ObjectiveGuide.WideCorners(raw) : raw) : new[] { from, target.position };
                _roadEnd = ok && car ? RoadEnd(raw, target.position) : null;
                _corner = 1;
                if (!ok && now - _lastLogAt > 10f) { _lastLogAt = now; Debug.Log("[HoE Follow] no walkable route: heading straight for the goal"); }
                // a route that stops short (the walkable map ends, or a barrier cuts it): say where, once per goal and spot
                if (ok && !complete)
                {
                    var end = _corners[_corners.Length - 1];
                    string key = $"{target.name}@{Mathf.Round(end.x / 5f)},{Mathf.Round(end.z / 5f)}";
                    if (key != _partialKey)
                    {
                        _partialKey = key;
                        Debug.Log($"[HoE Follow] PARTIAL route to {target.name} at ({target.position.x:0},{target.position.z:0}): it ends at ({end.x:0},{end.z:0}), {FlatDist(end, target.position):0} m short");
                    }
                }
            }
            float reach = car ? 5f : 1.3f;
            while (_corner < _corners.Length - 1 && FlatDist(from, _corners[_corner]) < reach) _corner++;
            var nextPt = _corners.Length > _corner ? _corners[_corner] : target.position;
            float goal = GoalDistance(from, target);

            // stuck: log it once per spot, then try to get free (jump on foot, back up in a car)
            if (FlatDist(from, _stuckPos) > 1.2f) { _stuckPos = from; _stuckSince = now; }
            else if (now - _stuckSince > 5f && goal > (car ? 16f : 2.2f))
            {
                Debug.Log($"[HoE Follow] STUCK at ({from.x:0.0},{from.y:0.00},{from.z:0.0}), {goal:0} m from {target.name}");
                _stuckSince = now; _lastStuckAt = now;
                // on foot: jump, then side-step (alternating sides) like a player walking round a pillar or a bin
                _stuckCount++;
                if (car == null) { if (_stuckCount % 2 == 1) _tap[Key.Space] = 3; else _sidestepUntil = now + 1.4f; }
                else _reverseUntil = now + 1.6f + Mathf.Min(_stuckCount, 5) * 0.35f;
            }

            if (car == null)
            {
                string near = hero.NearestPrompt();
                bool promptForGoal = goal < 3.5f && !string.IsNullOrEmpty(near) && near.Contains(target.name);   // the E prompt already names the goal
                if (goal < 1.8f || promptForGoal)
                {
                    string prompt = near;
                    if (now >= _followNextE && !string.IsNullOrEmpty(prompt)) { _tap[Key.E] = 3; _followNextE = now + 2.5f; Debug.Log($"[HoE Follow] E: {prompt}"); }
                    return;
                }
                if (now < _sidestepUntil) { _held.Add(Key.W); _held.Add((_stuckCount / 2) % 2 == 1 ? Key.D : Key.A); return; }
                var d = nextPt - heroT.position; d.y = 0f;
                if (d.sqrMagnitude < 0.01f) d = target.position - heroT.position;
                d.y = 0f;
                if (d.sqrMagnitude > 0.0001f)
                {
                    var cam = hero.cameraTransform ? hero.cameraTransform.GetComponent<Players.ThirdPersonCamera>() : null;
                    if (cam) cam.LookYaw(Quaternion.LookRotation(d).eulerAngles.y);
                }
                _held.Add(Key.W);
                if (goal > 10f) _held.Add(Key.LeftShift);
                return;
            }

            // driving
            // backing out of a dead end: wheels turned (the other way each time it gets stuck), like a driver who reverses
            // out of a tight spot instead of nudging the same tree again and again
            // a door down an alley (a meal to deliver): park close, get out and walk the last bit
            if (car.Wrecked && !_exitCar) { _exitCar = true; Debug.Log("[HoE Follow] the car broke down: gets out to go on foot"); }
            bool door = target.GetComponentInParent<Missions.DeliveryPoint>() != null;
            bool atRoadEnd = door && _roadEnd.HasValue && FlatDist(from, _roadEnd.Value) < 9f;     // the road ends here: walk on
            if (OnFootGoal(target) && !_exitCar && (atRoadEnd || goal < (door ? 28f : 11f) || ((_noRoute || _routeOnRoad) && goal < 30f)
                || (goal < (door ? 90f : 25f) && now - _lastStuckAt < 0.2f)
                // the car's route already ends here (a pontoon down a ramp, a square closed to cars): park and walk on
                || (!_noRoute && !_routeComplete && goal < 90f && _corners.Length > 0 && FlatDist(from, _corners[_corners.Length - 1]) < 12f)))
            {
                _exitCar = true;
                Debug.Log($"[HoE Follow] parks {goal:0} m from {target.name} and gets out to go on foot");
            }
            if (_exitCar)
            {
                _held.Add(Key.Space);
                if (car.SpeedKmh < 3f && now >= _followNextE) { _tap[Key.E] = 3; _followNextE = now + 2f; }
                return;
            }
            if (now < _reverseUntil) { _held.Add(Key.S); _held.Add(_stuckCount % 2 == 1 ? Key.A : Key.D); return; }
            if (car.IsBoat)
            {
                // on the water: come up to the goal at a walking pace (a felucca under sail, the pontoon) instead of
                // braking 12 m out, and keep pace with a boat that is moving
                var tb = target.GetComponentInParent<World.Boat>();
                float pace = tb ? Mathf.Abs(tb.Speed) * 3.6f : 0f;
                if (goal < 4f) { if (car.SpeedKmh > pace + 3f) _held.Add(Key.Space); else if (car.SpeedKmh < pace - 2f) _held.Add(Key.W); return; }
                if (goal < 45f && car.SpeedKmh > Mathf.Max(pace + 6f, goal * 1.4f)) { _held.Add(goal < 15f ? Key.Space : Key.S); }
            }
            else if (goal < 12f) { _held.Add(Key.Space); return; }                                // there: brake, the mission takes over
            var fwd = car.Heading; fwd.y = 0f;
            var to = nextPt - from; to.y = 0f;
            float ang = Vector3.SignedAngle(fwd, to, Vector3.up);
            _held.Add(Key.W);
            if (ang > 6f) _held.Add(Key.D); else if (ang < -6f) _held.Add(Key.A);
            if (Mathf.Abs(ang) > 35f && car.SpeedKmh > 22f) _held.Remove(Key.W);                // slow into corners
            if (_corner + 1 < _corners.Length && car.SpeedKmh > 55f)
            {
                var bend = _corners[_corner + 1] - nextPt; bend.y = 0f;
                if (bend.sqrMagnitude > 1f && Vector3.Angle(to, bend) > 9f) _held.Remove(Key.W);   // a swerve coming up
            }
            if (car.SpeedKmh > 20f)
            {
                float vNow = car.SpeedKmh / 3.6f, run = FlatDist(from, nextPt);
                var prevP = nextPt; var inDir = to;
                int nT = 0;
                for (int k = _corner + 1; k < _corners.Length && run < 90f; k++)
                {
                    var outDir = _corners[k] - prevP; outDir.y = 0f;
                    if (outDir.sqrMagnitude < 0.25f) continue;
                    float turn = Vector3.Angle(inDir, outDir);
                    if (nT < TurnRun.Length) { TurnRun[nT] = run; TurnAng[nT] = turn; nT++; }
                    float sum = 0f;
                    for (int t = nT - 1; t >= 0 && run - TurnRun[t] < 30f; t--) sum += TurnAng[t];
                    float vTurn = Mathf.Lerp(30f, 5.5f, Mathf.InverseLerp(10f, 100f, Mathf.Max(turn, sum * 0.75f)));   // m/s it can take that at
                    if (turn > 15f && vNow > Mathf.Sqrt(vTurn * vTurn + 2f * 5f * run)) { _held.Remove(Key.W); _held.Add(Key.Space); break; }
                    run += outDir.magnitude; inDir = outDir; prevP = _corners[k];
                }
            }
            if (goal < 35f && car.SpeedKmh > 25f) _held.Remove(Key.W);
            // a speed it can still stop from before the goal (braking about 4 m/s2), as a driver eases off well before
            float cap = Mathf.Sqrt(8f * Mathf.Max(0f, goal - 10f)) * 3.6f + 8f;
            if (car.SpeedKmh > cap) { _held.Remove(Key.W); if (car.SpeedKmh > cap + 6f) _held.Add(Key.Space); }
            // a wall, a kiosk or a parked car ahead within braking distance: off the gas and brake, like a driver would
            float v = car.SpeedKmh / 3.6f, look = 3f + v * v / 12f;
            if (!_routeOnRoad) look = Mathf.Min(look, FlatDist(from, nextPt) + 3f);                                   // the wall beyond the next bend is not in the way
            if (v > 2f && !_noRoute && WallAhead(car, look, target)) { _held.Remove(Key.W); if (v > 4f) _held.Add(Key.Space); }
        }

        /// <summary>The last point of the route on the road (sampled every 2 m) when the rest of it, at least 25 m, runs on
        /// pavements and lanes to the goal: where a driver parks and walks on. Null when the road goes (nearly) all the way.</summary>
        static Vector3? RoadEnd(Vector3[] c, Vector3 goal)
        {
            if (c == null || c.Length < 2) return null;
            int road = 1 << AI.Pedestrian.RoadArea;
            Vector3? last = null;
            for (int i = 1; i < c.Length; i++)
            {
                float L = Vector3.Distance(c[i - 1], c[i]);
                for (float t = 0f; t <= L; t += 2f)
                {
                    var p = Vector3.Lerp(c[i - 1], c[i], L > 0f ? t / L : 0f);
                    if (UnityEngine.AI.NavMesh.SamplePosition(p, out _, 0.4f, road)) last = p;
                }
            }
            if (!last.HasValue || FlatDist(last.Value, goal) < 25f) return null;
            return last;
        }

        static readonly RaycastHit[] AheadHits = new RaycastHit[16];

        /// <summary>Something solid in the car's path within 'dist' metres (a box the car's width, at bumper height).</summary>
        static bool WallAhead(World.DrivableCar car, float dist, Transform goal = null)
        {
            var fwd = car.Heading; fwd.y = 0f;
            if (fwd.sqrMagnitude < 1e-4f) return false;
            fwd.Normalize();
            Vector3 centre; float half, len, bottom;
            var bc = car.GetComponent<BoxCollider>();
            if (bc)
            {
                centre = car.transform.TransformPoint(bc.center);
                var s = Vector3.Scale(bc.size, car.transform.lossyScale) * 0.5f;
                half = Mathf.Min(Mathf.Abs(s.x), Mathf.Abs(s.z)) * 0.9f; len = Mathf.Max(Mathf.Abs(s.x), Mathf.Abs(s.z));
                bottom = centre.y - Mathf.Abs(s.y);
            }
            else
            {
                var b = new Bounds(car.transform.position, Vector3.zero);
                foreach (var r in car.GetComponentsInChildren<Renderer>()) b.Encapsulate(r.bounds);
                centre = b.center; half = 0.9f; len = 2.3f; bottom = b.min.y;
            }
            var o = new Vector3(centre.x, bottom + 0.8f, centre.z);
            int n = Physics.BoxCastNonAlloc(o, new Vector3(half, 0.35f, 0.25f), fwd, AheadHits, Quaternion.LookRotation(fwd), len + dist, ~0, QueryTriggerInteraction.Ignore);
            for (int i = 0; i < n; i++)
            {
                var c = AheadHits[i].collider;
                if (!c || c.transform.IsChildOf(car.transform) || AheadHits[i].distance <= 0f) continue;
                if (goal && (c.transform.IsChildOf(goal) || goal.IsChildOf(c.transform))) continue;   // driving up to it
                if (AheadHits[i].normal.y > 0.6f) continue;                                   // a ramp or the road itself
                if (c.GetComponentInParent<Players.HeroController>() != null) continue;
                return true;
            }
            return false;
        }

        /// <summary>A goal reached on foot: a family's door, a person to help or talk to (not a vehicle, not a place to park).</summary>
        static bool OnFootGoal(Transform t)
        {
            if (t == null) return false;
            if (t.GetComponentInParent<World.DrivableCar>() != null) return false;
            if (t.GetComponentInParent<Missions.DeliveryPoint>() != null) return true;
            if (t.name.Contains("Patient")) return true;                                       // the ambulance call's patient marker
            foreach (var mb in t.GetComponentsInChildren<MonoBehaviour>())
                if (mb is Players.IInteractable) return true;
            return false;
        }

        static int _quickIdx;

        /// <summary>Click one of the conversation's quick replies (the next one each time), like a player would.</summary>
        static void ClickQuickReply()
        {
            var root = GameObject.Find("QuickReplies");
            var buttons = root ? root.GetComponentsInChildren<UnityEngine.UI.Button>() : new UnityEngine.UI.Button[0];
            if (buttons.Length == 0) { Debug.Log("[HoE Follow] panel question: no quick replies to pick"); return; }
            var b = buttons[_quickIdx++ % buttons.Length];
            var label = b.GetComponentInChildren<TMPro.TMP_Text>();
            Debug.Log($"[HoE Follow] answers: '{(label ? label.text : b.name)}'");
            b.onClick.Invoke();
        }

        /// <summary>Debug: the driving route (the guide's) between pairs of points, checked against what stands in its way.</summary>
        static void NavPathProbe(float[] v)
        {
            int road = 1 << AI.Pedestrian.RoadArea;
            var path = new UnityEngine.AI.NavMeshPath();
            for (int k = 0; k + 3 < v.Length; k += 4)
            {
                var a = new Vector3(v[k], 0f, v[k + 1]); var b = new Vector3(v[k + 2], 0f, v[k + 3]);
                if (!UnityEngine.AI.NavMesh.SamplePosition(a, out var ha, 8f, UnityEngine.AI.NavMesh.AllAreas) ||
                    !UnityEngine.AI.NavMesh.SamplePosition(b, out var hb, 12f, UnityEngine.AI.NavMesh.AllAreas))
                { Debug.Log($"[HoE NavPath] ({a.x:0},{a.z:0}) -> ({b.x:0},{b.z:0}): not on the NavMesh"); continue; }
                UI.ObjectiveGuide.Route(ha.position, hb.position, true, path, out _, out var raw, out bool complete);
                if (raw == null) raw = new Vector3[0];
                var c = UI.ObjectiveGuide.WideCorners(raw) ?? raw;
                float onRoad = 0f, off = 0f, len = 0f;
                var sb = new System.Text.StringBuilder();
                sb.Append($"[HoE NavPath] ({a.x:0},{a.z:0}) -> ({b.x:0},{b.z:0}): {(complete ? "COMPLETE" : path.status.ToString())}, {c.Length} corners");
                for (int i = 1; i < c.Length; i++)
                {
                    float L = Vector3.Distance(c[i - 1], c[i]); len += L;
                    for (float t = 1f; t < L; t += 2f)
                    {
                        var q = Vector3.Lerp(c[i - 1], c[i], t / L);
                        if (UnityEngine.AI.NavMesh.SamplePosition(q, out _, 0.4f, road)) onRoad += 2f; else off += 2f;
                    }
                    // a car body's width along the leg, at bumper height: buildings, walls, kiosks in the way
                    var from = c[i - 1] + Vector3.up * 0.9f; var to = c[i] + Vector3.up * 0.9f; var d = to - from;
                    if (d.magnitude > 0.5f)
                    {
                        var hits = Physics.BoxCastAll(from, new Vector3(0.8f, 0.4f, 0.1f), d.normalized, Quaternion.LookRotation(d.normalized), d.magnitude, ~0, QueryTriggerInteraction.Ignore);
                        foreach (var h in hits)
                        {
                            if (h.normal.y > 0.6f || h.distance <= 0f) continue;
                            if (h.collider.GetComponentInParent<Players.HeroController>() || h.collider.GetComponentInParent<World.TrafficCar>() || h.collider.attachedRigidbody) continue;
                            sb.Append($"\n   leg {i} ({c[i - 1].x:0},{c[i - 1].z:0})->({c[i].x:0},{c[i].z:0}) passes {h.collider.transform.parent?.name}/{h.collider.name} at ({h.point.x:0},{h.point.z:0})");
                        }
                    }
                }
                sb.Append($"\n   length {len:0} m: {onRoad:0} m road, {off:0} m pavement/other");
                for (int i = 0; i < c.Length; i++) sb.Append(i % 8 == 0 ? "\n   " : " ").Append($"({c[i].x:0},{c[i].z:0})");
                Debug.Log(sb.ToString());
            }
        }

        static Transform Hero(string name)
        {
            foreach (var h in UnityEngine.Object.FindObjectsByType<Players.HeroController>(FindObjectsSortMode.None))
                if (h.name.StartsWith("Hero_" + name)) return h.transform;
            return null;
        }

        static Vector3 V(float[] a, Vector3 fallback) => a != null && a.Length >= 3 ? new Vector3(a[0], a[1], a[2]) : fallback;

        /// <summary>Test aid: why the guide finds (or doesn't find) a route to the objective from where Zain is.</summary>
        static void RouteCheck(string goalName)
        {
            var z = Hero("Zain");
            var hero = z ? z.GetComponent<Players.HeroController>() : null;
            var m = HudMission();
            var goalT = !string.IsNullOrEmpty(goalName) ? GameObject.Find(goalName)?.transform : m ? m.ObjectiveTarget : null;
            if (!hero || !goalT) { Debug.Log("[HoE Route] no hero or no objective target"); return; }
            bool driving = hero.CurrentVehicle != null;
            var from = driving ? hero.CurrentVehicle.transform.position : hero.transform.position;
            var goal = goalT.position;
            string P(Vector3 v) => $"({v.x:0.0},{v.y:0.00},{v.z:0.0})";
            var sb = new System.Text.StringBuilder($"[HoE Route] {(driving ? "driving" : "walking")} from {P(from)} to {goalT.name} {P(goal)}, {Vector3.Distance(from, goal):0} m");
            int car = UI.ObjectiveGuide.CarAgent;
            sb.Append($" | car agent {car}");
            var path = new UnityEngine.AI.NavMeshPath();
            void Try(string label, UnityEngine.AI.NavMeshQueryFilter f, float rFrom, float rGoal)
            {
                bool a = UnityEngine.AI.NavMesh.SamplePosition(from, out var hf, rFrom, f);
                bool b = UnityEngine.AI.NavMesh.SamplePosition(goal, out var hg, rGoal, f);
                sb.Append($" | {label}: start {(a ? P(hf.position) : "none")} goal {(b ? P(hg.position) : "none")}");
                if (a && b)
                {
                    bool ok = UnityEngine.AI.NavMesh.CalculatePath(hf.position, hg.position, f, path);
                    var last = path.corners.Length > 0 ? path.corners[path.corners.Length - 1] : hf.position;
                    sb.Append($" path {ok}/{path.status} {path.corners.Length} corners, ends {P(last)} ({Vector3.Distance(last, hg.position):0} m short)");
                }
            }
            foreach (float r in new[] { 30f, 80f, 200f })
            {
                var hc = default(UnityEngine.AI.NavMeshHit);
                bool cw = car != 0 && UnityEngine.AI.NavMesh.SamplePosition(goal, out hc, r, UI.ObjectiveGuide.CarFilter);
                bool ww = UnityEngine.AI.NavMesh.SamplePosition(goal, out var hw, r, UI.ObjectiveGuide.WalkingFilter);
                sb.Append($" | within {r:0} m of the goal: car mesh {(cw ? P(hc.position) + $" {Vector3.Distance(hc.position, goal):0} m" : "none")}, walk mesh {(ww ? P(hw.position) + $" {Vector3.Distance(hw.position, goal):0} m" : "none")}");
            }
            if (car != 0) Try("car mesh", UI.ObjectiveGuide.CarFilter, 8f, 45f);
            Try("walk mesh, road costs", UI.ObjectiveGuide.DrivingFilter, 8f, 12f);
            bool okR = UI.ObjectiveGuide.Route(from, goal, driving, path, out var end, out var corners, out bool complete);
            sb.Append($" | guide route {okR}, complete {complete}, {(corners != null ? corners.Length : 0)} corners, end {P(end)}, on guide road {UI.ObjectiveGuide.LastRouteOnRoad}");
            Debug.Log(sb.ToString());
        }

        /// <summary>Test aid: Zain steps up to a story character (in front of them, facing them) and the chat opens.</summary>
        static void TalkTo(string who)
        {
            var z = Hero("Zain");
            var hero = z ? z.GetComponent<Players.HeroController>() : null;
            var npc = UnityEngine.Object.FindObjectsByType<Story.StoryNpc>(FindObjectsSortMode.None)
                .Where(n => n.gameObject.activeInHierarchy && (n.name.StartsWith(who) || n.DisplayName == who))
                .OrderBy(n => hero ? (n.transform.position - hero.transform.position).sqrMagnitude : 0f).FirstOrDefault();
            if (!hero || !npc) { Debug.LogWarning("[HoE Test] talkTo: no " + who); return; }
            var f = npc.transform.forward; f.y = 0f; f = f.sqrMagnitude > 1e-4f ? f.normalized : Vector3.forward;
            var p = npc.transform.position + f * 1.5f;
            Story.StoryHeroes.Place(hero, p, Quaternion.LookRotation(-f));
            var cam = hero.cameraTransform ? hero.cameraTransform.GetComponent<Players.ThirdPersonCamera>() : null;
            if (cam) cam.LookYaw(Quaternion.LookRotation(-f).eulerAngles.y, 6f);
            AI.DialogueUI.Open(npc, hero);
            Debug.Log($"[HoE Test] talkTo: Zain talks to {npc.DisplayName}");
        }

        public const string VideoDir = "G:/GTA Egypt/Video/frames";

        /// <summary>The thing a shot is placed against: a hero, the car Zain sits in, or the scene object nearest Zain.</summary>
        static Transform RecAnchor(Shot s)
        {
            if (s == null) return null;
            if (s.follow == "ZainCar")
            {
                var z = Hero("Zain");
                var hc = z ? z.GetComponent<Players.HeroController>() : null;
                return hc && hc.CurrentVehicle ? hc.CurrentVehicle.CameraTarget : z;   // faces the way the car drives
            }
            if (!string.IsNullOrEmpty(s.follow)) return Hero(s.follow);
            if (!string.IsNullOrEmpty(s.target))
            {
                var z = Hero("Zain"); var zp = z ? z.position : Vector3.zero;
                var a = UnityEngine.Object.FindObjectsByType<Transform>(FindObjectsSortMode.None)
                    .Where(x => x.name.StartsWith(s.target) && x.gameObject.activeInHierarchy).OrderBy(x => (x.position - zp).sqrMagnitude).FirstOrDefault();
                if (!a) Debug.LogWarning("[HoE Rec] no object " + s.target);
                return a;
            }
            return null;
        }

        static (Vector3 pos, Vector3 look) RecPose(Shot s, Transform anchor, ref float smoothYaw, bool first)
        {
            var origin = Vector3.zero; var frame = Quaternion.identity;
            if (anchor)
            {
                origin = anchor.position;
                if (s.local)
                {
                    // the anchor's heading, smoothed so a car's small wobbles do not shake the picture
                    float yaw = anchor.eulerAngles.y;
                    smoothYaw = first ? yaw : Mathf.LerpAngle(smoothYaw, yaw, 0.12f);
                    frame = Quaternion.Euler(0f, smoothYaw, 0f);
                }
            }
            return (origin + frame * V(s.pos, new Vector3(0f, 20f, -20f)), origin + frame * V(s.look, Vector3.zero));
        }

        static void StartRec(Rec r)
        {
            if (Core.FrameRecorder.Active) { Debug.LogWarning("[HoE Rec] already recording; skipped " + r.name); return; }
            var go = new GameObject("_FrameRecorder");
            var rec = go.AddComponent<Core.FrameRecorder>();
            rec.folder = Path.Combine(VideoDir, r.name);
            rec.fps = Mathf.Clamp(r.fps, 10, 60);
            rec.frames = Mathf.Max(1, Mathf.RoundToInt(r.seconds * rec.fps));
            rec.hud = r.hud;
            if (r.padAt >= 0f) _padAtTime = Time.time + r.padAt;
            string label = r.hud ? "game view + HUD" : r.heroCam ? "Zain's camera" : "free camera";
            if (r.heroCam)
            {
                var z = Hero("Zain");
                rec.sourceCam = z ? z.GetComponentInChildren<Camera>() : null;
            }
            else if (!r.hud)
            {
                var from = r.from; var to = r.to;
                bool hasTo = to != null && to.pos != null && to.pos.Length >= 3;
                var a0 = RecAnchor(from);
                var a1 = hasTo ? (to.follow == from.follow && to.target == from.target ? a0 : RecAnchor(to)) : a0;
                float y0 = 0f, y1 = 0f; bool first = true;
                float fov0 = from.fov > 1f ? from.fov : 60f, fov1 = r.fovTo > 1f ? r.fovTo : (hasTo && to.fov > 1f ? to.fov : fov0);
                float orbit = r.orbit; bool linear = r.linear, rise = r.rise;
                rec.Pose = t =>
                {
                    float e = linear ? t : t * t * (3f - 2f * t);
                    var p0 = RecPose(from, a0, ref y0, first);
                    var p1 = hasTo ? RecPose(to, a1, ref y1, first) : p0;
                    first = false;
                    var pos = Vector3.Lerp(p0.pos, p1.pos, e);
                    var look = Vector3.Lerp(p0.look, p1.look, e);
                    if (rise && p0.pos.y > 1f && p1.pos.y > p0.pos.y + 1f)
                    {
                        float yy = p0.pos.y * Mathf.Pow(p1.pos.y / p0.pos.y, e);
                        float u = (yy - p0.pos.y) / (p1.pos.y - p0.pos.y);
                        pos = Vector3.Lerp(p0.pos, p1.pos, u); pos.y = yy;
                        look = Vector3.Lerp(p0.look, p1.look, u);
                    }
                    if (Mathf.Abs(orbit) > 0.01f) pos = look + Quaternion.Euler(0f, orbit * e, 0f) * (pos - look);
                    return (pos, look, Mathf.Lerp(fov0, fov1, e));
                };
            }
            string name = r.name;
            rec.OnDone = n => Debug.Log($"[HoE Rec] {name}: {n} frames ({label}) -> {Path.Combine(VideoDir, name)}");
            Debug.Log($"[HoE Rec] recording {name}: {r.seconds:0.0} s at {rec.fps} fps ({label})");
        }

        static void Capture(Request r)
        {
            Directory.CreateDirectory(Dir);
            foreach (var s in r.shots ?? new Shot[0])
            {
                Camera cam = null; GameObject temp = null;
                if (s.follow == "HeroCamera")
                {
                    var hero = Hero("Zain") ?? Hero("Nour");
                    cam = hero ? hero.GetComponentInChildren<Camera>() : null;
                }
                if (cam == null)
                {
                    temp = new GameObject("_CaptureCam");
                    cam = temp.AddComponent<Camera>();
                    cam.nearClipPlane = 0.1f; cam.farClipPlane = 7000f; cam.fieldOfView = s.fov;
                    var data = temp.AddComponent<UniversalAdditionalCameraData>();
                    data.renderPostProcessing = true; data.antialiasing = AntialiasingMode.FastApproximateAntialiasing;
                    var origin = Vector3.zero; var frame = Quaternion.identity;
                    Transform anchor = null;
                    if (!string.IsNullOrEmpty(s.follow)) anchor = Hero(s.follow);
                    else if (!string.IsNullOrEmpty(s.target))
                    {
                        // the object nearest Zain whose name starts with it (prefab copies, numbered names)
                        var z = Hero("Zain"); var zp = z ? z.position : Vector3.zero;
                        anchor = UnityEngine.Object.FindObjectsByType<Transform>(FindObjectsSortMode.None)
                            .Where(x => x.name.StartsWith(s.target) && x.gameObject.activeInHierarchy).OrderBy(x => (x.position - zp).sqrMagnitude).FirstOrDefault();
                        if (!anchor) Debug.LogWarning("[HoE CaptureBridge] no object " + s.target);
                    }
                    if (anchor) { origin = anchor.position; if (s.local) frame = Quaternion.Euler(0f, anchor.eulerAngles.y, 0f); }
                    var p = origin + frame * V(s.pos, new Vector3(0f, 20f, -20f));
                    var l = origin + frame * V(s.look, Vector3.zero);
                    temp.transform.position = p;
                    temp.transform.rotation = Quaternion.LookRotation((l - p).sqrMagnitude > 1e-4f ? l - p : Vector3.forward);
                }
                var rt = new RenderTexture(r.width, r.height, 24, RenderTextureFormat.ARGB32);
                var prevTarget = cam.targetTexture; var prevRect = cam.rect;
                cam.targetTexture = rt; cam.rect = new Rect(0, 0, 1, 1);
                var req = new RenderPipeline.StandardRequest { destination = rt };
                if (RenderPipeline.SupportsRenderRequest(cam, req)) RenderPipeline.SubmitRenderRequest(cam, req);
                else cam.Render();
                var prev = RenderTexture.active; RenderTexture.active = rt;
                var tex = new Texture2D(r.width, r.height, TextureFormat.RGB24, false);
                tex.ReadPixels(new Rect(0, 0, r.width, r.height), 0, 0); tex.Apply();
                RenderTexture.active = prev;
                cam.targetTexture = prevTarget; cam.rect = prevRect;
                File.WriteAllBytes(Path.Combine(Dir, $"{r.id}_{s.name}.png"), tex.EncodeToPNG());
                UnityEngine.Object.DestroyImmediate(tex); rt.Release(); UnityEngine.Object.DestroyImmediate(rt);
                if (temp) UnityEngine.Object.DestroyImmediate(temp);
            }
            Debug.Log($"[HoE CaptureBridge] {r.shots?.Length ?? 0} shots written to {Dir}");
        }
    }
}
