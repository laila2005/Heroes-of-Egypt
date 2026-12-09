using System.Collections.Generic;
using HeroesOfEgypt.Gameplay;
using UnityEngine;
using UnityEngine.UI;

namespace HeroesOfEgypt.UI
{
    /// <summary>
    /// The good-deeds HUD (on its own canvas above GameHud): "Today's good deeds" under the reputation panel (three goals
    /// with ticks, the hidden-lantern count and the kindness streak with its countdown), the reward pop-ups ("+25", the
    /// reason and the streak multiplier, with a chime), the rank-up banner with its perk and fanfare, and the lantern
    /// sense hint once the Neighbourhood Hero rank is reached.
    /// </summary>
    public class KindnessHud : MonoBehaviour
    {
        Canvas _canvas;
        RectTransform _root;
        UiPalette _pal;

        // today's panel
        CanvasGroup _panelGroup;
        readonly List<(Image icon, Text text)> _rows = new List<(Image, Text)>();
        Text _lanterns, _streak, _title;
        GameObject _streakRow;
        int _lastStreak;
        float _streakPulse;

        // pop-ups
        class Popup { public RectTransform rt; public CanvasGroup cg; public float age; public float y; }
        readonly List<Popup> _popups = new List<Popup>();

        // rank banner
        RectTransform _banner; CanvasGroup _bannerGroup; Text _bannerRank, _bannerPerk; float _bannerAge = 99f;

        // lantern sense
        CanvasGroup _senseGroup; Text _sense; bool _sensing;
        float _dayCheck;

        // photos: the flash and the polaroid
        Image _flash; float _flashA;
        RectTransform _polaroid; CanvasGroup _polaroidGroup; RawImage _photo; Text _photoTitle, _photoFact, _photoKick; float _polaroidAge = 99f;
        Texture2D _photoTex;
        Text _photos;

        // level-complete card: "LEVEL n COMPLETE", the title, three stars popping in, the time and "New best!"
        RectTransform _levelCard; CanvasGroup _levelGroup; Text _levelKick, _levelTitle, _levelTime, _levelBest;
        readonly Image[] _levelStars = new Image[3];
        Image _levelGlow;
        float _levelAge = 99f; int _levelEarned, _levelPopped; bool _levelFanfare;

        void Awake()
        {
            Kindness.Rewarded += OnRewarded;
            Kindness.RankUp += OnRankUp;
            Kindness.DailyChanged += RefreshGoals;
            PhotoAlbum.Snapped += OnPhoto;
            Story.StoryLevels.LevelCompleted += OnLevelCompleted;
        }

        void OnDestroy()
        {
            Kindness.Rewarded -= OnRewarded;
            Kindness.RankUp -= OnRankUp;
            Kindness.DailyChanged -= RefreshGoals;
            PhotoAlbum.Snapped -= OnPhoto;
            Story.StoryLevels.LevelCompleted -= OnLevelCompleted;
            if (_photoTex) Destroy(_photoTex);
        }

        void Start()
        {
            Build();
            StartCoroutine(PrewarmSounds());
        }

        /// <summary>The reward sounds are made in code: make them one per frame now, not in the middle of a reward.</summary>
        System.Collections.IEnumerator PrewarmSounds()
        {
            foreach (var id in new[] { UiAudio.Reward, UiAudio.Pickup, UiAudio.Lantern, UiAudio.RankUp, UiAudio.Offer, UiAudio.MissionComplete, UiAudio.Tick, UiAudio.Toast, UiAudio.Select })
            {
                yield return null;
                UiAudio.Prewarm(id);
            }
        }

