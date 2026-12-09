using System.Collections.Generic;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.Rendering;

namespace HeroesOfEgypt.Core
{
    public enum Weather { Clear, Hazy, Cloudy, Overcast, Rain, Khamaseen }

    /// <summary>
    /// Day, night and weather over Cairo. Runs after GameClock (which places the real sun) and sets everything else from
    /// the sun's height and the current weather: a procedural sky (blue noon, orange sunset, dark night with a moon),
    /// a moving cloud dome, fog (Cairo's usual haze, rain mist, the brown wall of a khamaseen sandstorm), ambient light,
    /// rain and blowing dust around each hero camera, wet shiny roads in rain, and the street lamps after sunset.
    /// The weather changes by itself every few game hours (mostly clear or hazy, as in Cairo); F6 cycles it, F7 moves
    /// the clock 2 hours on (Editor / development builds).
    /// </summary>
    [DefaultExecutionOrder(100)]
    public class WeatherSystem : MonoBehaviour
    {
        public static WeatherSystem Instance { get; private set; }

        public Weather weather = Weather.Hazy;
        public bool autoChange = true;
        public Vector2 hoursBetweenChanges = new Vector2(2f, 5f);
        public float transitionSeconds = 25f;
        public Light sun;
        public Material cloudMaterial;
        public bool debugKeys = true;

        struct Look
        {
            public float sunMul, shadow, cover, dark, fogStart, fogEnd, exposure, rain, dust, wet, haze;
            public Color fog, sunTint, skyTint;
        }

        static Look For(Weather w)
        {
            switch (w)
            {
                case Weather.Clear:     return new Look { sunMul = 1f, shadow = 1f, cover = 0.12f, fogStart = 700f, fogEnd = 7500f, exposure = 1.25f, haze = 0.9f, fog = new Color(0.74f, 0.79f, 0.86f), sunTint = Color.white, skyTint = new Color(0.5f, 0.5f, 0.5f) };
                case Weather.Cloudy:    return new Look { sunMul = 0.8f, shadow = 0.75f, cover = 0.55f, fogStart = 450f, fogEnd = 5500f, exposure = 1.05f, haze = 1f, fog = new Color(0.72f, 0.75f, 0.79f), sunTint = Color.white, skyTint = new Color(0.48f, 0.5f, 0.52f) };
                case Weather.Overcast:  return new Look { sunMul = 0.32f, shadow = 0.25f, cover = 0.93f, dark = 0.3f, fogStart = 250f, fogEnd = 3500f, exposure = 0.75f, haze = 1.3f, fog = new Color(0.6f, 0.62f, 0.65f), sunTint = new Color(0.85f, 0.88f, 0.95f), skyTint = new Color(0.42f, 0.43f, 0.45f) };
                case Weather.Rain:      return new Look { sunMul = 0.2f, shadow = 0.12f, cover = 1f, dark = 0.6f, fogStart = 40f, fogEnd = 1100f, exposure = 0.5f, haze = 1.6f, rain = 1f, wet = 1f, fog = new Color(0.47f, 0.5f, 0.54f), sunTint = new Color(0.8f, 0.85f, 0.95f), skyTint = new Color(0.38f, 0.4f, 0.43f) };
                case Weather.Khamaseen: return new Look { sunMul = 0.62f, shadow = 0.5f, cover = 0.3f, dark = 0.05f, fogStart = 90f, fogEnd = 1500f, exposure = 1f, haze = 2.2f, dust = 0.4f, fog = new Color(0.86f, 0.76f, 0.62f), sunTint = new Color(1f, 0.86f, 0.7f), skyTint = new Color(0.72f, 0.62f, 0.5f) };
                default:                return new Look { sunMul = 0.9f, shadow = 0.85f, cover = 0.08f, fogStart = 420f, fogEnd = 5400f, exposure = 1.15f, haze = 1.35f, fog = new Color(0.83f, 0.8f, 0.74f), sunTint = new Color(1f, 0.96f, 0.9f), skyTint = new Color(0.6f, 0.56f, 0.5f) };   // Hazy: Cairo's usual sky
            }
        }

