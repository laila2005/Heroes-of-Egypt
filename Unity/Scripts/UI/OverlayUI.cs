using System.Collections;
using System.Collections.Generic;
using HeroesOfEgypt.Story;
using UnityEngine;
using UnityEngine.UI;

namespace HeroesOfEgypt.UI
{
    public enum ToastKind { Info, Success, Fail, Reputation, Rank }

    /// <summary>
    /// Story messages drawn over the game (kept across scenes by UiServices): the big chapter title card,
    /// subtitles ("Speaker: line") and the stack of toasts. Colours follow the current chapter's palette.
    /// </summary>
    public class OverlayUI : MonoBehaviour
    {
        Canvas _canvas;
        RectTransform _root, _toastRoot;

        // chapter card
        CanvasGroup _card;
        RectTransform _cardTitleRt;
        Image _cardBand, _ornLine, _ornStar;
        Text _cardKicker, _cardTitle, _cardArabic, _cardSub;
        UiGradient _titleGrad, _arabicGrad;
        readonly Queue<(string, string)> _cards = new Queue<(string, string)>();
        bool _cardBusy;

        // subtitles
        CanvasGroup _sub;
        RectTransform _subRt;
        const float SubY = 250f;
        Image _subFill, _subRing;
        Text _subSpeaker, _subLine;
        float _subUntil;

        // toasts
        class ToastItem { public RectTransform Rt; public CanvasGroup Group; public float Born, Life, Y; }
        readonly List<ToastItem> _toasts = new List<ToastItem>();
        /// <summary>The big chapter / level title card is on screen.</summary>
        public bool CardVisible => _card && _card.alpha > 0.02f;
        readonly Queue<(string, ToastKind)> _pending = new Queue<(string, ToastKind)>();
        const int MaxToasts = 4;

        void Awake()
        {
            _canvas = UiFactory.Canvas("OverlayCanvas", 50, transform, false);
            _root = (RectTransform)_canvas.transform;
            BuildCard();
            BuildSubtitles();
            _toastRoot = UiFactory.Rect("Toasts", _root).Stretch();
        }

        // ---------- chapter card ----------
        void BuildCard()
        {
            var rt = UiFactory.Rect("ChapterCard", _root).Stretch();
            _card = rt.gameObject.AddComponent<CanvasGroup>();
            _card.alpha = 0f; _card.blocksRaycasts = false; _card.interactable = false;
            _cardBand = UiFactory.Img(rt, "Band", UiSprites.Band, Color.black.A(0.6f));
            _cardBand.rectTransform.At(new Vector2(0.5f, 0.5f), new Vector2(0f, 10f), new Vector2(4000f, 560f));
            _cardKicker = UiFactory.Label(rt, "Kicker", "", 22, Color.white, TextAnchor.MiddleCenter, UiTheme.Body, FontStyle.Bold, true);
            _cardKicker.rectTransform.At(new Vector2(0.5f, 0.5f), new Vector2(0f, 175f), new Vector2(1600f, 40f));
            _cardTitle = UiFactory.Label(rt, "Title", "", 84, Color.white, TextAnchor.MiddleCenter, UiTheme.Display, FontStyle.Bold, true);
            _cardTitleRt = _cardTitle.rectTransform;
            _cardTitleRt.At(new Vector2(0.5f, 0.5f), new Vector2(0f, 95f), new Vector2(1800f, 110f));
            _cardTitle.horizontalOverflow = HorizontalWrapMode.Overflow;
            _titleGrad = _cardTitle.gameObject.AddComponent<UiGradient>();
            _cardArabic = UiFactory.Label(rt, "Arabic", "", 76, Color.white, TextAnchor.MiddleCenter, UiTheme.Arabic, FontStyle.Bold, true);
            _cardArabic.rectTransform.At(new Vector2(0.5f, 0.5f), new Vector2(0f, -8f), new Vector2(1600f, 120f));
            _cardArabic.horizontalOverflow = HorizontalWrapMode.Overflow;
            _arabicGrad = _cardArabic.gameObject.AddComponent<UiGradient>();
            var orn = UiFactory.Rect("Ornament", rt).At(new Vector2(0.5f, 0.5f), new Vector2(0f, -82f), new Vector2(720f, 26f));
            _ornLine = UiFactory.Img(orn, "Line", UiSprites.LineFade, Color.white);
            _ornLine.rectTransform.anchorMin = new Vector2(0f, 0.5f); _ornLine.rectTransform.anchorMax = new Vector2(1f, 0.5f);
            _ornLine.rectTransform.sizeDelta = new Vector2(0f, 2f);
            _ornStar = UiFactory.Img(orn, "Star", UiSprites.Khatam, Color.white);
            _ornStar.rectTransform.At(new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(26f, 26f));
            _cardSub = UiFactory.Label(rt, "Subtitle", "", 27, Color.white, TextAnchor.MiddleCenter, UiTheme.Body, FontStyle.Normal, true);
            _cardSub.rectTransform.At(new Vector2(0.5f, 0.5f), new Vector2(0f, -130f), new Vector2(1600f, 44f));
        }

