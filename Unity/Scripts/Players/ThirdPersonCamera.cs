using UnityEngine;
using UnityEngine.InputSystem;

namespace HeroesOfEgypt.Players
{
    /// <summary>
    /// Simple orbit camera for one hero (one per player in split-screen). Reads the hero's own
    /// "Look" action, keeps the camera out of walls, and is not parented to the hero.
    /// (Cinemachine can replace this later; this keeps the split-screen setup simple.)
    /// </summary>
    [RequireComponent(typeof(Camera))]
    public class ThirdPersonCamera : MonoBehaviour
    {
        public Transform target;
        public PlayerInput input;
        public Vector3 pivotOffset = new Vector3(0f, 1.6f, 0f);
        public float distance = 4.5f;
        public float minPitch = -30f, maxPitch = 70f;
        public float sensitivity = 1f;
        public LayerMask collisionMask = ~0;
        public float collisionRadius = 0.25f;

        float _yaw, _pitch = 12f, _sinceLook = 10f, _carDistance;
        InputAction _look;
        World.DrivableCar _car;
        readonly RaycastHit[] _hits = new RaycastHit[24];

        /// <summary>Follow a car (chase camera that swings behind it while driving), or null to follow the hero again.</summary>
        public void SetVehicle(World.DrivableCar car)
        {
            _car = car;
            _sinceLook = 10f;
            if (car) { _carDistance = Mathf.Clamp(car.Length * 1.15f + 2.5f, 6.5f, 15f); _yaw = car.CameraTarget.eulerAngles.y; _pitch = 12f; }
        }

        /// <summary>Look in this compass direction (test aid, cutscene hand-offs).</summary>
        public void LookYaw(float yaw, float pitch = -999f) { _yaw = yaw; if (pitch > -900f) _pitch = Mathf.Clamp(pitch, minPitch, maxPitch); _sinceLook = 0f; }

        void Start()
        {
            if (input) _look = input.actions.FindAction("Look", true);
            if (target) _yaw = target.eulerAngles.y;
        }

        void LateUpdate()
        {
            if (!target) return;
            if (_look != null)
            {
                Vector2 d = _look.ReadValue<Vector2>() * sensitivity;
                // gamepad stick gives a rate, mouse gives a delta: scale stick by frame time
                if (input && input.currentControlScheme == "Gamepad") d *= Time.deltaTime * 60f;
                _yaw += d.x;
                _pitch = Mathf.Clamp(_pitch - d.y, minPitch, maxPitch);
                _sinceLook = d.sqrMagnitude > 0.01f ? 0f : _sinceLook + Time.deltaTime;
            }

            Transform follow = _car ? _car.CameraTarget : target;
            float baseDist = _car ? _carDistance : distance;
            Vector3 offset = _car ? new Vector3(0f, Mathf.Max(2f, _car.Height + 0.6f), 0f) : pivotOffset;
            // driving: when the player is not looking around, swing back behind the car
            if (_car && _sinceLook > 0.8f && Mathf.Abs(_car.Speed) > 1.5f)
            {
                float behind = follow.eulerAngles.y;                    // stays behind when reversing too, like most driving games
                _yaw = Mathf.LerpAngle(_yaw, behind, 2.5f * Time.deltaTime);
                _pitch = Mathf.Lerp(_pitch, 12f, 2f * Time.deltaTime);
            }

            Quaternion rot = Quaternion.Euler(_pitch, _yaw, 0f);
            Vector3 pivot = follow.position + offset;
            Vector3 desired = pivot - rot * Vector3.forward * baseDist;
            Transform ignore = _car ? _car.transform : target;

            // nearest wall along the way that is not the car or the hero: a single SphereCast stops at the first collider,
            // which is often the car's own roof, and then the camera went straight through the building behind it
            float dist = baseDist;
            int n = Physics.SphereCastNonAlloc(pivot, collisionRadius, (desired - pivot).normalized, _hits, baseDist,
                                               collisionMask, QueryTriggerInteraction.Ignore);
            for (int i = 0; i < n; i++)
            {
                var h = _hits[i];
                if (h.distance <= 0f || h.transform.IsChildOf(ignore) || h.transform.IsChildOf(target)) continue;
                dist = Mathf.Min(dist, Mathf.Max(0.5f, h.distance - 0.1f));
            }

            transform.SetPositionAndRotation(pivot - rot * Vector3.forward * dist, rot);
        }
    }
}
