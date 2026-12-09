using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using HeroesOfEgypt.AI;
using HeroesOfEgypt.Core;
using HeroesOfEgypt.Gameplay;
using HeroesOfEgypt.Missions;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Seasons;
using HeroesOfEgypt.Story;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.SceneManagement;
using UnityEngine.UI;

namespace HeroesOfEgypt.UI
{
    /// <summary>
    /// The in-game HUD, added automatically (by UiServices) to every scene with a HeroJoinManager:
    ///  - top left: chapter + current objective (first active mission);
    ///  - top centre: clock, "Ramadan day N", "Maghrib in N min";
    ///  - top right: Hero Reputation and rank;
    ///  - per hero, inside that hero's split-screen viewport: name card with energy bar, the "[E] Talk to ..." hint
    ///    and the objective waypoint (marker with distance, or an edge arrow when it is off screen);
    ///  - "Player 2: press A to join as Nour" while playing alone.
    /// Colours switch between Ramadan night and SUTech purple/teal with the chapter.
    /// </summary>
    public class GameHud : MonoBehaviour
    {
        public static GameHud Instance { get; private set; }

        Canvas _canvas;
        RectTransform _root;
        UiPalette _pal;

        // objective
        CanvasGroup _objGroup;
        Text _objKicker, _objTitle, _objLine, _objHint;
        float _objChangedAt;
        static readonly System.Text.RegularExpressions.Regex ControlsTail =
            new System.Text.RegularExpressions.Regex(@"^(.*?)\s*\(([^()]*)\)\s*$");
        Image _objGlow;
        string _lastObjectiveKey;
        float _objFlash;

        // "next goal" banner: every new story step is announced in the middle of the screen for a few seconds, so a
        // player who has never seen the game always knows what to do next (the top-left card alone was easy to miss)
        CanvasGroup _bannerGroup;
        Text _bannerKicker, _bannerLine, _bannerHint;
        string _bannerPendingLine, _bannerPendingHint;
        float _bannerAt = -99f;
        const float BannerHold = 4.2f;

        // clock
        CanvasGroup _clockGroup;
        Text _clockTime, _clockDate, _clockRamadan, _clockMaghrib;
        GameObject _ramadanRow;

        // reputation
        Text _repValue, _repRank;
        float _repShown = -1f;
        string _rankShown;

        // join hint
        CanvasGroup _joinGroup;
        Text _joinText;

        class HeroView
        {
            public bool BusShown;
            public PlayerInput Input;
            public HeroController Ctrl;
            public HeroStats Stats;
            public Camera Cam;
            public RectTransform Viewport, BarFill, Marker, Arrow;
            public Text Name, Programme, EnergyText, HintText, HintKey, MarkerDist, ArrowDist, Speed, SpeedSub;
            public CanvasGroup SpeedGroup, RadioGroup;
            public Text RadioStation, RadioTrack;
            public string RadioSig;
            public float RadioAt = -99f;
            public Image Avatar, BarFillImg;
            public CanvasGroup Card, Hint, MarkerGroup, ArrowGroup;
            public float BarShown = -1f;
            public string HintShown;
            public RectTransform Tag;
            public RectTransform HealthFill, CondFill;
            public Image HealthFillImg, CondFillImg, HurtFlash;
            public Text HealthText, CondText;
            public CanvasGroup CondGroup;
            public float HealthShown = -1f, HurtAlpha;
            public Vector2 MarkerPos;
            public bool WasOnScreen;
            public Transform LastTarget;
            public float TargetTop = 1.2f;
        }

        readonly List<HeroView> _views = new List<HeroView>();
        float _nextSlowUpdate;
        bool _clockHooked;
        readonly List<IftarCannon> _cannons = new List<IftarCannon>();

        void Awake()
        {
            Instance = this;
            Build();
            HeroStats.AnyHurt += OnHeroHurt;
            StoryMission.StepChanged += OnStoryStep;
        }

        /// <summary>A hero got hurt: their half of the screen flashes red at the edges, harder for a bigger knock.</summary>
        void OnHeroHurt(HeroStats who, float amount, string reason)
        {
            foreach (var v in _views)
                if (v.Stats == who) v.HurtAlpha = Mathf.Max(v.HurtAlpha, Mathf.Clamp(0.3f + amount / 40f, 0.3f, 0.85f));
        }

        void OnDestroy()
        {
            HeroStats.AnyHurt -= OnHeroHurt;
            StoryMission.StepChanged -= OnStoryStep;
            if (Instance == this) Instance = null;
            if (_clockHooked && GameClock.Instance) GameClock.Instance.onMaghrib.RemoveListener(OnMaghrib);
            foreach (var c in _cannons) if (c) c.onIftar.RemoveListener(OnCannon);
        }

        // ---------- building ----------
        void Build()
        {
            if (_canvas) Destroy(_canvas.gameObject);
            _views.Clear();
            _pal = UiTheme.Current;
            _canvas = UiFactory.Canvas("HUDCanvas", 10, transform, false);
            _root = (RectTransform)_canvas.transform;
            _repShown = -1f; _rankShown = null; _lastObjectiveKey = null;
            BuildObjective();
            BuildBanner();
            BuildClock();
            BuildReputation();
            BuildJoinHint();
        }

        void BuildObjective()
        {
            var p = UiFactory.Panel(_root, "Objective", _pal, 14, 0.82f);
            p.At(new Vector2(0f, 1f), new Vector2(20f, -18f), new Vector2(480f, 0f), new Vector2(0f, 1f));
            _objGroup = p.gameObject.AddComponent<CanvasGroup>();
            _objGroup.alpha = 0f;
            _objGlow = UiFactory.Img(p, "Glow", UiSprites.Shadow(18, 22), _pal.Accent.A(0f));
            _objGlow.IgnoreLayout().rectTransform.Stretch(-22f, -22f, -22f, -22f);
            _objGlow.transform.SetSiblingIndex(0);
            UiFactory.VLayout(p.gameObject, 16, 16, 10, 11, 3f, TextAnchor.UpperLeft, true);
            _objKicker = UiFactory.Label(p, "Kicker", "", 11, _pal.Accent, TextAnchor.MiddleLeft, UiTheme.Body, FontStyle.Bold);
            _objTitle = UiFactory.Label(p, "Title", "", 22, _pal.Text, TextAnchor.MiddleLeft, UiTheme.Body, FontStyle.Bold, true);
            var row = UiFactory.Rect("Row", p);
            UiFactory.HLayout(row.gameObject, 0, 0, 0, 0, 8f, TextAnchor.UpperLeft);
            var bullet = UiFactory.Img(row, "Bullet", UiSprites.Diamond, _pal.Accent2);
            bullet.Layout(9f, 9f);
            _objLine = UiFactory.Label(row, "Objective", "", 19, _pal.Text, TextAnchor.UpperLeft, null, FontStyle.Normal, true);
            _objLine.Layout(-1f, -1f, 1f);
            row.GetComponent<HorizontalLayoutGroup>().childAlignment = TextAnchor.MiddleLeft;
            _objHint = UiFactory.Label(p, "Controls", "", 15, _pal.TextMuted, TextAnchor.UpperLeft);
        }

