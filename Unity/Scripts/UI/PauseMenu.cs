using System.Collections.Generic;
using HeroesOfEgypt.AI;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using UnityEngine;
using UnityEngine.UI;

namespace HeroesOfEgypt.UI
{
    /// <summary>
    /// Pause menu (Esc / gamepad Start; not while a conversation is open): Resume, Restart Chapter, Missions (the 10 levels
    /// with their stars and best times; a finished level can be played again), Settings, Main Menu, Quit.
    /// Freezes time and audio, locks both heroes and their cameras, and restores everything on resume.
    /// </summary>
    public class PauseMenu : MonoBehaviour
    {
        public static bool IsPaused { get; private set; }

        Canvas _canvas;
        UiPalette _pal;
        RectTransform _root, _panel;
        CanvasGroup _group;
        bool _inSettings, _inMissions, _dialogueWasOpen;
        int _openedFrame;
        float _prevTimeScale = 1f;
        bool _prevCursorVisible;
        CursorLockMode _prevCursorLock;
        readonly Dictionary<HeroController, bool> _locks = new Dictionary<HeroController, bool>();
        readonly List<Behaviour> _frozenCameras = new List<Behaviour>();

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics() => IsPaused = false;

        void Update()
        {
            if (!IsPaused)
            {
                bool blocked = UiBlockers.AnyOpen || _dialogueWasOpen || UiServices.LoadingVisible || UiModal.Top;
                if (!blocked && UiInput.PausePressed()) Pause();
                return;
            }
            if (Time.frameCount == _openedFrame) return;
            if (UiModal.HandleCancel()) return;
            if (_inSettings || _inMissions)
            {
                if (UiInput.CancelPressed()) { UiAudio.Play(UiAudio.Back); ShowRoot(); }
                return;
            }
            if (UiInput.PausePressed() || UiInput.CancelPressed()) Resume();
        }

        void LateUpdate() => _dialogueWasOpen = UiBlockers.AnyOpen;

        void OnDestroy() { if (IsPaused) Resume(); }

        public void Pause()
        {
            if (IsPaused) return;
            IsPaused = true;
            _openedFrame = Time.frameCount;
            _prevTimeScale = Time.timeScale > 0f ? Time.timeScale : 1f;
            Time.timeScale = 0f;
            AudioListener.pause = true;
            _prevCursorVisible = Cursor.visible; _prevCursorLock = Cursor.lockState;
            Cursor.visible = true; Cursor.lockState = CursorLockMode.None;

            _locks.Clear();
            var jm = HeroJoinManager.Instance;
            if (jm)
                foreach (var p in jm.Players)
                {
                    var h = p ? p.GetComponent<HeroController>() : null;
                    if (!h) continue;
                    _locks[h] = h.InputLocked;
                    h.InputLocked = true;
                }
            _frozenCameras.Clear();
            foreach (var cam in FindObjectsByType<ThirdPersonCamera>(FindObjectsSortMode.None))
                if (cam.enabled) { cam.enabled = false; _frozenCameras.Add(cam); }

            if (!_canvas || _pal != UiTheme.Current) BuildCanvas();
            _canvas.gameObject.SetActive(true);
            ShowRoot();
        }

        public void Resume()
        {
            if (!IsPaused) return;
            IsPaused = false;
            Time.timeScale = _prevTimeScale;
            AudioListener.pause = false;
            Cursor.visible = _prevCursorVisible; Cursor.lockState = _prevCursorLock;
            foreach (var kv in _locks) if (kv.Key) kv.Key.InputLocked = kv.Value;
            _locks.Clear();
            foreach (var c in _frozenCameras) if (c) c.enabled = true;
            _frozenCameras.Clear();
            if (_canvas) _canvas.gameObject.SetActive(false);
            if (UnityEngine.EventSystems.EventSystem.current) UnityEngine.EventSystems.EventSystem.current.SetSelectedGameObject(null);
        }