        void Build()
        {
            _pal = UiTheme.Current;
            _canvas = UiFactory.Canvas("KindnessCanvas", 11, transform, false);
            _root = (RectTransform)_canvas.transform;

            // ---- Today's good deeds (under the reputation panel, top right)
            var p = UiFactory.Panel(_root, "TodaysDeeds", _pal, 18, 0.9f, _pal.Panel.A(0.9f), 0.5f);
            p.At(new Vector2(1f, 1f), new Vector2(-20f, -138f), new Vector2(330f, 0f), new Vector2(1f, 1f));
            _panelGroup = p.gameObject.AddComponent<CanvasGroup>();
            // the game's look: a faint khatam pattern inside, a gold frame, an ornament under the heading
            UiFactory.Pattern(p, _pal.Accent.A(0.06f), 0.8f);
            UiFactory.Img(p, "GoldRing", UiSprites.RoundedRing(18, 2f), _pal.Accent.A(0.75f)).IgnoreLayout().rectTransform.Stretch();
            UiFactory.VLayout(p.gameObject, 18, 18, 12, 14, 6f, TextAnchor.UpperLeft, true);
            var head = UiFactory.Rect("Heading", p);
            UiFactory.HLayout(head.gameObject, 0, 0, 0, 0, 8f, TextAnchor.MiddleLeft);
            UiFactory.Img(head, "Khatam", UiSprites.Khatam, _pal.Accent).Layout(18f, 18f);
            _title = UiFactory.Label(head, "Title", "Today's good deeds", 18, _pal.Accent, TextAnchor.MiddleLeft, UiTheme.Display, FontStyle.Bold, true);
            _title.Layout(-1f, -1f, 1f);
            _title.horizontalOverflow = HorizontalWrapMode.Overflow;
            UiFactory.Ornament(p, _pal, 290f, 14f).Layout(290f, 14f);
            for (int i = 0; i < 3; i++)
            {
                var row = UiFactory.Rect("Goal" + i, p);
                UiFactory.HLayout(row.gameObject, 0, 0, 0, 0, 7f, TextAnchor.UpperLeft);
                var icon = UiFactory.Img(row, "Tick", UiSprites.CircleRing, _pal.TextMuted);
                icon.Layout(16f, 16f);
                var text = UiFactory.Label(row, "Text", "", 17, _pal.Text, TextAnchor.UpperLeft, null, FontStyle.Normal, true);
                text.Layout(-1f, -1f, 1f);
                _rows.Add((icon, text));
            }
            var lrow = UiFactory.Rect("Lanterns", p);
            UiFactory.HLayout(lrow.gameObject, 0, 0, 3, 0, 7f, TextAnchor.MiddleLeft);
            UiFactory.Img(lrow, "Icon", UiSprites.Khatam, _pal.Accent2).Layout(16f, 16f);
            _lanterns = UiFactory.Label(lrow, "Count", "", 17, _pal.Accent2, TextAnchor.MiddleLeft, UiTheme.Body, FontStyle.Bold, true);
            _lanterns.Layout(-1f, -1f, 1f);
            var prow = UiFactory.Rect("Photos", p);
            UiFactory.HLayout(prow.gameObject, 0, 0, 0, 0, 7f, TextAnchor.MiddleLeft);
            UiFactory.Img(prow, "Icon", UiSprites.CircleRing, _pal.Accent2).Layout(16f, 16f);
            _photos = UiFactory.Label(prow, "Count", "", 17, _pal.Accent2, TextAnchor.MiddleLeft, UiTheme.Body, FontStyle.Bold, true);
            _photos.Layout(-1f, -1f, 1f);
            var srow = UiFactory.Rect("Streak", p);
            _streakRow = srow.gameObject;
            UiFactory.HLayout(srow.gameObject, 0, 0, 0, 0, 7f, TextAnchor.MiddleLeft);
            UiFactory.Img(srow, "Icon", UiSprites.Star5, _pal.Accent).Layout(16f, 16f);
            _streak = UiFactory.Label(srow, "Text", "", 17, _pal.Accent, TextAnchor.MiddleLeft, UiTheme.Body, FontStyle.Bold, true);
            _streak.Layout(-1f, -1f, 1f);
            _streakRow.SetActive(false);
            RefreshGoals();

            // ---- rank-up banner (centre)
            _banner = UiFactory.Panel(_root, "RankBanner", _pal, 22, 1f, _pal.Panel.A(0.92f), 0.7f);
            _banner.At(new Vector2(0.5f, 0.66f), Vector2.zero, new Vector2(620f, 0f), new Vector2(0.5f, 0.5f));
            _bannerGroup = _banner.gameObject.AddComponent<CanvasGroup>();
            _bannerGroup.alpha = 0f;
            UiFactory.VLayout(_banner.gameObject, 24, 24, 16, 18, 6f, TextAnchor.UpperCenter, true);
            var kick = UiFactory.Label(_banner, "Kicker", UiFactory.Spaced("New rank"), 12, _pal.Accent, TextAnchor.MiddleCenter, UiTheme.Body, FontStyle.Bold);
            kick.horizontalOverflow = HorizontalWrapMode.Overflow;
            UiFactory.Ornament(_banner, _pal, 260f, 18f).Layout(260f, 20f);
            _bannerRank = UiFactory.Label(_banner, "Rank", "", 34, _pal.Text, TextAnchor.MiddleCenter, UiTheme.Display, FontStyle.Bold, true);
            _bannerPerk = UiFactory.Label(_banner, "Perk", "", 16, _pal.Accent2, TextAnchor.MiddleCenter);

            BuildLevelCard();

            // ---- camera flash and the polaroid (right of centre, slightly turned)
            _flash = UiFactory.Img(_root, "Flash", UiSprites.Rounded(2), new Color(1f, 1f, 1f, 0f));
            _flash.rectTransform.Stretch(-10f, -10f, -10f, -10f);
            _polaroid = UiFactory.Rect("Polaroid", _root);
            _polaroid.At(new Vector2(0.72f, 0.5f), Vector2.zero, new Vector2(500f, 470f), new Vector2(0.5f, 0.5f));
            _polaroid.localRotation = Quaternion.Euler(0f, 0f, -4f);
            _polaroidGroup = _polaroid.gameObject.AddComponent<CanvasGroup>();
            _polaroidGroup.alpha = 0f;
            UiFactory.Img(_polaroid, "Shadow", UiSprites.Shadow(6, 22), new Color(0f, 0f, 0f, 0.55f)).rectTransform.Stretch(-20f, -20f, -14f, -26f);
            UiFactory.Img(_polaroid, "Paper", UiSprites.Rounded(6), new Color(0.98f, 0.97f, 0.93f)).rectTransform.Stretch();
            var photoGo = UiFactory.Rect("Photo", _polaroid);
            photoGo.At(new Vector2(0.5f, 1f), new Vector2(0f, -18f), new Vector2(464f, 309f), new Vector2(0.5f, 1f));
            _photo = photoGo.gameObject.AddComponent<RawImage>();
            _photo.color = Color.white; _photo.raycastTarget = false;
            var ink = new Color(0.16f, 0.14f, 0.12f);
            _photoKick = UiFactory.Label(_polaroid, "Kicker", "", 12, _pal.Accent2, TextAnchor.MiddleLeft, UiTheme.Body, FontStyle.Bold);
            _photoKick.rectTransform.At(new Vector2(0f, 0f), new Vector2(18f, 118f), new Vector2(464f, 20f), new Vector2(0f, 0f));
            _photoTitle = UiFactory.Label(_polaroid, "Title", "", 24, ink, TextAnchor.MiddleLeft, UiTheme.Display, FontStyle.Bold);
            _photoTitle.rectTransform.At(new Vector2(0f, 0f), new Vector2(18f, 86f), new Vector2(464f, 32f), new Vector2(0f, 0f));
            _photoFact = UiFactory.Label(_polaroid, "Fact", "", 15, new Color(0.3f, 0.27f, 0.24f), TextAnchor.UpperLeft);
            _photoFact.rectTransform.At(new Vector2(0f, 0f), new Vector2(18f, 12f), new Vector2(464f, 72f), new Vector2(0f, 0f));

            // ---- lantern sense (bottom centre)
            var s = UiFactory.Panel(_root, "LanternSense", _pal, 14, 0.5f, _pal.Panel.A(0.7f), 0.3f);
            s.At(new Vector2(0.5f, 0f), new Vector2(0f, 130f), new Vector2(0f, 42f), new Vector2(0.5f, 0f));
            _senseGroup = s.gameObject.AddComponent<CanvasGroup>();
            _senseGroup.alpha = 0f;
            var fit = s.gameObject.AddComponent<ContentSizeFitter>(); fit.horizontalFit = ContentSizeFitter.FitMode.PreferredSize;
            UiFactory.HLayout(s.gameObject, 16, 16, 6, 6, 8f, TextAnchor.MiddleCenter);
            UiFactory.Img(s, "Icon", UiSprites.Khatam, _pal.Accent2).Layout(14f, 14f);
            _sense = UiFactory.Label(s, "Text", "", 18, _pal.Text, TextAnchor.MiddleCenter, null, FontStyle.Bold, true);
            _sense.horizontalOverflow = HorizontalWrapMode.Overflow;
        }