        void BuildBanner()
        {
            // upper middle of the screen, below the clock and the toasts, above the heroes
            var p = UiFactory.Panel(_root, "NextGoal", _pal, 18, 0.9f);
            p.At(new Vector2(0.5f, 1f), new Vector2(0f, -330f), new Vector2(760f, 0f), new Vector2(0.5f, 1f));
            UiFactory.Img(p, "GoldRing", UiSprites.RoundedRing(18, 2f), _pal.Accent.A(0.8f)).IgnoreLayout().rectTransform.Stretch();
            _bannerGroup = p.gameObject.AddComponent<CanvasGroup>();
            _bannerGroup.alpha = 0f; _bannerGroup.blocksRaycasts = false; _bannerGroup.interactable = false;
            UiFactory.VLayout(p.gameObject, 28, 28, 14, 16, 6f, TextAnchor.UpperCenter, true);
            _bannerKicker = UiFactory.Label(p, "Kicker", UiFactory.Spaced("NEXT"), 13, _pal.Accent, TextAnchor.MiddleCenter, UiTheme.Body, FontStyle.Bold);
            _bannerLine = UiFactory.Label(p, "Goal", "", 30, _pal.Text, TextAnchor.MiddleCenter, UiTheme.Body, FontStyle.Bold, true);
            _bannerHint = UiFactory.Label(p, "Controls", "", 17, _pal.Accent2, TextAnchor.MiddleCenter, UiTheme.Body, FontStyle.Bold, true);
            _bannerAt = -99f;
        }

        void OnStoryStep(StoryMission m)
        {
            if (!m || m.State != MissionState.Active) return;
            string line = m.Step ?? "";
            if (string.IsNullOrWhiteSpace(line)) return;
            string hint = "";
            var cm = ControlsTail.Match(line);
            if (cm.Success && cm.Groups[2].Value.Length > 3) { line = cm.Groups[1].Value.TrimEnd(); hint = cm.Groups[2].Value.Trim(); }
            _bannerPendingLine = line; _bannerPendingHint = hint;
        }

        void UpdateBanner()
        {
            if (!_bannerGroup) return;
            // a new step waits while the level title card, a conversation or a choice covers the screen
            if (_bannerPendingLine != null && !UiServices.CardVisible && !DialogueUI.IsOpen && !StoryChoiceUI.IsOpen)
            {
                _bannerKicker.text = UiFactory.Spaced(_bannerAt < 0f ? "YOUR GOAL" : "NEXT");
                UiFactory.SetText(_bannerLine, _bannerPendingLine);
                _bannerHint.text = _bannerPendingHint;
                _bannerHint.gameObject.SetActive(!string.IsNullOrEmpty(_bannerPendingHint));
                _bannerPendingLine = null;
                _bannerAt = Time.unscaledTime;
                UiAudio.Play(UiAudio.Offer, 0.45f);
            }
            float age = Time.unscaledTime - _bannerAt;
            float a = age < 0.25f ? age / 0.25f : age < BannerHold ? 1f : 1f - (age - BannerHold) / 0.6f;
            if (DialogueUI.IsOpen || StoryChoiceUI.IsOpen) a = 0f;                     // never over a conversation
            a = Mathf.Clamp01(a);
            _bannerGroup.alpha = a;
            if (a > 0f) _bannerGroup.transform.localScale = Vector3.one * (age < 0.25f ? Mathf.Lerp(0.94f, 1f, age / 0.25f) : 1f);
        }

        void BuildClock()
        {
            var p = UiFactory.Panel(_root, "Clock", _pal, 18, 0.9f);
            p.At(new Vector2(0.5f, 1f), new Vector2(0f, -18f), new Vector2(250f, 0f), new Vector2(0.5f, 1f));
            _clockGroup = p.gameObject.AddComponent<CanvasGroup>();
            UiFactory.VLayout(p.gameObject, 14, 14, 6, 9, 1f, TextAnchor.UpperCenter, true);
            var top = UiFactory.Rect("Top", p);
            UiFactory.HLayout(top.gameObject, 0, 0, 0, 0, 12f, TextAnchor.MiddleCenter);
            _clockTime = UiFactory.Label(top, "Time", "--:--", 30, _pal.Text, TextAnchor.MiddleCenter, UiTheme.Display, FontStyle.Bold, true);
            _clockDate = UiFactory.Label(top, "Date", "", 14, _pal.TextMuted, TextAnchor.MiddleLeft, UiTheme.Body, FontStyle.Bold);
            var ram = UiFactory.Rect("Ramadan", p);
            _ramadanRow = ram.gameObject;
            UiFactory.HLayout(ram.gameObject, 0, 0, 0, 0, 8f, TextAnchor.MiddleCenter);
            UiFactory.Img(ram, "Crescent", UiSprites.Crescent, _pal.Accent).Layout(15f, 15f);
            _clockRamadan = UiFactory.Label(ram, "Day", "", 15, _pal.Accent, TextAnchor.MiddleCenter, UiTheme.Body, FontStyle.Bold);
            _clockMaghrib = UiFactory.Label(p, "Maghrib", "", 15, _pal.Accent2, TextAnchor.MiddleCenter, UiTheme.Body, FontStyle.Bold);
        }

