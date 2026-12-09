using System.Collections.Generic;
using HeroesOfEgypt.Players;
using UnityEngine;

namespace HeroesOfEgypt.World
{
    /// <summary>
    /// A vehicle the heroes are allowed to use: Zain's family car, the ambulance Zain drives as a paramedic volunteer,
    /// the SUTech university bus. Press Interact next to it to drive; the other hero can then get in as a passenger.
    /// Cars parked by other people are not drivable (this is a family game: nobody takes a stranger's car).
    ///
    /// Arcade handling with a bicycle model (no wheel physics to tune): throttle, brake, reverse, handbrake, steering
    /// that tightens at low speed. The car follows the ground under its front and rear axles (ramps, flyovers) and
    /// sweeps its box before every move, so it stops at walls, other cars and people instead of passing through them.
    /// </summary>
    [DisallowMultipleComponent]
    public class DrivableCar : MonoBehaviour, IInteractable, IHasPrompt
    {
        public string displayName = "the car";
        [Tooltip("Turn the model if its front is not +Z (degrees), like TrafficCar.modelYaw.")]
        public float modelYaw;
        [Header("Handling")]
        public float maxSpeed = 17f;          // m/s (~60 km/h, a Cairo street)
        public float maxReverse = 5f;
        public float acceleration = 5.5f;
        public float brakeDecel = 11f;
        public float coastDecel = 1.8f;
        public float handbrakeDecel = 16f;
        public float maxSteerDeg = 34f;
        public float wheelBase = 2.6f;
        [Header("People")]
        public int passengerSeats = 3;
        public float exitSpeed = 2.5f;        // m/s: slow enough to open the door
        [Header("Damage")]
        [Tooltip("Crashes and hard landings wear the car down; at 0 it breaks down and has to be left behind " +
                 "(helicopters and boats are never damaged).")]
        public bool takesDamage = true;
        [Range(0f, 100f)] public float condition = 100f;

        /// <summary>Broken down: the engine is dead, nobody can drive it until it is towed and fixed.</summary>
        public bool Wrecked => CanBeDamaged && condition <= 0f;
        public bool CanBeDamaged => takesDamage && !Heli && !Boat;
        /// <summary>A damaged engine pulls less and tops out lower (a smoking car limps along).</summary>
        public float Power => !CanBeDamaged || condition >= 55f ? 1f : Mathf.Lerp(0.45f, 1f, condition / 55f);
        /// <summary>Any car broke down (story levels react: the ambulance shift fails, Iftar Rush goes on foot).</summary>
        public static event System.Action<DrivableCar> AnyWrecked;
        /// <summary>Any car took damage: (car, how much).</summary>
        public static event System.Action<DrivableCar, float> AnyDamaged;
        float _lastCrash = -9f, _lastToast = -9f;
        /// <summary>The body bounds in the car's own space (smoke comes out of the bonnet).</summary>
        public Bounds LocalBounds => _local;

        public HeroController Driver { get; private set; }
        public IReadOnlyList<HeroController> Passengers => _passengers;
        /// <summary>Signed speed along the heading, m/s.</summary>
        public float Speed => Heli ? Heli.SpeedKmh / 3.6f : Boat ? Boat.Speed : _speed;
        public float SpeedKmh => Heli ? Heli.SpeedKmh : Boat ? Boat.SpeedKmh : Mathf.Abs(_speed) * 3.6f;