        void RefreshGoals()
        {
            if (_rows.Count == 0 || _pal == null) return;
            var goals = Kindness.Today;
            bool all = Kindness.TodayComplete;
            for (int i = 0; i < _rows.Count; i++)
            {
                var (icon, text) = _rows[i];
                bool has = i < goals.Count;
                icon.gameObject.transform.parent.gameObject.SetActive(has && !(all && i > 0));
                if (!has) continue;
                if (all && i == 0)
                {
                    icon.sprite = UiSprites.Check; icon.color = _pal.Good;
                    bool ramadan = Seasons.SeasonManager.Instance && Seasons.SeasonManager.Instance.IsRamadan;
                    text.text = ramadan ? "All done today - Ramadan Kareem!" : "All done today - well done!"; text.color = _pal.Good;
                    continue;
                }
                var g = goals[i];
                icon.sprite = g.Complete ? UiSprites.Check : UiSprites.CircleRing;
                icon.color = g.Complete ? _pal.Good : _pal.TextMuted;
                text.text = g.need > 1 ? $"{g.text}  ({g.done}/{g.need})" : g.text;
                text.color = g.Complete ? _pal.TextMuted : _pal.Text;
            }
        }

        void Update()
        {
            if (!_canvas) return;
            Kindness.Tick();
            _dayCheck -= Time.unscaledDeltaTime;
            if (_dayCheck <= 0f) { _dayCheck = 1f; _ = Kindness.Today; }       // a new game day (the story moves the date) = new goals
            bool hidden = PauseMenu.IsPaused || AI.DialogueUI.IsOpen || UiServices.LoadingVisible;
            _panelGroup.alpha = Mathf.MoveTowards(_panelGroup.alpha, hidden ? 0f : 1f, Time.unscaledDeltaTime * 4f);

            // lanterns and the streak
            int total = Kindness.LanternsTotal;
            _lanterns.text = total > 0 ? $"Hidden lanterns  {Kindness.LanternsFound}/{total}" : "";
            _photos.text = PhotoAlbum.Total > 0 ? $"Album photos  {PhotoAlbum.Count}/{PhotoAlbum.Total}" : "";
            _photos.transform.parent.gameObject.SetActive(PhotoAlbum.Total > 0);
            int st = Kindness.Streak;
            _streakRow.SetActive(st > 0);
            if (st > 0)
            {
                if (st != _lastStreak) _streakPulse = 1f;
                float left = Kindness.StreakTimeLeft;
                _streak.text = st > 1 ? $"Kindness streak  x{Kindness.Multiplier:0.##}   {(int)left / 60}:{(int)left % 60:00}"
                                      : $"Kindness streak started   {(int)left / 60}:{(int)left % 60:00}";
                _streakPulse = Mathf.MoveTowards(_streakPulse, 0f, Time.unscaledDeltaTime * 1.5f);
                _streak.rectTransform.localScale = Vector3.one * (1f + 0.15f * _streakPulse);
                _streak.color = left < 30f ? Color.Lerp(_pal.Accent, _pal.Bad, 0.5f + 0.5f * Mathf.Sin(Time.unscaledTime * 6f)) : _pal.Accent;
            }
            _lastStreak = st;

            UpdatePopups();
            UpdateBanner();
            UpdateLevelCard();
            UpdatePhoto();
            UpdateSense(hidden);
        }