        void BuildReputation()
        {
            var p = UiFactory.Panel(_root, "Reputation", _pal, 18, 0.9f);
            p.At(new Vector2(1f, 1f), new Vector2(-20f, -18f), new Vector2(330f, 0f), new Vector2(1f, 1f));
            UiFactory.Img(p, "GoldRing", UiSprites.RoundedRing(18, 2f), _pal.Accent.A(0.75f)).IgnoreLayout().rectTransform.Stretch();
            UiFactory.VLayout(p.gameObject, 18, 18, 9, 11, 2f, TextAnchor.UpperRight, true);
            var top = UiFactory.Rect("Top", p);
            UiFactory.HLayout(top.gameObject, 0, 0, 0, 0, 10f, TextAnchor.MiddleRight);
            var lbl = UiFactory.Label(top, "Label", UiFactory.Spaced("Reputation"), 14, _pal.TextMuted, TextAnchor.MiddleRight, UiTheme.Body, FontStyle.Bold);
            lbl.horizontalOverflow = HorizontalWrapMode.Overflow;
            UiFactory.Img(top, "Star", UiSprites.Star5, _pal.Accent).Layout(26f, 26f);
            _repValue = UiFactory.Label(top, "Value", "0", 34, _pal.Accent, TextAnchor.MiddleRight, UiTheme.Display, FontStyle.Bold, true);
            _repRank = UiFactory.Label(p, "Rank", "", 18, _pal.Text, TextAnchor.MiddleRight, UiTheme.Body, FontStyle.Bold, true);
        }

        void BuildJoinHint()
        {
            var p = UiFactory.Panel(_root, "JoinHint", _pal, 16, 0.6f, _pal.Panel.A(0.8f), 0.4f);
            p.At(new Vector2(1f, 0f), new Vector2(-28f, 28f), new Vector2(0f, 50f), new Vector2(1f, 0f));
            UiFactory.HLayout(p.gameObject, 10, 14, 5, 5, 8f, TextAnchor.MiddleLeft, true);
            UiFactory.KeyBadge(p, _pal, "A", 14);
            _joinText = UiFactory.Label(p, "Text", "Player 2: press A on a gamepad to join as Nour", 14, _pal.TextMuted, TextAnchor.MiddleLeft);
            _joinText.horizontalOverflow = HorizontalWrapMode.Overflow;
            _joinGroup = p.gameObject.AddComponent<CanvasGroup>();
            _joinGroup.alpha = 0f;
        }

