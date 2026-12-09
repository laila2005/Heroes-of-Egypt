using UnityEngine;

namespace HeroesOfEgypt.UI
{
    /// <summary>Slow, calm camera drift for the title screen backdrop (a gentle sway left/right and a little dolly).</summary>
    public class MenuCameraDrift : MonoBehaviour
    {
        public float period = 46f;
        public float yawAmplitude = 3.5f;
        public float pitchAmplitude = 1.0f;
        public Vector3 moveAmplitude = new Vector3(0.6f, 0.15f, 0.8f);

        Vector3 _pos;
        Quaternion _rot;

        void Start()
        {
            _pos = transform.position;
            _rot = transform.rotation;
        }

        void LateUpdate()
        {
            float t = Time.unscaledTime * Mathf.PI * 2f / Mathf.Max(1f, period);
            var offset = new Vector3(Mathf.Sin(t) * moveAmplitude.x, Mathf.Sin(t * 1.7f + 1f) * moveAmplitude.y, Mathf.Sin(t * 0.5f) * moveAmplitude.z);
            transform.SetPositionAndRotation(_pos + _rot * offset,
                _rot * Quaternion.Euler(Mathf.Sin(t * 1.3f + 0.5f) * pitchAmplitude, Mathf.Sin(t + 0.8f) * yawAmplitude, 0f));
        }
    }
}
