using UnityEngine;
using UnityEngine.UI;

namespace HeroesOfEgypt.UI
{
    /// <summary>
    /// Sits next to a UI Text and makes Arabic display correctly: shapes the letters, wraps the lines to the text box
    /// width in reading order, reorders them for the left-to-right renderer and right-aligns right-to-left paragraphs.
    /// Latin text passes through untouched. Set <see cref="Value"/> instead of Text.text.
    /// </summary>
    [RequireComponent(typeof(Text))]
    public class SmartText : MonoBehaviour
    {
        public bool flipAlignmentForRtl = true;

        Text _text;
        string _value;
        float _width = -1f;
        TextAnchor _align;
        HorizontalWrapMode _wrap;
        bool _bestFit, _captured;

        public Text Text => _text ? _text : (_text = GetComponent<Text>());

        public string Value
        {
            get => _value;
            set
            {
                if (value == _value && _captured) return;
                _value = value;
                Apply(true);
            }
        }

        void Capture()
        {
            if (_captured) return;
            _align = Text.alignment; _wrap = Text.horizontalOverflow; _bestFit = Text.resizeTextForBestFit;
            _captured = true;
        }

        void OnRectTransformDimensionsChange()
        {
            if (_value != null && ArabicShaper.HasArabic(_value)) Apply(false);
        }

        void Apply(bool force)
        {
            Capture();
            var t = Text;
            string v = _value ?? "";
            if (!ArabicShaper.HasArabic(v))
            {
                t.alignment = _align; t.horizontalOverflow = _wrap; t.resizeTextForBestFit = _bestFit;
                t.text = v;
                return;
            }
            float w = ((RectTransform)transform).rect.width;
            if (!force && Mathf.Abs(w - _width) < 0.5f) return;
            _width = w;
            bool rtl;
            if (_wrap == HorizontalWrapMode.Wrap && w > 1f)
            {
                t.resizeTextForBestFit = false;
                t.text = ArabicShaper.FixWrapped(v, t.font, t.fontSize, t.fontStyle, w, out rtl);
                t.horizontalOverflow = HorizontalWrapMode.Overflow;
            }
            else
            {
                rtl = ArabicShaper.IsRtl(ArabicShaper.Shape(v));
                t.text = ArabicShaper.Fix(v);
            }
            t.alignment = rtl && flipAlignmentForRtl ? Mirror(_align) : _align;
        }

        static TextAnchor Mirror(TextAnchor a)
        {
            switch (a)
            {
                case TextAnchor.UpperLeft: return TextAnchor.UpperRight;
                case TextAnchor.MiddleLeft: return TextAnchor.MiddleRight;
                case TextAnchor.LowerLeft: return TextAnchor.LowerRight;
                default: return a;
            }
        }
    }
}