        static Look Blend(Look a, Look b, float t) => new Look
        {
            sunMul = Mathf.Lerp(a.sunMul, b.sunMul, t), shadow = Mathf.Lerp(a.shadow, b.shadow, t), cover = Mathf.Lerp(a.cover, b.cover, t),
            dark = Mathf.Lerp(a.dark, b.dark, t), fogStart = Mathf.Lerp(a.fogStart, b.fogStart, t), fogEnd = Mathf.Lerp(a.fogEnd, b.fogEnd, t),
            exposure = Mathf.Lerp(a.exposure, b.exposure, t), rain = Mathf.Lerp(a.rain, b.rain, t), dust = Mathf.Lerp(a.dust, b.dust, t),
            wet = Mathf.Lerp(a.wet, b.wet, t), haze = Mathf.Lerp(a.haze, b.haze, t),
            fog = Color.Lerp(a.fog, b.fog, t), sunTint = Color.Lerp(a.sunTint, b.sunTint, t), skyTint = Color.Lerp(a.skyTint, b.skyTint, t),
        };

        Look _from, _to, _cur;
        float _t = 1f, _nextChangeHour = -1f, _lampCheck, _envSig = -10f, _envNext;
        Material _sky, _clouds;
        Light _moon;
        Transform _dome;
        bool _lampsOn = true;
        readonly List<Light> _lamps = new List<Light>();
        readonly Dictionary<Camera, (ParticleSystem rain, ParticleSystem dust, Transform holder)> _fx = new Dictionary<Camera, (ParticleSystem, ParticleSystem, Transform)>();
        readonly List<(Material m, Color baseColor, float smooth, bool alphaSmooth, float wetSmooth, float wetDark)> _wet = new List<(Material, Color, float, bool, float, float)>();
        Material _rainMat, _dustMat;

        void Awake()
        {
            Instance = this;
            _cur = _from = _to = For(weather);
        }

        void OnDestroy() { if (Instance == this) Instance = null; }

        void Start()
        {
            // procedural sky (day blue, sunset orange, night dark) instead of the fixed dusk photo
            var skyShader = Shader.Find("Skybox/Procedural");
            if (skyShader) { _sky = new Material(skyShader) { name = "Sky_Procedural (runtime)" }; RenderSettings.skybox = _sky; }
            if (sun) RenderSettings.sun = sun;
            RenderSettings.ambientMode = AmbientMode.Trilight;
            RenderSettings.fog = true; RenderSettings.fogMode = FogMode.Linear;

            var mg = new GameObject("Moon"); mg.transform.SetParent(transform, false);
            _moon = mg.AddComponent<Light>();
            _moon.type = LightType.Directional; _moon.color = new Color(0.62f, 0.7f, 0.95f); _moon.shadows = LightShadows.None; _moon.intensity = 0f;

            BuildCloudDome();
            CollectLamps();
            CollectWetMaterials();
            var pShader = Shader.Find("Universal Render Pipeline/Particles/Unlit") ?? Shader.Find("Particles/Standard Unlit");
            if (pShader)
            {
                _rainMat = new Material(pShader) { name = "Rain (runtime)" };
                SetTransparent(_rainMat, new Color(0.75f, 0.8f, 0.88f, 0.32f));
                _dustMat = new Material(pShader) { name = "Dust (runtime)" };
                _dustMat.SetTexture("_BaseMap", SoftDot());
                SetTransparent(_dustMat, new Color(0.84f, 0.72f, 0.56f, 0.09f));
            }
            ScheduleNext();
        }

        // ---------- public ----------

        public void SetWeather(Weather w, bool instant = false)
        {
            weather = w;
            _from = _cur; _to = For(w); _t = instant ? 1f : 0f;
            if (instant) { _cur = _to; _wetShown = _to.wet; }
            ScheduleNext();
            Story.StoryEvents.Toast("Weather: " + Label(w));
        }

        public static string Label(Weather w) => w switch
        {
            Weather.Clear => "clear skies", Weather.Hazy => "Cairo haze", Weather.Cloudy => "cloudy", Weather.Overcast => "overcast",
            Weather.Rain => "rain", Weather.Khamaseen => "khamaseen sandstorm", _ => w.ToString(),
        };

        // ---------- per frame ----------

        void Update()
        {
            if (debugKeys && (Application.isEditor || Debug.isDebugBuild) && Keyboard.current != null)
            {
                if (Keyboard.current.f6Key.wasPressedThisFrame) SetWeather((Weather)(((int)weather + 1) % 6));
                if (Keyboard.current.f7Key.wasPressedThisFrame && GameClock.Instance) GameClock.Instance.Advance(2f);
            }
            var clock = GameClock.Instance;
            if (autoChange && clock && _nextChangeHour >= 0f && Hours(clock) >= _nextChangeHour) SetWeather(PickCairoWeather());
        }

