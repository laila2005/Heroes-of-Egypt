using UnityEngine;

namespace HeroesOfEgypt.UI
{
    /// <summary>Small UI animations on unscaled time (works while the game is paused): spin, breathe, bob.</summary>
    public class UiSpin : MonoBehaviour
    {
        public float degreesPerSecond = 0f;
        public float breathe = 0f;       // scale amplitude
        public float bob = 0f;           // vertical amplitude (UI units)
        public float speed = 2f;
        Vector3 _scale;
        Vector2 _pos;
        RectTransform _rt;

        void Awake()
        {
            _rt = transform as RectTransform;
            _scale = transform.localScale;
            if (_rt) _pos = _rt.anchoredPosition;
        }

        void Update()
        {
            float t = Time.unscaledTime;
            if (degreesPerSecond != 0f) transform.localRotation = Quaternion.Euler(0f, 0f, -t * degreesPerSecond);
            if (breathe != 0f) transform.localScale = _scale * (1f + breathe * Mathf.Sin(t * speed));
            if (bob != 0f && _rt) _rt.anchoredPosition = _pos + new Vector2(0f, bob * Mathf.Sin(t * speed));
        }

        /// <summary>Call after moving the element yourself so bobbing continues around the new place.</summary>
        public void Rebase() { if (_rt) _pos = _rt.anchoredPosition; }
    }
}
