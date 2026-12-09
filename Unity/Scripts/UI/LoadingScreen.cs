using System.Collections;
using HeroesOfEgypt.Story;
using UnityEngine;
using UnityEngine.UI;

namespace HeroesOfEgypt.UI
{
    /// <summary>
    /// Full-screen loading screen shown while a scene changes: chapter number, English + Arabic title, place and date,
    /// a short true note about Cairo / Ramadan / SUTech, a spinning khatam star and a progress line.
    /// Shown by UiServices when StoryProgress.Play changes scene, hidden a moment after the new scene is ready.
    /// </summary>
    public class LoadingScreen : MonoBehaviour
    {
        Canvas _canvas;
        CanvasGroup _group;
        RectTransform _content, _barFill, _shimmer;
        float _shownAt, _progress = -1f;
        bool _waiting;
        Coroutine _hide;

        public bool Visible => _group && _group.alpha > 0.01f;

        void Awake()
        {
            _canvas = UiFactory.Canvas("LoadingCanvas", 100, transform, true);
            _group = _canvas.gameObject.AddComponent<CanvasGroup>();
            _group.alpha = 0f; _group.blocksRaycasts = false; _group.interactable = false;
            _canvas.gameObject.SetActive(false);
        }

        /// <summary>Show for a chapter (or with explicit texts when chapter is null).</summary>
        public void Show(StoryChapter? chapter, string title = null, string titleArabic = null, string subtitle = null)
        {
            if (_hide != null) { StopCoroutine(_hide); _hide = null; }
            bool campus = chapter.HasValue && UiTheme.IsCampusChapter(chapter.Value);
            var pal = chapter.HasValue ? UiTheme.ForChapter(chapter.Value) : UiTheme.Ramadan;
            string kicker = chapter.HasValue && chapter.Value != StoryChapter.Credits ? OverlayUI.ChapterLabel(chapter.Value) : "";
            title ??= chapter.HasValue ? StoryProgress.Title(chapter.Value) : "Heroes of Egypt";
            titleArabic ??= chapter.HasValue ? StoryProgress.TitleArabic(chapter.Value) : "أبطال مصر";
            subtitle ??= chapter.HasValue ? StoryProgress.Subtitle(chapter.Value) : "";
            Build(pal, kicker, title, titleArabic, subtitle, LoadingTips.Pick(campus));

            _canvas.gameObject.SetActive(true);
            _group.alpha = 1f; _group.blocksRaycasts = true;
            _shownAt = Time.unscaledTime;
            _progress = -1f;
            _waiting = true;
            Canvas.ForceUpdateCanvases();
        }

        public void SetProgress(float p) => _progress = Mathf.Clamp01(p);

        public void OnSceneLoaded()
        {
            if (!_waiting) return;
            _waiting = false;
            _progress = 1f;
            _hide = StartCoroutine(HideRoutine());
        }

        IEnumerator HideRoutine()
        {
            yield return null; yield return null;                              // let the new scene settle
            float wait = Mathf.Max(0.5f, 2.4f - (Time.unscaledTime - _shownAt)); // keep the tip on screen a little
            yield return new WaitForSecondsRealtime(wait);
            for (float t = 0f; t < 1f; t += Time.unscaledDeltaTime / 0.7f) { _group.alpha = 1f - Mathf.SmoothStep(0f, 1f, t); yield return null; }
            _group.alpha = 0f; _group.blocksRaycasts = false;
            _canvas.gameObject.SetActive(false);
            _hide = null;
        }

        void Update()
        {
            if (!Visible) return;
            if (_waiting && Time.unscaledTime - _shownAt > 60f) OnSceneLoaded();     // safety: never stay stuck
            if (_barFill)
            {
                bool known = _progress >= 0f;
                _barFill.gameObject.SetActive(known);
                _shimmer.gameObject.SetActive(!known);
                if (known) _barFill.anchorMax = new Vector2(Mathf.Lerp(_barFill.anchorMax.x, _progress, 1f - Mathf.Exp(-Time.unscaledDeltaTime * 8f)), 1f);
                else
                {
                    float x = Mathf.Repeat(Time.unscaledTime * 0.45f, 1.4f) - 0.2f;
                    _shimmer.anchorMin = new Vector2(x, 0f); _shimmer.anchorMax = new Vector2(x + 0.2f, 1f);
                }
            }
        }

