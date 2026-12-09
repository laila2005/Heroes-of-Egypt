using System.Collections.Generic;
using UnityEngine;
using UnityEngine.AI;
using UnityEngine.Rendering;

namespace HeroesOfEgypt.UI
{
    /// <summary>
    /// World-space wayfinding for the current objective, the way open-world games guide you, kept quiet:
    ///  - a route trail on the ground: gold chevrons flowing toward the goal along the walkable streets (NavMesh path),
    ///    only the next few dozen metres, fading in and out (longer and wider while driving);
    ///  - at the goal: a soft pulsing ring on the ground (close up) and a thin light pillar you can see over the roofs
    ///    (far away), so the marker never "disappears" when you arrive.
    /// One trail per hero (split screen), one goal beacon. GameHud calls Track() for each hero every frame.
    /// GameSettings.Guidance: Full = all of it, Markers = ring + screen marker only, Off = nothing.
    /// </summary>
    public class ObjectiveGuide : MonoBehaviour
    {
        public static ObjectiveGuide Instance { get; private set; }

        class Trail
        {
            public LineRenderer line, under;
            public float next;
            public int frame;
            public Transform target;
            public bool driving;
            public float alpha, tail = 0.9f, head = 0.08f;
            public bool ok;
            public readonly Gradient grad = new Gradient();
        }

        static readonly GradientColorKey[] White = { new GradientColorKey(Color.white, 0f), new GradientColorKey(Color.white, 1f) };

        readonly Dictionary<Transform, Trail> _trails = new Dictionary<Transform, Trail>();
        readonly List<Vector3> _pts = new List<Vector3>();
        NavMeshPath _path;
        Material _trailMat, _underMat, _ringMat, _pillarMat;
        Transform _ring, _pillar;
        Transform _goal;
        int _goalFrame;
        float _goalNear = float.MaxValue;
        Color _gold = new Color(1f, 0.8f, 0.36f);

        /// <summary>Is a route trail on the ground right now (for the "follow the arrows" tip)?</summary>
        public static bool TrailVisible { get; private set; }

        public static bool TrailOn => GameSettings.Guidance == GameSettings.GuidanceMode.Full;

        /// <summary>Route costs for a vehicle: the street (the "road" area) is cheap and the pavement very dear, so a
        /// driving route keeps to the roads (a pavement only for the last metres to a door, or where no road goes)
        /// instead of cutting along pavements and through gaps between buildings a car cannot pass.</summary>
        public static NavMeshQueryFilter DrivingFilter
        {
            get
            {
                var f = new NavMeshQueryFilter { agentTypeID = 0, areaMask = NavMesh.AllAreas };
                f.SetAreaCost(0, 40f);
                f.SetAreaCost(AI.Pedestrian.RoadArea, 1f);
                return f;
            }
        }

        static readonly Vector3[] OneCorner = new Vector3[1];
        static NavMeshPath _probePath;

        /// <summary>Where a route from 'from' to 'to' should start: the nearest NavMesh point that is CONNECTED to the goal.
        /// Right next to a building the nearest point can be on an island inside its hollow shell (cut off from the
        /// street): a route from there leads into the wall. Then nearby points (3-9 m round) are tried and the one whose
        /// route gets closest to the goal wins. 'goal' is the NavMesh point near 'to'. False: nowhere near the NavMesh.</summary>
        static int _carAgent = int.MinValue;

        /// <summary>The "Car" agent type (its NavMesh only covers streets a car fits through), or 0 when the project or the
        /// scene has none.</summary>
        public static int CarAgent
        {
            get
            {
                if (_carAgent != int.MinValue) return _carAgent;
                _carAgent = 0;
                for (int i = 0; i < NavMesh.GetSettingsCount(); i++)
                {
                    int id = NavMesh.GetSettingsByIndex(i).agentTypeID;
                    if (id != 0 && NavMesh.GetSettingsNameFromID(id) == "Car") { _carAgent = id; break; }
                }
                return _carAgent;
            }
        }

        /// <summary>Driving on the car NavMesh: roads cheap, anything else (a square, a forecourt) dear.</summary>
        public static NavMeshQueryFilter CarFilter
        {
            get
            {
                var f = new NavMeshQueryFilter { agentTypeID = CarAgent, areaMask = NavMesh.AllAreas };
                f.SetAreaCost(0, 40f);
                f.SetAreaCost(AI.Pedestrian.RoadArea, 1f);
                return f;
            }
        }

