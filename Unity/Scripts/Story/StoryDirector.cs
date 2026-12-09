using System;
using System.Collections;
using System.Collections.Generic;
using HeroesOfEgypt.Core;
using HeroesOfEgypt.Missions;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Seasons;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.SceneManagement;

namespace HeroesOfEgypt.Story
{
    /// <summary>
    /// Runs the story in the open-world scene (one per scene). Reads StoryProgress.Current and, for each chapter: fades out,
    /// sets the real date and time on the GameClock and the season mode, moves both heroes to the chapter's start (a "taxi
    /// ride" or the SUTech bus when the place is far away), shows the chapter card, fades in and begins the chapter's mission.
    /// When the mission completes it plays the mission's outro and calls StoryProgress.CompleteAndAdvance; a failed mission
    /// restarts its chapter. Debug keys (editor / development builds): F9 finish the chapter, F10 restart it, Shift+F9 back one.
    /// </summary>
    [DefaultExecutionOrder(-40)]
    public class StoryDirector : MonoBehaviour
    {
        [Serializable]
        public class ChapterSetup
        {
            public StoryChapter chapter;
            public Mission mission;
            public Transform zainStart, nourStart;
            [Tooltip("0 = eve of Ramadan (29 Sha'ban), 1..29 = day of Ramadan 1448 (Umm al-Qura). -1 = use the date below.")]
            public int ramadanDay = -1;
            public int year = 2026, month = 10, day = 4;
            [Range(0f, 24f)] public float startHour = 9.5f;
            public SeasonManager.Mode season = SeasonManager.Mode.FollowDate;
            [Tooltip("Game minutes per real second during the chapter.")]
            public float clockSpeed = 0.25f;
            [Tooltip("Shown during the fade when the heroes travel here from far away (taxi, university bus, a walk down El-Moez).")]
            [TextArea] public string travelNote = "";

            public DateTime StartTime()
            {
                DateTime d;
                if (ramadanDay >= 0)
                    d = ramadanDay == 0 ? StoryProgress.RamadanDate(1).AddDays(-1) : StoryProgress.RamadanDate(ramadanDay);
                else
                    d = new DateTime(Mathf.Clamp(year, 1950, 2100), Mathf.Clamp(month, 1, 12), Mathf.Clamp(day, 1, DateTime.DaysInMonth(Mathf.Clamp(year, 1950, 2100), Mathf.Clamp(month, 1, 12))));
                return d.Date.AddHours(Mathf.Clamp(startHour, 0f, 23.99f));
            }
        }

        public static StoryDirector Instance { get; private set; }

        public List<ChapterSetup> chapters = new List<ChapterSetup>();
        [Tooltip("Further than this from the next chapter's start = a ride (taxi / bus) with a travel note.")]
        public float farDistance = 150f;
        public bool debugKeys = true;

        public StoryChapter CurrentChapter { get; private set; }
        public bool Running { get; private set; }

        Coroutine _routine;
        bool _suppress, _booted, _endCard;
        string _failReason;
        readonly HashSet<HeroController> _placed = new HashSet<HeroController>();
        GUIStyle _endTitle, _endText;

        void Awake()
        {
            if (Instance != null && Instance != this) { Debug.LogWarning("[Story] Two StoryDirectors in the scene; this one is disabled."); enabled = false; return; }
            Instance = this;
        }

        void OnEnable() { StoryProgress.ChapterChanged += OnChapterChanged; }
        void OnDisable() { StoryProgress.ChapterChanged -= OnChapterChanged; StoryHeroes.HoldAll(false); }
        void OnDestroy() { if (Instance == this) Instance = null; }

        void Start() => StartCoroutine(Boot());

        public ChapterSetup Setup(StoryChapter c)
        {
            foreach (var s in chapters) if (s != null && s.chapter == c) return s;
            return null;
        }

        IEnumerator Boot()
        {
            StoryEvents.Fade(1f, 0f);
            float t = 0f;
            while ((HeroJoinManager.Instance == null || StoryHeroes.Count == 0) && t < 8f) { t += Time.unscaledDeltaTime; yield return null; }
            yield return null; yield return null;              // let every hero run Start (input actions, first teleport)

            if (SceneManager.GetActiveScene().name == GameScenes.Ramadan) StoryLevels.RememberBuilt(ch => Setup(ch) != null);
            var c = StoryProgress.Current;
            if (Setup(c) == null)
            {
                // a level this scene does not have yet (picked from a menu): the next one it has; otherwise (the scene was
                // opened directly in the editor) the first chapter it has
                var next = StoryLevels.IsLevel(c) ? StoryLevels.Next(c, ch => Setup(ch) != null) : StoryChapter.Credits;
                if (next != StoryChapter.Credits) c = next;
                else
                {
                    var first = FirstChapter();
                    if (first == null) { StoryEvents.Fade(0f, 0.5f); yield break; }
                    c = first.chapter;
                }
                _suppress = true; StoryProgress.Current = c; _suppress = false;
            }
            _booted = true;
            // chapters before this one are already done: show their results in the world (decorations, the lantern)
            foreach (var s in chapters)
                if (s != null && StoryLevels.Index(s.chapter) < StoryLevels.Index(c) && s.mission is StoryMission sm) sm.ApplyCompletedState();
            Run(c, true);
        }

