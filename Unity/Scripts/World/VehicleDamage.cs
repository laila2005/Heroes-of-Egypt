using System.Collections.Generic;
using UnityEngine;

namespace HeroesOfEgypt.World
{
    /// <summary>
    /// What a damaged car looks like and what happens to it afterwards (added to every drivable car by DrivableCar):
    ///  - smoke from the bonnet once it is damaged: light grey wisps, then thicker grey, then black when it breaks down;
    ///  - the body darkens with soot and dust as the condition drops;
    ///  - a car that broke down and was left alone is towed away by a mechanic and comes back fixed to where it was
    ///    parked at the start (only once no hero is near, so it never vanishes in front of the player).
    /// The numbers (condition, crashes, falls) live in DrivableCar.
    /// </summary>
    [DisallowMultipleComponent]
    [RequireComponent(typeof(DrivableCar))]
    public class VehicleDamage : MonoBehaviour
    {
        [Tooltip("Seconds a broken-down car stands empty before the mechanic tows it (and nobody is near).")]
        public float towAfter = 30f;
        [Tooltip("No hero closer than this when it is towed away / comes back.")]
        public float towClearance = 35f;

        DrivableCar _car;
        ParticleSystem _smoke;
        int _smokeLevel = -1;
        float _shown = 100f;
        Vector3 _homePos; Quaternion _homeRot;
        float _emptySince = -1f;
        readonly List<(Renderer r, int index, string prop, Color c)> _paint = new List<(Renderer, int, string, Color)>();
        MaterialPropertyBlock _mpb;
        bool _tinted;
        static Material _smokeMat;
        static Texture2D _puff;

        void Awake() => _car = GetComponent<DrivableCar>();

        void Start()
        {
            _homePos = transform.position; _homeRot = transform.rotation;
            var own = new MaterialPropertyBlock();
            foreach (var r in GetComponentsInChildren<Renderer>())
            {
                if (r is ParticleSystemRenderer) continue;
                r.GetPropertyBlock(own);                                         // a paint colour the scene gave this car
                var mats = r.sharedMaterials;
                for (int i = 0; i < mats.Length; i++)
                {
                    var m = mats[i];
                    if (!m) continue;
                    string prop = m.HasProperty("_BaseColor") ? "_BaseColor" : m.HasProperty("_Color") ? "_Color" : null;
                    if (prop != null) _paint.Add((r, i, prop, !own.isEmpty && own.HasColor(prop) ? own.GetColor(prop) : m.GetColor(prop)));
                }
            }
            Refresh(true);
        }

        void Update()
        {
            if (!_car) return;
            if (Mathf.Abs(_car.condition - _shown) > 0.5f) Refresh(false);
            Tow();
        }

        /// <summary>Smoke and soot to match the car's condition.</summary>
        public void Refresh(bool force)
        {
            float c = _car.condition;
            _shown = c;
            int level = c <= 0f ? 3 : c < 30f ? 2 : c < 60f ? 1 : 0;
            if (level != _smokeLevel || force) SetSmoke(level);
            // soot: the paint goes darker and duller below 70 %, down to about half when it breaks down
            float f = c >= 70f ? 1f : Mathf.Lerp(0.5f, 1f, c / 70f);
            if (f >= 0.999f && !_tinted) return;                                 // clean, and never touched
            _tinted = f < 0.999f;
            if (_mpb == null) _mpb = new MaterialPropertyBlock();
            foreach (var (r, index, prop, col) in _paint)
            {
                if (!r) continue;
                r.GetPropertyBlock(_mpb, index);
                _mpb.SetColor(prop, new Color(col.r * f, col.g * f, col.b * f * 0.95f, col.a));
                r.SetPropertyBlock(_mpb, index);
            }
        }

        // ---------- the mechanic's tow ----------

        void Tow()
        {
            bool empty = _car.Driver == null && _car.Passengers.Count == 0;
            if (!_car.Wrecked || !empty) { _emptySince = -1f; return; }
            if (_emptySince < 0f) _emptySince = Time.time;
            if (Time.time - _emptySince < towAfter) return;
            if (HeroNear(transform.position) || HeroNear(_homePos)) return;
            _car.StopDead();
            _car.Repair();
            transform.SetPositionAndRotation(_homePos, _homeRot);
            var rb = GetComponent<Rigidbody>();
            if (rb) { rb.position = _homePos; rb.rotation = _homeRot; }
            Physics.SyncTransforms();
            _emptySince = -1f;
            Refresh(true);
            Debug.Log($"[HoE Damage] {name} was towed back to its spot and repaired.");
            string n = _car.displayName;
            Story.StoryEvents.Toast($"A mechanic towed {n} back to where it was parked - it's fixed and ready to drive.");
        }

        bool HeroNear(Vector3 p)
        {
            foreach (var h in FindObjectsByType<Players.HeroController>(FindObjectsSortMode.None))
            {
                var d = h.transform.position - p; d.y = 0f;
                if (d.sqrMagnitude < towClearance * towClearance) return true;
            }
            return false;
        }

        // ---------- smoke ----------