        /// <summary>A helicopter flies with its own component; the car part keeps the seats, doors and camera.</summary>
        public Helicopter Heli { get; private set; }
        public bool IsAircraft => Heli != null;
        SirenLights _sirenLights; bool _sirenLooked;
        /// <summary>The emergency lights on this vehicle (the ambulance), or null.</summary>
        public SirenLights Siren
        {
            get { if (!_sirenLooked) { _sirenLooked = true; _sirenLights = GetComponentInChildren<SirenLights>(true); } return _sirenLights; }
        }
        /// <summary>A boat rides the Nile with its own component.</summary>
        public Boat Boat { get; private set; }
        public bool IsBoat => Boat != null;
        public bool Handbrake => _handbrake;
        public float Throttle => _throttle;
        public float Steer => _steer;
        public float Climb => _climb;
        float _climb;
        /// <summary>Climb (+1) / descend (-1), set by the pilot's HeroController every frame.</summary>
        public void SetFlight(float climb) => _climb = Mathf.Clamp(climb, -1f, 1f);
        /// <summary>The way the car drives (its model may be turned by modelYaw).</summary>
        public Vector3 Heading => (_rb ? _rb.rotation : transform.rotation) * Quaternion.Euler(0f, -modelYaw, 0f) * Vector3.forward;
        /// <summary>Body size: length along the heading and height (for the chase camera).</summary>
        public float Length => Mathf.Max(_local.size.x, _local.size.z);
        public float Height => _local.size.y;
        /// <summary>An empty that always faces the driving direction: what the camera follows.</summary>
        public Transform CameraTarget { get; private set; }
        /// <summary>Every car a hero is in right now (pedestrians step out of their way).</summary>
        public static readonly List<DrivableCar> Active = new List<DrivableCar>();

        readonly List<HeroController> _passengers = new List<HeroController>();
        Rigidbody _rb;
        Collider[] _own;
        Bounds _local;                        // body bounds in the car's local space
        float _speed, _throttle, _steer, _fall, _blockedFor;
        bool _handbrake;
        readonly List<(Transform t, float r)> _wheels = new List<(Transform, float)>();
        static readonly RaycastHit[] Hits = new RaycastHit[16];
        Audio.VehicleAudio _sound;

        /// <summary>The horn (the driver's H key / gamepad Y).</summary>
        public void Honk() { LastHonk = Time.time; if (_sound) _sound.Honk(); }
        /// <summary>When the horn last sounded (Time.time).</summary>
        public float LastHonk { get; private set; } = -99f;

        Vector3 _push;
        /// <summary>A shove from outside - a storm gust: a sideways velocity (m/s) that dies away over a second or so. The
        /// driver steers against it.</summary>
        public void Push(Vector3 velocity) { velocity.y = 0f; _push += velocity; }

        void Awake()
        {
            _own = GetComponentsInChildren<Collider>();
            Heli = GetComponent<Helicopter>();
            Boat = GetComponent<Boat>();
            if (!TryGetComponent(out _rb)) _rb = gameObject.AddComponent<Rigidbody>();
            _rb.isKinematic = true; _rb.interpolation = RigidbodyInterpolation.Interpolate;   // smooth for the chase camera
            MeasureBody();
            _sound = Audio.VehicleAudio.Attach(gameObject);
            if (CanBeDamaged && !GetComponent<VehicleDamage>()) gameObject.AddComponent<VehicleDamage>();
            var cam = new GameObject("CameraTarget").transform;
            cam.SetParent(transform, false);
            cam.localRotation = Quaternion.Euler(0f, -modelYaw, 0f);
            cam.localPosition = new Vector3(_local.center.x, _local.min.y, _local.center.z);
            CameraTarget = cam;
            foreach (var t in GetComponentsInChildren<Transform>())
            {
                if (!t.name.ToLowerInvariant().Contains("wheel")) continue;
                var r = t.GetComponent<Renderer>();
                if (r == null) continue;
                // spin only wheels whose pivot is their centre (otherwise they would wobble)
                if (Vector3.Distance(r.bounds.center, t.position) > 0.08f) continue;
                _wheels.Add((t, Mathf.Max(0.2f, r.bounds.extents.y)));
            }
        }