        static NavMeshPath _walkPath;

        /// <summary>Where a car stops for this goal: on the car NavMesh right by it, or else the last point a car can reach
        /// along the walking route to it (the end of the street before the alley to a door).</summary>
        static bool ParkingPoint(Vector3 from, Vector3 goal, NavMeshQueryFilter car, out Vector3 park)
        {
            park = goal;
            if (NavMesh.SamplePosition(goal, out var g, 6f, car)) { park = g.position; return true; }
            if (_walkPath == null) _walkPath = new NavMeshPath();
            var walk = WalkingFilter;
            if (NavMesh.SamplePosition(goal, out var gw, 10f, walk) && NavMesh.SamplePosition(from, out var fw, 8f, walk)
                && NavMesh.CalculatePath(fw.position, gw.position, walk, _walkPath) && _walkPath.corners.Length > 1)
            {
                var c = _walkPath.corners;
                for (int i = c.Length - 1; i > 0; i--)
                {
                    float L = Vector3.Distance(c[i - 1], c[i]);
                    for (float t = 0f; t <= L; t += 2f)
                    {
                        var p = Vector3.Lerp(c[i], c[i - 1], L > 0f ? t / L : 0f);
                        if (NavMesh.SamplePosition(p, out var h, 2.5f, car)) { park = h.position; return true; }
                    }
                }
            }
            if (NavMesh.SamplePosition(goal, out var far, 45f, car)) { park = far.position; return true; }
            return false;
        }

        /// <summary>The route the guide shows and the test autopilot follows. Driving: on the car NavMesh to where the car
        /// stops for the goal (falls back to the walking NavMesh with road costs where there is no car NavMesh). Walking:
        /// on foot to the goal. 'end' is where the route is meant to finish.</summary>
        public static bool Route(Vector3 from, Vector3 goal, bool driving, NavMeshPath path, out Vector3 end)
        {
            end = goal;
            if (driving && CarAgent != 0)
            {
                var cf = CarFilter;
                if (ParkingPoint(from, goal, cf, out var park) && ConnectedStart(from, park, cf, 8f, out var cs)
                    && NavMesh.CalculatePath(cs, park, cf, path) && path.status != NavMeshPathStatus.PathInvalid && path.corners.Length > 1)
                { end = park; _routeFilter = cf; return true; }
            }
            var filter = driving ? DrivingFilter : WalkingFilter;
            _routeFilter = filter;
            if (!NavMesh.SamplePosition(goal, out var g, driving ? 12f : 10f, filter)) return false;
            end = g.position;
            return ConnectedStart(from, g.position, filter, driving ? 8f : 3f, out var s)
                && NavMesh.CalculatePath(s, g.position, filter, path) && path.status != NavMeshPathStatus.PathInvalid && path.corners.Length > 1;
        }

        static NavMeshQueryFilter _routeFilter;
        static NavMeshPath _legPath;
        /// <summary>The last route came from a guide road's lanes (already wide and clear: not moved out at the bends).</summary>
        public static bool LastRouteOnRoad { get; private set; }
        static readonly System.Collections.Generic.List<Vector3> _chain = new System.Collections.Generic.List<Vector3>();

        /// <summary>The route as corners, the whole way. One NavMesh search only looks so far (about a kilometre of these
        /// streets), so a longer trip - Downtown to Al-Hussein University Hospital, 2.7 km - comes back partial although the
        /// streets do join. Then the search goes on from where it stopped, leg after leg. 'complete': it reaches 'end'.</summary>
        public static bool Route(Vector3 from, Vector3 goal, bool driving, NavMeshPath path, out Vector3 end, out Vector3[] corners, out bool complete)
        {
            corners = null; complete = false; LastRouteOnRoad = false;
            if (!Route(from, goal, driving, path, out end))
            {
                // no NavMesh out here (the Cairo-Ismailia Desert Road): along the road's lanes instead
                if (!World.GuideRoad.TryRoute(from, goal, driving, _chain, out end)) return false;
                corners = _chain.ToArray(); complete = true; LastRouteOnRoad = true;
                return true;
            }
            corners = path.corners;
            complete = path.status == NavMeshPathStatus.PathComplete;
            if (complete) return true;
            if (_legPath == null) _legPath = new NavMeshPath();
            _chain.Clear(); _chain.AddRange(corners);
            for (int leg = 0; leg < 8; leg++)
            {
                var last = _chain[_chain.Count - 1];
                float left = Vector3.Distance(last, end);
                if (left < 3f) { complete = true; break; }
                if (!NavMesh.CalculatePath(last, end, _routeFilter, _legPath) || _legPath.corners.Length < 2) break;
                var c = _legPath.corners;
                if (Vector3.Distance(c[c.Length - 1], end) > left - 5f) break;     // no headway: really cut off here
                for (int i = 1; i < c.Length; i++) _chain.Add(c[i]);
                if (_legPath.status == NavMeshPathStatus.PathComplete) { complete = true; break; }
            }
            corners = _chain.ToArray();
            return true;
        }