        HeroView BuildHeroView(PlayerInput pi, int index)
        {
            var v = new HeroView { Input = pi, Ctrl = pi.GetComponent<HeroController>(), Stats = pi.GetComponent<HeroStats>() };
            v.Cam = pi.GetComponentInChildren<Camera>(true);
            if (!v.Cam && v.Ctrl && v.Ctrl.cameraTransform) v.Cam = v.Ctrl.cameraTransform.GetComponent<Camera>();
            v.Viewport = UiFactory.Rect("Viewport_P" + (index + 1), _root).Stretch();
            v.Viewport.SetSiblingIndex(0);

            // colour and name follow who the hero is (her prefab), not the story role she plays
            bool nour = v.Stats ? v.Stats.displayName == "Nour" : index == 1;
            Color heroColor = nour ? UiTheme.NourColor : UiTheme.ZainColor;
            string name = v.Stats ? v.Stats.displayName : (nour ? "Nour" : "Zain");
            string nameAr = v.Stats ? v.Stats.displayNameArabic : (nour ? "نور" : "زين");

            // name card + energy
            var card = UiFactory.Panel(v.Viewport, "HeroCard", _pal, 18, 0.9f);
            card.At(Vector2.zero, new Vector2(24f, 24f), new Vector2(372f, 118f), Vector2.zero);
            v.Card = card.gameObject.AddComponent<CanvasGroup>();
            var ring = UiFactory.Img(card, "AvatarRing", UiSprites.CircleRing, _pal.Accent);
            ring.rectTransform.At(new Vector2(0f, 0.5f), new Vector2(50f, 0f), new Vector2(74f, 74f), new Vector2(0.5f, 0.5f));
            v.Avatar = UiFactory.Img(card, "Avatar", UiSprites.Circle, heroColor);
            v.Avatar.rectTransform.At(new Vector2(0f, 0.5f), new Vector2(50f, 0f), new Vector2(60f, 60f), new Vector2(0.5f, 0.5f));
            var initial = UiFactory.Label(v.Avatar.rectTransform, "Initial", name.Length > 0 ? name.Substring(0, 1) : "?", 32, Color.white, TextAnchor.MiddleCenter, UiTheme.Display, FontStyle.Bold, true);
            initial.rectTransform.Stretch();
            v.Name = UiFactory.Label(card, "Name", "", 24, _pal.Text, TextAnchor.MiddleLeft, UiTheme.Body, FontStyle.Bold);
            v.Name.rectTransform.At(new Vector2(0f, 1f), new Vector2(98f, -10f), new Vector2(260f, 32f), new Vector2(0f, 1f));
            v.Name.horizontalOverflow = HorizontalWrapMode.Overflow;
            v.Name.text = name + "  " + UiFactory.Colored(ArabicShaper.Fix(nameAr), _pal.Accent);
            v.Programme = UiFactory.Label(card, "Programme", v.Stats ? v.Stats.programme : "", 15, _pal.TextMuted, TextAnchor.MiddleLeft);
            v.Programme.rectTransform.At(new Vector2(0f, 1f), new Vector2(98f, -40f), new Vector2(260f, 22f), new Vector2(0f, 1f));
            // health (red cross): crashes and falls take it, it comes back slowly
            var htrack = UiFactory.Img(card, "HealthTrack", UiSprites.Rounded(5), Color.black.A(0.5f));
            htrack.rectTransform.At(new Vector2(0f, 0f), new Vector2(98f, 40f), new Vector2(200f, 10f), new Vector2(0f, 0f));
            v.HealthFillImg = UiFactory.Img(htrack.rectTransform, "Fill", UiSprites.Rounded(5), _pal.Good);
            v.HealthFill = v.HealthFillImg.rectTransform;
            v.HealthFill.anchorMin = Vector2.zero; v.HealthFill.anchorMax = Vector2.one;
            v.HealthFill.offsetMin = v.HealthFill.offsetMax = Vector2.zero;
            var plus = UiFactory.Img(card, "HealthIcon", UiSprites.Cross, _pal.Bad);
            plus.rectTransform.At(new Vector2(0f, 0f), new Vector2(312f, 45f), new Vector2(13f, 13f), new Vector2(0.5f, 0.5f));
            plus.rectTransform.localRotation = Quaternion.Euler(0f, 0f, 45f);      // the X turned into a medical +
            v.HealthText = UiFactory.Label(card, "Health", "100", 14, _pal.TextMuted, TextAnchor.MiddleLeft, UiTheme.Body, FontStyle.Bold);
            v.HealthText.rectTransform.At(new Vector2(0f, 0f), new Vector2(323f, 34f), new Vector2(50f, 22f), new Vector2(0f, 0f));
            v.HealthText.horizontalOverflow = HorizontalWrapMode.Overflow;

            // energy (gold diamond): sprinting uses it, food and rest bring it back
            var track = UiFactory.Img(card, "EnergyTrack", UiSprites.Rounded(5), Color.black.A(0.5f));
            track.rectTransform.At(new Vector2(0f, 0f), new Vector2(98f, 18f), new Vector2(200f, 10f), new Vector2(0f, 0f));
            v.BarFillImg = UiFactory.Img(track.rectTransform, "Fill", UiSprites.Rounded(5), _pal.Accent);
            v.BarFill = v.BarFillImg.rectTransform;
            v.BarFill.anchorMin = Vector2.zero; v.BarFill.anchorMax = new Vector2(0.7f, 1f);
            v.BarFill.offsetMin = v.BarFill.offsetMax = Vector2.zero;
            var dia = UiFactory.Img(card, "EnergyIcon", UiSprites.Diamond, _pal.Accent);
            dia.rectTransform.At(new Vector2(0f, 0f), new Vector2(312f, 23f), new Vector2(12f, 12f), new Vector2(0.5f, 0.5f));
            v.EnergyText = UiFactory.Label(card, "Energy", "", 14, _pal.TextMuted, TextAnchor.MiddleLeft, UiTheme.Body, FontStyle.Bold);
            v.EnergyText.rectTransform.At(new Vector2(0f, 0f), new Vector2(323f, 12f), new Vector2(50f, 22f), new Vector2(0f, 0f));
            v.EnergyText.horizontalOverflow = HorizontalWrapMode.Overflow;

            // a red flash at the screen edges when this hero gets hurt (behind everything else on their half)
            v.HurtFlash = UiFactory.Img(v.Viewport, "HurtFlash", UiSprites.Vignette, new Color(0.75f, 0.04f, 0.04f, 0f));
            v.HurtFlash.rectTransform.Stretch();
            v.HurtFlash.transform.SetSiblingIndex(0);

            // interaction hint
            var hint = UiFactory.Panel(v.Viewport, "Hint", _pal, 16, 0.7f, _pal.Panel.A(0.85f), 0.6f);
            hint.At(new Vector2(0.5f, 0f), new Vector2(0f, 150f), new Vector2(0f, 52f), new Vector2(0.5f, 0f));
            UiFactory.HLayout(hint.gameObject, 12, 22, 8, 8, 12f, TextAnchor.MiddleLeft, true);
            var key = UiFactory.KeyBadge(hint, _pal, "E", 18);
            v.HintKey = key.GetComponentInChildren<Text>();
            v.HintText = UiFactory.Label(hint, "Text", "", 21, _pal.Text, TextAnchor.MiddleLeft, UiTheme.Body, FontStyle.Bold);
            v.HintText.horizontalOverflow = HorizontalWrapMode.Overflow;
            v.Hint = hint.gameObject.AddComponent<CanvasGroup>();
            v.Hint.alpha = 0f;

            // speedometer while driving or riding
            var sp = UiFactory.Panel(v.Viewport, "Speedometer", _pal, 18, 0.9f);
            sp.At(new Vector2(1f, 0f), new Vector2(-24f, 24f), new Vector2(300f, 96f), new Vector2(1f, 0f));
            v.Speed = UiFactory.Label(sp, "Kmh", "0", 46, _pal.Text, TextAnchor.MiddleRight, UiTheme.Display, FontStyle.Bold);
            v.Speed.rectTransform.At(new Vector2(0f, 1f), new Vector2(10f, -4f), new Vector2(124f, 58f), new Vector2(0f, 1f));
            var unit = UiFactory.Label(sp, "Unit", "km/h", 17, _pal.TextMuted, TextAnchor.MiddleLeft, UiTheme.Body, FontStyle.Bold);
            unit.rectTransform.At(new Vector2(0f, 1f), new Vector2(142f, -24f), new Vector2(90f, 26f), new Vector2(0f, 1f));
            v.SpeedSub = UiFactory.Label(sp, "Vehicle", "", 14, _pal.TextMuted, TextAnchor.MiddleLeft);
            v.SpeedSub.rectTransform.At(new Vector2(0f, 0f), new Vector2(16f, 10f), new Vector2(274f, 22f), new Vector2(0f, 0f));
            v.SpeedSub.horizontalOverflow = HorizontalWrapMode.Overflow;
            // the car's condition: a small bar under km/h (green -> red), the per cent beside it
            var cond = UiFactory.Rect("Condition", sp);
            cond.At(new Vector2(0f, 0f), new Vector2(142f, 34f), new Vector2(150f, 20f), new Vector2(0f, 0f));
            v.CondGroup = cond.gameObject.AddComponent<CanvasGroup>();
            var ctrack = UiFactory.Img(cond, "Track", UiSprites.Rounded(4), Color.black.A(0.5f));
            ctrack.rectTransform.At(new Vector2(0f, 0.5f), Vector2.zero, new Vector2(96f, 8f), new Vector2(0f, 0.5f));
            v.CondFillImg = UiFactory.Img(ctrack.rectTransform, "Fill", UiSprites.Rounded(4), _pal.Good);
            v.CondFill = v.CondFillImg.rectTransform;
            v.CondFill.anchorMin = Vector2.zero; v.CondFill.anchorMax = Vector2.one;
            v.CondFill.offsetMin = v.CondFill.offsetMax = Vector2.zero;
            v.CondText = UiFactory.Label(cond, "Pct", "100%", 12, _pal.TextMuted, TextAnchor.MiddleLeft, UiTheme.Body, FontStyle.Bold);
            v.CondText.rectTransform.At(new Vector2(0f, 0.5f), new Vector2(102f, 0f), new Vector2(46f, 18f), new Vector2(0f, 0.5f));
            v.CondText.horizontalOverflow = HorizontalWrapMode.Overflow;
            v.SpeedGroup = sp.gameObject.AddComponent<CanvasGroup>();
            v.SpeedGroup.alpha = 0f;

            // car radio: the station and the song, above the speedometer for a few seconds after every change
            var radio = UiFactory.Panel(v.Viewport, "Radio", _pal, 16, 0.8f);
            radio.At(new Vector2(1f, 0f), new Vector2(-24f, 132f), new Vector2(300f, 64f), new Vector2(1f, 0f));
            var stripe = UiFactory.Img(radio, "Stripe", UiSprites.Rounded(3), _pal.Accent);
            stripe.rectTransform.At(new Vector2(0f, 0.5f), new Vector2(12f, 0f), new Vector2(4f, 40f), new Vector2(0f, 0.5f));
            v.RadioStation = UiFactory.Label(radio, "Station", "", 15, _pal.Accent, TextAnchor.MiddleLeft, UiTheme.Body, FontStyle.Bold);
            v.RadioStation.rectTransform.At(new Vector2(0f, 1f), new Vector2(26f, -8f), new Vector2(262f, 22f), new Vector2(0f, 1f));
            v.RadioStation.horizontalOverflow = HorizontalWrapMode.Overflow;
            v.RadioTrack = UiFactory.Label(radio, "Track", "", 17, _pal.Text, TextAnchor.MiddleLeft, UiTheme.Body, FontStyle.Bold);
            v.RadioTrack.rectTransform.At(new Vector2(0f, 0f), new Vector2(26f, 8f), new Vector2(262f, 26f), new Vector2(0f, 0f));
            v.RadioTrack.horizontalOverflow = HorizontalWrapMode.Overflow;
            v.RadioGroup = radio.gameObject.AddComponent<CanvasGroup>();
            v.RadioGroup.alpha = 0f;

            // the objective marker: a dark pin with a thin gold ring (readable on sky, sand and night streets) and a
            // distance tag. On screen it sits over the goal; off screen the same pin glides to the edge and a chevron
            // points the way, so it never jumps between two different symbols and never vanishes when you get close.
            v.Marker = UiFactory.Rect("Waypoint", v.Viewport).At(new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(64f, 64f), new Vector2(0.5f, 0.5f));
            v.MarkerGroup = v.Marker.gameObject.AddComponent<CanvasGroup>();
            var halo = UiFactory.Img(v.Marker, "Shadow", UiSprites.Glow, new Color(0f, 0f, 0f, 0.42f));
            halo.rectTransform.At(new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(72f, 72f));
            var pin = UiFactory.Img(v.Marker, "Pin", UiSprites.Diamond, _pal.Panel.A(0.94f));
            pin.rectTransform.At(new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(40f, 40f));
            var pinRing = UiFactory.Img(v.Marker, "Ring", UiSprites.DiamondRing, _pal.Accent);
            pinRing.rectTransform.At(new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(40f, 40f));
            var khatam = UiFactory.Img(v.Marker, "Khatam", UiSprites.Khatam, _pal.Accent);
            khatam.rectTransform.At(new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(15f, 15f));
            var tag = UiFactory.Img(v.Marker, "Tag", UiSprites.Rounded(9), _pal.Panel.A(0.82f));
            tag.rectTransform.At(new Vector2(0.5f, 0.5f), new Vector2(0f, -35f), new Vector2(80f, 22f));
            v.Tag = tag.rectTransform;
            v.MarkerDist = UiFactory.Label(tag.rectTransform, "Dist", "", 14, _pal.Text, TextAnchor.MiddleCenter, UiTheme.Body, FontStyle.Bold);
            v.MarkerDist.rectTransform.Stretch();
            v.MarkerDist.horizontalOverflow = HorizontalWrapMode.Overflow;
            v.ArrowDist = v.MarkerDist;
            v.Arrow = UiFactory.Rect("Pointer", v.Marker).At(new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(20f, 20f), new Vector2(0.5f, 0.5f));
            v.ArrowGroup = v.Arrow.gameObject.AddComponent<CanvasGroup>();
            UiFactory.Img(v.Arrow, "Chevron", UiSprites.Chevron, _pal.Accent).rectTransform.Stretch();
            v.MarkerGroup.alpha = 0f; v.ArrowGroup.alpha = 0f;
            return v;
        }

