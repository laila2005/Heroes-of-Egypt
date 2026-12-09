using System.Collections;
using System.Collections.Generic;
using HeroesOfEgypt.Gameplay;
using HeroesOfEgypt.Missions;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem.UI;
using UnityEngine.SceneManagement;
using UnityEngine.UI;

namespace HeroesOfEgypt.UI
{
    /// <summary>
    /// The UI's always-there part, created automatically before the first scene loads and kept across scene changes:
    ///  - listens to StoryEvents (chapter cards, toasts, subtitles, fades), HeroReputation and Mission events and
    ///    draws them (OverlayUI), plus the full-screen fade and the loading screen;
    ///  - on every scene load: makes sure there is an EventSystem with the Input System UI module, adds the in-game
    ///    HUD + pause menu ("_GameUI") to any scene with a HeroJoinManager, and the main menu to the MainMenu scene;
    ///  - applies the saved settings.
    /// Nothing has to be placed in scenes by hand.
    /// </summary>
    public class UiServices : MonoBehaviour
    {
        public static UiServices Instance { get; private set; }
        public static bool LoadingVisible => Instance && Instance._loading && Instance._loading.Visible;
        /// <summary>The level title card (or the loading screen) covers the screen.</summary>
        public static bool CardVisible => LoadingVisible || (Instance && Instance._overlay && Instance._overlay.CardVisible);

        OverlayUI _overlay;
        LoadingScreen _loading;
        Image _fade;
        Coroutine _fadeRoutine;
        int _lastRep;
        string _lastRank;
        readonly HashSet<Mission> _hooked = new HashSet<Mission>();
        readonly Dictionary<Mission, string> _failReason = new Dictionary<Mission, string>();

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics() => Instance = null;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        static void Boot()
        {
            if (Instance) return;
            var go = new GameObject("_UIServices");
            DontDestroyOnLoad(go);
            go.AddComponent<UiServices>();
        }

        void Awake()
        {
            if (Instance && Instance != this) { Destroy(gameObject); return; }
            Instance = this;
            GameSettings.ApplyAll();

            var fadeCanvas = UiFactory.Canvas("FadeCanvas", 45, transform, false);
            _fade = UiFactory.Img(fadeCanvas.transform, "Fade", null, Color.black.A(0f));
            _fade.rectTransform.Stretch();
            _fade.gameObject.SetActive(false);

            _overlay = new GameObject("Overlay").AddComponent<OverlayUI>();
            _overlay.transform.SetParent(transform, false);
            _loading = new GameObject("Loading").AddComponent<LoadingScreen>();
            _loading.transform.SetParent(transform, false);

            _lastRep = HeroReputation.Reputation;
            _lastRank = HeroReputation.Rank;

            StoryEvents.ChapterCardRequested += OnCard;
            StoryEvents.ToastRequested += OnToast;
            StoryEvents.SubtitleRequested += OnSubtitle;
            StoryEvents.FadeRequested += OnFade;
            StoryProgress.ChapterChanged += OnChapterChanged;
            HeroReputation.Changed += OnReputation;
            Mission.AnyStateChanged += OnMission;
            SceneManager.sceneLoaded += OnSceneLoaded;
        }

        void Start()
        {
            // in case the first sceneLoaded fired before we subscribed
            var s = SceneManager.GetActiveScene();
            if (s.isLoaded) SetUpScene(s);
        }

        void OnDestroy()
        {
            if (Instance != this) return;
            StoryEvents.ChapterCardRequested -= OnCard;
            StoryEvents.ToastRequested -= OnToast;
            StoryEvents.SubtitleRequested -= OnSubtitle;
            StoryEvents.FadeRequested -= OnFade;
            StoryProgress.ChapterChanged -= OnChapterChanged;
            HeroReputation.Changed -= OnReputation;
            Mission.AnyStateChanged -= OnMission;
            SceneManager.sceneLoaded -= OnSceneLoaded;
            Instance = null;
        }

        // ---------- scenes ----------
        void OnSceneLoaded(Scene scene, LoadSceneMode mode)
        {
            if (mode == LoadSceneMode.Single || scene == SceneManager.GetActiveScene()) SetUpScene(scene);
        }

        int _lastSceneHandle = -1;

        void SetUpScene(Scene scene)
        {
            if (scene.handle == _lastSceneHandle) return;
            _lastSceneHandle = scene.handle;
            UiTheme.Invalidate();
            Time.timeScale = Mathf.Approximately(Time.timeScale, 0f) ? 1f : Time.timeScale;   // never arrive paused
            AudioListener.pause = false;
            EnsureEventSystem(scene);
            _hooked.Clear(); _failReason.Clear();

            if (FindAnyObjectByType<HeroJoinManager>() && !FindAnyObjectByType<GameHud>())
            {
                var go = new GameObject("_GameUI");
                SceneManager.MoveGameObjectToScene(go, scene);
                go.AddComponent<GameHud>();
                go.AddComponent<KindnessHud>();
                go.AddComponent<WorldMap>();
                go.AddComponent<ObjectiveGuide>();
                go.AddComponent<GuideTips>();
                go.AddComponent<PauseMenu>();
            }
            if (scene.name == GameScenes.MainMenu && !FindAnyObjectByType<MainMenuController>())
            {
                var go = new GameObject("_MainMenu");
                SceneManager.MoveGameObjectToScene(go, scene);
                go.AddComponent<MainMenuController>();
            }
            if (scene.name != GameScenes.MainMenu) UiAudio.StopMusic();
            _loading.OnSceneLoaded();
        }