        // ---------- rewards ----------

        void OnRewarded(int points, string reason, float mult, string kind)
        {
            UiAudio.Play(kind == Kindness.Lantern ? UiAudio.Lantern : UiAudio.Reward, 0.9f);
            if (!_root) return;
            var rt = UiFactory.Rect("Reward", _root);
            rt.At(new Vector2(0.5f, 0.76f), Vector2.zero, new Vector2(700f, 90f), new Vector2(0.5f, 0.5f));
            var cg = rt.gameObject.AddComponent<CanvasGroup>();
            var big = UiFactory.Label(rt, "Points", "+" + points, 56, kind == Kindness.Lantern ? _pal.Accent2 : _pal.Accent, TextAnchor.MiddleCenter, UiTheme.Display, FontStyle.Bold, true);
            big.rectTransform.At(new Vector2(0.5f, 1f), new Vector2(0f, -4f), new Vector2(700f, 52f), new Vector2(0.5f, 1f));
            big.horizontalOverflow = HorizontalWrapMode.Overflow;
            string streak = mult > 1.01f ? "   " + UiFactory.Colored($"x{mult:0.##} streak", _pal.Accent2) : "";
            var why = UiFactory.Label(rt, "Reason", reason + streak, 22, _pal.Text, TextAnchor.MiddleCenter, UiTheme.Body, FontStyle.Bold, true);
            why.rectTransform.At(new Vector2(0.5f, 0f), new Vector2(0f, 6f), new Vector2(700f, 28f), new Vector2(0.5f, 0f));
            why.horizontalOverflow = HorizontalWrapMode.Overflow;
            // stack under any that are still showing
            float y = 0f;
            foreach (var p in _popups) if (p.age < 1.6f) y = Mathf.Min(y, p.y - 86f);
            _popups.Add(new Popup { rt = rt, cg = cg, age = 0f, y = y });
        }

