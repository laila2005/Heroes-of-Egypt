using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace HeroesOfEgypt.UI
{
    /// <summary>
    /// Animated look for any Selectable (button, toggle row, slider row, stepper): the fill, outline and text slide
    /// between "normal" and "selected" colours. Mouse hover selects the control, so mouse, keyboard and gamepad
    /// all show the same highlight. Plays the UI sound hooks.
    /// </summary>
    public class FancyButton : MonoBehaviour, IPointerEnterHandler, ISelectHandler, ISubmitHandler, IPointerClickHandler
    {
        public Selectable target;
        public Graphic fill, ring, icon;
        public Text label, sublabel;
        public Color fillNormal, fillSelected, ringNormal, ringSelected, labelNormal, labelSelected, subNormal, subSelected;
        public float labelSlide;          // label moves right by this much when selected
        public float pulse = 0.04f;       // outline breathing when selected

        float _t;
        Vector2 _labelPos;
        bool _hasPos;

        void Awake() { if (!target) target = GetComponent<Selectable>(); }

        bool Selected => target && EventSystem.current && EventSystem.current.currentSelectedGameObject == target.gameObject;

        void OnEnable() { _t = Selected ? 1f : 0f; Refresh(); }
        void Start() => Refresh();          // colours are assigned by the factory after AddComponent

        void Update()
        {
            float goal = Selected ? 1f : 0f;
            if (Mathf.Abs(_t - goal) > 0.001f || pulse > 0f) { _t = Mathf.MoveTowards(_t, goal, Time.unscaledDeltaTime * 7f); Refresh(); }
        }

        void Refresh()
        {
            float e = _t * _t * (3f - 2f * _t);
            bool on = !target || target.IsInteractable();
            float dim = on ? 1f : 0.4f;
            if (fill) fill.color = Fade(Color.Lerp(fillNormal, fillSelected, e), dim);
            if (ring)
            {
                var rc = Color.Lerp(ringNormal, ringSelected, e);
                if (e > 0.99f && pulse > 0f) rc.a *= 1f - pulse * 4f * (0.5f + 0.5f * Mathf.Sin(Time.unscaledTime * 4f));
                ring.color = Fade(rc, dim);
            }
            if (icon) icon.color = Fade(icon.color.A(e), dim);
            if (label)
            {
                label.color = Fade(Color.Lerp(labelNormal, labelSelected, e), dim);
                if (labelSlide != 0f)
                {
                    var rt = label.rectTransform;
                    if (!_hasPos) { _labelPos = rt.anchoredPosition; _hasPos = true; }
                    rt.anchoredPosition = _labelPos + new Vector2(labelSlide * e, 0f);
                }
            }
            if (sublabel) sublabel.color = Fade(Color.Lerp(subNormal, subSelected, e), dim);
        }

        static Color Fade(Color c, float k) { c.a *= k; return c; }

        public void OnPointerEnter(PointerEventData eventData)
        {
            if (target && target.IsInteractable() && EventSystem.current && !Selected)
                EventSystem.current.SetSelectedGameObject(target.gameObject);
        }

        public void OnSelect(BaseEventData eventData) => UiAudio.Play(UiAudio.Move);
        public void OnSubmit(BaseEventData eventData) { if (target && target.IsInteractable()) UiAudio.Play(UiAudio.Select); }
        public void OnPointerClick(PointerEventData eventData) { if (target && target.IsInteractable()) UiAudio.Play(UiAudio.Select); }
    }
}