        void LateUpdate()
        {
            if (_t < 1f) { _t = Mathf.Min(1f, _t + Time.deltaTime / Mathf.Max(0.1f, transitionSeconds)); }
            _cur = Blend(_from, _to, Mathf.SmoothStep(0f, 1f, _t));
            var clock = GameClock.Instance;
            float el = clock ? clock.SunElevation : 40f;
            float day = Mathf.Clamp01(Mathf.InverseLerp(-9f, 6f, el));          // 0 night .. 1 day
            float golden = Mathf.Clamp01(1f - Mathf.Abs(el - 2f) / 14f);       // sunset / sunrise glow

            // sun (GameClock already set its angle, colour and strength for the clear sky)
            if (sun)
            {
                sun.intensity *= _cur.sunMul;
                sun.color = Color.Lerp(sun.color, sun.color * _cur.sunTint, 0.8f);
                sun.shadowStrength = _cur.shadow;
            }
            // moon on clear-ish nights
            if (_moon)
            {
                _moon.intensity = (1f - day) * 0.16f * Mathf.Lerp(1f, 0.35f, _cur.cover);
                _moon.transform.rotation = Quaternion.Euler(Mathf.Max(20f, -el), (clock ? clock.SunAzimuth : 0f) + 0f, 0f);
                _moon.enabled = _moon.intensity > 0.01f;
            }

            // sky
            if (_sky)
            {
                _sky.SetFloat("_Exposure", Mathf.Lerp(0.06f, _cur.exposure, day) * Mathf.Lerp(1f, 1.15f, golden));
                _sky.SetColor("_SkyTint", _cur.skyTint);
                _sky.SetFloat("_AtmosphereThickness", Mathf.Lerp(0.8f, _cur.haze, day));
                _sky.SetColor("_GroundColor", Color.Lerp(new Color(0.05f, 0.05f, 0.06f), new Color(0.42f, 0.37f, 0.3f), day));
                _sky.SetFloat("_SunSize", 0.035f);
            }

            // fog: haze colour by day, the sunset tint, dark blue-grey at night (with Cairo's orange city glow)
            var sunCol = sun ? sun.color : Color.white;
            Color dayFog = Color.Lerp(_cur.fog, _cur.fog * new Color(1.15f, 0.82f, 0.62f), golden * 0.8f);
            Color nightFog = Color.Lerp(new Color(0.07f, 0.075f, 0.1f), new Color(0.16f, 0.11f, 0.08f), 0.4f + 0.6f * _cur.dust);
            RenderSettings.fogColor = Color.Lerp(nightFog, dayFog, day);
            RenderSettings.fogStartDistance = _cur.fogStart * Mathf.Lerp(0.6f, 1f, day);
            RenderSettings.fogEndDistance = _cur.fogEnd * Mathf.Lerp(0.55f, 1f, day);

            // ambient light (three colours: sky, horizon, ground)
            float dim = Mathf.Lerp(1f, 0.7f, _cur.cover * 0.6f + _cur.rain * 0.3f);
            // (nights keep a little of the city's glow, so the streets stay readable between the lamps)
            RenderSettings.ambientSkyColor = Color.Lerp(new Color(0.12f, 0.13f, 0.19f), new Color(0.56f, 0.62f, 0.72f) * dim, day);
            RenderSettings.ambientEquatorColor = Color.Lerp(new Color(0.15f, 0.12f, 0.11f), dayFog * 0.9f, day);
            RenderSettings.ambientGroundColor = Color.Lerp(new Color(0.04f, 0.04f, 0.04f), new Color(0.33f, 0.28f, 0.22f) * dim, day);
            // reflections of the sky: weaker under rain clouds (glossy wet streets would otherwise glare white at a
            // distance, like ice) and faint at night
            RenderSettings.reflectionIntensity = Mathf.Lerp(1f, 0.55f, Mathf.Max(_cur.rain, _wetShown < 0f ? 0f : _wetShown)) * Mathf.Lerp(0.4f, 1f, day);

            // clouds
            if (_clouds)
            {
                _clouds.SetFloat("_Cover", _cur.cover);
                _clouds.SetFloat("_Dark", _cur.dark);
                var lit = Color.Lerp(new Color(0.17f, 0.13f, 0.11f), Color.Lerp(Color.white, sunCol, 0.35f + 0.5f * golden), day);
                _clouds.SetColor("_Color", lit * Color.Lerp(Color.white, _cur.skyTint * 1.6f, _cur.dust));
                _clouds.SetColor("_Shade", Color.Lerp(new Color(0.08f, 0.065f, 0.06f), new Color(0.52f, 0.54f, 0.6f), day) * Color.Lerp(Color.white, _cur.skyTint * 1.5f, _cur.dust));
                // the night sky (the procedural sky is pitch black once the sun is down)
                float night = Mathf.Clamp01(Mathf.InverseLerp(-1f, -11f, el));
                _clouds.SetFloat("_Night", night);
                // Cairo's sky is never black: the city's light glows orange-brown low down, dull navy overhead
                _clouds.SetColor("_NightGlow", RenderSettings.fogColor * new Color(1.45f, 1.3f, 1.15f));
                _clouds.SetColor("_NightTop", Color.Lerp(new Color(0.065f, 0.075f, 0.115f), new Color(0.11f, 0.09f, 0.08f), _cur.cover));
                _clouds.SetFloat("_Stars", Mathf.Clamp01(1.7f - _cur.haze) * (1f - _cur.cover));
                if (_moon) _clouds.SetVector("_MoonDir", -_moon.transform.forward);
            }

            // ambient light and reflections follow the sky (otherwise wet roads mirror a noon sky at night)
            float sig = day * 3f + _cur.cover + _cur.exposure + _cur.dust + _cur.rain + golden;
            if (Mathf.Abs(sig - _envSig) > 0.08f && Time.unscaledTime >= _envNext)
            {
                _envSig = sig; _envNext = Time.unscaledTime + 1.5f;
                DynamicGI.UpdateEnvironment();
            }

            // rain streaks catch the light around them: silvery by day, faint grey at night
            if (_rainMat) _rainMat.SetColor("_BaseColor", Color.Lerp(new Color(0.42f, 0.44f, 0.48f, 0.22f), new Color(0.75f, 0.8f, 0.88f, 0.32f), day));

            UpdateCameraEffects();
            UpdateWetness();
            _lampCheck -= Time.deltaTime;
            if (_lampCheck <= 0f) { _lampCheck = 1f; UpdateLamps(el < 4f || (_cur.dust > 0.3f && el < 12f)); }
        }