        void BuildCanvas()
        {
            if (_canvas) Destroy(_canvas.gameObject);
            _pal = UiTheme.Current;
            _canvas = UiFactory.Canvas("PauseCanvas", 60, transform, true);
            _root = (RectTransform)_canvas.transform;
            _group = _canvas.gameObject.AddComponent<CanvasGroup>();
            UiFactory.Img(_root, "Dim", null, Color.Lerp(Color.black, _pal.Backdrop, 0.5f).A(0.78f), true).rectTransform.Stretch();
            UiFactory.Pattern(_root, _pal.Accent.A(0.04f), 1.4f);
            var glow = UiFactory.Img(_root, "Glow", UiSprites.Glow, _pal.Accent2.A(0.12f));
            glow.rectTransform.At(new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(1600f, 1200f));
        }

        void NewPanel(float width, float height)
        {
            if (_panel) { _panel.gameObject.SetActive(false); Destroy(_panel.gameObject); }
            _panel = UiFactory.Panel(_root, "Panel", _pal, 24, 1f, _pal.Panel.A(0.96f), 0.8f);
            _panel.At(new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(width, height));
            UiFactory.Pattern(_panel, _pal.Accent.A(0.035f), 0.8f).rectTransform.Stretch(8f, 8f, 8f, 8f);
        }

        void Header(string title, string arabic, float y)
        {
            var t = UiFactory.Label(_panel, "Title", UiFactory.Spaced(title), 38, _pal.Text, TextAnchor.MiddleCenter, UiTheme.Display, FontStyle.Bold, true);
            t.rectTransform.At(new Vector2(0.5f, 1f), new Vector2(0f, y), new Vector2(600f, 54f), new Vector2(0.5f, 1f));
            t.gameObject.AddComponent<UiGradient>().Set(Color.white, Color.Lerp(_pal.Accent, Color.white, 0.2f));
            var a = UiFactory.Label(_panel, "Arabic", "", 36, _pal.Accent2, TextAnchor.MiddleCenter, UiTheme.Arabic, FontStyle.Bold);
            a.text = ArabicShaper.Fix(arabic);
            a.rectTransform.At(new Vector2(0.5f, 1f), new Vector2(0f, y - 54f), new Vector2(600f, 54f), new Vector2(0.5f, 1f));
        }

        void ShowRoot()
        {
            _inSettings = false; _inMissions = false;
            bool inStory = StoryProgress.HasSave && StoryProgress.Current != StoryChapter.Credits;
            NewPanel(640f, inStory ? 772f : 700f);
            Header("Paused", "إيقاف مؤقت", -30f);
            float y = -146f;
            if (inStory)
            {
                var c = StoryProgress.Current;
                var ch = UiFactory.Label(_panel, "Chapter", OverlayUI.ChapterLabel(c) + "  ·  " + StoryProgress.Title(c), 20, _pal.Accent, TextAnchor.MiddleCenter, UiTheme.Body, FontStyle.Bold);
                ch.rectTransform.At(new Vector2(0.5f, 1f), new Vector2(0f, y), new Vector2(580f, 28f), new Vector2(0.5f, 1f));
                var sub = UiFactory.Label(_panel, "Place", StoryProgress.Subtitle(c), 16, _pal.TextMuted, TextAnchor.MiddleCenter);
                sub.rectTransform.At(new Vector2(0.5f, 1f), new Vector2(0f, y - 28f), new Vector2(580f, 24f), new Vector2(0.5f, 1f));
                y -= 64f;
            }
            UiFactory.Ornament(_panel, _pal, 420f).At(new Vector2(0.5f, 1f), new Vector2(0f, y - 6f), new Vector2(420f, 20f), new Vector2(0.5f, 1f));
            y -= 44f;

            var items = new List<Selectable>();
            void Add(string label, System.Action a)
            {
                var b = UiFactory.Button(_panel, label, _pal, a, ButtonStyle.Normal, null, 23);
                ((RectTransform)b.transform).At(new Vector2(0.5f, 1f), new Vector2(0f, y), new Vector2(440f, 60f), new Vector2(0.5f, 1f));
                items.Add(b);
                y -= 72f;
            }
            Add("Resume", Resume);
            if (inStory)
                Add("Restart Chapter", () => UiFactory.Confirm(_root, _pal, "Restart chapter?",
                    $"“{StoryProgress.Title(StoryProgress.Current)}” starts again from the beginning.", "Restart", "Cancel", RestartChapter));
            Add($"Missions  ·  {StoryLevels.TotalStars}/{StoryLevels.Order.Length * 3} stars", ShowMissions);
            Add("Settings", ShowSettings);
            Add("Main Menu", () => UiFactory.Confirm(_root, _pal, "Return to the main menu?",
                "Your chapter is saved. The current mission will start again next time.", "Main Menu", "Cancel", GoToMainMenu));
            Add("Quit Game", () => UiFactory.Confirm(_root, _pal, "Quit the game?", "Your chapter is saved.", "Quit", "Cancel", Quit));
            UiFactory.LinkVertical(items);

            var hint = UiFactory.Label(_panel, "Hint", "Esc / Start: resume     ·     B / Esc: back     ·     F1: developer overlay", 15, _pal.TextMuted, TextAnchor.MiddleCenter);
            hint.rectTransform.At(new Vector2(0.5f, 0f), new Vector2(0f, 22f), new Vector2(600f, 24f), new Vector2(0.5f, 0f));
            UiFactory.Select(items[0]);
        }