        public static bool ConnectedStart(Vector3 from, Vector3 goal, NavMeshQueryFilter filter, float radius, out Vector3 start)
        {
            start = from;
            if (_probePath == null) _probePath = new NavMeshPath();
            float Score(Vector3 p)
            {
                if (!NavMesh.CalculatePath(p, goal, filter, _probePath) || _probePath.corners.Length == 0) return float.MaxValue;
                if (_probePath.status == NavMeshPathStatus.PathComplete) return 0f;
                var stop = _probePath.corners[_probePath.corners.Length - 1];
                if (Vector3.Distance(stop, p) > 150f) return 0f;                  // out in the streets: only the search ran out
                return Vector3.Distance(stop, goal);
            }
            bool any = false; float best = float.MaxValue;
            if (NavMesh.SamplePosition(from, out var h0, radius, filter))
            {
                any = true; start = h0.position; best = Score(h0.position);
                if (best < 25f) return true;                                   // the usual case: connected
            }
            for (float r = 3f; r <= 9f; r += 3f)
                for (int k = 0; k < 8; k++)
                {
                    var q = from + Quaternion.Euler(0f, k * 45f, 0f) * Vector3.forward * r;
                    if (!NavMesh.SamplePosition(q, out var h, 2.5f, filter)) continue;
                    float sc = Score(h.position) + Vector3.Distance(h.position, from) * 0.5f;
                    if (sc < best) { best = sc; start = h.position; any = true; }
                    if (best < 25f) return true;
                }
            return any;
        }

        /// <summary>The walking route filter (every area, default costs).</summary>
        public static NavMeshQueryFilter WalkingFilter => new NavMeshQueryFilter { agentTypeID = 0, areaMask = NavMesh.AllAreas };

        /// <summary>A driving route takes corners wide: the walking route hugs the inside of every turn (right past the
        /// building on the corner), so each bend is moved up to 'offset' metres out, as far as the road allows.</summary>
        public static Vector3[] WideCorners(Vector3[] c, float offset = 3.5f)
        {
            if (c == null || c.Length < 3) return c;
            var o = (Vector3[])c.Clone();
            for (int i = 1; i < c.Length - 1; i++)
            {
                var a = c[i - 1] - c[i]; a.y = 0f;
                var b = c[i + 1] - c[i]; b.y = 0f;
                if (a.sqrMagnitude < 0.01f || b.sqrMagnitude < 0.01f) continue;
                var inside = a.normalized + b.normalized;                      // points into the inside of the bend
                if (inside.sqrMagnitude < 0.01f) continue;                    // straight on
                var outward = -inside.normalized;
                float off = Mathf.Min(offset, a.magnitude * 0.45f, b.magnitude * 0.45f);
                // only as far out as the drivable surface goes (a NavMesh ray stops at its edge)
                bool wall = CarAgent != 0
                    ? NavMesh.Raycast(c[i], c[i] + outward * (off + 1.5f), out var hit, CarFilter)
                    : NavMesh.Raycast(c[i], c[i] + outward * (off + 1.5f), out hit, NavMesh.AllAreas);
                if (wall)
                    off = Mathf.Max(0f, Mathf.Min(off, hit.distance - 1.5f));
                o[i] = c[i] + outward * off;
            }
            return o;
        }
        public static bool BeaconOn => GameSettings.Guidance != GameSettings.GuidanceMode.Off;