        // ---------- clouds ----------

        void BuildCloudDome()
        {
            if (cloudMaterial == null) { var sh = Shader.Find("HoE/Clouds"); if (sh) cloudMaterial = new Material(sh); }
            if (cloudMaterial == null) return;
            _clouds = new Material(cloudMaterial) { name = "Clouds (runtime)" };
            _clouds.SetTexture("_Noise", NoiseTexture(256, 1234));
            var go = new GameObject("CloudDome") { layer = UI.WorldMap.SkyLayer };
            go.transform.SetParent(transform, false);
            go.AddComponent<MeshFilter>().sharedMesh = DomeMesh(32, 12);
            var mr = go.AddComponent<MeshRenderer>();
            mr.sharedMaterial = _clouds; mr.shadowCastingMode = ShadowCastingMode.Off; mr.receiveShadows = false;
            go.transform.localScale = Vector3.one * 4600f;
            _dome = go.transform;
        }

        static Mesh DomeMesh(int seg, int rings)
        {
            var v = new List<Vector3>(); var t = new List<int>();
            for (int r = 0; r <= rings; r++)
            {
                float el = Mathf.Lerp(-0.08f, Mathf.PI / 2f, r / (float)rings);
                for (int s = 0; s <= seg; s++)
                {
                    float az = s * Mathf.PI * 2f / seg;
                    v.Add(new Vector3(Mathf.Cos(el) * Mathf.Cos(az), Mathf.Sin(el), Mathf.Cos(el) * Mathf.Sin(az)));
                }
            }
            for (int r = 0; r < rings; r++)
                for (int s = 0; s < seg; s++)
                {
                    int a = r * (seg + 1) + s, b = a + seg + 1;
                    t.AddRange(new[] { a, b, a + 1, a + 1, b, b + 1 });
                }
            var m = new Mesh { name = "CloudDome" };
            m.SetVertices(v); m.SetTriangles(t, 0);
            m.bounds = new Bounds(Vector3.zero, Vector3.one * 4f);
            return m;
        }

