using UnityEngine;

namespace HeroesOfEgypt.UI
{
    /// <summary>Soft candle-like flicker for lantern lights.</summary>
    [RequireComponent(typeof(Light))]
    public class LightFlicker : MonoBehaviour
    {
        public float amount = 0.12f;
        public float speed = 2.2f;
        Light _light;
        float _base, _seed;

        void Start()
        {
            _light = GetComponent<Light>();
            _base = _light.intensity;
            _seed = Random.value * 100f;
        }

        void Update()
        {
            float n = Mathf.PerlinNoise(_seed, Time.time * speed) - 0.5f;
            _light.intensity = _base * (1f + n * 2f * amount);
        }
    }
}