        void ShowSettings()
        {
            _inSettings = true;
            NewPanel(860f, 730f);
            Header("Settings", "الإعدادات", -26f);
            var area = UiFactory.Rect("Area", _panel).Stretch(50f, 50f, 150f, 36f);
            var first = SettingsPanel.Build(area, _pal, ShowRoot);
            UiFactory.Select(first);
        }

        // ---------------- the Missions board: the 11 levels, their stars and best times ----------------

        void ShowMissions()
        {
            _inMissions = true;
            NewPanel(1000f, 940f);
            Header("Missions", "المهمات", -26f);
            var sum = UiFactory.Label(_panel, "Total", $"{StoryLevels.TotalStars} / {StoryLevels.Order.Length * 3} stars   ·   play a finished level again to earn more stars",
                                      18, _pal.TextMuted, TextAnchor.MiddleCenter);
            sum.rectTransform.At(new Vector2(0.5f, 1f), new Vector2(0f, -140f), new Vector2(920f, 26f), new Vector2(0.5f, 1f));

            var items = new List<Selectable>();
            Selectable current = null;
            bool all = GameSettings.PresentationMode;
            int reached = StoryLevels.ReachedIndex;
            var director = StoryDirector.Instance;
            float y = -178f;
            for (int i = 0; i < StoryLevels.Order.Length; i++)
            {
                var c = StoryLevels.Order[i];
                bool built = director != null ? director.Setup(c) != null : StoryLevels.IsBuilt(c);
                bool unlocked = (all || i <= reached) && built;
                var row = LevelRow(_panel, _pal, c, i + 1, unlocked, built, unlocked ? () => PlayLevel(c) : (System.Action)null);
                ((RectTransform)row.transform).At(new Vector2(0.5f, 1f), new Vector2(0f, y), new Vector2(920f, 52f), new Vector2(0.5f, 1f));
                if (unlocked) { items.Add(row); if (StoryProgress.Current == c) current = row; }
                y -= 56f;
            }
            var back = UiFactory.Button(_panel, "Back", _pal, () => { UiAudio.Play(UiAudio.Back); ShowRoot(); });
            ((RectTransform)back.transform).At(new Vector2(0.5f, 0f), new Vector2(0f, 24f), new Vector2(300f, 54f), new Vector2(0.5f, 0f));
            items.Add(back);
            UiFactory.LinkVertical(items);
            UiFactory.Select(current != null ? current : items[0]);
        }

        void PlayLevel(StoryChapter c)
        {
            Resume();
            StoryProgress.Play(c);      // the StoryDirector fades out and starts that level (the same one = a restart)
        }