        /// <summary>Tileable fractal value noise (so the clouds never show a seam).</summary>
        static Texture2D NoiseTexture(int size, int seed)
        {
            var rnd = new System.Random(seed);
            float[] Grid(int n) { var g = new float[n * n]; for (int i = 0; i < g.Length; i++) g[i] = (float)rnd.NextDouble(); return g; }
            var octaves = new[] { (4, 0.5f), (8, 0.25f), (16, 0.15f), (32, 0.1f) };
            var grids = new List<float[]>();
            foreach (var (n, _) in octaves) grids.Add(Grid(n));
            var px = new Color32[size * size];
            for (int y = 0; y < size; y++)
                for (int x = 0; x < size; x++)
                {
                    float v = 0f;
                    for (int o = 0; o < octaves.Length; o++)
                    {
                        int n = octaves[o].Item1; var g = grids[o];
                        float fx = x * n / (float)size, fy = y * n / (float)size;
                        int x0 = (int)fx, y0 = (int)fy; float tx = fx - x0, ty = fy - y0;
                        tx = tx * tx * (3 - 2 * tx); ty = ty * ty * (3 - 2 * ty);
                        float G(int gx, int gy) => g[(gy % n) * n + (gx % n)];
                        float a = Mathf.Lerp(G(x0, y0), G(x0 + 1, y0), tx), b = Mathf.Lerp(G(x0, y0 + 1), G(x0 + 1, y0 + 1), tx);
                        v += Mathf.Lerp(a, b, ty) * octaves[o].Item2;
                    }
                    byte c = (byte)Mathf.Clamp(Mathf.RoundToInt(v * 255f), 0, 255);
                    px[y * size + x] = new Color32(c, c, c, 255);
                }
            var tex = new Texture2D(size, size, TextureFormat.RGBA32, true) { wrapMode = TextureWrapMode.Repeat, filterMode = FilterMode.Bilinear, name = "CloudNoise" };
            tex.SetPixels32(px); tex.Apply(true);
            return tex;
        }

        // ---------- rain and dust around each hero camera ----------

        void UpdateCameraEffects()
        {
            Vector3 centre = Vector3.zero; int cams = 0;
            foreach (var cam in Camera.allCameras)
            {
                if (!cam || !cam.isActiveAndEnabled || cam.targetTexture != null || cam.cameraType != CameraType.Game) continue;
                centre += cam.transform.position; cams++;
                if (!_fx.TryGetValue(cam, out var fx))
                {
                    var holder = new GameObject("WeatherFX_" + cam.name).transform;
                    holder.SetParent(transform, false);
                    fx = (MakeRain(holder), MakeDust(holder), holder);
                    _fx[cam] = fx;
                }
                fx.holder.position = cam.transform.position;
                Rate(fx.rain, 4500f * _cur.rain * (1f - _cur.dust));
                Rate(fx.dust, 300f * _cur.dust);
            }
            if (_dome && cams > 0) { centre /= cams; _dome.position = new Vector3(centre.x, centre.y - 60f, centre.z); }
        }

        static void Rate(ParticleSystem ps, float rate)
        {
            if (!ps) return;
            var em = ps.emission; em.rateOverTime = rate;
            if (rate > 1f && !ps.isPlaying) ps.Play();
            if (rate <= 1f && ps.isPlaying && ps.particleCount == 0) ps.Stop();
        }

        ParticleSystem MakeRain(Transform holder)
        {
            var go = new GameObject("Rain") { layer = UI.WorldMap.SkyLayer }; go.transform.SetParent(holder, false); go.transform.localPosition = Vector3.up * 14f;
            var ps = go.AddComponent<ParticleSystem>();
            ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            var main = ps.main; main.startLifetime = 1.4f; main.startSpeed = 0f; main.startSize = 0.025f; main.maxParticles = 7000;
            main.simulationSpace = ParticleSystemSimulationSpace.World; main.playOnAwake = false; main.loop = true;
            var em = ps.emission; em.rateOverTime = 0f;
            var sh = ps.shape; sh.shapeType = ParticleSystemShapeType.Box; sh.scale = new Vector3(44f, 1f, 44f);
            var vel = ps.velocityOverLifetime; vel.enabled = true; vel.space = ParticleSystemSimulationSpace.World;
            vel.x = new ParticleSystem.MinMaxCurve(-1.2f, -0.6f); vel.y = new ParticleSystem.MinMaxCurve(-17f, -14f); vel.z = new ParticleSystem.MinMaxCurve(0.2f, 0.6f);
            var r = go.GetComponent<ParticleSystemRenderer>();
            r.renderMode = ParticleSystemRenderMode.Stretch; r.velocityScale = 0.06f; r.lengthScale = 1f; r.sharedMaterial = _rainMat;
            r.shadowCastingMode = ShadowCastingMode.Off; r.receiveShadows = false;
            return ps;
        }

