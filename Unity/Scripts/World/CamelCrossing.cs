using HeroesOfEgypt.Story;
using UnityEngine;

namespace HeroesOfEgypt.World
{
    /// <summary>
    /// A herd of camels standing across the desert road in the storm, their herder at the roadside with a torch, as happens
    /// on the Cairo-Ismailia road. They are solid: drive into them and the van stops dead. Slow right down near them, or
    /// sound the horn (H), and the herder gets them moving off into the sand - or squeeze past them by the median.
    /// </summary>
    public class CamelCrossing : MonoBehaviour
    {
        [Tooltip("The vehicle the herd reacts to.")]
        public DrivableCar watch;
        [Tooltip("The camels and the herder; each keeps its own offset from the herd's centre.")]
        public Transform[] walkers;
        [Tooltip("The herder's animator (walks while the herd walks).")]
        public Animator herder;
        [Tooltip("Which of the walkers is the herder (no camel gait for him).")]
        public int herderIndex = -1;
        [Tooltip("The herd's centre on the road, and where it goes (off the road, in the sand).")]
        public Vector3 onRoad, offRoad;
        public float speed = 1.6f;
        [Tooltip("The van this close and slow (km/h) gets them moving.")]
        public float nearDistance = 45f, slowKmh = 15f;
        [Tooltip("A horn within this distance gets them moving.")]
        public float hornDistance = 90f;
        public string herderName = "Hagg Salem (camel herder)";
        [TextArea] public string line = "Ya satir! Sorry, ya basha - the wind scared them onto the road. Yalla, yalla, ya habibi... there, the road is yours!";
        [TextArea] public string warnLine = "Camels on the road ahead! Slow down, or sound the horn (H)";

        Vector3[] _offsets;
        float _t;
        bool _moving, _gone, _warned;
        static readonly int SpeedId = Animator.StringToHash("Speed");

        /// <summary>The herd went off the road.</summary>
        public bool Cleared => _gone;

        void Awake()
        {
            int n = walkers != null ? walkers.Length : 0;
            _offsets = new Vector3[n];
            for (int i = 0; i < n; i++) if (walkers[i]) _offsets[i] = walkers[i].position - onRoad;
        }

        /// <summary>Back across the road for a retry.</summary>
        public void ResetHerd()
        {
            if (_offsets == null) Awake();
            _moving = false; _gone = false; _warned = false; _t = 0f;
            Place(onRoad, false);
            if (herder) herder.SetFloat(SpeedId, 0f);
        }

        void Update()
        {
            if (walkers == null) return;
            if (!_moving && !_gone && watch != null)
            {
                var d = watch.transform.position - onRoad; d.y = 0f;
                float dist = d.magnitude;
                if (!_warned && dist < 230f && watch.Driver != null) { _warned = true; StoryEvents.Toast(warnLine); }
                bool slowNear = dist < nearDistance && watch.SpeedKmh < slowKmh && watch.Driver != null;
                bool horn = dist < hornDistance && Time.time - watch.LastHonk < 0.5f;
                if (slowNear || horn)
                {
                    _moving = true;
                    if (!string.IsNullOrEmpty(line)) StoryEvents.Subtitle(herderName, line, 5f);
                }
            }
            if (_moving)
            {
                float len = Mathf.Max(1f, Vector3.Distance(onRoad, offRoad));
                _t = Mathf.MoveTowards(_t, 1f, speed * Time.deltaTime / len);
                Place(Vector3.Lerp(onRoad, offRoad, _t), true);
                if (_t >= 1f) { _moving = false; _gone = true; Place(offRoad, false); }
            }
            if (herder) herder.SetFloat(SpeedId, _moving ? 1.9f : 0f, 0.2f, Time.deltaTime);
        }

        void Place(Vector3 centre, bool walking)
        {
            var dir = offRoad - onRoad; dir.y = 0f;
            var rot = dir.sqrMagnitude > 1e-4f ? Quaternion.LookRotation(dir) : Quaternion.identity;
            for (int i = 0; i < walkers.Length; i++)
            {
                var w = walkers[i];
                if (!w) continue;
                var p = centre + _offsets[i];
                if (walking && i != herderIndex)
                    p.y += Mathf.Abs(Mathf.Sin((Time.time * speed * 1.3f + i * 0.37f) * Mathf.PI)) * 0.05f;   // the rolling gait
                var r = i == herderIndex ? rot : rot * Quaternion.Euler(0f, (i % 2 == 0 ? 1f : -1f) * 12f, 0f);
                w.SetPositionAndRotation(p, r);
            }
        }
    }
}