        /// <summary>
        /// One level as a row (the pause menu's Missions board and the main menu's Chapter Select): number, English and
        /// Arabic title, three stars (earned in gold) and the best time. A locked level (not reached yet) or one the world
        /// scene does not have yet is greyed out and cannot be picked.
        /// </summary>
        public static Button LevelRow(Transform parent, UiPalette pal, StoryChapter c, int number, bool unlocked, bool built, System.Action onPick)
        {
            bool campus = UiTheme.IsCampusChapter(c);
            var tint = campus ? UiTheme.Campus.Accent : pal.Accent;
            bool current = StoryProgress.HasSave && StoryProgress.Current == c;
            var b = UiFactory.Button(parent, "", pal, onPick, ButtonStyle.Normal);
            b.name = $"Level_{number}_{c}";
            b.interactable = unlocked;
            var rt = (RectTransform)b.transform;
            var fx = b.GetComponent<FancyButton>();
            fx.fillNormal = pal.PanelSoft.A(0.55f); fx.fillSelected = Color.Lerp(pal.PanelSoft, tint, 0.28f).A(0.95f);
            fx.ringNormal = tint.A(current ? 0.6f : 0.18f); fx.ringSelected = tint;
            fx.label.gameObject.SetActive(false);

            var badgeCol = current ? pal.Accent2 : tint;
            var badge = UiFactory.Img(rt, "Badge", UiSprites.CircleRing, badgeCol);
            badge.rectTransform.At(new Vector2(0f, 0.5f), new Vector2(34f, 0f), new Vector2(40f, 40f), new Vector2(0.5f, 0.5f));
            var num = UiFactory.Label(badge.rectTransform, "Num", number.ToString(), 20, badgeCol, TextAnchor.MiddleCenter, UiTheme.Display, FontStyle.Bold);
            num.rectTransform.Stretch();

            var title = UiFactory.Label(rt, "Title", StoryProgress.Title(c), 22, pal.Text, TextAnchor.MiddleLeft, UiTheme.Body, FontStyle.Bold);
            title.rectTransform.anchorMin = new Vector2(0f, 0f); title.rectTransform.anchorMax = new Vector2(1f, 1f);
            title.rectTransform.offsetMin = new Vector2(66f, 0f); title.rectTransform.offsetMax = new Vector2(-430f, 0f);
            title.horizontalOverflow = HorizontalWrapMode.Overflow;
            fx.label = title; fx.labelNormal = pal.Text; fx.labelSelected = Color.white;

            var ar = UiFactory.Label(rt, "Arabic", "", 26, campus ? UiTheme.Campus.Accent2 : pal.Accent2, TextAnchor.MiddleRight, UiTheme.Arabic, FontStyle.Bold);
            ar.text = ArabicShaper.Fix(StoryProgress.TitleArabic(c));
            ar.horizontalOverflow = HorizontalWrapMode.Overflow;
            ar.rectTransform.At(new Vector2(1f, 0.5f), new Vector2(-236f, 0f), new Vector2(190f, 52f), new Vector2(1f, 0.5f));

            int stars = StoryLevels.Stars(c);
            var row = UiFactory.Rect("Stars", rt).At(new Vector2(1f, 0.5f), new Vector2(-120f, 0f), new Vector2(94f, 26f), new Vector2(1f, 0.5f));
            for (int k = 0; k < 3; k++)
            {
                var s = UiFactory.Img(row, "Star" + (k + 1), UiSprites.Star5, k < stars ? pal.Accent : pal.TextMuted.A(0.3f));
                s.rectTransform.At(new Vector2(0f, 0.5f), new Vector2(k * 34f, 0f), new Vector2(26f, 26f), new Vector2(0f, 0.5f));
            }

            string right = !built ? "Soon" : !unlocked ? "Locked" : StoryLevels.Best(c) > 0f ? StoryLevels.Clock(StoryLevels.Best(c)) : "--:--";
            var best = UiFactory.Label(rt, "Best", right, unlocked ? 18 : 16, unlocked ? pal.Text : pal.TextMuted, TextAnchor.MiddleRight, UiTheme.Body,
                                       unlocked ? FontStyle.Bold : FontStyle.Italic);
            best.horizontalOverflow = HorizontalWrapMode.Overflow;
            best.rectTransform.At(new Vector2(1f, 0.5f), new Vector2(-18f, 0f), new Vector2(92f, 30f), new Vector2(1f, 0.5f));

            if (!unlocked) { var g = b.gameObject.AddComponent<CanvasGroup>(); g.alpha = 0.5f; }
            return b;
        }

        void RestartChapter()
        {
            var c = StoryProgress.Current;
            Resume();
            StoryProgress.Play(c);      // the story restarts the chapter (and loads its scene if it is elsewhere)
        }

        void GoToMainMenu()
        {
            Resume();
            UiServices.LoadScene(GameScenes.MainMenu, "Heroes of Egypt", "أبطال مصر", "Back to the main menu");
        }

        static void Quit()
        {
#if UNITY_EDITOR
            UnityEditor.EditorApplication.isPlaying = false;
#else
            Application.Quit();
#endif
        }
    }
}