        ParticleSystem MakeDust(Transform holder)
        {
            var go = new GameObject("Dust") { layer = UI.WorldMap.SkyLayer }; go.transform.SetParent(holder, false); go.transform.localPosition = Vector3.up * 3f;
            var ps = go.AddComponent<ParticleSystem>();
            ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            var main = ps.main; main.startLifetime = 4f; main.startSpeed = 0f; main.startSize = new ParticleSystem.MinMaxCurve(1.5f, 4f);
            main.maxParticles = 3000; main.simulationSpace = ParticleSystemSimulationSpace.World; main.playOnAwake = false;
            main.startRotation = new ParticleSystem.MinMaxCurve(0f, Mathf.PI * 2f);
            var em = ps.emission; em.rateOverTime = 0f;
            var sh = ps.shape; sh.shapeType = ParticleSystemShapeType.Box; sh.scale = new Vector3(50f, 8f, 50f);
            var vel = ps.velocityOverLifetime; vel.enabled = true; vel.space = ParticleSystemSimulationSpace.World;
            vel.x = new ParticleSystem.MinMaxCurve(7f, 11f); vel.y = new ParticleSystem.MinMaxCurve(-0.3f, 0.6f); vel.z = new ParticleSystem.MinMaxCurve(2f, 4f);
            var col = ps.colorOverLifetime; col.enabled = true;
            var g = new Gradient(); g.SetKeys(new[] { new GradientColorKey(Color.white, 0f), new GradientColorKey(Color.white, 1f) },
                                             new[] { new GradientAlphaKey(0f, 0f), new GradientAlphaKey(1f, 0.3f), new GradientAlphaKey(1f, 0.7f), new GradientAlphaKey(0f, 1f) });
            col.color = g;
            var r = go.GetComponent<ParticleSystemRenderer>();
            r.renderMode = ParticleSystemRenderMode.Billboard; r.sharedMaterial = _dustMat;
            r.shadowCastingMode = ShadowCastingMode.Off; r.receiveShadows = false;
            return ps;
        }

        static void SetTransparent(Material m, Color c)
        {
            m.SetColor("_BaseColor", c); m.SetColor("_Color", c);
            m.SetFloat("_Surface", 1f); m.SetFloat("_Blend", 0f);
            m.SetOverrideTag("RenderType", "Transparent");
            m.SetInt("_SrcBlend", (int)BlendMode.SrcAlpha); m.SetInt("_DstBlend", (int)BlendMode.OneMinusSrcAlpha); m.SetInt("_ZWrite", 0);
            m.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
            m.renderQueue = (int)RenderQueue.Transparent;
        }

        static Texture2D SoftDot()
        {
            const int n = 64; var px = new Color32[n * n];
            for (int y = 0; y < n; y++)
                for (int x = 0; x < n; x++)
                {
                    float d = Vector2.Distance(new Vector2(x, y), new Vector2(n / 2f, n / 2f)) / (n / 2f);
                    byte a = (byte)(Mathf.Clamp01(1f - d) * Mathf.Clamp01(1f - d) * 255f);
                    px[y * n + x] = new Color32(255, 255, 255, a);
                }
            var t = new Texture2D(n, n, TextureFormat.RGBA32, false) { wrapMode = TextureWrapMode.Clamp, name = "SoftDot" };
            t.SetPixels32(px); t.Apply();
            return t;
        }

        // ---------- wet streets ----------