        // ---------- per frame ----------
        void Update()
        {
            if (UiTheme.Current != _pal) Build();

            if (Time.unscaledTime >= _nextSlowUpdate)
            {
                _nextSlowUpdate = Time.unscaledTime + 1f;
                GameSettings.ApplyLookSensitivity();
                HookWorldEvents();
            }

            SyncHeroViews();
            UpdateObjective();
            UpdateBanner();
            UpdateClock();
            UpdateReputation();
            UpdateJoinHint();

            var mission = MissionManager.Active.OrderByDescending(m => m.HudPriority).FirstOrDefault();
            Transform target = null;
            try { target = mission ? mission.ObjectiveTarget : null; } catch { target = null; }
            bool dialogue = UiBlockers.AnyOpen, paused = PauseMenu.IsPaused;
            foreach (var v in _views) UpdateHero(v, target, dialogue || paused);
        }

        void SyncHeroViews()
        {
            var jm = HeroJoinManager.Instance;
            var players = jm ? jm.Players : null;
            int n = players == null ? 0 : players.Count;
            for (int i = _views.Count - 1; i >= 0; i--)
            {
                var v = _views[i];
                if (i >= n || !v.Input || players[i] != v.Input)
                {
                    if (v.Viewport) Destroy(v.Viewport.gameObject);
                    _views.RemoveAt(i);
                }
            }
            for (int i = _views.Count; i < n; i++)
            {
                if (!players[i]) break;
                _views.Add(BuildHeroView(players[i], i));
            }
        }