        void UpdatePopups()
        {
            for (int i = _popups.Count - 1; i >= 0; i--)
            {
                var p = _popups[i];
                p.age += Time.unscaledDeltaTime;
                const float life = 2.4f;
                if (p.age > life || !p.rt) { if (p.rt) Destroy(p.rt.gameObject); _popups.RemoveAt(i); continue; }
                float pop = p.age < 0.18f ? Mathf.Lerp(1.35f, 1f, p.age / 0.18f) : 1f;
                p.rt.localScale = Vector3.one * pop;
                p.rt.anchoredPosition = new Vector2(0f, p.y + Mathf.SmoothStep(0f, 46f, p.age / life));
                p.cg.alpha = p.age < 0.1f ? p.age / 0.1f : Mathf.Clamp01((life - p.age) / 0.6f);
            }
        }

        // ---------- photos ----------

        void OnPhoto(Texture2D tex, string title, string fact, bool isNew, int count)
        {
            _flashA = 0.85f;
            if (_photoTex) Destroy(_photoTex);
            _photoTex = tex;
            if (!_polaroid) return;
            _photo.texture = tex;
            _photoKick.text = UiFactory.Spaced(isNew ? $"New in your album  -  {count}/{PhotoAlbum.Total}" : "Your album");
            UiFactory.SetText(_photoTitle, title);
            _photoFact.text = fact;
            _polaroidAge = 0f;
        }

        void UpdatePhoto()
        {
            if (_flash)
            {
                _flashA = Mathf.MoveTowards(_flashA, 0f, Time.unscaledDeltaTime * 2.6f);
                _flash.color = new Color(1f, 1f, 1f, _flashA);
            }
            if (!_polaroid) return;
            _polaroidAge += Time.unscaledDeltaTime;
            const float life = 7f;
            float t = _polaroidAge;
            _polaroidGroup.alpha = t < 0.35f ? t / 0.35f : Mathf.Clamp01((life - t) / 0.7f);
            float slide = t < 0.45f ? Mathf.SmoothStep(160f, 0f, t / 0.45f) : 0f;
            _polaroid.anchoredPosition = new Vector2(slide, 0f);
        }

