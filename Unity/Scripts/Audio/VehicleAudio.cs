using HeroesOfEgypt.Players;
using HeroesOfEgypt.World;
using UnityEngine;

namespace HeroesOfEgypt.Audio
{
    /// <summary>
    /// Engine, horn, door and siren sounds for anything with a motor: the cars, microbuses, buses and tuk-tuks in
    /// traffic, the cars the heroes drive, the Nile boats, the air-ambulance helicopter and the planes over Cairo.
    ///   * the engine loop's pitch follows the speed (cars change up through four gears) and its loudness the throttle
    ///   * a parked car is silent; getting in slams the door and starts the engine, getting out switches it off
    ///   * horns: the player's H key / gamepad Y (see HeroController), and traffic that is blocked or meets a hero
    ///   * the ambulance siren wails while its lights flash and it is moving
    /// Sources more than their range from the listener stop playing, so a city of traffic costs only what is near.
    /// </summary>
    public class VehicleAudio : MonoBehaviour
    {
        public enum Kind { Car, Microbus, Bus, Tuktuk, Boat, Heli, Plane }
        public Kind kind;

        DrivableCar _car;
        TrafficCar _traffic;
        SirenLights _siren;
        AudioSource _engine, _extra, _oneShot, _sirenSrc;
        Vector3 _lastPos;
        float _speed, _lastSpeed, _range, _nextGate, _engineOnAt = -1f, _nextFriendlyHorn, _maxSpeed = 17f;
        bool _inRange, _wasRunning;

        public static VehicleAudio Attach(GameObject go)
        {
            if (!go) return null;
            return go.TryGetComponent(out VehicleAudio v) ? v : go.AddComponent<VehicleAudio>();
        }

        void Awake()
        {
            _car = GetComponent<DrivableCar>();
            _traffic = GetComponent<TrafficCar>();
            _siren = GetComponentInChildren<SirenLights>(true);
        }

        void Start()
        {
            kind = Classify();
            string clip; float min;
            switch (kind)
            {
                case Kind.Heli: clip = "Rotor_Heli"; min = 12f; _range = 650f; break;
                case Kind.Plane: clip = "Jet_Plane"; min = 80f; _range = 3500f; break;
                case Kind.Boat: clip = "Engine_Boat"; min = 4f; _range = 90f; break;
                case Kind.Bus: clip = "Engine_Bus"; min = 5f; _range = 110f; break;
                case Kind.Microbus: clip = "Engine_Bus"; min = 4f; _range = 85f; break;
                case Kind.Tuktuk: clip = "Engine_Tuktuk"; min = 3f; _range = 70f; break;
                default: clip = "Engine_Car"; min = 3f; _range = 75f; break;
            }
            _engine = SoundBank.Source3D(gameObject, min, _range, true, kind == Kind.Plane || kind == Kind.Heli ? 60 : 150);
            _engine.clip = SoundBank.Get(clip);
            _engine.dopplerLevel = kind == Kind.Plane ? 1f : kind == Kind.Heli ? 0.6f : 0.3f;
            _oneShot = SoundBank.Source3D(gameObject, min * 1.5f, Mathf.Min(_range * 1.6f, 160f), false, 90);
            if (kind == Kind.Boat)
            {
                _extra = SoundBank.Source3D(gameObject, 3f, 45f, true, 160);
                _extra.clip = SoundBank.Get("Water_Lap");
            }
            if (_siren)
            {
                _sirenSrc = SoundBank.Source3D(gameObject, 8f, 220f, true, 40);
                _sirenSrc.clip = SoundBank.Get("Siren_Ambulance");
            }
            if (_traffic) _maxSpeed = Mathf.Max(4f, _traffic.maxSpeed);
            else if (_car) _maxSpeed = Mathf.Max(4f, _car.maxSpeed);
            _lastPos = transform.position;
            _nextFriendlyHorn = Time.time + Random.Range(10f, 40f);
        }

        Kind Classify()
        {
            if (GetComponentInParent<AirTraffic>() && !_car && !_traffic) return Kind.Plane;
            if (_car && _car.IsAircraft) return Kind.Heli;
            if (_car && _car.IsBoat) return Kind.Boat;
            string n = (name + " " + (_car ? _car.displayName : "")).ToLowerInvariant();
            float len = _traffic ? _traffic.length : _car ? _car.Length : 4.3f;
            if (n.Contains("tuk") || n.Contains("toktok") || n.Contains("scooter") || n.Contains("motorbike") || n.Contains("vespa") || len < 3.2f) return Kind.Tuktuk;
            if (len > 7.5f || (n.Contains("bus") && !n.Contains("microbus") && !n.Contains("minibus"))) return Kind.Bus;
            if (n.Contains("microbus") || n.Contains("minibus") || n.Contains("van") || n.Contains("ambulance") || len > 5.2f) return Kind.Microbus;
            return Kind.Car;
        }