        void UpdateHero(HeroView v, Transform target, bool hideHints)
        {
            if (!v.Input) return;
            // fit the viewport container to this hero's camera rect
            if (!v.Cam && v.Ctrl && v.Ctrl.cameraTransform) v.Cam = v.Ctrl.cameraTransform.GetComponent<Camera>();
            Rect r = v.Cam ? v.Cam.rect : new Rect(0f, 0f, 1f, 1f);
            v.Viewport.anchorMin = r.min; v.Viewport.anchorMax = r.max;
            v.Viewport.offsetMin = v.Viewport.offsetMax = Vector2.zero;

            // energy
            float e = v.Stats ? v.Stats.energy : 100f;
            v.BarShown = v.BarShown < 0f ? e : Mathf.MoveTowards(v.BarShown, e, Time.unscaledDeltaTime * 60f);
            v.BarFill.anchorMax = new Vector2(Mathf.Clamp01(v.BarShown / 100f), 1f);
            bool low = e < 25f;
            Color barColor = low ? Color.Lerp(_pal.Bad, _pal.Accent2, 0.5f + 0.5f * Mathf.Sin(Time.unscaledTime * 6f)) : Color.Lerp(_pal.Accent2, _pal.Accent, e / 100f);
            v.BarFillImg.color = barColor;
            v.EnergyText.text = Mathf.RoundToInt(e).ToString();

            // health
            float hp = v.Stats ? v.Stats.health : 100f;
            v.HealthShown = v.HealthShown < 0f ? hp : Mathf.MoveTowards(v.HealthShown, hp, Time.unscaledDeltaTime * 70f);
            v.HealthFill.anchorMax = new Vector2(Mathf.Clamp01(v.HealthShown / 100f), 1f);
            v.HealthFillImg.color = hp < 30f
                ? Color.Lerp(_pal.Bad, Color.white, 0.2f + 0.2f * Mathf.Sin(Time.unscaledTime * 7f))
                : Color.Lerp(_pal.Bad, _pal.Good, Mathf.InverseLerp(30f, 85f, hp));
            v.HealthText.text = Mathf.CeilToInt(hp).ToString();
            v.HurtAlpha = Mathf.MoveTowards(v.HurtAlpha, 0f, Time.unscaledDeltaTime * 0.9f);
            float lowPulse = hp > 0f && hp < 30f ? (0.1f + 0.08f * Mathf.Sin(Time.unscaledTime * 4f)) * (1f - hp / 30f) + 0.06f : 0f;
            var hc = v.HurtFlash.color; hc.a = Mathf.Max(v.HurtAlpha, lowPulse); v.HurtFlash.color = hc;
            v.Card.alpha = Mathf.MoveTowards(v.Card.alpha, DialogueUI.IsOpen ? 0.35f : 1f, Time.unscaledDeltaTime * 4f);

            // interaction hint
            string text = null;
            if (!hideHints && v.Ctrl)
            {
                if (v.Ctrl.CurrentSeat != null) text = "Stand up   " + UiFactory.Colored("sitting restores energy", _pal.TextMuted);
                else text = v.Ctrl.NearestPrompt();
            }
            bool show = !string.IsNullOrEmpty(text);
            if (show && text != v.HintShown)
            {
                v.HintShown = text;
                UiFactory.SetText(v.HintText, text);
            }
            if (show) v.HintKey.text = v.Input.currentControlScheme == "Gamepad" ? "X" : "E";
            v.Hint.alpha = Mathf.MoveTowards(v.Hint.alpha, show ? 1f : 0f, Time.unscaledDeltaTime * 8f);

            // speedometer
            var car = v.Ctrl ? v.Ctrl.CurrentVehicle : null;
            if (car)
            {
                v.Speed.text = Mathf.RoundToInt(car.SpeedKmh).ToString();
                string n = car.displayName.Length > 0 ? char.ToUpperInvariant(car.displayName[0]) + car.displayName.Substring(1) : "";
                if (car.IsAircraft)
                    v.SpeedSub.text = !v.Ctrl.IsDriving ? "Flying in " + car.displayName
                        : car.Heli.Spool < 0.85f ? "Rotor spinning up..."
                        : $"{Mathf.RoundToInt(car.Heli.Altitude)} m up   ·   Space up, Shift down";
                else if (car.Wrecked)
                    v.SpeedSub.text = "Broken down   ·   get out and find another way";
                else if (car.CanBeDamaged && car.condition < 50f)
                    v.SpeedSub.text = v.Ctrl.IsDriving ? $"Damaged - slower   ·   drive gently" : "Passenger";
                else
                // (about 40 characters fit the panel, so the name gives way to the radio key)
                v.SpeedSub.text = v.Ctrl.IsDriving ? (car.IsBoat ? n + "  ·  R: radio" : car.Siren ? "H: horn  ·  N: siren " + (GameSettings.SirenSound ? "off" : "on") + "  ·  R: radio"
                                                                      : "Space: brake  ·  H: horn  ·  R: radio")
                                : car.passengersOnly ? "Sit back and enjoy the ride  ·  R: radio" : "Passenger  ·  R: radio";
                v.CondGroup.alpha = car.CanBeDamaged ? 1f : 0f;
                if (car.CanBeDamaged)
                {
                    float c = car.condition;
                    v.CondFill.anchorMax = new Vector2(Mathf.Clamp01(c / 100f), 1f);
                    v.CondFillImg.color = c < 25f ? Color.Lerp(_pal.Bad, Color.white, 0.2f + 0.2f * Mathf.Sin(Time.unscaledTime * 7f))
                                                  : Color.Lerp(_pal.Bad, _pal.Good, Mathf.InverseLerp(20f, 85f, c));
                    v.CondText.text = Mathf.CeilToInt(c) + "%";
                }
            }
            v.SpeedGroup.alpha = Mathf.MoveTowards(v.SpeedGroup.alpha, car && !hideHints ? 1f : 0f, Time.unscaledDeltaTime * 5f);
            UpdateRadio(v, car != null && !hideHints);

            UpdateWaypoint(v, target);
        }

        /// <summary>The radio card: shown for a few seconds when this hero gets in, or the station or the song changes.</summary>
        void UpdateRadio(HeroView v, bool inVehicle)
        {
            var radio = HeroesOfEgypt.Audio.CarRadio.Instance;
            if (!v.RadioGroup) return;
            float now = Time.unscaledTime;
            if (radio && inVehicle)
            {
                var st = radio.CurrentStation;
                var tr = radio.CurrentTrack;
                string sig = st == null ? "off" : st.id + "|" + (tr != null ? tr.title : "...");
                if (sig != v.RadioSig)
                {
                    v.RadioSig = sig;
                    v.RadioAt = now;
                    if (st == null)
                    {
                        UiFactory.SetText(v.RadioStation, "♪  RADIO");
                        UiFactory.SetText(v.RadioTrack, "Off   " + UiFactory.Colored("R: turn on", _pal.TextMuted));
                    }
                    else
                    {
                        UiFactory.SetText(v.RadioStation, "♪  " + st.name.ToUpperInvariant() + "  " + st.freq);
                        UiFactory.SetText(v.RadioTrack, tr == null ? "Tuning..." : tr.title + (string.IsNullOrEmpty(tr.titleAr) ? "" : "   " + tr.titleAr));
                    }
                }
            }
            else v.RadioSig = null;                                   // getting in again shows the card again
            float hold = v.RadioSig == "off" ? 2.5f : 5f;
            bool show = radio && inVehicle && now - v.RadioAt < hold;
            v.RadioGroup.alpha = Mathf.MoveTowards(v.RadioGroup.alpha, show ? 1f : 0f, Time.unscaledDeltaTime * (show ? 6f : 2f));
        }

