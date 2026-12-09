using System.Collections;
using System.Collections.Generic;
using HeroesOfEgypt.Gameplay;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace HeroesOfEgypt.UI
{
    /// <summary>
    /// The title screen UI (built in code at runtime over the 3D backdrop of the MainMenu scene):
    /// "Heroes of Egypt / أبطال مصر", Continue, New Game, Chapter Select (with the class-demo "presentation mode"),
    /// Settings, Credits and Quit. Opens the credits by itself when the story has reached its end.
    /// Mouse, keyboard and gamepad all work (Esc / B goes back).
    /// </summary>
    public class MainMenuController : MonoBehaviour
    {
        public string version = "v1.0 · college build";

        enum Page { Root, Chapters, Settings, Credits, Hero }

        readonly UiPalette _pal = UiTheme.Ramadan;
        Canvas _canvas;
        RectTransform _root, _left, _pageRoot;
        CanvasGroup _leftGroup, _pageGroup;
        Image _blackout;
        Page _page = Page.Root;
        readonly List<Selectable> _menu = new List<Selectable>();
        GameObject _returnTo;
        ScrollRect _credits;
        bool _creditsAuto;

        void Awake()
        {
            EnsureCamera();
            Build();
        }

        void Start()
        {
            Time.timeScale = 1f;
            Cursor.visible = true; Cursor.lockState = CursorLockMode.None;
            UiAudio.PlayMusic(UiAudio.MenuTheme);                 // AUDIO HOOK: Resources/HoE_Audio/MenuTheme
            StartCoroutine(Intro());
        }

        static void EnsureCamera()
        {
            if (Camera.main || FindAnyObjectByType<Camera>()) return;
            var cam = new GameObject("Menu Camera", typeof(Camera), typeof(AudioListener)).GetComponent<Camera>();
            cam.tag = "MainCamera";
            cam.clearFlags = CameraClearFlags.SolidColor;
            cam.backgroundColor = UiTheme.Ramadan.Backdrop;
        }

        IEnumerator Intro()
        {
            bool endOfStory = StoryProgress.HasSave && StoryProgress.Current == StoryChapter.Credits;
            _leftGroup.alpha = 0f;
            while (UiServices.LoadingVisible) yield return null;      // arriving from the game: wait for the loading screen
            for (float t = 0f; t < 1f; t += Time.unscaledDeltaTime / 1.6f)
            {
                float e = Mathf.SmoothStep(0f, 1f, t);
                _blackout.color = Color.black.A(1f - e);
                _leftGroup.alpha = Mathf.Clamp01(t * 1.6f - 0.4f);
                _left.anchoredPosition = new Vector2(0f, Mathf.Lerp(-24f, 0f, e));
                yield return null;
            }
            _blackout.gameObject.SetActive(false);
            _leftGroup.alpha = 1f; _left.anchoredPosition = Vector2.zero;
            if (endOfStory) OpenCredits(true);
            else if (_page == Page.Root && _menu.Count > 0) UiFactory.Select(_menu[0]);
        }

        // ---------- layout ----------
        void Build()
        {
            _canvas = UiFactory.Canvas("MainMenuCanvas", 10, transform, true);
            _root = (RectTransform)_canvas.transform;

            var scrim = UiFactory.Img(_root, "LeftScrim", UiSprites.FadeRight, _pal.Backdrop.A(0.94f));
            scrim.rectTransform.anchorMin = Vector2.zero; scrim.rectTransform.anchorMax = new Vector2(0f, 1f);
            scrim.rectTransform.pivot = new Vector2(0f, 0.5f); scrim.rectTransform.sizeDelta = new Vector2(1250f, 0f);
            var bottom = UiFactory.Img(_root, "BottomScrim", UiSprites.FadeUp, Color.black.A(0.55f));
            bottom.rectTransform.anchorMin = Vector2.zero; bottom.rectTransform.anchorMax = new Vector2(1f, 0f);
            bottom.rectTransform.pivot = new Vector2(0.5f, 0f); bottom.rectTransform.sizeDelta = new Vector2(0f, 240f);

            _left = UiFactory.Rect("Left", _root).Stretch();
            _leftGroup = _left.gameObject.AddComponent<CanvasGroup>();

            var title = UiFactory.Label(_left, "Title", "HEROES OF EGYPT", 90, Color.white, TextAnchor.UpperLeft, UiTheme.Display, FontStyle.Bold, true);
            title.rectTransform.At(new Vector2(0f, 1f), new Vector2(108f, -88f), new Vector2(1100f, 110f), new Vector2(0f, 1f));
            title.horizontalOverflow = HorizontalWrapMode.Overflow;
            title.gameObject.AddComponent<UiGradient>().Set(Color.Lerp(_pal.Text, Color.white, 0.5f), _pal.Accent);
            var outline = title.gameObject.AddComponent<Outline>();
            outline.effectColor = Color.black.A(0.25f); outline.effectDistance = new Vector2(1f, -1f);

            var arabic = UiFactory.Label(_left, "TitleArabic", "", 100, Color.white, TextAnchor.UpperLeft, UiTheme.Arabic, FontStyle.Bold, true);
            arabic.text = ArabicShaper.Fix("أبطال مصر");
            arabic.rectTransform.At(new Vector2(0f, 1f), new Vector2(112f, -186f), new Vector2(900f, 150f), new Vector2(0f, 1f));
            arabic.horizontalOverflow = HorizontalWrapMode.Overflow;
            arabic.gameObject.AddComponent<UiGradient>().Set(_pal.Accent, _pal.Accent2);

            var orn = UiFactory.Ornament(_left, _pal, 520f, 20f);
            orn.At(new Vector2(0f, 1f), new Vector2(108f, -340f), new Vector2(520f, 20f), new Vector2(0f, 0.5f));
            var tag = UiFactory.Label(_left, "Tagline", "Ramadan Nights in Cairo   ·   a SUTech college project", 24, _pal.TextMuted, TextAnchor.UpperLeft, UiTheme.Body, FontStyle.Italic, true);
            tag.rectTransform.At(new Vector2(0f, 1f), new Vector2(110f, -366f), new Vector2(900f, 34f), new Vector2(0f, 1f));

            // menu buttons
            float y = -450f;
            void Add(string label, System.Action a, string sub = null)
            {
                var b = UiFactory.Button(_left, label, _pal, a, ButtonStyle.Menu, sub);
                ((RectTransform)b.transform).At(new Vector2(0f, 1f), new Vector2(96f, y), new Vector2(560f, 64f), new Vector2(0f, 1f));
                _menu.Add(b);
                y -= 72f;
            }
            if (StoryProgress.HasSave && StoryProgress.Current != StoryChapter.Credits)
            {
                var c = StoryProgress.Current;
                Add("Continue", () => Play(c), OverlayUI.ChapterLabel(c) + " · " + StoryProgress.Title(c));
            }
            Add("New Game", NewGame);
            Add("Choose Hero", () => OpenHeroPage(false), HeroSubtitle());
            Add("Chapter Select", () => OpenChapters());
            Add("Settings", OpenSettings);
            Add("Credits", () => OpenCredits(false));
            Add("Quit", Quit);
            UiFactory.LinkVertical(_menu);

            var foot = UiFactory.Label(_root, "Footer", CreditsText.OsmLine + "     ·     " + version, 16, _pal.TextMuted, TextAnchor.LowerLeft, UiTheme.Body, FontStyle.Normal, true);
            foot.rectTransform.At(Vector2.zero, new Vector2(110f, 30f), new Vector2(1100f, 26f), Vector2.zero);
            var keys = UiFactory.Label(_root, "Keys", "↑↓ / D-pad  choose     Enter / A  select     Esc / B  back", 16, _pal.TextMuted, TextAnchor.LowerRight, UiTheme.Body, FontStyle.Normal, true);
            keys.rectTransform.At(new Vector2(1f, 0f), new Vector2(-60f, 30f), new Vector2(900f, 26f), new Vector2(1f, 0f));

            _pageRoot = UiFactory.Rect("Page", _root).At(new Vector2(1f, 0.5f), new Vector2(-70f, 10f), new Vector2(1000f, 900f), new Vector2(1f, 0.5f));
            _pageGroup = _pageRoot.gameObject.AddComponent<CanvasGroup>();
            _pageRoot.gameObject.SetActive(false);

            _blackout = UiFactory.Img(_root, "Blackout", null, Color.black, false);
            _blackout.rectTransform.Stretch();
        }

        void Update()
        {
            if (UiModal.HandleCancel()) return;
            if (_page != Page.Root && UiInput.CancelPressed()) { UiAudio.Play(UiAudio.Back); ClosePage(); return; }
            UpdateChapterInfo();

            // keep something selected for keyboard / gamepad users
            if (EventSystem.current && !EventSystem.current.currentSelectedGameObject && _page == Page.Root && _menu.Count > 0 && !_blackout.gameObject.activeSelf
                && (UiInput.ScrollAxis() != 0f))
                UiFactory.Select(_menu[0]);

            if (_page == Page.Credits && _credits)
            {
                float v = UiInput.ScrollAxis();
                float range = Mathf.Max(1f, _credits.content.rect.height - _credits.viewport.rect.height);
                var mouse = UnityEngine.InputSystem.Mouse.current;
                if (Mathf.Abs(v) > 0.01f || (mouse != null && mouse.scroll.ReadValue().y != 0f)) _creditsAuto = false;   // the player took over
                if (Mathf.Abs(v) > 0.01f)
                    _credits.verticalNormalizedPosition = Mathf.Clamp01(_credits.verticalNormalizedPosition + v * 700f * Time.unscaledDeltaTime / range);
                else if (_creditsAuto)
                    _credits.verticalNormalizedPosition = Mathf.Clamp01(_credits.verticalNormalizedPosition - 55f * Time.unscaledDeltaTime / range);
            }
        }

        // ---------- actions ----------
        void Play(StoryChapter c)
        {
            UiAudio.StopMusic();
            StoryProgress.Play(c);     // the loading screen appears (UiServices) and the world scene loads
        }

        /// <summary>New Game first asks who you play (the hero page), then starts.</summary>
        void NewGame() => OpenHeroPage(true);

        void StartNewGame()
        {
            void Go()
            {
                UiAudio.StopMusic();
                HeroReputation.ResetAll();
                StoryProgress.NewGame();
            }
            if (StoryProgress.HasSave && StoryProgress.Current != StoryChapter.Orientation)
                UiFactory.Confirm(_root, _pal, "Start a new game?", "Your saved chapter and Hero Reputation will start again from the beginning.", "New Game", "Cancel", Go);
            else Go();
        }

        static void Quit()
        {
#if UNITY_EDITOR
            UnityEditor.EditorApplication.isPlaying = false;
#else
            Application.Quit();
#endif
        }

        // ---------- hero page ----------
        static string HeroSubtitle()
        {
            if (GameSettings.PlayerHero == HeroId.Nour)
                return "Nour · " + HeroLook.HijabColours[GameSettings.HijabColour].name.ToLowerInvariant() + " hijab";
            return "Zain";
        }

        Image _zainPortrait, _nourPortrait, _zainChosen, _nourChosen;
        Text _zainTag, _nourTag, _hijabLabel;
        RectTransform _swatchRow;
        readonly List<FancyButton> _swatchFx = new List<FancyButton>();

        static Sprite Portrait(string file) => Resources.Load<Sprite>("HoE_UI/Portraits/" + file);
        static Sprite NourPortrait(int hijab) =>
            Portrait("Hero_Nour_" + HeroLook.HijabColours[Mathf.Clamp(hijab, 0, HeroLook.HijabColours.Length - 1)].name);

        /// <summary>"Choose your hero": Zain or Nour (and Nour's hijab colour). Player 1 plays this hero and leads the story;
        /// in co-op player 2 plays the other one.</summary>
        void OpenHeroPage(bool forNewGame)
        {
            var panel = NewPage(Page.Hero, 900f, "Choose your hero", "اختر بطلك");
            var note = UiFactory.Label(panel, "Note", "Player 1 plays this hero and leads the story. In co-op, player 2 plays the other one.",
                                       18, _pal.TextMuted, TextAnchor.MiddleCenter, UiTheme.Body, FontStyle.Italic);
            note.rectTransform.At(new Vector2(0.5f, 1f), new Vector2(0f, -112f), new Vector2(912f, 30f), new Vector2(0.5f, 1f));

            var zain = HeroCard(panel, HeroId.Zain, new Vector2(-226f, -150f), out _zainPortrait, out _zainChosen, out _zainTag);
            var nour = HeroCard(panel, HeroId.Nour, new Vector2(226f, -150f), out _nourPortrait, out _nourChosen, out _nourTag);

            // Nour's hijab colours, under her card
            _swatchRow = UiFactory.Rect("Hijab", panel).At(new Vector2(0.5f, 1f), new Vector2(226f, -712f), new Vector2(420f, 64f), new Vector2(0.5f, 1f));
            _hijabLabel = UiFactory.Label(_swatchRow, "Label", "Hijab", 18, _pal.TextMuted, TextAnchor.MiddleLeft, UiTheme.Body, FontStyle.Bold);
            _hijabLabel.rectTransform.At(new Vector2(0f, 0.5f), new Vector2(6f, 0f), new Vector2(170f, 30f), new Vector2(0f, 0.5f));
            _swatchFx.Clear();
            var swatches = new List<Selectable>();
            var opts = HeroLook.HijabColours;
            for (int i = 0; i < opts.Length; i++)
            {
                int idx = i;
                var srt = UiFactory.Rect("Swatch_" + opts[i].name, _swatchRow).At(new Vector2(1f, 0.5f), new Vector2(-12f - (opts.Length - 1 - i) * 62f, 0f), new Vector2(50f, 50f), new Vector2(1f, 0.5f));
                var ring = UiFactory.Img(srt, "Ring", UiSprites.CircleRing, Color.clear); ring.rectTransform.Stretch();
                var dot = UiFactory.Img(srt, "Dot", UiSprites.Circle, opts[i].colour, true); dot.rectTransform.Stretch(7f, 7f, 7f, 7f);
                var b = srt.gameObject.AddComponent<Button>();
                b.transition = Selectable.Transition.None; b.targetGraphic = dot;
                b.onClick.AddListener(() => { GameSettings.HijabColour = idx; GameSettings.PlayerHero = HeroId.Nour; RefreshHeroPage(); });
                var fx = srt.gameObject.AddComponent<FancyButton>();
                fx.target = b; fx.ring = ring; fx.ringNormal = Color.white.A(0.25f); fx.ringSelected = _pal.Accent;
                _swatchFx.Add(fx);
                swatches.Add(b);
            }

            var start = UiFactory.Button(panel, forNewGame ? "Start" : "Done", _pal, () =>
            {
                GameSettings.PlayerHero = GameSettings.PlayerHero;          // remember the default choice too
                if (forNewGame) StartNewGame(); else { ClosePage(); RebuildRootSubtitles(); }
            });
            ((RectTransform)start.transform).At(new Vector2(0.5f, 0f), new Vector2(160f, 26f), new Vector2(300f, 56f), new Vector2(0.5f, 0f));
            var back = UiFactory.Button(panel, "Back", _pal, () => { UiAudio.Play(UiAudio.Back); ClosePage(); RebuildRootSubtitles(); });
            ((RectTransform)back.transform).At(new Vector2(0.5f, 0f), new Vector2(-160f, 26f), new Vector2(300f, 56f), new Vector2(0.5f, 0f));

            // navigation: the two cards side by side, the swatches under Nour, the buttons at the bottom
            void Nav(Selectable sel, Selectable up, Selectable down, Selectable left, Selectable right) =>
                sel.navigation = new Navigation { mode = Navigation.Mode.Explicit, selectOnUp = up, selectOnDown = down, selectOnLeft = left, selectOnRight = right };
            Nav(zain, back, back, nour, nour);
            Nav(nour, start, swatches[0], zain, zain);
            for (int i = 0; i < swatches.Count; i++)
                Nav(swatches[i], nour, start, i > 0 ? swatches[i - 1] : zain, i < swatches.Count - 1 ? swatches[i + 1] : null);
            Nav(back, zain, zain, start, start);
            Nav(start, swatches[swatches.Count - 1], nour, back, back);

            RefreshHeroPage();
            UiFactory.Select(forNewGame ? start : GameSettings.PlayerHero == HeroId.Nour ? nour : zain);
        }

        Button HeroCard(RectTransform panel, HeroId id, Vector2 pos, out Image portrait, out Image chosen, out Text tag)
        {
            bool isNour = id == HeroId.Nour;
            Color hc = isNour ? UiTheme.NourColor : UiTheme.ZainColor;
            var rt = UiFactory.Rect("Card_" + id, panel).At(new Vector2(0.5f, 1f), pos, new Vector2(420f, 552f), new Vector2(0.5f, 1f));
            var fill = UiFactory.Img(rt, "Fill", UiSprites.Rounded(20), _pal.PanelSoft.A(0.5f), true); fill.rectTransform.Stretch();
            var glow = UiFactory.Img(rt, "Glow", UiSprites.FadeUp, hc.A(0.22f)); glow.rectTransform.Stretch(2f, 2f, 140f, 2f);
            portrait = UiFactory.Img(rt, "Portrait", isNour ? NourPortrait(GameSettings.HijabColour) : Portrait("Hero_Zain"), Color.white);
            portrait.preserveAspect = true; portrait.rectTransform.Stretch(16f, 16f, 14f, 118f);
            if (!portrait.sprite)
            {
                portrait.sprite = UiSprites.Circle; portrait.color = hc.A(0.85f);
                portrait.rectTransform.At(new Vector2(0.5f, 1f), new Vector2(0f, -70f), new Vector2(240f, 240f), new Vector2(0.5f, 1f));
                var ini = UiFactory.Label(portrait.rectTransform, "Initial", isNour ? "N" : "Z", 120, Color.white, TextAnchor.MiddleCenter, UiTheme.Display, FontStyle.Bold, true);
                ini.rectTransform.Stretch();
            }
            var name = UiFactory.Label(rt, "Name", isNour ? "Nour" : "Zain", 42, Color.white, TextAnchor.MiddleLeft, UiTheme.Display, FontStyle.Bold, true);
            name.rectTransform.At(new Vector2(0f, 0f), new Vector2(26f, 62f), new Vector2(240f, 52f), new Vector2(0f, 0f));
            var ar = UiFactory.Label(rt, "Arabic", "", 40, hc, TextAnchor.MiddleRight, UiTheme.Arabic, FontStyle.Bold);
            ar.text = ArabicShaper.Fix(isNour ? "نور" : "زين");
            ar.rectTransform.At(new Vector2(1f, 0f), new Vector2(-26f, 62f), new Vector2(160f, 52f), new Vector2(1f, 0f));
            var prog = UiFactory.Label(rt, "Programme", isNour ? "Computer Science & AI student" : "Cybersecurity student", 18, _pal.TextMuted, TextAnchor.MiddleLeft, UiTheme.Body, FontStyle.Italic);
            prog.rectTransform.At(new Vector2(0f, 0f), new Vector2(28f, 28f), new Vector2(370f, 28f), new Vector2(0f, 0f));
            chosen = UiFactory.Img(rt, "Chosen", UiSprites.RoundedRing(20, 4f), hc); chosen.rectTransform.Stretch(-3f, -3f, -3f, -3f);
            var badge = UiFactory.Panel(rt, "Badge", _pal, 12, 0.4f, hc, 0f);
            badge.At(new Vector2(0f, 1f), new Vector2(16f, -16f), new Vector2(150f, 36f), new Vector2(0f, 1f));
            tag = UiFactory.Label(badge, "Tag", "PLAYER 1", 17, Color.white, TextAnchor.MiddleCenter, UiTheme.Body, FontStyle.Bold);
            tag.rectTransform.Stretch();
            var ring = UiFactory.Img(rt, "Ring", UiSprites.RoundedRing(20, 2f), Color.clear); ring.rectTransform.Stretch();

            var btn = rt.gameObject.AddComponent<Button>();
            btn.transition = Selectable.Transition.None; btn.targetGraphic = fill;
            btn.onClick.AddListener(() => { GameSettings.PlayerHero = id; RefreshHeroPage(); });
            var fx = rt.gameObject.AddComponent<FancyButton>();
            fx.target = btn; fx.fill = fill; fx.ring = ring; fx.label = name;
            fx.fillNormal = _pal.PanelSoft.A(0.45f); fx.fillSelected = _pal.PanelSoft.A(0.95f);
            fx.ringNormal = _pal.Edge.A(0.3f); fx.ringSelected = _pal.Accent;
            fx.labelNormal = Color.white; fx.labelSelected = _pal.Accent;
            return btn;
        }

        void RefreshHeroPage()
        {
            if (_page != Page.Hero) return;
            bool nour = GameSettings.PlayerHero == HeroId.Nour;
            int hijab = GameSettings.HijabColour;
            if (_zainChosen) _zainChosen.enabled = !nour;
            if (_nourChosen) _nourChosen.enabled = nour;
            if (_zainTag) _zainTag.transform.parent.gameObject.SetActive(!nour);
            if (_nourTag) _nourTag.transform.parent.gameObject.SetActive(nour);
            var sp = NourPortrait(hijab);
            if (_nourPortrait && sp) _nourPortrait.sprite = sp;
            if (_hijabLabel) _hijabLabel.text = "Hijab: " + HeroLook.HijabColours[hijab].name.ToLowerInvariant();
            for (int i = 0; i < _swatchFx.Count; i++)
                if (_swatchFx[i]) _swatchFx[i].ringNormal = i == hijab ? Color.white.A(0.95f) : Color.white.A(0.25f);
        }

        /// <summary>The root menu shows the chosen hero under "Choose Hero".</summary>
        void RebuildRootSubtitles()
        {
            foreach (var b in _menu)
            {
                if (!b || b.name != "Btn_Choose Hero") continue;
                var sub = b.transform.Find("Sub");
                if (sub && sub.TryGetComponent(out Text t)) t.text = HeroSubtitle();
            }
        }

        // ---------- pages ----------
        RectTransform NewPage(Page page, float height, string title, string arabic)
        {
            _returnTo = EventSystem.current ? EventSystem.current.currentSelectedGameObject : null;
            foreach (Transform t in _pageRoot) { t.gameObject.SetActive(false); Destroy(t.gameObject); }
            _page = page;
            _pageRoot.gameObject.SetActive(true);
            _pageRoot.sizeDelta = new Vector2(1000f, height);
            var panel = UiFactory.Panel(_pageRoot, "Panel", _pal, 26, 1f, _pal.Panel.A(0.93f), 0.7f);
            panel.Stretch();
            UiFactory.Pattern(panel, _pal.Accent.A(0.03f), 0.9f).rectTransform.Stretch(8f, 8f, 8f, 8f);
            var t1 = UiFactory.Label(panel, "Title", title, 46, Color.white, TextAnchor.MiddleLeft, UiTheme.Display, FontStyle.Bold, true);
            t1.rectTransform.At(new Vector2(0f, 1f), new Vector2(44f, -26f), new Vector2(600f, 64f), new Vector2(0f, 1f));
            t1.gameObject.AddComponent<UiGradient>().Set(Color.white, _pal.Accent);
            var t2 = UiFactory.Label(panel, "Arabic", "", 44, _pal.Accent2, TextAnchor.MiddleRight, UiTheme.Arabic, FontStyle.Bold);
            t2.text = ArabicShaper.Fix(arabic);
            t2.rectTransform.At(new Vector2(1f, 1f), new Vector2(-44f, -22f), new Vector2(400f, 70f), new Vector2(1f, 1f));
            var line = UiFactory.Img(panel, "Line", UiSprites.LineFade, _pal.Accent.A(0.6f));
            line.rectTransform.At(new Vector2(0.5f, 1f), new Vector2(0f, -100f), new Vector2(900f, 2f), new Vector2(0.5f, 0.5f));
            StartCoroutine(FadeInPage());
            return panel;
        }

        IEnumerator FadeInPage()
        {
            for (float t = 0f; t < 1f; t += Time.unscaledDeltaTime / 0.25f)
            {
                _pageGroup.alpha = t;
                _pageRoot.anchoredPosition = new Vector2(Mathf.Lerp(30f, 0f, t) - 70f, 10f);
                yield return null;
            }
            _pageGroup.alpha = 1f; _pageRoot.anchoredPosition = new Vector2(-70f, 10f);
        }

        void ClosePage()
        {
            _page = Page.Root;
            _credits = null;
            foreach (Transform t in _pageRoot) { t.gameObject.SetActive(false); Destroy(t.gameObject); }
            _pageRoot.gameObject.SetActive(false);
            if (_returnTo && _returnTo.activeInHierarchy && EventSystem.current) EventSystem.current.SetSelectedGameObject(_returnTo);
            else if (_menu.Count > 0) UiFactory.Select(_menu[0]);
        }

        void OpenChapters()
        {
            var panel = NewPage(Page.Chapters, 920f, "Chapter Select", "اختيار الفصل");
            var items = new List<Selectable>();

            // presentation mode switch
            var row = UiFactory.Rect("PresentationRow", panel).At(new Vector2(0.5f, 1f), new Vector2(0f, -120f), new Vector2(912f, 62f), new Vector2(0.5f, 1f));
            var bg = UiFactory.Img(row, "Bg", UiSprites.Rounded(14), _pal.PanelSoft.A(0.5f)); bg.rectTransform.Stretch();
            var rg = UiFactory.Img(row, "Ring", UiSprites.RoundedRing(14, 2f), Color.clear); rg.rectTransform.Stretch();
            var name = UiFactory.Label(row, "Name", "Presentation mode: all chapters", 21, _pal.Text, TextAnchor.MiddleLeft, null, FontStyle.Bold);
            name.rectTransform.Stretch(22f, 300f, 0f, 0f);
            var hint = UiFactory.Label(row, "Hint", "for the class demo", 16, _pal.TextMuted, TextAnchor.MiddleRight, null, FontStyle.Italic);
            hint.rectTransform.Stretch(380f, 110f, 0f, 0f);
            var sw = UiFactory.Switch(row, _pal, GameSettings.PresentationMode, v => { GameSettings.PresentationMode = v; OpenChaptersKeepSelection(); });
            ((RectTransform)sw.transform).At(new Vector2(1f, 0.5f), new Vector2(-22f, 0f), new Vector2(70f, 34f), new Vector2(1f, 0.5f));
            var fx = sw.gameObject.AddComponent<FancyButton>();
            fx.target = sw; fx.fill = bg; fx.ring = rg; fx.label = name;
            fx.fillNormal = _pal.PanelSoft.A(0.5f); fx.fillSelected = _pal.PanelSoft.A(0.95f);
            fx.ringNormal = Color.clear; fx.ringSelected = _pal.Accent; fx.labelNormal = _pal.Text; fx.labelSelected = _pal.Accent;
            items.Add(sw);

            // the 11 levels in play order (StoryLevels.Order), with their stars and best times
            bool all = GameSettings.PresentationMode;
            int reached = StoryLevels.ReachedIndex;
            _rowChapter.Clear();
            Selectable current = null;
            float y = -192f;
            for (int i = 0; i < StoryLevels.Order.Length; i++)
            {
                var c = StoryLevels.Order[i];
                bool built = StoryLevels.IsBuilt(c);
                bool unlocked = (all || i <= reached) && built;
                var b = PauseMenu.LevelRow(panel, _pal, c, i + 1, unlocked, built, unlocked ? () => Play(c) : (System.Action)null);
                ((RectTransform)b.transform).At(new Vector2(0.5f, 1f), new Vector2(0f, y), new Vector2(912f, 51f), new Vector2(0.5f, 1f));
                _rowChapter[b.gameObject] = c;
                if (unlocked) { items.Add(b); if (StoryProgress.HasSave && StoryProgress.Current == c) current = b; }
                y -= 55f;
            }
            // the selected level's place and date (or why it is locked), under the list
            _chapterInfo = UiFactory.Label(panel, "Info", "", 17, _pal.TextMuted, TextAnchor.MiddleCenter, UiTheme.Body, FontStyle.Italic);
            _chapterInfo.rectTransform.At(new Vector2(0.5f, 1f), new Vector2(0f, y + 2f), new Vector2(912f, 28f), new Vector2(0.5f, 1f));
            _chapterInfo.horizontalOverflow = HorizontalWrapMode.Overflow;
            _chapterInfoFor = null;
            var back = UiFactory.Button(panel, "Back", _pal, () => { UiAudio.Play(UiAudio.Back); ClosePage(); });
            ((RectTransform)back.transform).At(new Vector2(0.5f, 0f), new Vector2(0f, 22f), new Vector2(300f, 54f), new Vector2(0.5f, 0f));
            items.Add(back);
            UiFactory.LinkVertical(items);
            UiFactory.Select(current != null ? current : items.Count > 2 ? items[1] : items[0]);
        }

        readonly Dictionary<GameObject, StoryChapter> _rowChapter = new Dictionary<GameObject, StoryChapter>();
        Text _chapterInfo;
        GameObject _chapterInfoFor;

        /// <summary>Chapter Select: the line under the list follows the selected (or hovered) level.</summary>
        void UpdateChapterInfo()
        {
            if (_page != Page.Chapters || !_chapterInfo || !EventSystem.current) return;
            var sel = EventSystem.current.currentSelectedGameObject;
            if (sel == _chapterInfoFor && _chapterInfoFor != null) return;
            _chapterInfoFor = sel;
            if (sel != null && _rowChapter.TryGetValue(sel, out var c))
            {
                int i = StoryLevels.Index(c);
                bool unlocked = GameSettings.PresentationMode || i <= StoryLevels.ReachedIndex;
                _chapterInfo.text = !StoryLevels.IsBuilt(c) ? "Coming soon - this level is still being built"
                                  : unlocked ? StoryProgress.Subtitle(c)
                                  : "Locked - finish the level before it (or turn on presentation mode)";
            }
            else _chapterInfo.text = $"{StoryLevels.TotalStars} / {StoryLevels.Order.Length * 3} stars   ·   play a finished level again to earn more stars";
        }

        void OpenChaptersKeepSelection()
        {
            var keep = _returnTo;
            OpenChapters();
            _returnTo = keep;
            var sw = _pageRoot.GetComponentInChildren<Toggle>();
            if (sw) UiFactory.Select(sw);
        }

        void OpenSettings()
        {
            var panel = NewPage(Page.Settings, 790f, "Settings", "الإعدادات");
            var area = UiFactory.Rect("Area", panel).Stretch(44f, 44f, 128f, 30f);
            var first = SettingsPanel.Build(area, _pal, ClosePage);
            UiFactory.Select(first);
        }

        void OpenCredits(bool endOfStory)
        {
            var panel = NewPage(Page.Credits, 920f, endOfStory ? "The End" : "Credits", endOfStory ? "النهاية" : "شكر وتقدير");
            _credits = UiFactory.Scroll(panel, _pal, out var content);
            ((RectTransform)_credits.transform).Stretch(40f, 30f, 118f, 96f);
            foreach (var line in CreditsText.Build(_pal)) AddCreditLine(content, line);
            _credits.verticalNormalizedPosition = 1f;
            _creditsAuto = endOfStory;

            var back = UiFactory.Button(panel, endOfStory ? "Back to the menu" : "Back", _pal, () => { UiAudio.Play(UiAudio.Back); ClosePage(); });
            ((RectTransform)back.transform).At(new Vector2(0.5f, 0f), new Vector2(0f, 24f), new Vector2(340f, 54f), new Vector2(0.5f, 0f));
            back.navigation = new Navigation { mode = Navigation.Mode.None };
            UiFactory.Select(back);
            if (endOfStory) _returnTo = _menu.Count > 0 ? _menu[0].gameObject : null;
        }

        void AddCreditLine(RectTransform content, CreditLine l)
        {
            if (l.Kind == CreditKind.Space) { UiFactory.Rect("Space", content).Layout(-1f, 18f); return; }
            int size; Color color; Font font = UiTheme.Body; FontStyle style = FontStyle.Normal; TextAnchor align = TextAnchor.UpperLeft;
            switch (l.Kind)
            {
                case CreditKind.Title:
                    size = ArabicShaper.HasArabic(l.Text) ? 50 : 48; color = _pal.Accent; style = FontStyle.Bold; align = TextAnchor.UpperCenter;
                    font = ArabicShaper.HasArabic(l.Text) ? UiTheme.Arabic : UiTheme.Display; break;
                case CreditKind.Heading: size = 30; color = _pal.Accent; font = UiTheme.Display; style = FontStyle.Bold; break;
                case CreditKind.Sub: size = 21; color = _pal.Accent2; style = FontStyle.Bold; break;
                case CreditKind.Small: size = 15; color = _pal.TextMuted; break;
                default: size = 18; color = _pal.Text; break;
            }
            var t = UiFactory.Label(content, l.Kind.ToString(), "", size, color, align, font, style);
            t.text = l.Text;                         // already shaped (see CreditsText)
            if (l.Kind == CreditKind.Heading) UiFactory.Rect("Gap", content).Layout(-1f, 4f).transform.SetSiblingIndex(t.transform.GetSiblingIndex());
        }
    }
}
