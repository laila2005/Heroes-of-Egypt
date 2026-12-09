using UnityEngine;

namespace HeroesOfEgypt.Story
{
    /// <summary>
    /// The Iftar cannon moment for the story: hooked by the StoryBuilder to IftarCannon.onIftar. Plays a cannon boom
    /// heard across the city (made in code, so it works before real recordings are added; untick when the IftarCannon has
    /// its own cannon clip), and shows the cannon / Adhan subtitles. The Adhan itself is a licensed recording on the
    /// IftarCannon's adhan AudioSource; it is never synthesised.
    /// </summary>
    public class StoryCannonFx : MonoBehaviour
    {
        public bool playProceduralBoom = true;
        [Range(0f, 1f)] public float volume = 0.9f;
        public bool showSubtitles = true;

        public static event System.Action Fired;
        public static float LastFiredTime { get; private set; } = -999f;

        AudioSource _src;
        static AudioClip _boom;

        public void Fire()
        {
            LastFiredTime = Time.time;
            if (playProceduralBoom)
            {
                if (_src == null)
                {
                    _src = gameObject.AddComponent<AudioSource>();
                    _src.spatialBlend = 0f;            // heard all over Cairo, like the real one
                    _src.playOnAwake = false;
                }
                _src.PlayOneShot(Boom(), volume);
            }
            if (showSubtitles)
            {
                StoryEvents.Subtitle("", "BOOM! The Iftar cannon fires from the Citadel. It's Maghrib - Iftar time!", 4f);
                StartCoroutine(AdhanLine());
            }
            Fired?.Invoke();
        }

        System.Collections.IEnumerator AdhanLine()
        {
            yield return new WaitForSeconds(4.2f);
            StoryEvents.Subtitle("", "(The Maghrib Adhan rises from the mosques: \"Allahu Akbar, Allahu Akbar...\")", 5f);
        }

        /// <summary>A deep cannon boom with a long rumble: low noise burst, a fast pitch drop, exponential decay.</summary>
        public static AudioClip Boom()
        {
            if (_boom != null) return _boom;
            const int rate = 44100;
            int n = rate * 3;
            var data = new float[n];
            var rnd = new System.Random(1969);
            float lp = 0f, lp2 = 0f;
            for (int i = 0; i < n; i++)
            {
                float t = i / (float)rate;
                float noise = (float)(rnd.NextDouble() * 2.0 - 1.0);
                lp += (noise - lp) * 0.035f;                     // low-pass: rumble
                lp2 += (lp - lp2) * 0.08f;
                float thump = Mathf.Sin(2f * Mathf.PI * (38f + 70f * Mathf.Exp(-t * 18f)) * t) * Mathf.Exp(-t * 4.5f);
                float env = Mathf.Min(1f, t * 400f) * Mathf.Exp(-t * 1.6f);
                data[i] = Mathf.Clamp((lp2 * 9f * env) + thump * 0.8f, -1f, 1f);
            }
            _boom = AudioClip.Create("IftarCannonBoom", n, 1, rate, false);
            _boom.SetData(data, 0);
            return _boom;
        }
    }
}