        void UpdateWaypoint(HeroView v, Transform target)
        {
            bool guidanceOff = GameSettings.Guidance == GameSettings.GuidanceMode.Off;
            // the goal at the other end of the desert road (Orientation Day's campus, 49 km from Downtown): the marker and the
            // gold route lead to the SUTech bus stop first
            var stop = target && v.Ctrl ? World.BusTravel.StopToward(v.Ctrl.transform.position, target.position) : null;
            if (stop)
            {
                if (!v.BusShown && !guidanceOff)
                    StoryEvents.Toast($"Your goal is {Vector3.Distance(v.Ctrl.transform.position, target.position) / 1000f:0} km away: "
                                      + $"take the SUTech bus to {stop.destinationName} - the gold marker shows the stop");
                target = stop.transform;
            }
            v.BusShown = stop;
            var guide = ObjectiveGuide.Instance;
            if (guide && v.Ctrl) guide.Track(v.Ctrl.transform, guidanceOff ? null : target, v.Ctrl.CurrentVehicle, _pal.Accent);
            bool has = target && v.Cam && v.Cam.isActiveAndEnabled && !PauseMenu.IsPaused && !guidanceOff;
            float goal = 0f, pointerGoal = 0f;
            if (has)
            {
                if (target != v.LastTarget) { v.LastTarget = target; v.TargetTop = TopOf(target); }
                float dist = Vector3.Distance(v.Input.transform.position, target.position);
                v.MarkerDist.text = (stop ? "Bus stop  " : "")
                                    + (dist >= 1000f ? (dist / 1000f).ToString("0.0", CultureInfo.InvariantCulture) + " km" : Mathf.RoundToInt(dist) + " m");
                if (v.Tag) v.Tag.sizeDelta = new Vector2(stop ? 136f : 80f, 22f);
                Vector3 vp = v.Cam.WorldToViewportPoint(target.position + Vector3.up * (v.TargetTop + 0.6f));
                Vector2 size = v.Viewport.rect.size;
                bool behind = vp.z < 0f;
                if (behind) { vp.x = 1f - vp.x; vp.y = 1f - vp.y; }
                var p = new Vector2((vp.x - 0.5f) * size.x, (vp.y - 0.5f) * size.y);
                var half = size * 0.5f - new Vector2(72f, 80f);
                bool onScreen = !behind && Mathf.Abs(p.x) <= half.x && Mathf.Abs(p.y) <= half.y;
                Vector2 pos = p;
                var tagAt = new Vector2(0f, -35f);
                if (!onScreen)
                {
                    var dir = behind ? new Vector2(Mathf.Clamp(p.x, -size.x, size.x), -size.y) : p;       // behind you: along the bottom
                    if (dir.sqrMagnitude < 1f) dir = Vector2.down;
                    // ride an ellipse inside the screen, clear of the HUD panels in the corners
                    float ea = size.x * 0.5f - 90f, eb = size.y * 0.5f - (dir.y < 0f ? 220f : 120f);      // stay above the prompt at the bottom
                    pos = dir / Mathf.Sqrt(dir.x * dir.x / (ea * ea) + dir.y * dir.y / (eb * eb));
                    var nd = dir.normalized;
                    v.Arrow.anchoredPosition = nd * 33f;
                    v.Arrow.localRotation = Quaternion.Euler(0f, 0f, Mathf.Atan2(dir.y, dir.x) * Mathf.Rad2Deg);   // the chevron points +x
                    tagAt = -nd * 40f;                                                                             // the tag on the far side
                    pointerGoal = 1f;
                }
                v.Tag.anchoredPosition = Vector2.Lerp(v.Tag.anchoredPosition, tagAt, 1f - Mathf.Exp(-14f * Time.unscaledDeltaTime));
                // stick to the goal while it is on screen, glide when it leaves or comes back
                v.MarkerPos = onScreen && v.WasOnScreen ? pos : Vector2.Lerp(v.MarkerPos, pos, 1f - Mathf.Exp(-16f * Time.unscaledDeltaTime));
                v.WasOnScreen = onScreen;
                v.Marker.anchoredPosition = v.MarkerPos;
                float scale = Mathf.Lerp(1f, 0.8f, Mathf.InverseLerp(25f, 500f, dist));
                scale *= 1f + 0.28f * Mathf.Exp(-(Time.unscaledTime - _objChangedAt) * 5f);           // a little pop for a new objective
                v.Marker.localScale = Vector3.one * scale;
                bool tagOn = !(onScreen && dist < 8f);                                                     // up close the ring on the ground says it
                if (v.Tag.gameObject.activeSelf != tagOn) v.Tag.gameObject.SetActive(tagOn);
                goal = dist < 3f && v.Hint.alpha > 0.5f ? 0.25f : 1f;                                       // within reach the prompt takes over
            }
            float sp = Time.unscaledDeltaTime * 6f;
            v.MarkerGroup.alpha = Mathf.MoveTowards(v.MarkerGroup.alpha, goal, sp);
            v.ArrowGroup.alpha = Mathf.MoveTowards(v.ArrowGroup.alpha, pointerGoal, sp * 1.5f);
        }

        /// <summary>How high the goal stands (a person, a car, a crate): the pin floats just above it.</summary>
        static float TopOf(Transform t)
        {
            float top = float.MinValue;
            foreach (var r in t.GetComponentsInChildren<Renderer>())
                if (!(r is ParticleSystemRenderer) && r.enabled) top = Mathf.Max(top, r.bounds.max.y);
            return top == float.MinValue ? 1.2f : Mathf.Clamp(top - t.position.y, 0.4f, 4f);
        }