        ChapterSetup FirstChapter()
        {
            ChapterSetup best = null;
            foreach (var s in chapters) if (s != null && (best == null || StoryLevels.Index(s.chapter) < StoryLevels.Index(best.chapter))) best = s;
            return best;
        }

        void OnChapterChanged(StoryChapter c)
        {
            if (_suppress || !_booted || !isActiveAndEnabled) return;
            if (Setup(c) == null) return;                                     // another scene (Credits -> main menu)
            if (GameScenes.For(c) != SceneManager.GetActiveScene().name && SceneManager.GetActiveScene().name != GameScenes.Campus) return;   // a scene load follows
            Run(c, false);
        }

        /// <summary>Start (or restart) a chapter in this scene.</summary>
        public void Run(StoryChapter c, bool boot = false)
        {
            if (_routine != null) StopCoroutine(_routine);
            _routine = StartCoroutine(ChapterRoutine(c, boot));
        }

        IEnumerator ChapterRoutine(StoryChapter c, bool boot)
        {
            var s = Setup(c);
            if (s == null) yield break;
            var previous = Running ? Setup(CurrentChapter) : null;
            CurrentChapter = c;
            Running = true;
            _endCard = false;

            while (true)
            {
                // ---- leave the previous chapter behind the black ----
                if (!boot) { StoryEvents.Fade(1f, 0.6f); yield return Wait(0.7f); }
                StoryHeroes.LockAll(false);
                StoryHeroes.HoldAll(true);                  // the old level's rooms are about to go: nobody falls through
                StoryChoiceUI.Cancel();
                LanternCraftUI.Cancel();
                StoryDialogue.ForceClose();
                if (previous != null && previous.mission != null)
                {
                    if (previous.mission is StoryMission pm) pm.OnChapterExit();
                    if (previous.mission.State == MissionState.Active) previous.mission.ResetMission();
                }
                ShowChapterObjects(s);
                HeroesOfEgypt.Players.HeroOutfit.Formal = c == StoryChapter.Graduation;     // presentation day: suit and formal dress

                // ---- the trip ----
                bool far = s.zainStart != null && !StoryHeroes.AnyWithin(s.zainStart.position, farDistance);
                if (far && !boot && !string.IsNullOrEmpty(s.travelNote)) { StoryEvents.Toast(s.travelNote); yield return Wait(2.4f); }
                else if (boot && !string.IsNullOrEmpty(s.travelNote) && far) StoryEvents.Toast(s.travelNote);

                // ---- time, season, places ----
                var clock = GameClock.Instance;
                if (clock != null)
                {
                    clock.Paused = false;
                    clock.SetDateTime(s.StartTime());
                    clock.GameMinutesPerSecond = s.clockSpeed;
                }
                if (SeasonManager.Instance != null) SeasonManager.Instance.SetMode(s.season);
                if (s.mission != null && s.mission.State != MissionState.NotStarted) s.mission.ResetMission();
                if (s.mission is StoryMission sm) sm.ResetScene();
                PlaceHeroes(s);
                StoryHeroes.HoldAll(false);
                yield return Wait(0.5f);
                StoryEvents.Fade(0f, 1.1f);
                StoryEvents.ChapterCard(StoryProgress.Title(c), StoryProgress.Subtitle(c));
                yield return Wait(3.2f);

                // ---- play ----
                if (s.mission == null) break;
                _failReason = null;
                s.mission.onFailed.RemoveListener(OnFailed);
                s.mission.onFailed.AddListener(OnFailed);
                if (s.mission is StoryMission timed && timed.twoStarSeconds <= 0f && timed.threeStarSeconds <= 0f)
                {
                    var d = StoryLevels.DefaultStarSeconds(c);           // no times set in the scene: the level's defaults
                    timed.twoStarSeconds = d.x; timed.threeStarSeconds = d.y;
                }
                s.mission.Begin();
                float started = Time.time;                  // game time: the pause menu and the map do not count
                while (s.mission.State == MissionState.Active) yield return null;
                if (s.mission.State == MissionState.Completed)
                {
                    float seconds = Time.time - started;
                    int stars = s.mission is StoryMission rated ? rated.EvaluateStars(seconds) : 1;
                    if (StoryLevels.IsLevel(c)) StoryLevels.Record(c, stars, seconds);
                    break;
                }

                // failed: say why, then the chapter starts again
                StoryEvents.Toast(string.IsNullOrEmpty(_failReason) ? "Let's try that again." : _failReason);
                yield return Wait(4f);
                previous = s;
                boot = false;
            }

            if (s.mission is StoryMission done) yield return done.Outro();
            Advance(c);
        }

        void OnFailed(string reason) => _failReason = reason;