        void MeasureBody()
        {
            var rot = transform.rotation; var pos = transform.position;
            transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
            bool first = true;
            foreach (var r in GetComponentsInChildren<Renderer>())
            {
                // the body only: a boat's spray or a trail lives in world space, and its bounds would stretch the car
                // (the chase camera then floated high above a jet car and lost it)
                if (r is ParticleSystemRenderer || r is TrailRenderer || r is LineRenderer) continue;
                if (first) { _local = r.bounds; first = false; } else _local.Encapsulate(r.bounds);
            }
            if (first) _local = new Bounds(Vector3.up * 0.75f, new Vector3(1.8f, 1.5f, 4.3f));
            transform.SetPositionAndRotation(pos, rot);
            // the wheelbase is about 60 % of the length along the heading
            var h = Quaternion.Euler(0f, -modelYaw, 0f) * Vector3.forward;
            float len = Mathf.Abs(h.x) > Mathf.Abs(h.z) ? _local.size.x : _local.size.z;
            wheelBase = Mathf.Clamp(len * 0.6f, 1.8f, 6.5f);
        }

        // ---------- getting in and out ----------

        /// <summary>No hero can take the wheel (the captain's tour boat, boats cruising by): only passengers.</summary>
        public bool passengersOnly;

        /// <summary>Hip points of the seats in the model's own space (driver first), from the model's manifest. When set,
        /// heroes sit exactly there.</summary>
        public Vector3[] seatHips;
        /// <summary>Open boats (jet cars, the speedboat): heroes stay visible, sitting in their seats.</summary>
        public bool openTop;
        public bool SeatsAreHips => seatHips != null && seatHips.Length > 0;

        /// <summary>Stop at once (a level restarting puts the car back on its spot).</summary>
        public void StopDead() { _speed = 0f; _throttle = 0f; _steer = 0f; _handbrake = false; _fall = 0f; _blockedFor = 0f; _push = Vector3.zero; }

        /// <summary>Good as new (a level starting again, the mechanic's tow).</summary>
        public void Repair() { condition = 100f; }

        /// <summary>Ride along without anyone driving (an autopilot steers: the captain's Nile tour).</summary>
        public bool BoardAsPassenger(HeroController hero)
        {
            if (hero == null || hero.CurrentVehicle != null || _passengers.Contains(hero) || _passengers.Count >= passengerSeats) return false;
            _passengers.Add(hero);
            if (!Active.Contains(this)) Active.Add(this);
            hero.EnterVehicle(this, false, SeatLocal(_passengers.Count));
            return true;
        }

        public bool CanEnter(HeroController hero) => !passengersOnly && !Wrecked &&
            hero != null && Driver != hero && !_passengers.Contains(hero) && (Driver == null || _passengers.Count < passengerSeats);

        public bool Interact(HeroController hero)
        {
            if (Wrecked && Driver == null && hero != null && hero.CurrentVehicle == null)
            {
                Story.StoryEvents.Toast($"The engine is dead. A mechanic will tow {displayName} away - find another way!");
                return true;
            }
            if (!CanEnter(hero)) return false;
            bool asDriver = Driver == null;
            if (asDriver) Driver = hero; else _passengers.Add(hero);
            if (!Active.Contains(this)) Active.Add(this);
            hero.EnterVehicle(this, asDriver, SeatLocal(asDriver ? 0 : _passengers.Count));
            if (_sound) _sound.OnEnter(asDriver);
            return true;
        }

        public string Prompt => passengersOnly ? null : Wrecked ? (Driver == null ? Cap(displayName) + " has broken down" : null) : Driver == null ? (Heli ? "Fly " : "Drive ") + displayName : (_passengers.Count < passengerSeats ? "Ride with " + Driver.name.Replace("Hero_", "").Replace("(Clone)", "") : null);