        void Awake()
        {
            Instance = this;
            _path = new NavMeshPath();
            _trailMat = MakeMat("Guide trail (runtime)", ChevronTexture(), false);
            _underMat = MakeMat("Guide trail shadow (runtime)", BandTexture(), false);
            _underMat.SetColor("_BaseColor", new Color(0.02f, 0.03f, 0.05f, 0.62f));
            _underMat.renderQueue = _trailMat.renderQueue - 1;                        // the dark band first, chevrons on top
            _ringMat = MakeMat("Guide ring (runtime)", RingTexture(), false);
            _pillarMat = MakeMat("Guide pillar (runtime)", PillarTexture(), true);
            _ring = MakeQuad("Objective ring", _ringMat);
            _pillar = MakePillar(_pillarMat);
        }

        void OnDestroy()
        {
            if (Instance == this) Instance = null;
            foreach (var t in _trails.Values) if (t.line) Destroy(t.line.gameObject);   // the band is its child
            if (_ring) Destroy(_ring.gameObject);
            if (_pillar) Destroy(_pillar.gameObject);
        }

        /// <summary>This hero follows that goal this frame (null = nothing to follow).</summary>
        public void Track(Transform hero, Transform target, bool driving, Color accent)
        {
            if (!hero) return;
            _gold = accent;
            if (!_trails.TryGetValue(hero, out var t))
            {
                var go = new GameObject("Guide trail (" + hero.name + ")");
                go.transform.rotation = Quaternion.Euler(-90f, 0f, 0f);            // the ribbon lies flat, facing up
                var lr = go.AddComponent<LineRenderer>();
                lr.alignment = LineAlignment.TransformZ;
                lr.textureMode = LineTextureMode.Tile;
                lr.numCapVertices = 0; lr.numCornerVertices = 2;
                lr.shadowCastingMode = ShadowCastingMode.Off; lr.receiveShadows = false;
                lr.sharedMaterial = _trailMat;
                lr.useWorldSpace = true;
                lr.positionCount = 0;
                // a soft dark band under the chevrons: contrast on sunny pavement and dark asphalt alike
                var ugo = new GameObject("Shadow band"); ugo.transform.SetParent(go.transform, false);
                var ul = ugo.AddComponent<LineRenderer>();
                ul.alignment = LineAlignment.TransformZ; ul.textureMode = LineTextureMode.Stretch;
                ul.numCapVertices = 0; ul.numCornerVertices = 2; ul.useWorldSpace = true;
                ul.shadowCastingMode = ShadowCastingMode.Off; ul.receiveShadows = false;
                ul.sharedMaterial = _underMat; ul.positionCount = 0;
                t = new Trail { line = lr, under = ul };
                _trails[hero] = t;
            }
            t.frame = Time.frameCount;
            if (t.target != target || t.driving != driving) { t.target = target; t.driving = driving; t.next = 0f; t.ok = false; }
            if (target)
            {
                _goal = target; _goalFrame = Time.frameCount;
                _goalNear = Mathf.Min(_goalNear, Vector3.Distance(hero.position, target.position));
            }
            float dist = target ? Vector3.Distance(hero.position, target.position) : 0f;
            bool want = target && TrailOn && dist > 7f;
            if (want && Time.unscaledTime >= t.next)
            {
                t.next = Time.unscaledTime + 0.3f;
                t.ok = BuildTrail(t, hero.position, target.position, driving);
            }
            want &= t.ok;                                                         // no route found: fade the old one out
            t.alpha = Mathf.MoveTowards(t.alpha, want && t.line.positionCount > 1 ? 1f : 0f, Time.unscaledDeltaTime * 3f);
        }

