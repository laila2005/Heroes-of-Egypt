using System.Collections.Generic;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using HeroesOfEgypt.UI;
using UnityEngine;

namespace HeroesOfEgypt.Gameplay
{
    /// <summary>
    /// The lantern hunt: small glowing Ramadan fawanees hidden in corners, alleys and nooks of every district. Walk into
    /// one to collect it (a chime, a sparkle, +10 reputation, and the counter goes up); found ones stay found between
    /// sessions. Milestones pay extra (Kindness). Neighbourhood Heroes get a "lantern sense": the HUD tells them when one
    /// is close (Perks.LanternSense).
    /// </summary>
    public class LanternHunt : MonoBehaviour
    {
        public static LanternHunt Instance { get; private set; }
        public int total;

        static readonly List<HiddenLantern> Live = new List<HiddenLantern>();

        /// <summary>Distance from the nearest hero to the nearest uncollected lantern (or -1).</summary>
        public static float NearestDistance { get; private set; } = -1f;
        public static Vector3 NearestPosition { get; private set; }

        float _scan;

        void Awake()
        {
            Instance = this;
            Kindness.LanternsTotal = total;
        }

        void OnDestroy() { if (Instance == this) Instance = null; }

        public static void Register(HiddenLantern l) { if (!Live.Contains(l)) Live.Add(l); }
        public static void Unregister(HiddenLantern l) => Live.Remove(l);

        void Update()
        {
            _scan -= Time.deltaTime;
            if (_scan > 0f) return;
            _scan = 0.1f;
            var heroes = StoryHeroes.All();
            float best = float.MaxValue; Vector3 bestPos = default;
            for (int i = Live.Count - 1; i >= 0; i--)
            {
                var l = Live[i];
                if (!l) { Live.RemoveAt(i); continue; }
                var p = l.transform.position;
                foreach (var h in heroes)
                {
                    if (!h) continue;
                    var hp = h.transform.position;
                    float dx = hp.x - p.x, dz = hp.z - p.z, d = Mathf.Sqrt(dx * dx + dz * dz);
                    if (d < 1.5f && Mathf.Abs(hp.y - p.y) < 2.5f && !h.CurrentVehicle) { Collect(l); goto next; }
                    if (d < best) { best = d; bestPos = p; }
                }
                next:;
            }
            NearestDistance = best < float.MaxValue ? best : -1f;
            NearestPosition = bestPos;
        }

        /// <summary>A hero took this lantern (walked into it, or pressed Interact next to it).</summary>
        public void Take(HiddenLantern l) { if (l && Live.Contains(l)) Collect(l); }

        void Collect(HiddenLantern l)
        {
            Live.Remove(l);
            UiAudio.Play(UiAudio.Lantern);
            Sparkle(l.transform.position + Vector3.up * 0.3f);
            Kindness.TakeLantern(l.id);
            Destroy(l.gameObject);
        }

        static Material _sparkMat;

        static Texture2D SoftDot()
        {
            const int n = 32; var px = new Color32[n * n];
            for (int y = 0; y < n; y++)
                for (int x = 0; x < n; x++)
                {
                    float d = Vector2.Distance(new Vector2(x + 0.5f, y + 0.5f), new Vector2(n / 2f, n / 2f)) / (n / 2f);
                    float a = Mathf.Clamp01(1f - d); a *= a;
                    px[y * n + x] = new Color32(255, 255, 255, (byte)(a * 255f));
                }
            var t = new Texture2D(n, n, TextureFormat.RGBA32, false) { wrapMode = TextureWrapMode.Clamp, name = "SparkDot" };
            t.SetPixels32(px); t.Apply();
            return t;
        }

        /// <summary>A burst of golden sparks where a lantern was taken.</summary>
        public static void Sparkle(Vector3 at)
        {
            var go = new GameObject("LanternSparkle");
            go.transform.position = at;
            var ps = go.AddComponent<ParticleSystem>();
            ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            var main = ps.main;
            main.duration = 0.5f; main.loop = false; main.startLifetime = new ParticleSystem.MinMaxCurve(0.5f, 1.1f);
            main.startSpeed = new ParticleSystem.MinMaxCurve(1.5f, 4.5f); main.startSize = new ParticleSystem.MinMaxCurve(0.05f, 0.14f);
            main.startColor = new ParticleSystem.MinMaxGradient(new Color(1f, 0.85f, 0.35f), new Color(1f, 0.55f, 0.15f));
            main.gravityModifier = 0.6f; main.simulationSpace = ParticleSystemSimulationSpace.World; main.stopAction = ParticleSystemStopAction.Destroy;
            var em = ps.emission; em.rateOverTime = 0f; em.SetBursts(new[] { new ParticleSystem.Burst(0f, 40) });
            var sh = ps.shape; sh.shapeType = ParticleSystemShapeType.Sphere; sh.radius = 0.25f;
            var r = go.GetComponent<ParticleSystemRenderer>();
            if (!_sparkMat)
            {
                var sh2 = Shader.Find("Universal Render Pipeline/Particles/Unlit") ?? Shader.Find("Particles/Standard Unlit");
                if (sh2)
                {
                    _sparkMat = new Material(sh2) { name = "LanternSparks (runtime)" };
                    _sparkMat.SetColor("_BaseColor", Color.white);
                    _sparkMat.SetTexture("_BaseMap", SoftDot());
                    _sparkMat.SetFloat("_Surface", 1f); _sparkMat.SetFloat("_Blend", 2f);               // additive
                    _sparkMat.SetInt("_SrcBlend", (int)UnityEngine.Rendering.BlendMode.SrcAlpha);
                    _sparkMat.SetInt("_DstBlend", (int)UnityEngine.Rendering.BlendMode.One);
                    _sparkMat.SetInt("_ZWrite", 0);
                    _sparkMat.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
                    _sparkMat.renderQueue = (int)UnityEngine.Rendering.RenderQueue.Transparent;
                }
            }
            if (_sparkMat) r.sharedMaterial = _sparkMat;
            ps.Play();
        }
    }

}