        public string ExitPrompt => Heli ? (Heli.Landed ? "Get out" : null) : Boat ? (Boat.CanLeave ? "Step off" : null) : Mathf.Abs(_speed) <= exitSpeed ? "Get out" : null;
        /// <summary>What a passenger's hint says (someone else, or the captain, is steering).</summary>
        public string PassengerHint => Heli ? (Heli.Landed ? "Get out" : null)
            : Boat ? (Boat.CanLeave && Mathf.Abs(Boat.Speed) < 2f ? "Step off" : null)
            : Mathf.Abs(_speed) <= exitSpeed ? "Get out" : null;
        /// <summary>What the on-screen hint says while driving (E stops the car first when it is still rolling).</summary>
        public string DriveHint => Heli ? (Heli.Landed ? "Get out" : "Land and get out")
            : Boat ? (Boat.CanLeave ? "Step off" : "Steer to a dock or the bank to step off")
            : Wrecked ? "Broken down: get out"
            : Mathf.Abs(_speed) <= exitSpeed ? "Get out" : "Stop and get out";

        /// <summary>Seat 0 = driver (front left: Egypt drives on the right), 1 = front passenger, 2+ = back.</summary>
        Vector3 SeatLocal(int seat)
        {
            if (SeatsAreHips) return seatHips[Mathf.Clamp(seat, 0, seatHips.Length - 1)];
            var h = Quaternion.Euler(0f, -modelYaw, 0f);
            float side = seat % 2 == 0 ? -1f : 1f;
            float fwd = seat < 2 ? 0.15f : -0.75f;
            var off = h * new Vector3(side * _local.extents.x * 0.42f, 0f, fwd * _local.extents.z);
            return new Vector3(_local.center.x + off.x, _local.min.y + 0.3f, _local.center.z + off.z);
        }

        /// <summary>A free spot outside the door of that seat (or any free spot around the car).</summary>
        public Vector3 ExitPoint(bool driverSide)
        {
            if (Boat) return Boat.LandingPoint();
            var h = Heading; var right = Vector3.Cross(Vector3.up, h);
            float halfW = _local.extents.x, halfL = _local.extents.z;
            var c = transform.TransformPoint(_local.center); c.y = transform.TransformPoint(_local.min).y;
            var tries = new List<Vector3>();
            float s = driverSide ? -1f : 1f;
            tries.Add(c + right * s * (halfW + 0.7f));
            tries.Add(c - right * s * (halfW + 0.7f));
            tries.Add(c - h * (halfL + 0.9f));
            tries.Add(c + h * (halfL + 0.9f));
            foreach (var p in tries)
            {
                var g = p + Vector3.up * 2f;
                if (!Physics.Raycast(g, Vector3.down, out var hit, 4f, ~0, QueryTriggerInteraction.Ignore)) continue;
                var feet = hit.point + Vector3.up * 0.05f;
                if (!Physics.CheckCapsule(feet + Vector3.up * 0.35f, feet + Vector3.up * 1.5f, 0.3f, ~0, QueryTriggerInteraction.Ignore)) return feet;
            }
            return c + Vector3.up * (_local.size.y + 0.2f);                                 // last resort: on the roof, never inside a wall
        }

        public void Leave(HeroController hero)
        {
            bool was = Driver == hero || _passengers.Contains(hero);
            if (Driver == hero) { Driver = null; _throttle = 0f; _steer = 0f; _climb = 0f; }
            _passengers.Remove(hero);
            if (was && _sound) _sound.OnLeave();
            if (Driver == null && _passengers.Count > 0)
            {
                // nobody drives: passengers stay seated, the car rolls to a stop
            }
            if (Driver == null && _passengers.Count == 0) Active.Remove(this);
        }

        void OnDisable() { Active.Remove(this); }

        /// <summary>Set by the driver's HeroController every frame.</summary>
        public void SetInput(float throttle, float steer, bool handbrake)
        {
            _throttle = Mathf.Clamp(throttle, -1f, 1f); _steer = Mathf.Clamp(steer, -1f, 1f); _handbrake = handbrake;
        }

        // ---------- driving ----------