        bool BuildTrail(Trail t, Vector3 from, Vector3 to, bool driving)
        {
            if (!Route(from, to, driving, _path, out var end, out var raw, out bool complete)) return false;
            var c = driving && !LastRouteOnRoad ? WideCorners(raw) : raw;
            if (c == null || c.Length < 2) return false;
            // a route that stops short of where it should end (another district, the campus 50 km away) leads to a dead end
            if (!complete && Vector3.Distance(c[c.Length - 1], end) > 25f) return false;
            float maxLen = driving ? 130f : 45f, step = driving ? 1.6f : 0.75f, skip = driving ? 5f : 1.4f;
            _pts.Clear();
            float walked = 0f, nextAt = skip;
            for (int i = 1; i < c.Length && walked < maxLen + skip; i++)
            {
                var a = c[i - 1]; var b = c[i];
                float L = Vector3.Distance(a, b);
                while (nextAt <= walked + L && nextAt <= maxLen + skip)
                {
                    var p = Vector3.Lerp(a, b, (nextAt - walked) / Mathf.Max(L, 1e-4f));
                    _pts.Add(OnGround(p));
                    nextAt += step;
                }
                walked += L;
            }
            if (_pts.Count < 2) return false;
            var lr = t.line;
            lr.positionCount = _pts.Count;
            for (int i = 0; i < _pts.Count; i++) lr.SetPosition(i, _pts[i]);
            t.under.positionCount = _pts.Count;
            for (int i = 0; i < _pts.Count; i++) t.under.SetPosition(i, _pts[i] - Vector3.up * 0.01f);
            float w = driving ? 2.6f : 0.95f;
            lr.widthMultiplier = w;
            t.under.widthMultiplier = w * 1.3f;
            lr.textureScale = new Vector2(1f / (w * 1.25f), 1f);
            t.tail = walked <= maxLen + skip ? 0.9f : 0.6f;                   // fade out early when the route goes on
            float len = Mathf.Max(1f, (_pts.Count - 1) * step);
            t.head = Mathf.Clamp(2.5f / len, 0.02f, 0.3f);                      // a short fade-in just ahead of your feet
            return true;
        }

        /// <summary>A point of the path just above the street (not on a car roof or a person).</summary>
        static Vector3 OnGround(Vector3 navPoint)
        {
            // never below the surface people walk on: the walkable mesh can sit on a raised pavement while a ray finds
            // the road under it
            float y = navPoint.y;
            if (Physics.Raycast(navPoint + Vector3.up * 1.2f, Vector3.down, out var hit, 2.6f, ~0, QueryTriggerInteraction.Ignore)
                && Mathf.Abs(hit.point.y - navPoint.y) < 0.6f)
                y = Mathf.Max(y, hit.point.y);
            return new Vector3(navPoint.x, y + 0.1f, navPoint.z);
        }

        /// <summary>Test aid: the first hero's trail (points, first point height, alpha).</summary>
        public string DebugLine()
        {
            foreach (var kv in _trails)
            {
                var t = kv.Value;
                var p0 = t.line.positionCount > 0 ? t.line.GetPosition(0) : Vector3.zero;
                return $"trail {t.line.positionCount} pts, y0 {p0.y:0.00}, alpha {t.alpha:0.00}, on {t.line.enabled}, target {(t.target ? t.target.name : "-")}";
            }
            return "no trail";
        }