        static void EnsureEventSystem(Scene scene)
        {
            var es = FindAnyObjectByType<EventSystem>();
            if (es)
            {
                // an old StandaloneInputModule only reads the legacy axes: swap in the Input System module (gamepads)
                var legacy = es.GetComponent<StandaloneInputModule>();
                if (legacy && !es.GetComponent<InputSystemUIInputModule>())
                {
                    DestroyImmediate(legacy);
                    es.gameObject.AddComponent<InputSystemUIInputModule>();
                }
                return;
            }
            var go = new GameObject("EventSystem", typeof(EventSystem), typeof(InputSystemUIInputModule));
            SceneManager.MoveGameObjectToScene(go, scene);
        }

        /// <summary>Load a scene behind the loading screen (used by Pause > Main Menu).</summary>
        public static void LoadScene(string scene, string title, string titleArabic, string subtitle)
        {
            if (!Application.CanStreamedLevelBeLoaded(scene))
            {
                Debug.LogError($"[HoE UI] Scene '{scene}' is not in Build Settings. Run 'Heroes of Egypt > Build Main Menu Scene'.");
                OverlayToast($"Scene '{scene}' is not in the build settings", ToastKind.Fail);
                return;
            }
            Time.timeScale = 1f; AudioListener.pause = false;
            if (Instance) Instance.StartCoroutine(Instance.LoadRoutine(scene, title, titleArabic, subtitle));
            else SceneManager.LoadScene(scene);
        }

        IEnumerator LoadRoutine(string scene, string title, string titleArabic, string subtitle)
        {
            _loading.Show(null, title, titleArabic, subtitle);
            yield return null; yield return null;                     // let the loading screen render first
            var op = SceneManager.LoadSceneAsync(scene);
            if (op == null) { _loading.OnSceneLoaded(); yield break; }
            while (!op.isDone) { _loading.SetProgress(op.progress / 0.9f); yield return null; }
        }

        // ---------- story events ----------
        void OnChapterChanged(StoryChapter c)
        {
            UiTheme.Invalidate();
            string target = GameScenes.For(c);
            if (target != SceneManager.GetActiveScene().name && Application.CanStreamedLevelBeLoaded(target))
            {
                // StoryProgress.Play loads the scene right after this event: show the loading screen first
                if (c == StoryChapter.Credits) _loading.Show(c, "Thank you for playing", "شكراً على اللعب", "Credits");
                else _loading.Show(c);
                Time.timeScale = 1f; AudioListener.pause = false;
            }
        }

        void OnCard(string title, string subtitle) { if (_overlay) _overlay.ShowCard(title, subtitle); }
        void OnToast(string text) { if (_overlay) _overlay.Toast(text, ToastKind.Info); }
        void OnSubtitle(string speaker, string line, float seconds) { if (_overlay) _overlay.Subtitle(speaker, line, seconds); }
        void OnFade(float alpha, float seconds) => FadeTo(alpha, seconds);

        public static void OverlayToast(string text, ToastKind kind)
        {
            if (Instance && Instance._overlay) Instance._overlay.Toast(text, kind);
        }

        public void FadeTo(float alpha, float seconds)
        {
            if (_fadeRoutine != null) StopCoroutine(_fadeRoutine);
            _fadeRoutine = StartCoroutine(FadeRoutine(Mathf.Clamp01(alpha), Mathf.Max(0f, seconds)));
        }

        IEnumerator FadeRoutine(float target, float seconds)
        {
            _fade.gameObject.SetActive(true);
            float from = _fade.color.a;
            for (float t = 0f; t < seconds; t += Time.unscaledDeltaTime)
            {
                _fade.color = Color.black.A(Mathf.Lerp(from, target, Mathf.SmoothStep(0f, 1f, t / seconds)));
                yield return null;
            }
            _fade.color = Color.black.A(target);
            if (target <= 0.001f) _fade.gameObject.SetActive(false);
            _fadeRoutine = null;
        }

        void OnReputation(int total, string reason)
        {
            int delta = total - _lastRep;
            _lastRep = total;
            string rank = HeroReputation.Rank;
            if (reason == "reset") { _lastRank = rank; return; }
            if (Gameplay.Kindness.Paying) { _lastRank = rank; return; }    // KindnessHud shows these rewards (and rank-ups)
            if (delta != 0 && _overlay)
            {
                string why = string.IsNullOrEmpty(reason) ? "" : "   " + UiFactory.Colored(reason, UiTheme.Current.TextMuted);
                _overlay.Toast((delta > 0 ? "+" : "") + delta + " Hero Reputation" + why, ToastKind.Reputation);
            }
            if (rank != _lastRank && delta > 0 && _overlay) _overlay.Toast("New rank: " + rank, ToastKind.Rank);
            _lastRank = rank;
        }

        void OnMission(Mission m)
        {
            if (!m || !_overlay) return;
            switch (m.State)
            {
                case MissionState.Active:
                    if (_hooked.Add(m)) m.onFailed.AddListener(r => _failReason[m] = r);
                    _overlay.Toast("New mission: " + m.title, ToastKind.Info);
                    break;
                case MissionState.Completed:
                    _overlay.Toast("Mission complete: " + m.title, ToastKind.Success);
                    UiAudio.Play(UiAudio.MissionComplete);
                    break;
                case MissionState.Failed:
                    _failReason.TryGetValue(m, out var why);
                    _overlay.Toast("Mission failed: " + m.title + (string.IsNullOrEmpty(why) ? "" : " — " + why), ToastKind.Fail);
                    break;
            }
        }
    }
}
