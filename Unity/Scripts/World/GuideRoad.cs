using System.Collections.Generic;
using UnityEngine;

namespace HeroesOfEgypt.World
{
    /// <summary>
    /// A long road with no NavMesh - the Cairo-Ismailia Desert Road - that the objective guide (and the test autopilot)
    /// follows lane by lane, instead of a straight line across the sand and into the median where the road bends.
    /// Egypt drives on the right: towards Ismailia the route keeps right of the median, coming back the other side, and
    /// it crosses the concrete median only at its U-turn openings. Along the next few hundred metres the route moves
    /// across its carriageway round whatever stands in the lane (a stalled car, a lane closure), the way a driver would.
    /// </summary>
    public class GuideRoad : MonoBehaviour
    {
        [Tooltip("The centre line (the median), world space, in order.")]
        public Vector3[] points;
        [Tooltip("U-turn openings in the median: metres along the road.")]
        public float[] openings = new float[0];
        [Tooltip("Half the road's width: the median to the outer edge.")]
        public float halfWidth = 12f;
        [Tooltip("The lane a route keeps to when it is clear: metres from the median.")]
        public float lane = 7.5f;
        [Tooltip("How far beside the road a start or a goal may be (a fuel station, a car in the sand).")]
        public float reach = 90f;

        const float Step = 20f;          // a route corner every 20 m along the checked stretch
        const float Checked = 600f;      // how far ahead the lane is checked for obstacles

        static readonly List<GuideRoad> All = new List<GuideRoad>();
        static readonly Collider[] Hits = new Collider[24];
        static readonly List<float> Lanes = new List<float>();
        static readonly float[] Margins = { 1.9f, 1.4f };                    // half the clear width wanted: roomy, else just enough
        float[] _s;

        void OnEnable() { if (!All.Contains(this)) All.Add(this); _s = null; }
        void OnDisable() => All.Remove(this);

        /// <summary>A route along a guide road from 'from' to 'goal' (both near it): its corners into 'into' (cleared first),
        /// 'end' where it is meant to stop - just behind the goal when the goal stands on the road (a car pulls up behind a
        /// broken-down microbus), else the goal. False: no guide road there, or the trip is too short to need one.</summary>
        public static bool TryRoute(Vector3 from, Vector3 goal, bool driving, List<Vector3> into, out Vector3 end)
        {
            end = goal;
            foreach (var r in All)
                if (r && r.points != null && r.points.Length > 1 && r.Build(from, goal, driving, into, out end)) return true;
            return false;
        }

        bool Build(Vector3 from, Vector3 goal, bool driving, List<Vector3> into, out Vector3 end)
        {
            end = goal;
            if (!Project(from, out float sF, out float oF) || !Project(goal, out float sG, out float oG)) return false;
            if (Mathf.Abs(oF) > reach || Mathf.Abs(oG) > reach) return false;
            float dir = Mathf.Sign(sG - sF);
            float side = Mathf.Abs(oF) < 1f ? dir : Mathf.Sign(oF);              // the carriageway we are on (+1: towards the end)
            float goalSide = Mathf.Abs(oG) < 1f ? dir : Mathf.Sign(oG);
            if (Mathf.Abs(sG - sF) < 40f && goalSide == side) return false;    // close by on this side: straight there
            into.Clear();
            into.Add(from);
            float cur = sF, prev = Mathf.Clamp(Mathf.Abs(oF), 3f, 9f), budget = Checked;

            // on the carriageway for the other direction: on to the next opening and turn there
            if (side != dir)
            {
                float o = NextOpening(cur, side, -14f);                         // still inside the opening (40 m wide): turn here
                if (!float.IsNaN(o))
                {
                    prev = Leg(into, cur, o, side, prev, ref budget);
                    cur = UTurn(into, o, side, prev, cur); side = dir;
                }
            }
            // the goal on the far side of the median: past it to the next opening, turn, come back
            if (goalSide != side && side == dir)
            {
                float o = NextOpening(sG, side, 5f);
                if (!float.IsNaN(o) && Mathf.Abs(o - sG) < 4000f)
                {
                    prev = Leg(into, cur, o, side, prev, ref budget);
                    cur = UTurn(into, o, side, prev, cur); side = -side;
                }
            }
            // the last stretch: to just short of the goal; off the road (the fuel station), on to the goal itself
            float travel = Mathf.Sign(sG - cur);
            float stop = sG - travel * (driving ? 9f : 2f);
            prev = Leg(into, cur, stop, side, prev, ref budget);
            var last = At(stop, side * prev, out _);
            into.Add(last);
            if (!driving || Mathf.Abs(oG) > halfWidth) { into.Add(goal); end = goal; }
            else end = last;
            return into.Count > 1;
        }