        bool EngineRunning
        {
            get
            {
                if (kind == Kind.Plane) return true;
                if (_traffic) return true;
                if (_car == null) return true;
                if (_car.IsAircraft) return _car.Heli.Spool > 0.01f;
                if (_car.Wrecked) return false;                                // broken down: the engine is dead
                return _car.Driver != null || Mathf.Abs(_car.Speed) > 0.3f;
            }
        }

        bool PlayerAboard
        {
            get
            {
                if (_car == null) return false;
                if (_car.Driver != null) return true;
                return _car.Passengers.Count > 0;
            }
        }

        void Update()
        {
            if (_engine == null || _engine.clip == null) return;
            float dt = Mathf.Max(Time.deltaTime, 1e-4f);
            var p = transform.position;
            float measured = Vector3.Distance(p, _lastPos) / dt;
            _lastPos = p;
            _lastSpeed = _speed;
            _speed = _car ? Mathf.Abs(_car.Speed) : Mathf.Lerp(_speed, measured > 200f ? _speed : measured, 6f * dt);

            // only what is near the listener plays
            if (Time.time >= _nextGate)
            {
                _nextGate = Time.time + 0.4f + Random.value * 0.2f;
                var l = Listener();
                _inRange = l == null || (l.position - p).sqrMagnitude < _range * _range * 1.1f;
            }

            bool running = EngineRunning && _inRange;
            bool aboard = PlayerAboard;
            // the player's own vehicle is heard close up, a little less spatial
            _engine.spatialBlend = aboard ? 0.55f : 1f;
            _engine.priority = aboard ? 10 : (kind == Kind.Plane || kind == Kind.Heli ? 60 : 150);

            if (_car && !_car.IsAircraft && !_car.IsBoat && aboard && !_wasRunning && _car.Driver != null)
                _engineOnAt = Time.time + 0.9f;                         // the starter cranks first (OnEnter plays it)
            _wasRunning = _car == null || _car.Driver != null || _car.IsAircraft;

            if (running && Time.time >= _engineOnAt)
            {
                if (!_engine.isPlaying) { _engine.time = Random.Range(0f, _engine.clip.length); _engine.Play(); }
                Shape(dt);
            }
            else if (_engine.isPlaying)
            {
                _engine.volume = Mathf.MoveTowards(_engine.volume, 0f, dt * 2.5f);
                if (_engine.volume <= 0.001f) _engine.Stop();
            }

            if (_extra)
            {
                bool on = _inRange && (_speed > 0.4f || PlayerAboard);
                if (on && !_extra.isPlaying) _extra.Play();
                if (!on && _extra.isPlaying) _extra.Stop();
                _extra.volume = 0.25f + 0.55f * Mathf.Clamp01(_speed / Mathf.Max(1f, _maxSpeed));
            }

            if (_sirenSrc)
            {
                bool wail = HeroesOfEgypt.UI.GameSettings.SirenSound && _siren.on && _inRange && (_speed > 1f || (_car && _car.Driver != null));
                if (wail && !_sirenSrc.isPlaying) _sirenSrc.Play();
                if (!wail && _sirenSrc.isPlaying) _sirenSrc.Stop();
                _sirenSrc.volume = _car && _car.Driver != null ? 0.22f : 0.32f;      // softer from the driver's seat
            }

            // Cairo traffic greets: now and then a friendly toot when a hero is near
            if (_traffic && _inRange && Time.time >= _nextFriendlyHorn)
            {
                _nextFriendlyHorn = Time.time + Random.Range(25f, 70f);
                var l = Listener();
                if (l && (l.position - p).sqrMagnitude < 35f * 35f && _speed > 2f && !InDesert(p)) Honk(true);
            }
        }

        static bool InDesert(Vector3 p) { p.y = 0f; return p.magnitude > 6000f; }

