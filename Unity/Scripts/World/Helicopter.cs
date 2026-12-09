using HeroesOfEgypt.Players;
using UnityEngine;

namespace HeroesOfEgypt.World
{
    /// <summary>
    /// Arcade helicopter flight on top of a DrivableCar (which handles getting in and out, seats and the chase camera).
    /// Controls (from HeroController): forward/back = W/S or left stick, turn = A/D or left stick, climb = Space or right
    /// trigger, descend = Shift or left trigger. The rotor spools up for a couple of seconds before it can lift; it can only
    /// be left once landed; Interact in the air lands it automatically (Interact again or climbing cancels the landing, and it
    /// gives up by itself when something is in the way). Bumping into buildings just stops it (no crashes).
    /// </summary>
    [RequireComponent(typeof(DrivableCar))]
    public class Helicopter : MonoBehaviour
    {
        public float maxForward = 42f;       // m/s (~150 km/h)
        public float maxBack = 8f;
        public float acceleration = 9f;
        public float climbRate = 9f;
        public float yawRate = 75f;
        public float ceiling = 450f;         // metres above the ground
        public float tiltDegrees = 14f;
        public float spoolSeconds = 2.2f;
        public Transform mainRotor, tailRotor;
        public Vector3 mainAxis = Vector3.up, tailAxis = Vector3.right;

        DrivableCar _car;
        Rigidbody _rb;
        Collider[] _own;
        float _fwd, _vy, _yaw, _spool, _altitude, _bottom, _tiltX, _tiltZ;
        float _radius = 6f;
        bool _landed = true, _autoLand;
        float _landCheckAt, _landBest;
        static readonly RaycastHit[] Hits = new RaycastHit[16];

        public bool Landed => _landed;
        public float Altitude => _altitude;
        public float Spool => _spool;
        public float SpeedKmh => Mathf.Abs(_fwd) * 3.6f;
        public bool AutoLanding => _autoLand;
        /// <summary>The last automatic landing gave up because something was in the way (cleared by the next AutoLand).</summary>
        public bool LandingAborted { get; private set; }

        /// <summary>Interact in the air: bring it down gently, then the pilot can get out.</summary>
        public void AutoLand()
        {
            if (_landed || _autoLand) return;
            _autoLand = true; LandingAborted = false;
            _landBest = _altitude; _landCheckAt = Time.time + 1.6f;
            Story.StoryEvents.Toast("Landing... press E again or climb (Space) to cancel");
        }

        /// <summary>Stop an automatic landing: the pilot has the controls again.</summary>
        public void CancelAutoLand(string why = null)
        {
            if (!_autoLand) return;
            _autoLand = false;
            if (!string.IsNullOrEmpty(why)) Story.StoryEvents.Toast(why);
        }

        /// <summary>Wind pushing the helicopter while it flies (m/s, horizontal): a level's gusts near a landing zone.</summary>
        [System.NonSerialized] public Vector3 wind;

        /// <summary>Turn to face a point (test aid, cutscenes).</summary>
        public void FaceTowards(Vector3 point)
        {
            var d = point - transform.position; d.y = 0f;
            if (d.sqrMagnitude > 0.01f) _yaw = Quaternion.LookRotation(d).eulerAngles.y;
        }

        /// <summary>Hover at a point, engine running (test aid).</summary>
        public void PlaceInAir(Vector3 position)
        {
            _fwd = 0f; _vy = 0f; _landed = false; _autoLand = false; _spool = 1f;
            if (_rb) _rb.position = position;
            transform.position = position;
        }

        /// <summary>Back on its pad, engine off (a level starting again).</summary>
        public void ResetTo(Vector3 position, Quaternion rotation)
        {
            _fwd = 0f; _vy = 0f; _spool = 0f; _landed = true; _autoLand = false; _altitude = 0f; _tiltX = 0f; _tiltZ = 0f;
            wind = Vector3.zero;
            _yaw = rotation.eulerAngles.y - (_car ? _car.modelYaw : 0f);
            if (_rb) { _rb.position = position; _rb.rotation = rotation; }
            transform.SetPositionAndRotation(position, rotation);
        }

        void Awake()
        {
            _car = GetComponent<DrivableCar>();
            if (!TryGetComponent(out _rb)) { _rb = gameObject.AddComponent<Rigidbody>(); _rb.isKinematic = true; _rb.interpolation = RigidbodyInterpolation.Interpolate; }   // DrivableCar may wake up after us
            _own = GetComponentsInChildren<Collider>();
            _yaw = transform.eulerAngles.y - _car.modelYaw;
            // the lowest point of the model (skids) below the pivot, and a radius for the swept collision test
            var b = new Bounds(transform.position, Vector3.zero);
            foreach (var r in GetComponentsInChildren<Renderer>()) b.Encapsulate(r.bounds);
            _bottom = transform.position.y - b.min.y;
            _radius = Mathf.Clamp(Mathf.Max(b.extents.x, b.extents.z) * 0.45f, 1.5f, 6f);
        }

        void Update()
        {
            // the blades: fast and blurred when spooled, slowly winding down after the pilot leaves
            float rpm = _spool * 1500f;
            if (mainRotor) mainRotor.Rotate(mainAxis, rpm * Time.deltaTime, Space.Self);
            if (tailRotor) tailRotor.Rotate(tailAxis, rpm * 1.6f * Time.deltaTime, Space.Self);
        }