        /// <summary>Corners along one carriageway from sA to sB. Over the checked stretch: fixed points every 20 m along the
        /// road (so the route does not shimmer as the car moves), each on a clear line through the lane. Beyond it: the
        /// road's own bends, at the lane it got to. Returns the distance from the median it ended at.</summary>
        float Leg(List<Vector3> into, float sA, float sB, float side, float prev, ref float budget)
        {
            float dir = Mathf.Sign(sB - sA);
            if (Mathf.Abs(sB - sA) < 1f) return prev;
            float s = dir > 0f ? Mathf.Ceil((sA + 12f) / Step) * Step : Mathf.Floor((sA - 12f) / Step) * Step;
            while ((sB - s) * dir > 6f && budget > 0f)
            {
                prev = Mathf.Abs(Pick(s, side, prev, dir, out var q));
                into.Add(q);
                s += dir * Step; budget -= Step;
            }
            if ((sB - s) * dir > 6f)
            {
                Prepare();
                if (dir > 0f) { for (int i = 0; i < points.Length; i++) if (_s[i] > s && _s[i] < sB - 6f) into.Add(At(_s[i], side * prev, out _)); }
                else { for (int i = points.Length - 1; i >= 0; i--) if (_s[i] < s && _s[i] > sB + 6f) into.Add(At(_s[i], side * prev, out _)); }
            }
            return prev;
        }

        /// <summary>Through the opening at 'o' in a wide arc, from the 'side' carriageway onto the other one. 'car': where
        /// along the road the car is now - already in the opening, the turn goes on from there, not from behind it.
        /// Returns where along the road the turn ends.</summary>
        float UTurn(List<Vector3> into, float o, float side, float prev, float car)
        {
            float m = Mathf.Max(prev, 6f);
            float sIn = o - side * 4f, sX = o + side * 5f;
            if ((car - o) * side > -2f) sX = car + side * 3f;                 // in the opening already: across right here
            if ((sIn - car) * side > 3f) into.Add(At(sIn, side * m, out _));
            into.Add(At(sX, side * 1.2f, out _));
            into.Add(At(sX, -side * 1.2f, out _));
            float sOut = sX - side * 9f;
            into.Add(At(sOut, -side * m, out _));
            return sOut;
        }

        /// <summary>The nearest opening more than 'margin' metres ahead of 's' for traffic going 'travel' (+1: towards the end).</summary>
        float NextOpening(float s, float travel, float margin)
        {
            float best = float.NaN, bd = float.MaxValue;
            if (openings != null)
                foreach (var o in openings)
                {
                    float ahead = (o - s) * travel;
                    if (ahead > margin && ahead < bd) { bd = ahead; best = o; }
                }
            return best;
        }