        public void ShowCard(string title, string subtitle)
        {
            _cards.Enqueue((title ?? "", subtitle ?? ""));
            if (!_cardBusy) StartCoroutine(CardRoutine());
        }

        IEnumerator CardRoutine()
        {
            _cardBusy = true;
            while (_cards.Count > 0)
            {
                var (title, sub) = _cards.Dequeue();
                while (UiServices.LoadingVisible) yield return null;
                var pal = UiTheme.Current;

                // a story chapter? then add "CHAPTER n" and the Arabic title
                string kicker = "", arabic = "";
                foreach (StoryChapter c in System.Enum.GetValues(typeof(StoryChapter)))
                {
                    if (StoryProgress.Title(c) != title) continue;
                    kicker = ChapterLabel(c);
                    arabic = StoryProgress.TitleArabic(c);
                    pal = UiTheme.ForChapter(c);
                    break;
                }
                _cardKicker.text = UiFactory.Spaced(kicker);
                _cardKicker.color = pal.Accent;
                UiFactory.SetText(_cardTitle, title);
                _titleGrad.Set(Color.white, Color.Lerp(pal.Accent, Color.white, 0.25f));
                _cardTitle.color = pal.Text;
                _cardArabic.text = ArabicShaper.Fix(arabic);
                _arabicGrad.Set(pal.Accent, pal.Accent2);
                _cardArabic.color = Color.white;
                UiFactory.SetText(_cardSub, sub);
                _cardSub.color = pal.TextMuted;
                _cardBand.color = Color.Lerp(Color.black, pal.Backdrop, 0.5f).A(0.72f);
                _ornLine.color = pal.Accent.A(0.9f); _ornStar.color = pal.Accent;
                UiAudio.Play(UiAudio.ChapterCard);

                var orn = (RectTransform)_ornLine.transform.parent;
                for (float t = 0f; t < 1f; t += Time.unscaledDeltaTime / 1.1f)
                {
                    float e = Mathf.SmoothStep(0f, 1f, t);
                    _card.alpha = e;
                    _cardTitleRt.localScale = Vector3.one * Mathf.Lerp(1.06f, 1f, e);
                    orn.sizeDelta = new Vector2(Mathf.Lerp(40f, 720f, e), 26f);
                    yield return null;
                }
                _card.alpha = 1f; _cardTitleRt.localScale = Vector3.one; orn.sizeDelta = new Vector2(720f, 26f);
                for (float t = 0f; t < 3.8f; t += Time.unscaledDeltaTime) yield return null;
                for (float t = 0f; t < 1f; t += Time.unscaledDeltaTime / 1.1f) { _card.alpha = 1f - Mathf.SmoothStep(0f, 1f, t); yield return null; }
                _card.alpha = 0f;
            }
            _cardBusy = false;
        }

        public static string ChapterLabel(StoryChapter c) =>
            c == StoryChapter.Credits ? "The End" :
            c == StoryChapter.Orientation ? "Level 1  -  Prologue" :
            c == StoryChapter.EidEve ? $"Level {StoryLevels.Number(c)}  -  Finale" : "Level " + StoryLevels.Number(c);

        // ---------- subtitles ----------
        void BuildSubtitles()
        {
            var rt = UiFactory.Rect("Subtitles", _root);
            rt.At(new Vector2(0.5f, 0f), new Vector2(0f, SubY), new Vector2(1180f, 0f), new Vector2(0.5f, 0f));
            _subRt = rt;
            _sub = rt.gameObject.AddComponent<CanvasGroup>();
            _sub.alpha = 0f; _sub.blocksRaycasts = false;
            _subFill = UiFactory.Img(rt, "Fill", UiSprites.Rounded(16), Color.black.A(0.6f));
            _subFill.IgnoreLayout().rectTransform.Stretch();
            _subRing = UiFactory.Img(rt, "Ring", UiSprites.RoundedRing(16, 1.5f), Color.white.A(0.3f));
            _subRing.IgnoreLayout().rectTransform.Stretch();
            UiFactory.VLayout(rt.gameObject, 28, 28, 14, 16, 4f, TextAnchor.UpperCenter, true);
            _subSpeaker = UiFactory.Label(rt, "Speaker", "", 21, Color.white, TextAnchor.MiddleCenter, UiTheme.Body, FontStyle.Bold, true);
            _subLine = UiFactory.Label(rt, "Line", "", 28, Color.white, TextAnchor.MiddleCenter, UiTheme.Body, FontStyle.Normal, true);
        }

        public void Subtitle(string speaker, string line, float seconds)
        {
            var pal = UiTheme.Current;
            UiFactory.SetText(_subSpeaker, speaker ?? "");
            _subSpeaker.gameObject.SetActive(!string.IsNullOrEmpty(speaker));
            _subSpeaker.color = pal.Accent;
            UiFactory.SetText(_subLine, line ?? "");
            _subLine.color = pal.Text;
            _subFill.color = Color.Lerp(Color.black, pal.Backdrop, 0.6f).A(0.72f);
            _subRing.color = pal.Edge.A(0.35f);
            _subUntil = Time.unscaledTime + Mathf.Max(1f, seconds);
            if (string.IsNullOrEmpty(line)) _subUntil = 0f;
        }