        void CollectWetMaterials()
        {
            var clones = new Dictionary<Material, Material>();
            foreach (var r in FindObjectsByType<MeshRenderer>(FindObjectsSortMode.None))
            {
                var mats = r.sharedMaterials; bool changed = false;
                for (int i = 0; i < mats.Length; i++)
                {
                    var m = mats[i];
                    if (m == null) continue;
                    string n = m.name;
                    bool street = n.StartsWith("Map_Road_") || n.StartsWith("Map_Outer_Streets") || n.StartsWith("Map_Plaza") || n.StartsWith("Service_Sidewalk");
                    if (!street) continue;
                    if (!clones.TryGetValue(m, out var c))
                    {
                        c = new Material(m) { name = m.name + " (wet)" };
                        clones[m] = c;
                        bool alphaSmooth = c.IsKeywordEnabled("_SMOOTHNESS_TEXTURE_ALBEDO_CHANNEL_A");
                        // asphalt goes dark and mirror-like; paving stones only darken and get a soft sheen (fully
                        // glossy pale tiles read as ice under a bright rain sky)
                        bool pavers = n.Contains("Footway") || n.Contains("Plaza") || n.Contains("Sidewalk") || n.Contains("Pedestrian");
                        _wet.Add((c, c.HasProperty("_BaseColor") ? c.GetColor("_BaseColor") : Color.white, c.HasProperty("_Smoothness") ? c.GetFloat("_Smoothness") : 0.2f, alphaSmooth,
                                  pavers ? 0.38f : 0.72f, pavers ? 0.62f : 0.66f));
                    }
                    mats[i] = c; changed = true;
                }
                if (changed) r.sharedMaterials = mats;
            }
        }

        float _wetShown = -1f;

        void UpdateWetness()
        {
            // the ground gets wet in a minute of rain and dries more slowly
            float target = _cur.wet;
            _wetShown = _wetShown < 0f ? target : Mathf.MoveTowards(_wetShown, target, Time.deltaTime / (target > _wetShown ? 40f : 120f));
            float w = _wetShown;
            foreach (var (m, baseColor, smooth, alphaSmooth, wetSmooth, wetDark) in _wet)
            {
                if (!m) continue;
                m.SetColor("_BaseColor", baseColor * Mathf.Lerp(1f, wetDark, w));
                if (alphaSmooth)
                {
                    bool constant = w > 0.05f;
                    if (constant) { m.DisableKeyword("_SMOOTHNESS_TEXTURE_ALBEDO_CHANNEL_A"); m.SetFloat("_SmoothnessTextureChannel", 0f); m.SetFloat("_Smoothness", Mathf.Lerp(0.2f, wetSmooth, w)); }
                    else { m.EnableKeyword("_SMOOTHNESS_TEXTURE_ALBEDO_CHANNEL_A"); m.SetFloat("_SmoothnessTextureChannel", 1f); m.SetFloat("_Smoothness", smooth); }
                }
                else m.SetFloat("_Smoothness", Mathf.Lerp(smooth, Mathf.Max(smooth, wetSmooth), w));
            }
        }

        // ---------- street lamps ----------

        void CollectLamps()
        {
            foreach (var l in FindObjectsByType<Light>(FindObjectsSortMode.None))
            {
                if (l.type == LightType.Directional || l == _moon) continue;
                if (l.GetComponentInParent<World.SirenLights>() != null) continue;
                string root = l.transform.root.name;
                if (root.StartsWith("_Story") || root.StartsWith("SUTech") || root.Contains("Interior")) continue;   // indoor lights stay on
                if (root.StartsWith("LanternHunt") || root.StartsWith("PhotoSpots")) continue;   // hidden lanterns and photo stands glow day and night
                if (!l.enabled) continue;
                _lamps.Add(l);
            }
        }

        void UpdateLamps(bool on)
        {
            if (on == _lampsOn) return;
            _lampsOn = on;
            foreach (var l in _lamps) if (l) l.enabled = on;
        }

        // ---------- the weather over the day ----------

        static float Hours(GameClock c) => (float)(c.Now - new System.DateTime(2020, 1, 1)).TotalHours;

        void ScheduleNext()
        {
            var clock = GameClock.Instance;
            _nextChangeHour = clock ? Hours(clock) + Random.Range(hoursBetweenChanges.x, hoursBetweenChanges.y) : -1f;
        }

        /// <summary>Cairo: mostly clear or hazy; clouds now and then; rain and khamaseen dust storms are rare events.</summary>
        static Weather PickCairoWeather()
        {
            float r = Random.value * 100f;
            if (r < 36f) return Weather.Clear;
            if (r < 68f) return Weather.Hazy;
            if (r < 86f) return Weather.Cloudy;
            if (r < 93f) return Weather.Overcast;
            if (r < 98f) return Weather.Rain;
            return Weather.Khamaseen;
        }
    }
}