        void Advance(StoryChapter done)
        {
            var next = StoryLevels.Next(done, ch => Setup(ch) != null);   // a level this scene does not have yet is skipped
            if (next == StoryChapter.Credits && !Application.CanStreamedLevelBeLoaded(GameScenes.MainMenu))
            {
                // no main menu scene yet: end card here
                _suppress = true; StoryProgress.Current = next; _suppress = false;
                Running = false;
                _endCard = true;
                StoryHeroes.LockAll(true);
                StoryEvents.Fade(0.85f, 1.5f);
                return;
            }
            Running = Setup(next) != null;
            StoryProgress.Play(next);                     // same scene -> OnChapterChanged runs the next level
        }

        void ShowChapterObjects(ChapterSetup current)
        {
            foreach (var s in chapters)
            {
                if (s == null || !(s.mission is StoryMission sm) || sm.chapterOnlyObjects == null) continue;
                foreach (var go in sm.chapterOnlyObjects) if (go != null && s != current) go.SetActive(false);
            }
            if (current?.mission is StoryMission cur && cur.chapterOnlyObjects != null)
                foreach (var go in cur.chapterOnlyObjects) if (go != null) go.SetActive(true);
        }

        void PlaceHeroes(ChapterSetup s)
        {
            _placed.Clear();
            // out of any car first (a teleport would leave a hero parented to the vehicle)
            foreach (var h in StoryHeroes.All()) if (h.CurrentVehicle != null) h.ExitVehicle();
            StoryHeroes.PlaceBoth(s.zainStart, s.nourStart);
            foreach (var h in StoryHeroes.All())
            {
                _placed.Add(h);
                var st = h.GetComponent<Gameplay.HeroStats>();
                if (st != null && st.health < 100f) st.SetHealth(100f);   // a new level starts fresh
            }
        }

        void Update()
        {
            // a second player joined mid-chapter: Nour arrives next to Zain (HeroJoinManager spawns her at its own spawn point)
            if (Running)
            {
                // a copy: StoryHeroes.Zain / Nour below refill the shared list that All() returns
                foreach (var h in new List<HeroController>(StoryHeroes.All()))
                {
                    if (_placed.Contains(h)) continue;
                    _placed.Add(h);
                    var other = StoryHeroes.IdOf(h) == Gameplay.HeroId.Nour ? StoryHeroes.Zain : StoryHeroes.Nour;
                    if (other != null && other != h)
                    {
                        var p = other.transform.position + other.transform.right * 1.5f;
                        if (Physics.Raycast(p + Vector3.up * 2f, Vector3.down, out var hit, 5f, ~0, QueryTriggerInteraction.Ignore)) p = hit.point;
                        StoryHeroes.Place(h, p, other.transform.rotation);
                    }
                    StoryEvents.Toast(StoryHeroes.NameOf(h) + " joins the adventure!");
                }
            }

            if (!debugKeys || !(Application.isEditor || Debug.isDebugBuild)) return;
            var kb = Keyboard.current;
            if (kb == null) return;
            bool shift = kb.leftShiftKey.isPressed || kb.rightShiftKey.isPressed;
            if (kb.f9Key.wasPressedThisFrame)
            {
                if (shift)
                {
                    var prev = StoryLevels.Previous(CurrentChapter, ch => Setup(ch) != null);
                    if (Setup(prev) != null) { _suppress = true; StoryProgress.Current = prev; _suppress = false; Run(prev); }
                }
                else if (Setup(CurrentChapter)?.mission is StoryMission m) m.DebugSkip();
            }
            if (kb.f10Key.wasPressedThisFrame && Setup(CurrentChapter) != null) Run(CurrentChapter);
        }

        static IEnumerator Wait(float seconds)
        {
            float t = 0f;
            while (t < seconds) { t += Time.unscaledDeltaTime; yield return null; }
        }

        void OnGUI()
        {
            if (!_endCard) return;
            if (_endTitle == null)
            {
                _endTitle = new GUIStyle(GUI.skin.label) { fontSize = 40, fontStyle = FontStyle.Bold, alignment = TextAnchor.MiddleCenter, normal = { textColor = new Color(1f, 0.82f, 0.4f) } };
                _endText = new GUIStyle(GUI.skin.label) { fontSize = 18, alignment = TextAnchor.MiddleCenter, wordWrap = true, normal = { textColor = Color.white } };
            }
            float w = Mathf.Min(900f, Screen.width - 40f);
            var r = new Rect((Screen.width - w) / 2f, Screen.height * 0.22f, w, 70f);
            GUI.Label(r, "Heroes of Egypt - Abtal Masr", _endTitle);
            GUI.Label(new Rect(r.x, r.yMax + 10f, w, 260f),
                "Zain and Nour: from Orientation Day at SUTech to a Ramadan in Islamic Cairo and Downtown, and back for the graduation project.\n\n" +
                "Thank you for playing.\n\n" +
                "A college project, ElSewedy University of Technology (SUTech). Characters: Quaternius (CC0). Textures: Poly Haven (CC0).\n" +
                "Map data (c) OpenStreetMap contributors. Full credits in the project report.\n\n" +
                "Press F10 to play the finale again.", _endText);
        }
    }
}