        void UpdateObjective()
        {
            var mission = MissionManager.Active.OrderByDescending(m => m.HudPriority).FirstOrDefault();
            bool story = StoryProgress.HasSave && GameScenes.For(StoryProgress.Current) == SceneManager.GetActiveScene().name;
            var chapter = StoryProgress.Current;
            string kicker = story ? OverlayUI.ChapterLabel(chapter) + "   ·   " + StoryProgress.Title(chapter) : "";

            string title = "", titleAr = "", line = "";
            if (mission)
            {
                title = mission.title;
                titleAr = mission.titleArabic;
                try { line = mission.Objective; } catch { line = mission.title; }
            }
            else if (story)
            {
                title = StoryProgress.Title(chapter);
                titleAr = StoryProgress.TitleArabic(chapter);
                line = StoryProgress.Subtitle(chapter);
                kicker = OverlayUI.ChapterLabel(chapter);
            }

            // "Orientation Day: Walk to the desk  (move: WASD ...)" -> line "Walk to the desk", controls "move: WASD ..."
            if (!string.IsNullOrEmpty(title) && line.StartsWith(title + ":", System.StringComparison.OrdinalIgnoreCase))
                line = line.Substring(title.Length + 1).TrimStart();
            string controls = "";
            var cm = ControlsTail.Match(line ?? "");
            if (cm.Success && cm.Groups[2].Value.Length > 3) { line = cm.Groups[1].Value.TrimEnd(); controls = cm.Groups[2].Value.Trim(); }
            if (mission) kicker = "";                                                   // the title already says it

            bool show = !string.IsNullOrEmpty(title) || !string.IsNullOrEmpty(line);
            string key = kicker + "|" + title + "|" + line + "|" + controls;
            if (key != _lastObjectiveKey)
            {
                bool objectiveChanged = _lastObjectiveKey != null && show;
                _lastObjectiveKey = key;
                _objKicker.text = UiFactory.Spaced(kicker);
                _objKicker.gameObject.SetActive(kicker.Length > 0);
                _objTitle.text = string.IsNullOrEmpty(titleAr) ? title : title + "    " + UiFactory.Colored(ArabicShaper.Fix(titleAr), _pal.Accent2);
                _objTitle.gameObject.SetActive(!string.IsNullOrEmpty(title));
                UiFactory.SetText(_objLine, line);
                _objLine.transform.parent.gameObject.SetActive(!string.IsNullOrEmpty(line));
                _objHint.text = controls;
                _objChangedAt = Time.unscaledTime;
                _objLine.color = mission ? _pal.Text : _pal.TextMuted;
                if (objectiveChanged) { _objFlash = 1f; UiAudio.Play(UiAudio.Toast, 0.5f); }
            }
            // fresh objective: full card with the controls; after a few seconds it steps back (dimmer, no controls)
            bool fresh = Time.unscaledTime - _objChangedAt < 8f;
            bool hintOn = fresh && !string.IsNullOrEmpty(_objHint.text);
            if (_objHint.gameObject.activeSelf != hintOn) _objHint.gameObject.SetActive(hintOn);
            _objGroup.alpha = Mathf.MoveTowards(_objGroup.alpha, show ? (fresh ? 1f : 0.62f) : 0f, Time.unscaledDeltaTime * 2f);
            _objFlash = Mathf.MoveTowards(_objFlash, 0f, Time.unscaledDeltaTime * 0.8f);
            _objGlow.color = _pal.Accent.A(0.55f * _objFlash * (0.6f + 0.4f * Mathf.Sin(Time.unscaledTime * 10f)));
        }

        void UpdateClock()
        {
            var clock = GameClock.Instance;
            _clockGroup.alpha = clock ? 1f : 0f;
            if (!clock) return;
            var now = clock.Now;
            _clockTime.text = now.ToString("HH:mm", CultureInfo.InvariantCulture);
            _clockDate.text = now.ToString("ddd", CultureInfo.InvariantCulture).ToUpperInvariant() + "\n" + now.ToString("d MMM", CultureInfo.InvariantCulture);
            var season = SeasonManager.Instance;
            bool ramadan = season && season.IsRamadan;
            _ramadanRow.SetActive(ramadan);
            if (ramadan) _clockRamadan.text = "Ramadan day " + season.RamadanDay + "   " + ArabicShaper.FixRtl(season.RamadanDay + " رمضان");

            float h = clock.HoursUntilMaghrib;
            string m = "";
            if (ramadan && h <= 0f && h > -0.75f) m = "Iftar time!  " + ArabicShaper.Fix("رمضان كريم");
            else if (h > 0f && (ramadan || h < 1.5f))
            {
                int mins = Mathf.CeilToInt(h * 60f);
                m = mins < 60 ? $"Maghrib in {mins} min" : $"Maghrib in {mins / 60} h {mins % 60:00} min";
            }
            _clockMaghrib.text = m;
            _clockMaghrib.gameObject.SetActive(m.Length > 0);
            if (h > 0f && h < 0.25f) _clockMaghrib.color = Color.Lerp(_pal.Accent2, _pal.Text, 0.5f + 0.5f * Mathf.Sin(Time.unscaledTime * 5f));
            else _clockMaghrib.color = _pal.Accent2;
        }

        void UpdateReputation()
        {
            int rep = HeroReputation.Reputation;
            if (_repShown < 0f) _repShown = rep;
            _repShown = Mathf.MoveTowards(_repShown, rep, Mathf.Max(1f, Mathf.Abs(rep - _repShown) * 3f) * Time.unscaledDeltaTime);
            _repValue.text = Mathf.RoundToInt(_repShown).ToString();
            string rank = HeroReputation.Rank;
            if (rank != _rankShown) { _rankShown = rank; UiFactory.SetText(_repRank, rank); }
        }

        void UpdateJoinHint()
        {
            var jm = HeroJoinManager.Instance;
            bool alone = jm && jm.Players.Count == 1 && jm.nourPrefab;
            bool freePad = alone && Gamepad.all.Any(p => !jm.Players.Any(pl => pl && pl.devices.Contains(p)));
            bool show = alone && !PauseMenu.IsPaused && !DialogueUI.IsOpen && (Time.timeSinceLevelLoad < 12f || freePad);
            if (show) _joinText.text = StoryText.Mirror(freePad ? "Player 2: press A to join as Nour" : "Player 2: plug in a gamepad to join as Nour");
            _joinGroup.alpha = Mathf.MoveTowards(_joinGroup.alpha, show ? 1f : 0f, Time.unscaledDeltaTime * 3f);
        }

        // ---------- world hooks (sound + toast) ----------
        void HookWorldEvents()
        {
            if (!_clockHooked && GameClock.Instance)
            {
                GameClock.Instance.onMaghrib.AddListener(OnMaghrib);
                _clockHooked = true;
            }
            foreach (var c in FindObjectsByType<IftarCannon>(FindObjectsSortMode.None))
            {
                if (_cannons.Contains(c)) continue;
                _cannons.Add(c);
                c.onIftar.AddListener(OnCannon);
            }
        }

        void OnMaghrib()
        {
            var season = SeasonManager.Instance;
            if (!season || !season.IsRamadan) return;
            UiAudio.Play(UiAudio.Adhan);                 // AUDIO HOOK: Resources/HoE_Audio/Adhan
            UiServices.OverlayToast("Maghrib: Iftar time!  Ramadan Kareem  " + "—" + "  رمضان كريم", ToastKind.Rank);
        }

        void OnCannon() => UiAudio.Play(UiAudio.IftarCannon);   // AUDIO HOOK: Resources/HoE_Audio/IftarCannon
    }
}
