using UnityEngine;

namespace HeroesOfEgypt.UI
{
    /// <summary>Hanging lanterns and lights swaying a little in the evening breeze (rotates around the hanging point).</summary>
    public class GentleSway : MonoBehaviour
    {
        public float degrees = 3f;
        public float speed = 0.8f;
        float _phase;
        Quaternion _rot;

        void Start()
        {
            _rot = transform.localRotation;
            _phase = Random.value * 10f;
        }

        void Update()
        {
            float t = Time.time * speed + _phase;
            transform.localRotation = _rot * Quaternion.Euler(Mathf.Sin(t * 1.3f) * degrees * 0.5f, 0f, Mathf.Sin(t) * degrees);
        }
    }
}