        void FixedUpdate()
        {
            if (Heli || Boat) return;                                                   // flown / sailed by their own component
            if (Driver == null && Mathf.Abs(_speed) < 0.01f && _fall == 0f) return;    // parked
            float dt = Time.fixedDeltaTime;

            // speed
            float t = Driver != null ? _throttle : 0f;
            float power = Power, top = maxSpeed * power;
            if (Wrecked && t > 0f) t = 0f;                                              // the engine is dead: the brakes still work
            if (_handbrake && Driver != null) _speed = Mathf.MoveTowards(_speed, 0f, handbrakeDecel * dt);
            else if (t > 0.05f)
            {
                if (_speed < -0.1f) _speed = Mathf.MoveTowards(_speed, 0f, brakeDecel * t * dt);
                else if (_speed > top) _speed = Mathf.MoveTowards(_speed, top, coastDecel * dt);
                else _speed = Mathf.MoveTowards(_speed, top * t, acceleration * power * (1f - 0.6f * Mathf.Clamp01(_speed / top)) * dt);
            }
            else if (t < -0.05f)
            {
                if (_speed > 0.1f) _speed = Mathf.MoveTowards(_speed, 0f, brakeDecel * -t * dt);
                else if (!Wrecked) _speed = Mathf.MoveTowards(_speed, -maxReverse * -t, acceleration * 0.6f * dt);
            }
            else _speed = Mathf.MoveTowards(_speed, 0f, coastDecel * dt);

            // steering (bicycle model): tighter at low speed, gentler at high speed
            float steerDeg = maxSteerDeg * (Driver != null ? _steer : 0f) * Mathf.Lerp(1f, 0.4f, Mathf.Abs(_speed) / maxSpeed);
            // nosed up against something with the wheel turned: creep round it (getting out of a tight parking space)
            float turnSpeed = _speed;
            if (_blockedFor > 0.1f && Driver != null && Mathf.Abs(_throttle) > 0.1f && Mathf.Abs(_steer) > 0.2f)
                turnSpeed = Mathf.Sign(_throttle) * 1.2f;
            float yawRate = turnSpeed / wheelBase * Mathf.Tan(steerDeg * Mathf.Deg2Rad) * Mathf.Rad2Deg;
            var heading = Quaternion.Euler(0f, yawRate * dt, 0f) * Heading;
            heading.y = 0f; heading.Normalize();

            // move with a swept box, stop at whatever is in the way
            var delta = heading * _speed * dt + _push * dt;
            _push = Vector3.MoveTowards(_push, Vector3.zero, 3.2f * dt);
            var pos = _rb.position;
            if (delta.sqrMagnitude > 1e-8f)
            {
                float dist = delta.magnitude; var dir = delta / dist;
                var rot = Quaternion.LookRotation(heading) * Quaternion.Euler(0f, modelYaw, 0f);
                var centre = pos + rot * new Vector3(_local.center.x, _local.center.y + 0.18f, _local.center.z);
                var half = new Vector3(_local.extents.x * 0.95f, Mathf.Max(0.2f, _local.extents.y - 0.25f), _local.extents.z * 0.97f);
                int n = Physics.BoxCastNonAlloc(centre, half, dir, Hits, rot, dist + 0.05f, ~0, QueryTriggerInteraction.Ignore);
                float allowed = dist; Collider blocker = null; Vector3 blockNormal = -dir;
                for (int i = 0; i < n; i++)
                {
                    var h = Hits[i];
                    if (IsOwn(h.collider) || h.distance <= 0f) continue;                 // ourselves / already touching at start
                    if (h.normal.y > 0.55f) continue;                                    // a ramp or the ground
                    if (IsCarried(h.collider)) continue;                                 // a hero riding along
                    float a = Mathf.Max(0f, h.distance - 0.05f);
                    if (a < allowed) { allowed = a; blocker = h.collider; blockNormal = h.normal; }
                }
                if (blocker != null)
                {
                    delta = dir * allowed;
                    if (Mathf.Abs(_speed) > 2f) Debug.Log($"[HoE Drive] {name} bumped into '{blocker.transform.root.name}/{blocker.name}' at {SpeedKmh:0} km/h.");
                    // how hard: the part of the speed that went straight into it (scraping along a wall is cheap)
                    var nrm = blockNormal; nrm.y = 0f;
                    float square = nrm.sqrMagnitude > 1e-4f ? Mathf.Clamp01(Vector3.Dot(dir, -nrm.normalized)) : 1f;
                    float impact = Mathf.Abs(_speed) * 3.6f * square;
                    if (impact > 14f) Crash(impact, blocker);
                    _speed = -_speed * 0.1f;                                              // it stops (a little bounce back)
                    _blockedFor += dt;
                }
                else _blockedFor = 0f;
                pos += delta;
            }

            // follow the ground under both axles (flyover ramps, kerbs, the desert road)
            var front = pos + heading * wheelBase * 0.5f; var rear = pos - heading * wheelBase * 0.5f;
            bool gf = GroundAt(front, out float yf), gr = GroundAt(rear, out float yr);
            if (gf || gr)
            {
                if (!gf) yf = yr; if (!gr) yr = yf;
                float target = (yf + yr) * 0.5f - _local.min.y;
                if (pos.y - target > 0.6f) { _fall += 9.8f * dt; pos.y = Mathf.Max(target, pos.y - _fall * dt); }   // drop off a ledge
                else { if (_fall > 5.5f) Landed(_fall); _fall = 0f; pos.y = Mathf.Lerp(pos.y, target, 0.5f); }
                float pitch = -Mathf.Atan2(yf - yr, wheelBase) * Mathf.Rad2Deg;
                var look = Quaternion.LookRotation(heading) * Quaternion.Euler(pitch, 0f, 0f);
                _rb.MoveRotation(look * Quaternion.Euler(0f, modelYaw, 0f));
            }
            else
            {
                _fall += 9.8f * dt; pos.y -= _fall * dt;
                _rb.MoveRotation(Quaternion.LookRotation(heading) * Quaternion.Euler(0f, modelYaw, 0f));
            }
            _rb.MovePosition(pos);

            // wheels roll
            foreach (var (w, r) in _wheels) if (w) w.Rotate(Vector3.right, _speed * dt / r * Mathf.Rad2Deg, Space.Self);
        }

