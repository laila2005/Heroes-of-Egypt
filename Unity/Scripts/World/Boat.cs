using System.Collections.Generic;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using UnityEngine;

namespace HeroesOfEgypt.World
{

    /// <summary>
    /// A boat on top of a DrivableCar (seats, getting in, the camera): it rides on the Nile's surface, bobs on the
    /// ripples, lifts its bow and leans into turns, throws spray when fast, and turns back at the banks (a soft bump, no
    /// damage). You can only get out at a dock or right beside the bank. Driven by a hero (HeroController) or by a
    /// BoatAutopilot (feluccas, the jet cars cruising past, the captain's tour).
    /// </summary>
    [RequireComponent(typeof(DrivableCar))]
    public class Boat : MonoBehaviour
    {
        public float maxSpeed = 18f;          // m/s (~65 km/h)
        public float maxReverse = 3f;
        public float acceleration = 5f;
        public float turnRate = 55f;
        public float bob = 0.06f;
        public bool spray = true;

        DrivableCar _car;
        Rigidbody _rb;
        float _speed, _yaw, _pitch, _roll, _t;
        ParticleSystem _wake;
        float _autoThrottle, _autoSteer; bool _auto;

        public float Speed => _speed;
        public float SpeedKmh => Mathf.Abs(_speed) * 3.6f;
        public static readonly List<BoatDock> Docks = new List<BoatDock>();
        public static readonly List<Boat> All = new List<Boat>();
        void OnEnable() { if (!All.Contains(this)) All.Add(this); }
        void OnDisable() => All.Remove(this);

        /// <summary>Where a hero steps off: the dock's step, or the nearest dry ground beside the bank.</summary>
        public Vector3 LandingPoint()
        {
            foreach (var d in Docks)
                if (d && Vector3.Distance(d.transform.position, transform.position) < d.radius)
                    return d.step ? d.step.position : d.transform.position + Vector3.up * 0.5f;
            var w = NileWater.Instance;
            for (float r = 3f; r <= 14f; r += 1.5f)
                for (int k = 0; k < 16; k++)
                {
                    var p = transform.position + Quaternion.Euler(0f, k * 22.5f, 0f) * Vector3.forward * r;
                    if (w && w.NearWater(p, 1.8f)) continue;                     // past the Corniche railing
                    if (Physics.Raycast(p + Vector3.up * 4f, Vector3.down, out var hit, 8f, ~0, QueryTriggerInteraction.Ignore) && hit.normal.y > 0.7f)
                        return hit.point + Vector3.up * 0.05f;
                }
            return transform.position + Vector3.up * 1.2f;
        }

        /// <summary>Close to a dock (or the bank): a hero can step off.</summary>
        public bool CanLeave
        {
            get
            {
                if (Mathf.Abs(_speed) > 2f) return false;
                foreach (var d in Docks) if (d && Vector3.Distance(d.transform.position, transform.position) < d.radius) return true;
                var w = NileWater.Instance;
                return w && !w.IsWater(transform.position, 7f);           // the bank within 7 m
            }
        }

        /// <summary>Put the boat somewhere and stop it (back to its mooring after a rental or a tour).</summary>
        public void ResetTo(Vector3 position, Quaternion rotation)
        {
            _speed = 0f;
            _yaw = rotation.eulerAngles.y - (_car ? _car.modelYaw : 0f);
            if (_rb) { _rb.position = position; _rb.rotation = rotation; }
            transform.SetPositionAndRotation(position, rotation);
        }

        /// <summary>An autopilot drives instead of a hero (throttle -1..1, steer -1..1).</summary>
        public void Autopilot(float throttle, float steer) { _auto = true; _autoThrottle = throttle; _autoSteer = steer; }

        void Awake()
        {
            _car = GetComponent<DrivableCar>();
            if (!TryGetComponent(out _rb)) { _rb = gameObject.AddComponent<Rigidbody>(); _rb.isKinematic = true; _rb.interpolation = RigidbodyInterpolation.Interpolate; }   // DrivableCar may wake up after us
            _yaw = transform.eulerAngles.y - _car.modelYaw;
            _t = Random.value * 10f;
            if (spray) _wake = MakeWake();
        }

