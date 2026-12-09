using UnityEngine;

namespace HeroesOfEgypt.World
{
    /// <summary>
    /// A car, microbus, tuk-tuk or scooter driving a loop through real streets (lane points made from OpenStreetMap
    /// roads by the scene builder, on the right-hand side as in Egypt). Speeds up and slows for turns, and brakes for
    /// anything in front of it: people, heroes, other cars. If it is stuck for a long time it squeezes past, Cairo style.
    /// </summary>
    public class TrafficCar : MonoBehaviour
    {
        public Vector3[] path;
        public int index;
        public float maxSpeed = 9f;
        [Tooltip("Turn the model if it drives backwards or sideways (degrees).")]
        public float modelYaw;
        public float length = 4.3f, width = 1.8f;
        [Tooltip("Height of the pivot above the wheels' contact with the road.")]
        public float groundOffset;
        public AudioClip horn;

        static readonly RaycastHit[] CastHits = new RaycastHit[16];
        float _speed, _stuck, _ghost, _hornCooldown, _pull, _pitch;
        Quaternion _yaw;
        Audio.VehicleAudio _sound;
        Collider[] _own;

        void Start()
        {
            _own = GetComponentsInChildren<Collider>();
            _sound = Audio.VehicleAudio.Attach(gameObject);          // engine loop and horn (a horn clip set here wins)
            _speed = maxSpeed * 0.5f;
            var f = transform.forward; f.y = 0f;
            _yaw = Quaternion.LookRotation(f.sqrMagnitude > 1e-4f ? f.normalized : Vector3.forward);
        }

        /// <summary>Direction the vehicle drives (its model may be turned by modelYaw).</summary>
        Vector3 Heading => _yaw * Quaternion.Euler(0f, -modelYaw, 0f) * Vector3.forward;

        void Update()
        {
            if (path == null || path.Length < 2) return;
            float dt = Time.deltaTime;
            var pos = transform.position;
            var target = path[index];
            var to = target - pos; to.y = 0f;
            if (to.magnitude < 2.2f) { index = (index + 1) % path.Length; return; }

            // an ambulance with its lights on coming up behind: pull over to the right and slow right down until it has
            // gone by (oncoming, it just slows) - the drive through rush-hour Cairo feels like a real emergency run
            bool yielding = false;
            var amb = SirenLights.NearestOn(pos, 32f);
            if (amb)
            {
                var rel = amb.transform.position - pos; rel.y = 0f;
                yielding = Vector3.Dot(rel, Heading) < 6f || rel.magnitude < 12f;        // behind or beside us, or oncoming close
            }
            _pull = Mathf.MoveTowards(_pull, yielding ? 1f : 0f, (yielding ? 0.9f : 0.5f) * dt);
            if (_pull > 0.001f)
            {
                var r = Vector3.Cross(Vector3.up, to.normalized);
                to += r * (_pull * 1.7f);                                                  // aim at the kerb side of the lane
            }
            var dir = to.normalized;

            // corner ahead: slow down for sharp turns
            var next = path[(index + 1) % path.Length] - target; next.y = 0f;
            float corner = next.sqrMagnitude > 0.01f ? Vector3.Angle(dir, next) : 0f;
            float cruise = Mathf.Lerp(maxSpeed, 3f, Mathf.InverseLerp(15f, 120f, corner) * Mathf.InverseLerp(25f, 6f, to.magnitude));

            // brake for anything in front
            bool blocked = false;
            if (_ghost <= 0f)
            {
                float look = 2.5f + _speed * 1.1f;
                var half = new Vector3(width * 0.45f, 0.5f, 0.2f);
                var start = pos + Vector3.up * 1.0f + Heading * (length * 0.5f + 0.4f);
                int n = Physics.BoxCastNonAlloc(start, half, Heading, CastHits, Quaternion.LookRotation(Heading), look, ~0, QueryTriggerInteraction.Ignore);
                for (int k = 0; k < n; k++)
                {
                    var h = CastHits[k];
                    if (IsOwn(h.collider) || h.collider.bounds.size.x > 60f || h.collider.bounds.size.z > 60f) continue;  // not ourselves, not the ground slab
                    blocked = true; break;
                }
            }
            else _ghost -= dt;

            if (blocked)
            {
                _stuck += dt;
                if (_stuck > 1.5f && _hornCooldown <= 0f && _sound) { _sound.Honk(); _hornCooldown = 4f + Random.value * 3f; }
                if (_stuck > 7f) { _ghost = 2.5f; _stuck = 0f; }
            }
            else _stuck = 0f;
            _hornCooldown -= dt;

            float want = blocked ? 0f : cruise;
            if (yielding) want = Mathf.Min(want, 1.2f);
            _speed = Mathf.MoveTowards(_speed, want, (want < _speed ? 9f : 2.5f) * dt);

            // steer: turn rate grows with speed, so it looks like driving and not sliding
            float turn = 30f + _speed * 10f;
            var wantRot = Quaternion.LookRotation(dir) * Quaternion.Euler(0f, modelYaw, 0f);
            _yaw = Quaternion.RotateTowards(_yaw, wantRot, turn * dt);
            pos += Heading * _speed * dt;

            // the road's height here: along the stretch from the last lane point to the next, so a car stays on a
            // flyover deck all the way up and down its ramps, and tilts nose-up / nose-down with them
            var prev = path[(index - 1 + path.Length) % path.Length];
            var seg = target - prev; float dyRoad = seg.y; seg.y = 0f;
            float segLen = seg.magnitude, along = 1f;
            if (segLen > 0.05f) { var rel = pos - prev; rel.y = 0f; along = Mathf.Clamp01(Vector3.Dot(rel, seg) / (segLen * segLen)); }
            float roadY = Mathf.Lerp(prev.y, target.y, along);
            pos.y = Mathf.MoveTowards(pos.y, roadY + groundOffset, (2f + _speed) * dt);
            float wantPitch = segLen > 0.5f ? -Mathf.Atan2(dyRoad, segLen) * Mathf.Rad2Deg : 0f;
            _pitch = Mathf.MoveTowards(_pitch, Mathf.Clamp(wantPitch, -12f, 12f), 10f * dt);
            var side = Vector3.Cross(Vector3.up, Heading);
            transform.rotation = side.sqrMagnitude > 1e-4f ? Quaternion.AngleAxis(_pitch, side.normalized) * _yaw : _yaw;
            transform.position = pos;
        }

        bool IsOwn(Collider c)
        {
            foreach (var o in _own) if (o == c) return true;
            return false;
        }
    }
}