        // ---------- damage ----------

        /// <summary>Hit something solid at impactKmh (the head-on part of the speed).</summary>
        void Crash(float impactKmh, Collider what)
        {
            if (!CanBeDamaged || Time.time - _lastCrash < 0.5f) return;
            // people and cats: the car just stops (pedestrians step aside; in this game nobody is ever run over)
            if (what.GetComponentInParent<AI.ITalkable>() != null || what.GetComponentInParent<HeroController>() != null ||
                what.GetComponentInParent<StrayCat>() != null || what.GetComponentInParent<Missions.AmbulancePatient>() != null ||
                what is CharacterController) return;
            _lastCrash = Time.time;
            float dmg = (impactKmh - 14f) * 0.75f;
            string thing = Describe(what);
            Debug.Log($"[HoE Damage] {name} crashed into {thing} ({what.transform.root.name}) at {impactKmh:0} km/h: -{dmg:0} -> {Mathf.Max(0f, condition - dmg):0}%");
            if (_sound) _sound.Crash(impactKmh);
            HurtOccupants((impactKmh - 24f) * 0.5f, "crash");
            Damage(dmg, impactKmh > 30f ? "Crashed into " + thing + "!" : null);
        }

        /// <summary>Came down after a drop (off a ramp, a flyover, a ledge) falling at v m/s.</summary>
        void Landed(float v)
        {
            if (!CanBeDamaged) return;
            float h = v * v / 19.6f;                                                    // the height it fell
            Debug.Log($"[HoE Damage] {name} landed after a {h:0.0} m drop.");
            if (_sound) _sound.Crash(Mathf.Min(95f, 15f + h * 12f));
            HurtOccupants(Mathf.Min(70f, (h - 2f) * 6f), "fall");
            // off a flyover or a bridge: the axles and the engine mounts do not survive that
            if (h >= 6f) Damage(condition, null);
            else Damage((h - 1.5f) * 18f, "A hard landing!");
        }

