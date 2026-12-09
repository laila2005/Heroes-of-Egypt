using System.Collections.Generic;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using UnityEngine;

namespace HeroesOfEgypt.World
{
    /// <summary>
    /// Steers a Boat along a loop of points on the river (feluccas drifting by, jet cars cruising, the captain's tour).
    /// Hands over to a hero who takes the wheel, and slows down for boats ahead.
    /// </summary>
    [RequireComponent(typeof(Boat))]
    public class BoatAutopilot : MonoBehaviour
    {
        public Vector3[] route;
        public float cruise = 0.5f;            // throttle
        public bool loop = true;
        public int next;
        public System.Action onFinished;

        Boat _boat; DrivableCar _car;

        void Awake() { _boat = GetComponent<Boat>(); _car = GetComponent<DrivableCar>(); }

        void FixedUpdate()
        {
            if (route == null || route.Length == 0 || _car.Driver != null) return;
            var p = transform.position;
            var target = route[next]; target.y = p.y;
            var to = target - p;
            if (to.magnitude < 14f)
            {
                next++;
                if (next >= route.Length)
                {
                    if (loop) next = 0;
                    else { next = route.Length - 1; enabled = false; onFinished?.Invoke(); return; }
                }
            }
            var fwd = _car.Heading; fwd.y = 0f;
            float angle = Vector3.SignedAngle(fwd, to, Vector3.up);
            float steer = Mathf.Clamp(angle / 35f, -1f, 1f);
            float thr = cruise * Mathf.Lerp(1f, 0.45f, Mathf.Abs(steer));
            // give way to a boat right ahead
            foreach (var other in Boat.All)
            {
                if (!other || other == _boat) continue;
                var d = other.transform.position - p;
                if (d.magnitude < 16f && Vector3.Dot(d.normalized, fwd) > 0.8f) thr *= 0.3f;
            }
            _boat.Autopilot(thr, steer);
        }
    }
}