        void Build(UiPalette pal, string kicker, string title, string arabic, string subtitle, string tip)
        {
            if (_content) Destroy(_content.gameObject);
            _content = UiFactory.Rect("Content", _canvas.transform).Stretch();

            UiFactory.Img(_content, "Backdrop", null, pal.Backdrop).rectTransform.Stretch();
            var glow = UiFactory.Img(_content, "Glow", UiSprites.Glow, pal.Accent2.A(0.22f));
            glow.rectTransform.At(new Vector2(0.5f, 0.5f), new Vector2(0f, 60f), new Vector2(1900f, 1300f));
            UiFactory.Pattern(_content, pal.Accent.A(0.05f), 1.4f);
            var vignette = UiFactory.Img(_content, "Bottom", UiSprites.FadeUp, Color.black.A(0.6f));
            vignette.rectTransform.anchorMin = Vector2.zero; vignette.rectTransform.anchorMax = new Vector2(1f, 0.45f);
            vignette.rectTransform.offsetMin = vignette.rectTransform.offsetMax = Vector2.zero;

            var k = UiFactory.Label(_content, "Kicker", UiFactory.Spaced(kicker), 22, pal.Accent, TextAnchor.MiddleCenter, UiTheme.Body, FontStyle.Bold);
            k.rectTransform.At(new Vector2(0.5f, 0.5f), new Vector2(0f, 250f), new Vector2(1400f, 40f));
            var t = UiFactory.Label(_content, "Title", title, 82, pal.Text, TextAnchor.MiddleCenter, UiTheme.Display, FontStyle.Bold, true);
            t.rectTransform.At(new Vector2(0.5f, 0.5f), new Vector2(0f, 168f), new Vector2(1800f, 110f));
            t.horizontalOverflow = HorizontalWrapMode.Overflow;
            t.gameObject.AddComponent<UiGradient>().Set(Color.white, Color.Lerp(pal.Accent, Color.white, 0.2f));
            var a = UiFactory.Label(_content, "Arabic", "", 78, Color.white, TextAnchor.MiddleCenter, UiTheme.Arabic, FontStyle.Bold, true);
            a.text = ArabicShaper.Fix(arabic);
            a.rectTransform.At(new Vector2(0.5f, 0.5f), new Vector2(0f, 62f), new Vector2(1600f, 120f));
            a.horizontalOverflow = HorizontalWrapMode.Overflow;
            a.gameObject.AddComponent<UiGradient>().Set(pal.Accent, pal.Accent2);
            UiFactory.Ornament(_content, pal, 640f).At(new Vector2(0.5f, 0.5f), new Vector2(0f, -10f), new Vector2(640f, 24f));
            var s = UiFactory.Label(_content, "Subtitle", subtitle, 27, pal.TextMuted, TextAnchor.MiddleCenter);
            s.rectTransform.At(new Vector2(0.5f, 0.5f), new Vector2(0f, -58f), new Vector2(1500f, 44f));

            // tip
            var tipBox = UiFactory.Panel(_content, "Tip", pal, 20, 0.8f, pal.Panel.A(0.8f), 0.5f);
            tipBox.At(new Vector2(0.5f, 0f), new Vector2(0f, 120f), new Vector2(1220f, 150f), new Vector2(0.5f, 0f));
            var star = UiFactory.Img(tipBox, "Star", UiSprites.Khatam, pal.Accent);
            star.rectTransform.At(new Vector2(0f, 0.5f), new Vector2(56f, 0f), new Vector2(46f, 46f), new Vector2(0.5f, 0.5f));
            var head = UiFactory.Label(tipBox, "Head", "", 17, pal.Accent, TextAnchor.UpperLeft, UiTheme.Body, FontStyle.Bold);
            head.text = UiFactory.Spaced("Did you know?") + "     " + ArabicShaper.Fix("هل تعلم؟");
            head.rectTransform.Stretch(104f, 30f, 20f, 100f);
            var body = UiFactory.Label(tipBox, "Body", tip, 24, pal.Text, TextAnchor.UpperLeft);
            body.rectTransform.Stretch(104f, 34f, 52f, 14f);

            // spinner
            var spin = UiFactory.Rect("Spinner", _content).At(new Vector2(1f, 0f), new Vector2(-96f, 330f), new Vector2(64f, 64f), new Vector2(0.5f, 0.5f));
            UiFactory.Img(spin, "Outline", UiSprites.KhatamOutline, pal.Accent).rectTransform.Stretch();
            UiFactory.Img(spin, "Core", UiSprites.Khatam, pal.Accent2).rectTransform.Stretch(22f, 22f, 22f, 22f);
            spin.gameObject.AddComponent<UiSpin>().degreesPerSecond = 70f;
            var ld = UiFactory.Label(_content, "Loading", UiFactory.Spaced("Loading"), 16, pal.TextMuted, TextAnchor.MiddleRight, UiTheme.Body, FontStyle.Bold);
            ld.rectTransform.At(new Vector2(1f, 0f), new Vector2(-142f, 330f), new Vector2(300f, 30f), new Vector2(1f, 0.5f));

            // progress line along the bottom
            var bar = UiFactory.Rect("Bar", _content);
            bar.anchorMin = new Vector2(0f, 0f); bar.anchorMax = new Vector2(1f, 0f); bar.pivot = new Vector2(0.5f, 0f);
            bar.sizeDelta = new Vector2(0f, 5f); bar.anchoredPosition = Vector2.zero;
            UiFactory.Img(bar, "Track", null, Color.black.A(0.5f)).rectTransform.Stretch();
            _barFill = UiFactory.Img(bar, "Fill", null, pal.Accent).rectTransform;
            _barFill.anchorMin = Vector2.zero; _barFill.anchorMax = new Vector2(0f, 1f); _barFill.offsetMin = _barFill.offsetMax = Vector2.zero;
            _shimmer = UiFactory.Img(bar, "Shimmer", UiSprites.LineFade, pal.Accent).rectTransform;
            _shimmer.offsetMin = _shimmer.offsetMax = Vector2.zero;
        }
    }
}