        /// <summary>Wear the car down by amount (0-100). At 0 it breaks down.</summary>
        public void Damage(float amount, string why = null)
        {
            if (!CanBeDamaged || amount <= 0f || Wrecked) return;
            float before = condition;
            condition = Mathf.Max(0f, condition - amount);
            AnyDamaged?.Invoke(this, amount);
            if (condition <= 0f) { BreakDown(); return; }
            bool aboard = Driver != null || _passengers.Count > 0;
            if (!aboard) return;
            string n = Cap(displayName);
            if (before >= 20f && condition < 20f) Toast($"{n} is badly damaged - one more crash and it breaks down!", true);
            else if (before >= 50f && condition < 50f) Toast($"{n} is smoking - it is slower now. Drive gently!", true);
            else if (!string.IsNullOrEmpty(why)) Toast($"{why}  {n}: {Mathf.CeilToInt(condition)}%", false);
        }

        void BreakDown()
        {
            condition = 0f; _throttle = 0f;
            Debug.Log($"[HoE Damage] {name} broke down.");
            if (_sound) _sound.Breakdown();
            if (Driver != null || _passengers.Count > 0)
                Toast($"{Cap(displayName)} has broken down! Get out (E) and find another way.", true);
            AnyWrecked?.Invoke(this);
        }

        void HurtOccupants(float amount, string reason)
        {
            if (amount < 1f) return;                                                    // a knock, not a hurt
            if (Driver) Driver.Hurt(amount, reason);
            foreach (var p in _passengers) if (p) p.Hurt(amount * 0.8f, reason);              // belted in the back
        }

        void Toast(string text, bool important)
        {
            if (!important && Time.time - _lastToast < 3f) return;
            _lastToast = Time.time;
            Story.StoryEvents.Toast(text);
        }

        static string Cap(string s) => string.IsNullOrEmpty(s) ? s : char.ToUpperInvariant(s[0]) + s.Substring(1);

        static string Describe(Collider c)
        {
            if (c.GetComponentInParent<TrafficCar>() != null || c.GetComponentInParent<DrivableCar>() != null) return "another car";
            string n = (c.transform.root.name + "/" + c.name).ToLowerInvariant();
            if (n.Contains("bridge") || n.Contains("flyover")) return "the bridge";
            if (n.Contains("tree") || n.Contains("palm")) return "a tree";
            if (n.Contains("lamp") || n.Contains("pole") || n.Contains("light")) return "a lamp post";
            if (n.Contains("barrier") || n.Contains("roadwork") || n.Contains("cone")) return "the roadworks";
            if (n.Contains("bld") || n.Contains("build") || n.Contains("house") || n.Contains("shop") || n.Contains("mosque") || n.Contains("wall")) return "a building";
            if (n.Contains("kiosk") || n.Contains("stall") || n.Contains("cart")) return "a stall";
            return "something";
        }

        bool GroundAt(Vector3 p, out float y)
        {
            y = 0f;
            int n = Physics.RaycastNonAlloc(p + Vector3.up * 2.5f, Vector3.down, Hits, 6f, ~0, QueryTriggerInteraction.Ignore);
            float best = float.MaxValue;
            for (int i = 0; i < n; i++)
            {
                if (IsOwn(Hits[i].collider) || IsCarried(Hits[i].collider) || Hits[i].normal.y < 0.5f) continue;
                if (Hits[i].distance < best) { best = Hits[i].distance; y = Hits[i].point.y; }
            }
            return best < float.MaxValue;
        }

        bool IsOwn(Collider c)
        {
            foreach (var o in _own) if (o == c) return true;
            return false;
        }

        bool IsCarried(Collider c)
        {
            var h = c.GetComponentInParent<HeroController>();
            return h != null && (h == Driver || _passengers.Contains(h));
        }
    }
}