        // ---------- toasts ----------
        public void Toast(string text, ToastKind kind)
        {
            if (string.IsNullOrEmpty(text)) return;
            _pending.Enqueue((text, kind));
        }

        void Spawn(string text, ToastKind kind)
        {
            var pal = UiTheme.Current;
            Color tint = kind == ToastKind.Success ? pal.Good : kind == ToastKind.Fail ? pal.Bad : kind == ToastKind.Rank ? pal.Accent2 : pal.Accent;
            Sprite icon = kind == ToastKind.Success ? UiSprites.Check : kind == ToastKind.Fail ? UiSprites.Cross :
                          kind == ToastKind.Reputation ? UiSprites.Star5 : kind == ToastKind.Rank ? UiSprites.Crescent : UiSprites.Khatam;

            var rt = UiFactory.Panel(_toastRoot, "Toast", pal, 16, 0.8f, pal.Panel.A(0.92f), 0.5f);
            rt.anchorMin = rt.anchorMax = new Vector2(0.5f, 1f); rt.pivot = new Vector2(0.5f, 1f);
            rt.sizeDelta = new Vector2(500f, 42f);
            var stripe = UiFactory.Img(rt, "Stripe", UiSprites.Rounded(4), tint);
            stripe.rectTransform.anchorMin = new Vector2(0f, 0f); stripe.rectTransform.anchorMax = new Vector2(0f, 1f);
            stripe.rectTransform.pivot = new Vector2(0f, 0.5f); stripe.rectTransform.sizeDelta = new Vector2(4f, -14f);
            stripe.rectTransform.anchoredPosition = new Vector2(8f, 0f);
            var ic = UiFactory.Img(rt, "Icon", icon, tint);
            ic.rectTransform.At(new Vector2(0f, 0.5f), new Vector2(32f, 0f), new Vector2(18f, 18f), new Vector2(0.5f, 0.5f));
            var label = UiFactory.Label(rt, "Text", text, 16, pal.Text, TextAnchor.MiddleLeft, UiTheme.Body, FontStyle.Bold);
            label.rectTransform.Stretch(50f, 14f, 0f, 0f);
            label.resizeTextForBestFit = true; label.resizeTextMinSize = 12; label.resizeTextMaxSize = 16;
            var g = rt.gameObject.AddComponent<CanvasGroup>();
            g.alpha = 0f; g.blocksRaycasts = false;
            float y = -118f - _toasts.Count * 48f;
            rt.anchoredPosition = new Vector2(0f, y + 24f);
            _toasts.Add(new ToastItem { Rt = rt, Group = g, Born = Time.unscaledTime, Life = kind == ToastKind.Fail ? 4.5f : 3.5f, Y = y + 24f });
            UiAudio.Play(UiAudio.Toast, 0.7f);
        }

        void Update()
        {
            // subtitles
            float subGoal = Time.unscaledTime < _subUntil ? 1f : 0f;
            _sub.alpha = Mathf.MoveTowards(_sub.alpha, subGoal, Time.unscaledDeltaTime * 5f);
            // a scripted line while a conversation panel is open goes just above the panel (it used to land on top of it,
            // two boxes of text over each other); kept below the clock and the objective at the top of the screen
            float top = AI.DialogueUI.PanelTop, scale = Mathf.Max(0.01f, _canvas.scaleFactor);
            float subY = top > 0f ? Mathf.Min(top / scale + 18f, _root.rect.height - 300f) : SubY;
            var sp = _subRt.anchoredPosition;
            sp.y = _sub.alpha <= 0.01f ? subY : Mathf.Lerp(sp.y, subY, 1f - Mathf.Exp(-14f * Time.unscaledDeltaTime));
            _subRt.anchoredPosition = sp;

            // toasts (wait while the loading screen covers everything)
            if (!UiServices.LoadingVisible)
                while (_pending.Count > 0 && _toasts.Count < MaxToasts)
                {
                    var (t, k) = _pending.Dequeue();
                    Spawn(t, k);
                }
            for (int i = _toasts.Count - 1; i >= 0; i--)
            {
                var it = _toasts[i];
                if (!it.Rt) { _toasts.RemoveAt(i); continue; }
                float age = Time.unscaledTime - it.Born;
                if (age > it.Life + 0.5f) { Destroy(it.Rt.gameObject); _toasts.RemoveAt(i); continue; }
            }
            for (int i = 0; i < _toasts.Count; i++)
            {
                var it = _toasts[i];
                float age = Time.unscaledTime - it.Born;
                float target = -118f - i * 48f;
                it.Y = Mathf.Lerp(it.Y, target, 1f - Mathf.Exp(-Time.unscaledDeltaTime * 12f));
                it.Rt.anchoredPosition = new Vector2(0f, it.Y);
                it.Group.alpha = age < 0.25f ? age / 0.25f : age > it.Life ? Mathf.Clamp01(1f - (age - it.Life) / 0.5f) : 1f;
            }
        }
    }
}