        void LateUpdate()
        {
            // trails of heroes nobody tracked this frame fade out
            bool anyTrail = false;
            foreach (var kv in _trails)
            {
                var t = kv.Value;
                if (!kv.Key || t.frame != Time.frameCount) t.alpha = Mathf.MoveTowards(t.alpha, 0f, Time.unscaledDeltaTime * 3f);
                bool show = t.alpha > 0.01f;
                anyTrail |= t.alpha > 0.6f;
                if (t.line.enabled != show) { t.line.enabled = show; t.under.enabled = show; }
                if (show)
                {
                    t.grad.SetKeys(White, new[] { new GradientAlphaKey(0f, 0f), new GradientAlphaKey(t.alpha, t.head), new GradientAlphaKey(t.alpha, Mathf.Max(t.tail, t.head + 0.05f)), new GradientAlphaKey(0f, 1f) });
                    t.line.colorGradient = t.grad;
                    t.under.colorGradient = t.grad;
                }
            }
            TrailVisible = anyTrail;
            { var c = Color.Lerp(_gold, Color.white, 0.35f); c.a = 1f; _trailMat.SetColor("_BaseColor", c); }
            _trailMat.SetTextureOffset("_BaseMap", new Vector2(-Time.time * 0.8f, 0f));      // chevrons flow toward the goal

            // the goal beacon
            bool goal = _goal && _goalFrame >= Time.frameCount - 1 && BeaconOn;
            float near = _goalNear; _goalNear = float.MaxValue;
            if (!goal) { SetActive(_ring, false); SetActive(_pillar, false); return; }
            var gp = _goal.position;
            Vector3 ground = gp;
            if (Physics.Raycast(gp + Vector3.up * 1.0f, Vector3.down, out var hit, 4f, ~0, QueryTriggerInteraction.Ignore)) ground = hit.point;
            // ring: close up (under 70 m), gently breathing
            float ringA = 1f - Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(45f, 70f, near));
            SetActive(_ring, ringA > 0.01f);
            if (ringA > 0.01f)
            {
                float pulse = 1f + 0.08f * Mathf.Sin(Time.time * 3f);
                _ring.position = ground + Vector3.up * 0.06f;
                _ring.localScale = new Vector3(2.6f * pulse, 2.6f * pulse, 1f);
                var rc = _gold; rc.a = 0.85f * ringA * (0.8f + 0.2f * Mathf.Sin(Time.time * 3f));
                _ringMat.SetColor("_BaseColor", rc);
            }
            // pillar: far away (over 30 m), thin and soft, gone up close
            float pillarA = Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(25f, 60f, near)) * (1f - Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(900f, 1600f, near)));
            if (!TrailOn) pillarA = 0f;
            SetActive(_pillar, pillarA > 0.01f);
            if (pillarA > 0.01f)
            {
                float width = Mathf.Lerp(0.5f, 3f, Mathf.InverseLerp(60f, 1200f, near));     // stays visible far away
                _pillar.position = ground + Vector3.up * 30f;
                _pillar.localScale = new Vector3(width, 30f, width);
                var pc = _gold; pc.a = 0.45f * pillarA;
                _pillarMat.SetColor("_BaseColor", pc);
            }
        }

        static void SetActive(Transform t, bool on) { if (t && t.gameObject.activeSelf != on) t.gameObject.SetActive(on); }

        // ---------- look ----------

        static Material MakeMat(string name, Texture2D tex, bool additive)
        {
            var sh = Shader.Find("Universal Render Pipeline/Particles/Unlit") ?? Shader.Find("Sprites/Default");
            var m = new Material(sh) { name = name, hideFlags = HideFlags.DontSave };
            m.SetTexture("_BaseMap", tex); m.mainTexture = tex;
            m.SetColor("_BaseColor", Color.white);
            m.SetFloat("_Surface", 1f);
            m.SetFloat("_Blend", additive ? 2f : 0f);
            m.SetFloat("_Cull", 0f);
            m.SetInt("_SrcBlend", (int)BlendMode.SrcAlpha);
            m.SetInt("_DstBlend", (int)(additive ? BlendMode.One : BlendMode.OneMinusSrcAlpha));
            m.SetInt("_ZWrite", 0);
            m.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
            m.renderQueue = (int)RenderQueue.Transparent + 5;
            return m;
        }

        static Transform MakeQuad(string name, Material m)
        {
            var go = GameObject.CreatePrimitive(PrimitiveType.Quad);
            go.name = name;
            Destroy(go.GetComponent<Collider>());
            go.transform.rotation = Quaternion.Euler(90f, 0f, 0f);
            var r = go.GetComponent<MeshRenderer>();
            r.sharedMaterial = m; r.shadowCastingMode = ShadowCastingMode.Off; r.receiveShadows = false;
            go.SetActive(false);
            return go.transform;
        }

        static Transform MakePillar(Material m)
        {
            var go = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
            go.name = "Objective light pillar";
            Destroy(go.GetComponent<Collider>());
            var r = go.GetComponent<MeshRenderer>();
            r.sharedMaterial = m; r.shadowCastingMode = ShadowCastingMode.Off; r.receiveShadows = false;
            go.layer = 0;
            go.SetActive(false);
            return go.transform;
        }

        static Texture2D NewTex(int w, int h, TextureWrapMode wrap)
        {
            return new Texture2D(w, h, TextureFormat.RGBA32, true) { wrapMode = wrap, filterMode = FilterMode.Trilinear, anisoLevel = 4, hideFlags = HideFlags.DontSave };
        }

        /// <summary>One bold chevron pointing along +U (the trail's direction): white fill (tinted by the material) with a
        /// thick dark outline so it reads on bright pavement in the sun as well as on dark asphalt at night.</summary>
        static Texture2D ChevronTexture()
        {
            const int S = 128;
            var tex = NewTex(S, S, TextureWrapMode.Repeat);
            tex.mipMapBias = -0.6f; tex.anisoLevel = 8;                                   // stays crisp at a low angle
            var px = new Color[S * S];
            float px1 = 2f / S;
            for (int y = 0; y < S; y++)
                for (int x = 0; x < S; x++)
                {
                    var p = new Vector2((x + 0.5f) / S * 2f - 1f, (y + 0.5f) / S * 2f - 1f);
                    float d = Mathf.Min(Segment(p, new Vector2(-0.42f, 0.66f), new Vector2(0.34f, 0f)),
                                        Segment(p, new Vector2(0.34f, 0f), new Vector2(-0.42f, -0.66f))) - 0.2f;
                    float fill = Mathf.Clamp01(0.5f - d / px1);
                    float edge = Mathf.Clamp01(0.5f - (d - 0.12f) / px1) * 0.85f;
                    float side = 1f - Mathf.SmoothStep(0.86f, 1f, Mathf.Abs(p.y));
                    float lum = fill;                                                       // white inside, black rim
                    px[y * S + x] = new Color(lum, lum, lum, Mathf.Max(fill, edge) * side);
                }
            tex.SetPixels(px); tex.Apply(true, true);
            return tex;
        }

        /// <summary>Across the ribbon: solid in the middle, soft at both edges.</summary>
        static Texture2D BandTexture()
        {
            const int W = 4, H = 64;
            var tex = NewTex(W, H, TextureWrapMode.Clamp);
            var px = new Color[W * H];
            for (int y = 0; y < H; y++)
            {
                float v = Mathf.Abs((y + 0.5f) / H * 2f - 1f);
                float a = 1f - Mathf.SmoothStep(0.45f, 1f, v);
                for (int x = 0; x < W; x++) px[y * W + x] = new Color(1f, 1f, 1f, a);
            }
            tex.SetPixels(px); tex.Apply(true, true);
            return tex;
        }

        static Texture2D RingTexture()
        {
            const int S = 128;
            var tex = NewTex(S, S, TextureWrapMode.Clamp);
            var px = new Color[S * S];
            for (int y = 0; y < S; y++)
                for (int x = 0; x < S; x++)
                {
                    var p = new Vector2((x + 0.5f) / S * 2f - 1f, (y + 0.5f) / S * 2f - 1f);
                    float r = p.magnitude, pxl = 2f / S;
                    float ring = Mathf.Clamp01(0.5f - (Mathf.Abs(r - 0.86f) - 0.05f) / pxl);
                    float inner = Mathf.Clamp01(0.5f - (Mathf.Abs(r - 0.62f) - 0.015f) / pxl) * 0.6f;
                    float fill = r < 0.86f ? 0.12f * (1f - r) : 0f;
                    // eight small notches on the ring, like a khatam
                    float ang = Mathf.Atan2(p.y, p.x);
                    float notch = Mathf.Abs(Mathf.Sin(ang * 4f)) < 0.08f && Mathf.Abs(r - 0.86f) < 0.1f ? 0.4f : 1f;
                    px[y * S + x] = new Color(1f, 1f, 1f, Mathf.Clamp01(Mathf.Max(ring * notch, inner) + fill));
                }
            tex.SetPixels(px); tex.Apply(true, true);
            return tex;
        }

        /// <summary>Bright at the foot, fading to nothing at the top (the cylinder's V runs bottom to top).</summary>
        static Texture2D PillarTexture()
        {
            const int W = 8, H = 128;
            var tex = NewTex(W, H, TextureWrapMode.Clamp);
            var px = new Color[W * H];
            for (int y = 0; y < H; y++)
            {
                float v = (y + 0.5f) / H;
                float a = Mathf.Pow(1f - v, 1.6f) * Mathf.SmoothStep(0f, 1f, v / 0.04f);
                for (int x = 0; x < W; x++) px[y * W + x] = new Color(1f, 1f, 1f, a);
            }
            tex.SetPixels(px); tex.Apply(true, true);
            return tex;
        }

        static float Segment(Vector2 p, Vector2 a, Vector2 b)
        {
            var pa = p - a; var ba = b - a;
            float h = Mathf.Clamp01(Vector2.Dot(pa, ba) / Vector2.Dot(ba, ba));
            return (pa - ba * h).magnitude;
        }
    }
}