        // ---------- rank up ----------

        void OnRankUp(string rank, string perk)
        {
            UiAudio.Play(UiAudio.RankUp);
            if (!_banner) return;
            UiFactory.SetText(_bannerRank, rank);
            _bannerPerk.text = perk;
            _bannerAge = 0f;
        }

        void UpdateBanner()
        {
            if (!_banner) return;
            _bannerAge += Time.unscaledDeltaTime;
            const float life = 4.5f;
            float a = _bannerAge < 0.3f ? _bannerAge / 0.3f : Mathf.Clamp01((life - _bannerAge) / 0.6f);
            _bannerGroup.alpha = _bannerAge < life ? a : 0f;
            _banner.localScale = Vector3.one * (_bannerAge < 0.3f ? Mathf.Lerp(0.85f, 1f, _bannerAge / 0.3f) : 1f);
        }

        // ---------- level complete ----------

        const float LevelLife = 5.5f, FirstStarAt = 0.6f, StarGap = 0.42f;

        void BuildLevelCard()
        {
            // the same look as the rank-up banner, a little lower (under it, if both show at once)
            _levelCard = UiFactory.Panel(_root, "LevelCompleteCard", _pal, 24, 1f, _pal.Panel.A(0.94f), 0.8f);
            _levelCard.At(new Vector2(0.5f, 0.44f), Vector2.zero, new Vector2(700f, 318f), new Vector2(0.5f, 0.5f));
            _levelGroup = _levelCard.gameObject.AddComponent<CanvasGroup>();
            _levelGroup.alpha = 0f;
            UiFactory.Pattern(_levelCard, _pal.Accent.A(0.05f), 0.8f).rectTransform.Stretch(8f, 8f, 8f, 8f);
            UiFactory.Img(_levelCard, "GoldRing", UiSprites.RoundedRing(24, 2f), _pal.Accent.A(0.8f)).rectTransform.Stretch();

            Text Line(string name, int size, Color c, Font font, FontStyle style, float y, float h)
            {
                var t = UiFactory.Label(_levelCard, name, "", size, c, TextAnchor.MiddleCenter, font, style, true);
                t.rectTransform.At(new Vector2(0.5f, 1f), new Vector2(0f, y), new Vector2(660f, h), new Vector2(0.5f, 1f));
                t.horizontalOverflow = HorizontalWrapMode.Overflow;
                return t;
            }
            _levelKick = Line("Kicker", 20, _pal.Accent, UiTheme.Body, FontStyle.Bold, -22f, 30f);
            UiFactory.Ornament(_levelCard, _pal, 300f, 18f).At(new Vector2(0.5f, 1f), new Vector2(0f, -58f), new Vector2(300f, 18f), new Vector2(0.5f, 1f));
            _levelTitle = Line("Title", 34, _pal.Text, UiTheme.Display, FontStyle.Bold, -80f, 48f);

            var stars = UiFactory.Rect("Stars", _levelCard).At(new Vector2(0.5f, 1f), new Vector2(0f, -134f), new Vector2(300f, 76f), new Vector2(0.5f, 1f));
            _levelGlow = UiFactory.Img(stars, "Glow", UiSprites.Glow, _pal.Accent.A(0f));
            _levelGlow.rectTransform.At(new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(420f, 200f));
            for (int k = 0; k < 3; k++)
            {
                var s = UiFactory.Img(stars, "Star" + (k + 1), UiSprites.Star5, _pal.TextMuted.A(0.3f));
                s.rectTransform.At(new Vector2(0.5f, 0.5f), new Vector2((k - 1) * 92f, k == 1 ? 6f : 0f), new Vector2(k == 1 ? 72f : 62f, k == 1 ? 72f : 62f));
                _levelStars[k] = s;
            }
            _levelTime = Line("Time", 20, _pal.Text, UiTheme.Body, FontStyle.Bold, -218f, 30f);
            _levelBest = Line("NewBest", 22, _pal.Accent2, UiTheme.Display, FontStyle.Bold, -254f, 34f);
        }