        void FixedUpdate()
        {
            float dt = Time.fixedDeltaTime;
            bool pilot = _car.Driver != null;
            _spool = Mathf.MoveTowards(_spool, pilot ? 1f : 0f, dt / (pilot ? spoolSeconds : spoolSeconds * 3f));
            if (!pilot && _landed) { _fwd = 0f; _vy = 0f; _autoLand = false; return; }

            float thr = pilot ? _car.Throttle : 0f, steer = pilot ? _car.Steer : 0f, climb = pilot ? _car.Climb : -0.6f;
            if (_autoLand)
            {
                climb = -0.7f;                                                   // the pilot may still slide it a little (HeroController scales it)
                // no progress for a while (a ledge, a wall, a mast under it): give up and hand the controls back
                if (Time.time >= _landCheckAt)
                {
                    if (_altitude > 0.3f && _altitude > _landBest - 0.4f)
                    {
                        _autoLand = false; LandingAborted = true; climb = 0f;
                        Story.StoryEvents.Toast("Can't land here - something is in the way. Fly to open ground and press E again");
                    }
                    _landBest = Mathf.Min(_landBest, _altitude); _landCheckAt = Time.time + 1.6f;
                }
            }
            bool canLift = _spool > 0.85f;

            // vertical
            float targetVy = canLift ? climb * climbRate : -2f;
            _vy = Mathf.MoveTowards(_vy, targetVy, 14f * dt);

            // forward / back and turning (barely any while sitting on the pad)
            float targetFwd = _landed ? 0f : (thr >= 0f ? thr * maxForward : thr * maxBack);
            _fwd = Mathf.MoveTowards(_fwd, targetFwd, acceleration * dt * (Mathf.Abs(targetFwd) < Mathf.Abs(_fwd) ? 1.4f : 1f));
            _yaw += steer * yawRate * (_landed ? 0.25f : 1f) * dt;

            var pos = _rb.position;
            var heading = Quaternion.Euler(0f, _yaw, 0f) * Vector3.forward;
            var move = heading * _fwd * dt + Vector3.up * _vy * dt;
            if (!_landed) move += new Vector3(wind.x, 0f, wind.z) * dt;          // gusts drift it sideways in the air

            // sweep: stop at buildings, masts and the like (a soft stop, never a crash)
            if (move.sqrMagnitude > 1e-8f)
            {
                float dist = move.magnitude; var dir = move / dist;
                var centre = pos + Vector3.up * (-_bottom + _radius + 0.25f);         // the sweep sphere's bottom just above the skids: kerbs and pad edges don't stop it
                int n = Physics.SphereCastNonAlloc(centre, _radius, dir, Hits, dist + 0.1f, ~0, QueryTriggerInteraction.Ignore);
                float allowed = dist;
                Vector3 away = Vector3.zero;
                for (int i = 0; i < n; i++)
                {
                    var h = Hits[i];
                    if (IsOwn(h.collider) || h.distance <= 0f || IsCarried(h.collider)) continue;
                    if (h.normal.y > 0.7f && dir.y <= 0f) continue;                    // the ground: handled by landing below
                    if (h.distance - 0.1f < allowed) { allowed = Mathf.Max(0f, h.distance - 0.1f); away = new Vector3(h.normal.x, 0f, h.normal.z); }
                }
                if (allowed < dist) { _fwd *= -0.15f; if (_vy > 0f) _vy = 0f; }
                pos += dir * allowed;
                // landing beside a wall or a ledge: ease away from it so it can come down
                if (_autoLand && allowed < dist && away.sqrMagnitude > 0.01f) pos += away.normalized * 2.5f * dt;
            }

            // the ground below: landing, and the ceiling
            float groundY = GroundBelow(pos, out bool found);
            if (!found) groundY = pos.y - _bottom - 50f;
            float floor = groundY + _bottom;
            _altitude = pos.y - floor;
            bool wantsUp = targetVy > 0.1f;                                  // lifting off: never snap back to the pad
            if (pos.y <= floor + 0.02f && !wantsUp)
            {
                pos.y = floor; _vy = 0f;
                if (!_landed) { _landed = true; _autoLand = false; _fwd *= 0.2f; }
            }
            else
            {
                if (pos.y < floor) { pos.y = floor; _vy = Mathf.Max(_vy, 0f); }
                if (_altitude > 0.25f) _landed = false;
            }
            if (pos.y > floor + ceiling) { pos.y = floor + ceiling; _vy = Mathf.Min(_vy, 0f); }

            // the body tilts into the motion
            float wantX = _landed ? 0f : Mathf.Clamp(thr, -1f, 1f) * tiltDegrees;
            float wantZ = _landed ? 0f : -steer * tiltDegrees * 0.6f * Mathf.Clamp01(Mathf.Abs(_fwd) / 10f + 0.3f);
            _tiltX = Mathf.Lerp(_tiltX, wantX, 3f * dt);
            _tiltZ = Mathf.Lerp(_tiltZ, wantZ, 3f * dt);
            _rb.MovePosition(pos);
            _rb.MoveRotation(Quaternion.Euler(_tiltX, _yaw, _tiltZ) * Quaternion.Euler(0f, _car.modelYaw, 0f));
        }

        float GroundBelow(Vector3 p, out bool found)
        {
            found = false;
            int n = Physics.RaycastNonAlloc(p + Vector3.up * (_bottom + 1f), Vector3.down, Hits, 1500f, ~0, QueryTriggerInteraction.Ignore);
            float best = float.MaxValue, y = 0f;
            for (int i = 0; i < n; i++)
            {
                if (IsOwn(Hits[i].collider) || IsCarried(Hits[i].collider)) continue;
                if (Hits[i].distance < best) { best = Hits[i].distance; y = Hits[i].point.y; found = true; }
            }
            return y;
        }

        bool IsOwn(Collider c) { foreach (var o in _own) if (o == c) return true; return false; }

        bool IsCarried(Collider c)
        {
            var h = c.GetComponentInParent<HeroController>();
            return h != null && h.CurrentVehicle == _car;
        }
    }
}
