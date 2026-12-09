using UnityEngine;

namespace HeroesOfEgypt.World
{
    /// <summary>Red and blue emergency lights that flash in turn while <see cref="on"/> (the ambulance on a call).</summary>
    public class SirenLights : MonoBehaviour
    {
        public bool on;
        public Light red, blue;
        public float rate = 3.2f;
        public float intensity = 6f;

        static readonly System.Collections.Generic.List<SirenLights> _all = new System.Collections.Generic.List<SirenLights>();
        void OnEnable() { if (!_all.Contains(this)) _all.Add(this); }
        void OnDisable() => _all.Remove(this);

        /// <summary>The nearest emergency vehicle with its lights on within range (traffic makes way for it), or null.</summary>
        public static SirenLights NearestOn(Vector3 p, float range)
        {
            SirenLights best = null; float bd = range * range;
            foreach (var s in _all)
            {
                if (!s || !s.on) continue;
                var d = s.transform.position - p; d.y = 0f;
                if (d.sqrMagnitude < bd) { bd = d.sqrMagnitude; best = s; }
            }
            return best;
        }

        void Update()
        {
            float t = Time.time * rate;
            bool phase = Mathf.FloorToInt(t) % 2 == 0;
            float pulse = on ? Mathf.Clamp01(Mathf.Sin(t * Mathf.PI * 2f) * 0.5f + 0.7f) * intensity : 0f;
            if (red) { red.enabled = on; red.intensity = phase ? pulse : 0.15f * intensity; }
            if (blue) { blue.enabled = on; blue.intensity = phase ? 0.15f * intensity : pulse; }
        }
    }
}