        void FixedUpdate()
        {
            float dt = Time.fixedDeltaTime;
            _t += dt;
            bool hero = _car.Driver != null;
            float thr = hero ? _car.Throttle : _auto ? _autoThrottle : 0f;
            float steer = hero ? _car.Steer : _auto ? _autoSteer : 0f;
            bool brake = hero && _car.Handbrake;
            _auto = false;

            // speed: throttle, coasting, braking (water drag stops a boat quickly)
            float target = thr >= 0f ? thr * maxSpeed : thr * maxReverse;
            float rate = brake ? acceleration * 2.5f : Mathf.Abs(target) < Mathf.Abs(_speed) ? acceleration * 0.9f : acceleration;
            _speed = Mathf.MoveTowards(_speed, brake ? 0f : target, rate * dt);
            // turning needs water flowing past the rudder
            _yaw += steer * turnRate * Mathf.Clamp(Mathf.Abs(_speed) / 5f, 0.15f, 1f) * Mathf.Sign(_speed == 0f ? 1f : _speed) * dt;

            var pos = _rb.position;
            var heading = Quaternion.Euler(0f, _yaw, 0f) * Vector3.forward;
            var next = pos + heading * _speed * dt;
            var w = NileWater.Instance;
            // the bank ahead (with the bow's length): bump back, never climb out of the river
            var bow = next + heading * Mathf.Sign(_speed) * (_car.Length * 0.5f + 0.8f);
            if (w && Mathf.Abs(_speed) > 0.01f && !w.IsWater(bow, 0.5f)) { _speed = -_speed * 0.2f; next = pos; }
            float y = (w ? w.surfaceY : -0.06f) + Mathf.Sin(_t * 1.7f) * bob + Mathf.Sin(_t * 2.9f + 1.3f) * bob * 0.5f;
            next.y = y;

            // the bow lifts with speed, the hull leans into turns, small rocking on the ripples
            float wantPitch = -Mathf.Clamp01(Mathf.Abs(_speed) / maxSpeed) * 5f + Mathf.Sin(_t * 1.3f) * 1.2f;
            float wantRoll = -steer * Mathf.Clamp01(Mathf.Abs(_speed) / 8f) * 8f + Mathf.Sin(_t * 1.1f + 0.5f) * 1.5f;
            _pitch = Mathf.Lerp(_pitch, wantPitch, 2.5f * dt);
            _roll = Mathf.Lerp(_roll, wantRoll, 2.5f * dt);
            _rb.MovePosition(next);
            _rb.MoveRotation(Quaternion.Euler(_pitch, _yaw, _roll) * Quaternion.Euler(0f, _car.modelYaw, 0f));

            if (_wake)
            {
                var em = _wake.emission;
                em.rateOverTime = Mathf.Abs(_speed) > 2.5f ? Mathf.Abs(_speed) * 6f : 0f;
                if (!_wake.isPlaying && Mathf.Abs(_speed) > 2.5f) _wake.Play();
            }
        }

        static Material _sprayMat;

        ParticleSystem MakeWake()
        {
            var go = new GameObject("Wake");
            go.transform.SetParent(transform, false);
            go.transform.localPosition = Quaternion.Euler(0f, -_car.modelYaw, 0f) * new Vector3(0f, 0.05f, -1.8f);
            var ps = go.AddComponent<ParticleSystem>();
            ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            var main = ps.main;
            main.startLifetime = new ParticleSystem.MinMaxCurve(0.5f, 1.1f); main.startSpeed = new ParticleSystem.MinMaxCurve(1.5f, 3.5f);
            main.startSize = new ParticleSystem.MinMaxCurve(0.25f, 0.7f); main.gravityModifier = 0.8f;
            main.startColor = new Color(1f, 1f, 1f, 0.75f); main.simulationSpace = ParticleSystemSimulationSpace.World; main.maxParticles = 400;
            var em = ps.emission; em.rateOverTime = 0f;
            var sh = ps.shape; sh.shapeType = ParticleSystemShapeType.Cone; sh.angle = 35f; sh.radius = 0.6f;
            sh.rotation = new Vector3(-60f, 180f, 0f);
            var col = ps.colorOverLifetime; col.enabled = true;
            var g = new Gradient(); g.SetKeys(new[] { new GradientColorKey(Color.white, 0f), new GradientColorKey(Color.white, 1f) },
                                             new[] { new GradientAlphaKey(0.8f, 0f), new GradientAlphaKey(0f, 1f) });
            col.color = g;
            var r = go.GetComponent<ParticleSystemRenderer>();
            if (!_sprayMat)
            {
                var sh2 = Shader.Find("Universal Render Pipeline/Particles/Unlit") ?? Shader.Find("Particles/Standard Unlit");
                if (sh2)
                {
                    _sprayMat = new Material(sh2) { name = "Spray (runtime)" };
                    _sprayMat.SetColor("_BaseColor", new Color(0.95f, 0.97f, 1f, 0.6f));
                    _sprayMat.SetFloat("_Surface", 1f);
                    _sprayMat.SetInt("_SrcBlend", (int)UnityEngine.Rendering.BlendMode.SrcAlpha);
                    _sprayMat.SetInt("_DstBlend", (int)UnityEngine.Rendering.BlendMode.OneMinusSrcAlpha);
                    _sprayMat.SetInt("_ZWrite", 0);
                    _sprayMat.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
                    _sprayMat.renderQueue = (int)UnityEngine.Rendering.RenderQueue.Transparent;
                }
            }
            if (_sprayMat) r.sharedMaterial = _sprayMat;
            r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            return ps;
        }
    }

}