        void SetSmoke(int level)
        {
            _smokeLevel = level;
            if (level == 0) { if (_smoke) _smoke.Stop(true, ParticleSystemStopBehavior.StopEmitting); return; }
            if (!_smoke) _smoke = MakeSmoke();
            var main = _smoke.main;
            var em = _smoke.emission;
            switch (level)
            {
                case 1:
                    em.rateOverTime = 9f;
                    main.startColor = new ParticleSystem.MinMaxGradient(new Color(0.86f, 0.86f, 0.86f, 0.6f), new Color(0.95f, 0.95f, 0.95f, 0.75f));
                    main.startSize = new ParticleSystem.MinMaxCurve(0.6f, 1.1f);
                    break;
                case 2:
                    em.rateOverTime = 20f;
                    main.startColor = new ParticleSystem.MinMaxGradient(new Color(0.42f, 0.42f, 0.42f, 0.8f), new Color(0.58f, 0.58f, 0.58f, 0.9f));
                    main.startSize = new ParticleSystem.MinMaxCurve(0.8f, 1.5f);
                    break;
                default:
                    em.rateOverTime = 30f;
                    main.startColor = new ParticleSystem.MinMaxGradient(new Color(0.06f, 0.06f, 0.06f, 0.9f), new Color(0.16f, 0.16f, 0.16f, 1f));
                    main.startSize = new ParticleSystem.MinMaxCurve(1f, 2f);
                    break;
            }
            if (!_smoke.isPlaying) _smoke.Play();
        }

        ParticleSystem MakeSmoke()
        {
            var go = new GameObject("DamageSmoke");
            go.transform.SetParent(transform, false);
            // over the engine: the front of the bonnet, a little above it
            var b = _car.LocalBounds;
            var h = Quaternion.Euler(0f, -_car.modelYaw, 0f) * Vector3.forward;
            float half = Mathf.Abs(h.x) > Mathf.Abs(h.z) ? b.extents.x : b.extents.z;
            var p = b.center + h * Mathf.Max(0.3f, half - 0.75f);
            p.y = b.min.y + b.size.y * 0.62f;
            go.transform.localPosition = p;
            go.transform.localRotation = Quaternion.Euler(-90f, 0f, 0f);         // the cone points up

            var ps = go.AddComponent<ParticleSystem>();
            ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            var main = ps.main;
            main.startLifetime = new ParticleSystem.MinMaxCurve(1.6f, 2.8f);
            main.startSpeed = new ParticleSystem.MinMaxCurve(0.8f, 1.6f);
            main.startRotation = new ParticleSystem.MinMaxCurve(0f, Mathf.PI * 2f);
            main.gravityModifier = -0.05f;                                       // warm smoke rises
            main.simulationSpace = ParticleSystemSimulationSpace.World;          // it trails behind a moving car
            main.maxParticles = 200;
            main.playOnAwake = false;
            var sh = ps.shape; sh.shapeType = ParticleSystemShapeType.Cone; sh.angle = 14f; sh.radius = 0.25f;
            var sz = ps.sizeOverLifetime; sz.enabled = true;
            sz.size = new ParticleSystem.MinMaxCurve(1f, AnimationCurve.Linear(0f, 0.6f, 1f, 2.6f));
            var col = ps.colorOverLifetime; col.enabled = true;
            var g = new Gradient();
            g.SetKeys(new[] { new GradientColorKey(Color.white, 0f), new GradientColorKey(Color.white, 1f) },
                      new[] { new GradientAlphaKey(0f, 0f), new GradientAlphaKey(1f, 0.12f), new GradientAlphaKey(0.6f, 0.5f), new GradientAlphaKey(0f, 1f) });
            col.color = g;
            var rot = ps.rotationOverLifetime; rot.enabled = true; rot.z = new ParticleSystem.MinMaxCurve(-0.6f, 0.6f);
            var noise = ps.noise; noise.enabled = true; noise.strength = 0.35f; noise.frequency = 0.4f;
            var r = go.GetComponent<ParticleSystemRenderer>();
            r.renderMode = ParticleSystemRenderMode.Billboard;
            r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            r.receiveShadows = false;
            var mat = SmokeMaterial();
            if (mat) r.sharedMaterial = mat;
            return ps;
        }

        static Material SmokeMaterial()
        {
            if (_smokeMat) return _smokeMat;
            var sh = Shader.Find("Universal Render Pipeline/Particles/Unlit") ?? Shader.Find("Particles/Standard Unlit");
            if (!sh) return null;
            _smokeMat = new Material(sh) { name = "Damage smoke (runtime)", hideFlags = HideFlags.DontSave };
            _smokeMat.SetTexture("_BaseMap", Puff());
            _smokeMat.SetColor("_BaseColor", Color.white);
            _smokeMat.SetFloat("_Surface", 1f);
            _smokeMat.SetInt("_SrcBlend", (int)UnityEngine.Rendering.BlendMode.SrcAlpha);
            _smokeMat.SetInt("_DstBlend", (int)UnityEngine.Rendering.BlendMode.OneMinusSrcAlpha);
            _smokeMat.SetInt("_ZWrite", 0);
            _smokeMat.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
            _smokeMat.renderQueue = (int)UnityEngine.Rendering.RenderQueue.Transparent;
            return _smokeMat;
        }

        /// <summary>A soft, lumpy puff (white; the particle colour tints it).</summary>
        static Texture2D Puff()
        {
            if (_puff) return _puff;
            const int N = 64;
            _puff = new Texture2D(N, N, TextureFormat.RGBA32, false) { name = "SmokePuff", wrapMode = TextureWrapMode.Clamp, hideFlags = HideFlags.DontSave };
            var px = new Color32[N * N];
            for (int y = 0; y < N; y++)
            for (int x = 0; x < N; x++)
            {
                float u = (x + 0.5f) / N * 2f - 1f, v = (y + 0.5f) / N * 2f - 1f;
                float d = Mathf.Sqrt(u * u + v * v);
                float lump = 0.75f + 0.25f * Mathf.PerlinNoise(x * 0.11f + 3.1f, y * 0.11f + 7.7f);
                float a = Mathf.Clamp01(1f - d / lump);
                a = a * a * (3f - 2f * a);
                px[y * N + x] = new Color32(255, 255, 255, (byte)Mathf.RoundToInt(a * 255f));
            }
            _puff.SetPixels32(px);
            _puff.Apply(false, true);
            return _puff;
        }
    }
}