        void OnLevelCompleted(Story.StoryChapter level, int stars, float seconds, bool newBest)
        {
            if (!_levelCard) return;
            _levelKick.text = UiFactory.Spaced($"Level {Story.StoryLevels.Number(level)} complete");
            UiFactory.SetText(_levelTitle, Story.StoryProgress.Title(level));
            float best = Story.StoryLevels.Best(level);
            _levelTime.text = best > 0f && best < seconds - 0.5f
                ? $"Time {Story.StoryLevels.Clock(seconds)}     ·     Best {Story.StoryLevels.Clock(best)}"
                : $"Time {Story.StoryLevels.Clock(seconds)}";
            _levelBest.text = newBest ? "New best!" : "";
            _levelEarned = Mathf.Clamp(stars, 0, 3);
            _levelPopped = 0; _levelFanfare = false;
            _levelAge = 0f;
            foreach (var s in _levelStars) { s.color = _pal.TextMuted.A(0.3f); s.rectTransform.localScale = Vector3.one * 0.9f; }
            // (the mission-complete sting itself is played by UiServices)
        }

        void UpdateLevelCard()
        {
            if (!_levelCard) return;
            _levelAge += Time.unscaledDeltaTime;
            float t = _levelAge;
            _levelGroup.alpha = t < LevelLife ? (t < 0.3f ? t / 0.3f : Mathf.Clamp01((LevelLife - t) / 0.6f)) : 0f;
            if (t >= LevelLife) return;
            _levelCard.localScale = Vector3.one * (t < 0.3f ? Mathf.Lerp(0.85f, 1f, t / 0.3f) : 1f);

            // the stars pop in one by one: a chime for each earned star, a fanfare for all three
            for (int k = 0; k < 3; k++)
            {
                float at = FirstStarAt + StarGap * k;
                var img = _levelStars[k];
                if (k >= _levelEarned || t < at) continue;
                if (_levelPopped <= k) { _levelPopped = k + 1; UiAudio.Play(UiAudio.Reward, 0.9f); }
                float p = (t - at) / 0.22f;
                float scale = p < 1f ? Mathf.Lerp(0.3f, 1.4f, p) : Mathf.Lerp(1.4f, 1f, Mathf.Clamp01((p - 1f) * 2.5f));
                img.rectTransform.localScale = Vector3.one * scale;
                img.color = _pal.Accent;
            }
            float allAt = FirstStarAt + StarGap * 2f + 0.3f;
            if (_levelEarned >= 3 && t >= allAt)
            {
                if (!_levelFanfare) { _levelFanfare = true; UiAudio.Play(UiAudio.RankUp); }
                _levelGlow.color = _pal.Accent.A(0.22f + 0.08f * Mathf.Sin((t - allAt) * 5f));
            }
            else _levelGlow.color = _pal.Accent.A(0f);
            if (_levelBest.text.Length > 0)
                _levelBest.rectTransform.localScale = Vector3.one * (t < allAt ? 0f : 1f + 0.07f * Mathf.Sin((t - allAt) * 6f));
        }

        // ---------- lantern sense ----------

        void UpdateSense(bool hidden)
        {
            float range = Perks.LanternSense;
            float d = LanternHunt.NearestDistance;
            bool show = !hidden && range > 0f && d >= 0f && d <= range;
            if (show && !_sensing) UiAudio.Play(UiAudio.Tick, 0.6f);
            _sensing = show;
            if (show) _sense.text = $"A hidden lantern glows nearby  -  {Mathf.RoundToInt(d)} m";
            _senseGroup.alpha = Mathf.MoveTowards(_senseGroup.alpha, show ? 1f : 0f, Time.unscaledDeltaTime * 3f);
        }
    }
}