        /// <summary>A clear line through the lane at 's': the free distance from the median closest to the last one (no
        /// needless lane changes), then to the usual lane. Returns the signed offset; 'at' is the point.</summary>
        float Pick(float s, float side, float prev, float travel, out Vector3 at)
        {
            Lanes.Clear();
            for (float m = 2f; m <= halfWidth - 1.55f; m += 0.6f) Lanes.Add(m);
            float p = prev, ln = lane;
            Lanes.Sort((x, y) => (Mathf.Abs(x - p) + 0.35f * Mathf.Abs(x - ln)).CompareTo(Mathf.Abs(y - p) + 0.35f * Mathf.Abs(y - ln)));
            foreach (float half in Margins)
                foreach (var m in Lanes)
                {
                    var q = At(s, side * m, out var d);
                    if (Free(q, d * travel, half)) { at = q; return side * m; }
                }
            at = At(s, side * p, out _);
            return side * p;
        }

        /// <summary>Is the lane clear from 10 m behind this point to 35 m ahead of it ('ahead': the way we drive), 'half'
        /// metres either side? What stands still counts (a stalled car, a barrier); what moves on its own Rigidbody (the
        /// heroes' own vehicle) and people do not, nor the road and the desert themselves.</summary>
        static bool Free(Vector3 at, Vector3 ahead, float half)
        {
            int n = Physics.OverlapBoxNonAlloc(at + ahead * 12.5f + Vector3.up * 0.95f, new Vector3(half, 0.6f, 22.5f), Hits,
                                               Quaternion.LookRotation(ahead), ~0, QueryTriggerInteraction.Ignore);
            for (int i = 0; i < n; i++)
            {
                var h = Hits[i];
                if (h.attachedRigidbody != null || h is CharacterController) continue;
                var b = h.bounds.size;
                if (b.x > 60f || b.z > 60f) continue;
                return false;
            }
            return true;
        }

        // ---------------- the centre line ----------------

        void Prepare()
        {
            if (_s != null && _s.Length == points.Length) return;
            _s = new float[points.Length];
            for (int i = 1; i < points.Length; i++) _s[i] = _s[i - 1] + Flat(points[i] - points[i - 1]).magnitude;
        }

        static Vector3 Flat(Vector3 v) { v.y = 0f; return v; }

        /// <summary>Where 'p' is: metres along the road, and metres right of the median looking towards the road's end.</summary>
        bool Project(Vector3 p, out float s, out float off)
        {
            Prepare();
            s = 0f; off = 0f;
            float best = float.MaxValue;
            for (int i = 0; i + 1 < points.Length; i++)
            {
                var a = points[i];
                var ab = Flat(points[i + 1] - a);
                float L2 = ab.sqrMagnitude;
                if (L2 < 1e-4f) continue;
                var ap = Flat(p - a);
                float t = Mathf.Clamp01(Vector3.Dot(ap, ab) / L2);
                float d2 = (ap - ab * t).sqrMagnitude;
                if (d2 >= best) continue;
                best = d2;
                float L = Mathf.Sqrt(L2);
                var dir = ab / L;
                s = _s[i] + t * L;
                off = Vector3.Dot(ap, new Vector3(dir.z, 0f, -dir.x));
            }
            return best < float.MaxValue;
        }

        /// <summary>The point 's' metres along the road and 'off' metres right of the median, and the road's direction there.</summary>
        Vector3 At(float s, float off, out Vector3 dir)
        {
            Prepare();
            int lo = 0, hi = points.Length - 1;
            s = Mathf.Clamp(s, 0f, _s[hi]);
            while (hi - lo > 1) { int mid = (lo + hi) / 2; if (_s[mid] <= s) lo = mid; else hi = mid; }
            var ab = Flat(points[hi] - points[lo]);
            float L = ab.magnitude;
            dir = L > 1e-3f ? ab / L : Vector3.forward;
            var c = points[lo] + ab * (L > 1e-3f ? (s - _s[lo]) / L : 0f);
            c.y = Mathf.Lerp(points[lo].y, points[hi].y, L > 1e-3f ? (s - _s[lo]) / L : 0f);
            return c + new Vector3(dir.z, 0f, -dir.x) * off;
        }
    }
}
