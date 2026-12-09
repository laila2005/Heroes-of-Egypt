using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace HeroesOfEgypt.UI
{
    public enum ButtonStyle { Menu, Normal, Pill }

    /// <summary>
    /// Builds the UGUI pieces in code (no prefabs): canvases scaled for 1080p, rounded panels with outline and soft
    /// shadow, labels (Arabic-aware), animated buttons, sliders, switches, steppers, input fields, scroll views and
    /// confirm boxes. Reference resolution 1920x1080; everything is in those units.
    /// </summary>
    public static class UiFactory
    {
        public static readonly Vector2 Reference = new Vector2(1920f, 1080f);

        // ---------- canvas & rects ----------
        public static Canvas Canvas(string name, int sortOrder, Transform parent = null, bool raycasts = true)
        {
            var go = new GameObject(name, typeof(RectTransform)) { layer = 5 };
            if (parent) go.transform.SetParent(parent, false);
            var c = go.AddComponent<Canvas>();
            c.renderMode = RenderMode.ScreenSpaceOverlay;
            c.sortingOrder = sortOrder;
            c.pixelPerfect = false;
            var s = go.AddComponent<CanvasScaler>();
            s.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize;
            s.referenceResolution = Reference;
            s.screenMatchMode = CanvasScaler.ScreenMatchMode.MatchWidthOrHeight;
            s.matchWidthOrHeight = 0.5f;
            if (raycasts) go.AddComponent<GraphicRaycaster>();
            return c;
        }

        public static RectTransform Rect(string name, Transform parent)
        {
            var go = new GameObject(name, typeof(RectTransform)) { layer = 5 };
            var rt = (RectTransform)go.transform;
            rt.SetParent(parent, false);
            return rt;
        }

        /// <summary>Fill the parent, inset by the given margins (negative = bigger than the parent).</summary>
        public static RectTransform Stretch(this RectTransform rt, float left = 0f, float right = 0f, float top = 0f, float bottom = 0f)
        {
            rt.anchorMin = Vector2.zero; rt.anchorMax = Vector2.one;
            rt.offsetMin = new Vector2(left, bottom); rt.offsetMax = new Vector2(-right, -top);
            return rt;
        }

        /// <summary>Anchor to a point of the parent (0..1), with the same pivot unless given.</summary>
        public static RectTransform At(this RectTransform rt, Vector2 anchor, Vector2 pos, Vector2 size, Vector2? pivot = null)
        {
            rt.anchorMin = rt.anchorMax = anchor;
            rt.pivot = pivot ?? anchor;
            rt.anchoredPosition = pos; rt.sizeDelta = size;
            return rt;
        }

        public static T Layout<T>(this T c, float prefW = -1f, float prefH = -1f, float flexW = -1f, float flexH = -1f, float minH = -1f) where T : Component
        {
            var le = c.GetComponent<LayoutElement>();
            if (!le) le = c.gameObject.AddComponent<LayoutElement>();
            le.preferredWidth = prefW; le.preferredHeight = prefH; le.flexibleWidth = flexW; le.flexibleHeight = flexH;
            if (minH >= 0f) le.minHeight = minH;
            return c;
        }

        public static T IgnoreLayout<T>(this T c) where T : Component
        {
            var le = c.GetComponent<LayoutElement>();
            if (!le) le = c.gameObject.AddComponent<LayoutElement>();
            le.ignoreLayout = true;
            return c;
        }

        public static VerticalLayoutGroup VLayout(GameObject go, int padL, int padR, int padT, int padB, float spacing,
                                                  TextAnchor align = TextAnchor.UpperLeft, bool fitHeight = false)
        {
            var v = go.AddComponent<VerticalLayoutGroup>();
            v.padding = new RectOffset(padL, padR, padT, padB);
            v.spacing = spacing; v.childAlignment = align;
            v.childControlWidth = true; v.childControlHeight = true;
            v.childForceExpandWidth = true; v.childForceExpandHeight = false;
            if (fitHeight) go.AddComponent<ContentSizeFitter>().verticalFit = ContentSizeFitter.FitMode.PreferredSize;
            return v;
        }

        public static HorizontalLayoutGroup HLayout(GameObject go, int padL, int padR, int padT, int padB, float spacing,
                                                    TextAnchor align = TextAnchor.MiddleLeft, bool fitWidth = false)
        {
            var h = go.AddComponent<HorizontalLayoutGroup>();
            h.padding = new RectOffset(padL, padR, padT, padB);
            h.spacing = spacing; h.childAlignment = align;
            h.childControlWidth = true; h.childControlHeight = true;
            h.childForceExpandWidth = false; h.childForceExpandHeight = false;
            if (fitWidth) go.AddComponent<ContentSizeFitter>().horizontalFit = ContentSizeFitter.FitMode.PreferredSize;
            return h;
        }

        // ---------- graphics ----------
        public static Image Img(Transform parent, string name, Sprite sprite, Color color, bool raycast = false)
        {
            var rt = Rect(name, parent);
            var img = rt.gameObject.AddComponent<Image>();
            img.sprite = sprite; img.color = color; img.raycastTarget = raycast;
            if (sprite) img.type = sprite.border != Vector4.zero ? Image.Type.Sliced : Image.Type.Simple;
            return img;
        }

        /// <summary>Rounded panel: soft shadow, translucent fill, thin outline. Children added later sit on top.</summary>
        public static RectTransform Panel(Transform parent, string name, UiPalette pal, int radius = 18, float shadow = 1f,
                                          Color? fill = null, float ringAlpha = 0.55f, bool raycast = false)
        {
            var rt = Rect(name, parent);
            if (shadow > 0f)
                Img(rt, "Shadow", UiSprites.Shadow(radius, 22), new Color(0f, 0f, 0f, 0.55f * shadow)).IgnoreLayout().rectTransform.Stretch(-22f, -22f, -16f, -28f);
            Img(rt, "Fill", UiSprites.Rounded(radius), fill ?? pal.Panel, raycast).IgnoreLayout().rectTransform.Stretch();
            if (ringAlpha > 0f)
                Img(rt, "Ring", UiSprites.RoundedRing(radius, 1.5f), pal.Edge.A(ringAlpha)).IgnoreLayout().rectTransform.Stretch();
            return rt;
        }

        /// <summary>Full-screen tiled star pattern (very faint) for backgrounds.</summary>
        public static Image Pattern(Transform parent, Color color, float tileScale = 1f)
        {
            var img = Img(parent, "Pattern", UiSprites.Pattern, color);
            img.type = Image.Type.Tiled;
            img.pixelsPerUnitMultiplier = 1f / Mathf.Max(0.1f, tileScale);
            img.IgnoreLayout().rectTransform.Stretch();
            return img;
        }

        /// <summary>Gold line - khatam star - gold line.</summary>
        public static RectTransform Ornament(Transform parent, UiPalette pal, float width, float starSize = 22f)
        {
            var rt = Rect("Ornament", parent);
            rt.sizeDelta = new Vector2(width, starSize);
            var line = Img(rt, "Line", UiSprites.LineFade, pal.Accent.A(0.85f));
            line.rectTransform.anchorMin = new Vector2(0f, 0.5f); line.rectTransform.anchorMax = new Vector2(1f, 0.5f);
            line.rectTransform.sizeDelta = new Vector2(0f, 2f);
            var star = Img(rt, "Star", UiSprites.Khatam, pal.Accent);
            star.rectTransform.At(new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(starSize, starSize));
            var inner = Img(star.rectTransform, "Inner", UiSprites.Khatam, pal.Panel.A(1f));
            inner.rectTransform.At(new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(starSize * 0.45f, starSize * 0.45f));
            return rt;
        }

        // ---------- text ----------
        public static Text Label(Transform parent, string name, string text, int size, Color color,
                                 TextAnchor align = TextAnchor.MiddleLeft, Font font = null, FontStyle style = FontStyle.Normal, bool shadow = false)
        {
            var rt = Rect(name, parent);
            var t = rt.gameObject.AddComponent<Text>();
            t.font = font ? font : UiTheme.Body;
            t.fontSize = size; t.fontStyle = style; t.color = color; t.alignment = align;
            t.supportRichText = true; t.raycastTarget = false;
            t.horizontalOverflow = HorizontalWrapMode.Wrap; t.verticalOverflow = VerticalWrapMode.Overflow;
            if (shadow)
            {
                var s = rt.gameObject.AddComponent<Shadow>();
                s.effectColor = new Color(0f, 0f, 0f, 0.7f); s.effectDistance = new Vector2(1.5f, -2f);
            }
            SetText(t, text);
            return t;
        }

        /// <summary>Set a label's text; Arabic gets shaped, wrapped and right-aligned (SmartText).</summary>
        public static void SetText(Text t, string s)
        {
            if (!t) return;
            s ??= "";
            var st = t.GetComponent<SmartText>();
            if (st) { st.Value = s; return; }
            if (ArabicShaper.HasArabic(s)) { t.gameObject.AddComponent<SmartText>().Value = s; return; }
            if (t.text != s) t.text = s;
        }

        /// <summary>"CHAPTER 2" -> "C H A P T E R  2" style letter spacing for small caps labels.</summary>
        public static string Spaced(string s)
        {
            var sb = new System.Text.StringBuilder(s.Length * 2);
            foreach (char c in s.ToUpperInvariant()) { sb.Append(c); sb.Append(c == ' ' ? "  " : " "); }
            return sb.ToString().TrimEnd();
        }

        public static string Colored(string s, Color c) => $"<color={UiTheme.ToHex(c)}>{s}</color>";

        /// <summary>Small key cap: [E], [X], [Esc].</summary>
        public static RectTransform KeyBadge(Transform parent, UiPalette pal, string key, int size = 20)
        {
            var rt = Rect("Key_" + key, parent);
            var bg = Img(rt, "Bg", UiSprites.Rounded(8), pal.Accent);
            bg.IgnoreLayout().rectTransform.Stretch();
            var t = Label(rt, "Key", key, size, pal.TextOnAccent, TextAnchor.MiddleCenter, UiTheme.Body, FontStyle.Bold);
            t.rectTransform.Stretch(6f, 6f, 0f, 0f);
            t.horizontalOverflow = HorizontalWrapMode.Overflow;
            float w = Mathf.Max(size * 1.7f, key.Length * size * 0.62f + 18f);
            rt.sizeDelta = new Vector2(w, size * 1.7f);
            rt.Layout(w, size * 1.7f);
            return rt;
        }

        // ---------- controls ----------
        public static Button Button(Transform parent, string text, UiPalette pal, Action onClick, ButtonStyle style = ButtonStyle.Normal,
                                    string sub = null, int fontSize = 0)
        {
            var rt = Rect("Btn_" + text, parent);
            int radius = style == ButtonStyle.Pill ? 18 : style == ButtonStyle.Menu ? 10 : 12;
            var fill = Img(rt, "Fill", style == ButtonStyle.Menu ? UiSprites.FadeRight : UiSprites.Rounded(radius), Color.clear, true);
            fill.IgnoreLayout().rectTransform.Stretch();
            Image ring = null;
            if (style != ButtonStyle.Menu)
            {
                ring = Img(rt, "Ring", UiSprites.RoundedRing(radius, 2f), Color.clear);
                ring.IgnoreLayout().rectTransform.Stretch();
            }
            var btn = rt.gameObject.AddComponent<Button>();
            btn.transition = Selectable.Transition.None;
            btn.targetGraphic = fill;
            if (onClick != null) btn.onClick.AddListener(() => onClick());

            var fx = rt.gameObject.AddComponent<FancyButton>();
            fx.target = btn; fx.fill = fill; fx.ring = ring;
            int fs = fontSize > 0 ? fontSize : style == ButtonStyle.Menu ? 30 : style == ButtonStyle.Pill ? 19 : 22;

            if (style == ButtonStyle.Menu)
            {
                var icon = Img(rt, "Icon", UiSprites.Khatam, pal.TextOnAccent.A(0f));
                icon.IgnoreLayout().rectTransform.At(new Vector2(0f, 0.5f), new Vector2(26f, 0f), new Vector2(22f, 22f), new Vector2(0.5f, 0.5f));
                fx.icon = icon;
                var label = Label(rt, "Label", text, fs, pal.Text, TextAnchor.MiddleLeft, UiTheme.Body, FontStyle.Bold);
                label.IgnoreLayout().rectTransform.Stretch(24f, 20f, 0f, 0f);
                label.horizontalOverflow = HorizontalWrapMode.Overflow;
                fx.label = label; fx.labelSlide = 26f;
                fx.fillNormal = pal.Accent.A(0f); fx.fillSelected = pal.Accent.A(0.95f);
                fx.labelNormal = pal.Text; fx.labelSelected = pal.TextOnAccent;
                if (!string.IsNullOrEmpty(sub))
                {
                    var s = Label(rt, "Sub", sub, 18, pal.TextMuted, TextAnchor.MiddleRight, UiTheme.Body, FontStyle.Italic);
                    s.IgnoreLayout().rectTransform.Stretch(180f, 18f, 0f, 0f);
                    fx.sublabel = s; fx.subNormal = pal.TextMuted; fx.subSelected = pal.Accent;
                }
                fx.pulse = 0f;
            }
            else
            {
                var label = Label(rt, "Label", text, fs, pal.Text, TextAnchor.MiddleCenter, UiTheme.Body, FontStyle.Bold);
                label.IgnoreLayout().rectTransform.Stretch(14f, 14f, 2f, 2f);
                label.resizeTextForBestFit = true; label.resizeTextMinSize = 12; label.resizeTextMaxSize = fs;
                fx.label = label;
                fx.fillNormal = pal.PanelSoft; fx.fillSelected = pal.Accent;
                fx.ringNormal = pal.Edge.A(0.35f); fx.ringSelected = pal.Accent.A(1f);
                fx.labelNormal = pal.Text; fx.labelSelected = pal.TextOnAccent;
            }
            return btn;
        }

        public static Slider Slider(Transform parent, UiPalette pal, float min, float max, float value, Action<float> onChange)
        {
            var rt = Rect("Slider", parent);
            var track = Img(rt, "Track", UiSprites.Rounded(5), Color.black.A(0.45f), true);
            track.rectTransform.anchorMin = new Vector2(0f, 0.5f); track.rectTransform.anchorMax = new Vector2(1f, 0.5f);
            track.rectTransform.sizeDelta = new Vector2(0f, 10f);
            var fillArea = Rect("FillArea", rt);
            fillArea.anchorMin = new Vector2(0f, 0.5f); fillArea.anchorMax = new Vector2(1f, 0.5f); fillArea.sizeDelta = new Vector2(0f, 10f);
            var fill = Img(fillArea, "Fill", UiSprites.Rounded(5), pal.Accent);
            fill.rectTransform.Stretch();
            var handleArea = Rect("HandleArea", rt);
            handleArea.anchorMin = new Vector2(0f, 0.5f); handleArea.anchorMax = new Vector2(1f, 0.5f); handleArea.sizeDelta = new Vector2(-28f, 30f);
            var handle = Img(handleArea, "Handle", UiSprites.Circle, pal.Text, true);
            handle.rectTransform.sizeDelta = new Vector2(30f, 0f);
            var s = rt.gameObject.AddComponent<Slider>();
            s.transition = Selectable.Transition.None;
            s.fillRect = fill.rectTransform; s.handleRect = handle.rectTransform; s.targetGraphic = handle;
            s.direction = UnityEngine.UI.Slider.Direction.LeftToRight;
            s.minValue = min; s.maxValue = max; s.value = value;
            if (onChange != null) s.onValueChanged.AddListener(v => onChange(v));
            return s;
        }

        public static Toggle Switch(Transform parent, UiPalette pal, bool value, Action<bool> onChange)
        {
            var rt = Rect("Switch", parent);
            var track = Img(rt, "Track", UiSprites.Rounded(17), Color.black.A(0.45f), true);
            track.rectTransform.Stretch();
            var on = Img(rt, "On", UiSprites.Rounded(17), pal.Accent);
            on.rectTransform.Stretch();
            var knob = Img(rt, "Knob", UiSprites.Circle, pal.Text);
            var t = rt.gameObject.AddComponent<Toggle>();
            t.transition = Selectable.Transition.None;
            t.targetGraphic = track; t.graphic = on; t.toggleTransition = Toggle.ToggleTransition.Fade;
            void Place(bool v)
            {
                var k = knob.rectTransform;
                k.anchorMin = k.anchorMax = k.pivot = new Vector2(v ? 1f : 0f, 0.5f);
                k.anchoredPosition = new Vector2(v ? -4f : 4f, 0f);
                k.sizeDelta = new Vector2(26f, 26f);
                knob.color = v ? pal.TextOnAccent : pal.Text;
            }
            t.SetIsOnWithoutNotify(value);
            Place(value);
            t.onValueChanged.AddListener(v => { Place(v); onChange?.Invoke(v); });
            return t;
        }

        public static UiStepper Stepper(Transform parent, UiPalette pal, string[] options, int index, Action<int> onChange)
        {
            var rt = Rect("Stepper", parent);
            var bg = Img(rt, "Bg", UiSprites.Rounded(12), Color.black.A(0.45f), true);
            bg.rectTransform.Stretch();
            var left = Img(rt, "Left", UiSprites.Chevron, pal.Accent);
            left.rectTransform.At(new Vector2(0f, 0.5f), new Vector2(22f, 0f), new Vector2(18f, 18f), new Vector2(0.5f, 0.5f));
            left.rectTransform.localScale = new Vector3(-1f, 1f, 1f);
            var right = Img(rt, "Right", UiSprites.Chevron, pal.Accent);
            right.rectTransform.At(new Vector2(1f, 0.5f), new Vector2(-22f, 0f), new Vector2(18f, 18f), new Vector2(0.5f, 0.5f));
            var value = Label(rt, "Value", "", 21, pal.Text, TextAnchor.MiddleCenter, UiTheme.Body, FontStyle.Bold);
            value.rectTransform.Stretch(44f, 44f, 0f, 0f);
            var s = rt.gameObject.AddComponent<UiStepper>();
            s.transition = Selectable.Transition.None;
            s.targetGraphic = bg; s.valueText = value; s.options = options;
            s.Index = index;
            s.onChanged = onChange;
            return s;
        }

        public static InputField Input(Transform parent, UiPalette pal, string placeholder, int limit)
        {
            var rt = Rect("Input", parent);
            var bg = Img(rt, "Bg", UiSprites.Rounded(12), Color.black.A(0.4f), true);
            bg.IgnoreLayout().rectTransform.Stretch();
            var ring = Img(rt, "Ring", UiSprites.RoundedRing(12, 2f), pal.Edge.A(0.45f));
            ring.IgnoreLayout().rectTransform.Stretch();
            var text = Label(rt, "Text", "", 22, pal.Text, TextAnchor.MiddleLeft);
            text.IgnoreLayout().rectTransform.Stretch(16f, 16f, 4f, 4f);
            text.supportRichText = false;
            var ph = Label(rt, "Placeholder", placeholder, 21, pal.TextMuted.A(0.75f), TextAnchor.MiddleLeft, null, FontStyle.Italic);
            ph.IgnoreLayout().rectTransform.Stretch(16f, 16f, 4f, 4f);
            var f = rt.gameObject.AddComponent<InputField>();
            f.transition = Selectable.Transition.None;
            f.targetGraphic = bg; f.textComponent = text; f.placeholder = ph;
            f.characterLimit = limit; f.lineType = InputField.LineType.SingleLine;
            f.customCaretColor = true; f.caretColor = pal.Accent; f.caretWidth = 2;
            f.selectionColor = pal.Accent.A(0.35f);
            var fx = rt.gameObject.AddComponent<FancyButton>();
            fx.target = f; fx.ring = ring; fx.ringNormal = pal.Edge.A(0.35f); fx.ringSelected = pal.Accent; fx.pulse = 0f;
            return f;
        }

        public static ScrollRect Scroll(Transform parent, UiPalette pal, out RectTransform content)
        {
            var rt = Rect("Scroll", parent);
            var viewport = Rect("Viewport", rt).Stretch(0f, 22f, 0f, 0f);
            viewport.gameObject.AddComponent<RectMask2D>();
            Img(viewport, "Hit", null, Color.clear, true).rectTransform.Stretch();
            content = Rect("Content", viewport);
            content.anchorMin = new Vector2(0f, 1f); content.anchorMax = new Vector2(1f, 1f); content.pivot = new Vector2(0.5f, 1f);
            content.sizeDelta = Vector2.zero;
            VLayout(content.gameObject, 8, 8, 8, 24, 6f, TextAnchor.UpperLeft, true);

            var bar = Rect("Scrollbar", rt);
            bar.anchorMin = new Vector2(1f, 0f); bar.anchorMax = new Vector2(1f, 1f); bar.pivot = new Vector2(1f, 0.5f);
            bar.sizeDelta = new Vector2(8f, 0f); bar.anchoredPosition = Vector2.zero;
            Img(bar, "Track", UiSprites.Rounded(4), Color.black.A(0.35f)).rectTransform.Stretch();
            var slide = Rect("Slide", bar).Stretch();
            var handle = Img(slide, "Handle", UiSprites.Rounded(4), pal.Accent.A(0.8f), true);
            handle.rectTransform.Stretch();
            var sb = bar.gameObject.AddComponent<Scrollbar>();
            sb.handleRect = handle.rectTransform; sb.targetGraphic = handle; sb.direction = Scrollbar.Direction.BottomToTop;
            sb.navigation = new Navigation { mode = Navigation.Mode.None };

            var sr = rt.gameObject.AddComponent<ScrollRect>();
            sr.viewport = viewport; sr.content = content; sr.horizontal = false; sr.vertical = true;
            sr.movementType = ScrollRect.MovementType.Clamped; sr.scrollSensitivity = 45f; sr.inertia = true;
            sr.verticalScrollbar = sb; sr.verticalScrollbarVisibility = ScrollRect.ScrollbarVisibility.Permanent;
            return sr;
        }

        // ---------- navigation ----------
        /// <summary>Up/down between the items (wrapping), left/right left free for sliders and steppers.</summary>
        public static void LinkVertical(IList<Selectable> items, bool wrap = true)
        {
            int n = items.Count;
            for (int i = 0; i < n; i++)
            {
                if (!items[i]) continue;
                var nav = new Navigation
                {
                    mode = Navigation.Mode.Explicit,
                    selectOnUp = i > 0 ? items[i - 1] : wrap ? items[n - 1] : null,
                    selectOnDown = i < n - 1 ? items[i + 1] : wrap ? items[0] : null,
                };
                items[i].navigation = nav;
            }
        }

        public static void Select(Selectable s)
        {
            if (!s || !EventSystem.current) return;
            EventSystem.current.SetSelectedGameObject(null);
            EventSystem.current.SetSelectedGameObject(s.gameObject);
        }

        // ---------- confirm box ----------
        public static void Confirm(Transform canvas, UiPalette pal, string title, string body, string yes, string no, Action onYes, Action onNo = null)
        {
            var root = Rect("Confirm", canvas).Stretch();
            var modal = root.gameObject.AddComponent<UiModal>();
            modal.onCancel = onNo;
            Img(root, "Dim", null, Color.black.A(0.65f), true).rectTransform.Stretch();
            var panel = Panel(root, "Panel", pal, 22, 1f, pal.Panel.A(0.97f), 0.8f);
            panel.At(new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(760f, 320f));
            var t = Label(panel, "Title", title, 34, pal.Accent, TextAnchor.UpperCenter, UiTheme.Display, FontStyle.Bold);
            t.rectTransform.At(new Vector2(0.5f, 1f), new Vector2(0f, -34f), new Vector2(680f, 50f));
            var b = Label(panel, "Body", body, 22, pal.Text, TextAnchor.UpperCenter);
            b.rectTransform.At(new Vector2(0.5f, 1f), new Vector2(0f, -98f), new Vector2(660f, 100f));
            Button yesBtn = null, noBtn = null;
            yesBtn = Button(panel, yes, pal, () => { UnityEngine.Object.Destroy(root.gameObject); onYes?.Invoke(); });
            yesBtn.GetComponent<RectTransform>().At(new Vector2(0.5f, 0f), new Vector2(-130f, 40f), new Vector2(230f, 58f), new Vector2(0.5f, 0f));
            noBtn = Button(panel, no, pal, () => modal.Cancel());
            noBtn.GetComponent<RectTransform>().At(new Vector2(0.5f, 0f), new Vector2(130f, 40f), new Vector2(230f, 58f), new Vector2(0.5f, 0f));
            yesBtn.navigation = new Navigation { mode = Navigation.Mode.Explicit, selectOnRight = noBtn, selectOnLeft = noBtn };
            noBtn.navigation = new Navigation { mode = Navigation.Mode.Explicit, selectOnRight = yesBtn, selectOnLeft = yesBtn };
            Select(noBtn);
        }
    }
}