        void Shape(float dt)
        {
            float s = Mathf.Clamp01(_speed / _maxSpeed);
            float throttle = _car && _car.Driver != null ? Mathf.Abs(_car.Throttle) : Mathf.Clamp01((_speed - _lastSpeed) / dt * 0.6f + 0.3f);
            float pitch, vol;
            switch (kind)
            {
                case Kind.Heli:
                {
                    var h = _car.Heli;
                    pitch = 0.45f + 0.55f * h.Spool + 0.08f * Mathf.Clamp01(h.SpeedKmh / 150f);
                    vol = 0.95f * h.Spool;
                    break;
                }
                case Kind.Plane:
                    pitch = 0.85f + 0.3f * Mathf.Clamp01(_speed / 95f);
                    vol = 1f;
                    break;
                case Kind.Boat:
                    pitch = 0.7f + 0.75f * s + 0.08f * throttle;
                    vol = 0.45f + 0.45f * Mathf.Max(throttle, s);
                    break;
                case Kind.Bus:
                case Kind.Microbus:
                {
                    float g = s * 3f; int gi = Mathf.Min(2, (int)g); float w = g - gi;
                    pitch = (kind == Kind.Microbus ? 1.15f : 0.95f) * (0.75f + (gi == 0 ? 0.6f * w : 0.25f + 0.45f * w)) + 0.06f * throttle;
                    vol = 0.5f + 0.45f * Mathf.Max(throttle, s * 0.7f);
                    break;
                }
                case Kind.Tuktuk:
                    pitch = 0.8f + 0.9f * s + 0.1f * throttle;
                    vol = 0.45f + 0.45f * Mathf.Max(throttle, s);
                    break;
                default:
                {
                    // four gears: the revs climb in each gear, then drop as it changes up
                    float g = s * 4f; int gi = Mathf.Min(3, (int)g); float w = g - gi;
                    pitch = 0.62f + (gi == 0 ? 0.8f * w : 0.32f + 0.52f * w) - 0.03f * gi + 0.07f * throttle;
                    vol = 0.42f + 0.5f * Mathf.Max(throttle, s * 0.6f);
                    break;
                }
            }
            if (_car && _car.Driver == null && !_car.IsAircraft) vol *= 0.6f;     // rolling with nobody at the wheel
            if (_car && _car.CanBeDamaged && _car.condition < 50f)
            {
                // a damaged engine misfires: the revs stumble now and then
                float rough = (50f - _car.condition) / 50f;
                pitch *= 1f - 0.05f * rough * Mathf.PerlinNoise(Time.time * 9f, 0.37f);
                vol *= 1f - 0.3f * rough * Mathf.Clamp01(Mathf.PerlinNoise(Time.time * 6f, 1.7f) * 2f - 0.8f);
            }
            _engine.pitch = Mathf.Lerp(_engine.pitch, pitch, 8f * dt);
            _engine.volume = Mathf.Lerp(_engine.volume, vol * (PlayerAboard ? 0.75f : 1f), 6f * dt);
        }

        static Transform _listenerT;
        static Transform Listener()
        {
            if (!_listenerT || !_listenerT.gameObject.activeInHierarchy)
            {
                var l = FindAnyObjectByType<AudioListener>();
                _listenerT = l ? l.transform : null;
            }
            return _listenerT;
        }

        // ------------------------------------------------------------------ one-shots

        /// <summary>A crash: a light thud for a bump, a heavy crunch for a real hit.</summary>
        public void Crash(float impactKmh)
        {
            if (_oneShot == null) return;
            var c = SoundBank.Get(impactKmh > 35f ? "Car_Crash" : "Car_Bump");
            if (c) _oneShot.PlayOneShot(c, Mathf.Clamp(0.4f + impactKmh / 80f, 0.4f, 1f));
        }

        /// <summary>The engine dies: a last splutter and the hiss of the radiator.</summary>
        public void Breakdown()
        {
            if (_oneShot == null) return;
            var c = SoundBank.Get("Car_Breakdown");
            if (c) _oneShot.PlayOneShot(c, 0.9f);
        }

        public void Honk(bool friendly = false)
        {
            if (_oneShot == null) return;
            string clip = kind switch
            {
                Kind.Bus => "Horn_Bus",
                Kind.Boat => "Horn_Bus",
                Kind.Tuktuk => "Horn_Tuktuk",
                Kind.Heli or Kind.Plane => null,
                _ => friendly ? "Horn_CarDouble" : "Horn_Car",
            };
            var c = _traffic && _traffic.horn && !friendly ? _traffic.horn : SoundBank.Get(clip);
            if (!c) return;
            _oneShot.pitch = kind == Kind.Boat ? 0.7f : Random.Range(0.96f, 1.04f);
            _oneShot.spatialBlend = PlayerAboard ? 0.5f : 1f;
            _oneShot.PlayOneShot(c, friendly ? 0.55f : 0.85f);
        }

        /// <summary>A hero got in (DrivableCar.Interact): the door, and the starter if they took the wheel.</summary>
        public void OnEnter(bool asDriver)
        {
            if (_oneShot == null) return;
            if (kind == Kind.Boat) { _oneShot.PlayOneShot(SoundBank.Get("Splash"), 0.5f); return; }
            if (kind == Kind.Heli) return;
            _oneShot.pitch = 1f;
            _oneShot.PlayOneShot(SoundBank.Get(kind == Kind.Bus ? "Bus_AirBrake" : "Car_Door"), 0.8f);
            if (asDriver && !_engine.isPlaying)
            {
                var start = SoundBank.Get("Car_Start");
                if (start) _oneShot.PlayOneShot(start, kind == Kind.Car ? 0.7f : 0.8f);
                _engineOnAt = Time.time + 0.9f;
            }
        }

        public void OnLeave()
        {
            if (_oneShot == null || kind == Kind.Heli) return;
            if (kind == Kind.Boat) { _oneShot.PlayOneShot(SoundBank.Get("Splash"), 0.35f); return; }
            _oneShot.pitch = 1.05f;
            _oneShot.PlayOneShot(SoundBank.Get("Car_Door"), 0.8f);
        }
    }
}
