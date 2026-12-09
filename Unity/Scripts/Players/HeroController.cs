using System.Collections.Generic;
using HeroesOfEgypt.Gameplay;
using HeroesOfEgypt.World;
using UnityEngine;
using UnityEngine.InputSystem;

namespace HeroesOfEgypt.Players
{
    /// <summary>
    /// Third-person on-foot movement for Zain and Nour (CharacterController + Input System).
    /// Each hero has its own PlayerInput, so two players can play at once in split-screen.
    /// Works without animations; if an Animator is assigned it gets "Speed" and "Grounded".
    /// </summary>
    [RequireComponent(typeof(CharacterController), typeof(PlayerInput))]
    public class HeroController : MonoBehaviour
    {
        [Header("Movement")]
        public float walkSpeed = 2.2f;
        public float runSpeed = 4.5f;
        public float sprintSpeed = 7.0f;
        public float turnSmoothTime = 0.08f;
        public float jumpHeight = 1.1f;
        public float gravity = -20f;

        [Header("References")]
        [Tooltip("The camera that follows this hero (its own split-screen camera).")]
        public Transform cameraTransform;
        public Animator animator;
        public float interactRadius = 2f;

        CharacterController _cc;
        PlayerInput _input;
        HeroStats _stats;
        InputAction _move, _sprint, _jump, _interact, _drive, _horn;
        float _verticalVelocity, _turnVelocity, _animSpeed;
        bool _wantExit;
        Vector3 _lastSafe; bool _hasSafe; float _safeTimer;
        float _lastFallAt = -99f; int _falls;
        bool _wasGrounded = true;
        /// <summary>Falling faster than this (m/s) when landing hurts (about a 4 m drop with this gravity).</summary>
        const float HurtFallSpeed = 13f;

        /// <summary>True while the hero is down after losing all their health.</summary>
        public bool Fainting { get; private set; }

        public float CurrentSpeed { get; private set; }
        /// <summary>True while a conversation (or a cutscene) has the controls.</summary>
        public bool InputLocked { get; set; }
        /// <summary>Held still, gravity off: between levels, while the old level's rooms are hidden and before the hero
        /// stands at the next start (a hero in a top-floor flat would otherwise drop to the street).</summary>
        public bool Held { get; set; }
        /// <summary>The chair this hero is sitting on, or null.</summary>
        public Seat CurrentSeat { get; private set; }
        /// <summary>The car / ambulance / bus this hero is in, or null.</summary>
        public DrivableCar CurrentVehicle { get; private set; }
        public bool IsDriving => CurrentVehicle != null && CurrentVehicle.Driver == this;
        SitPose _sitPose;
        Renderer[] _bodyRenderers;

        void Awake()
        {
            _cc = GetComponent<CharacterController>();
            _input = GetComponent<PlayerInput>();
            _stats = GetComponent<HeroStats>();
            _sitPose = GetComponent<SitPose>();
            if (!GetComponent<Audio.Footsteps>()) gameObject.AddComponent<Audio.Footsteps>();
        }

        // Start (not OnEnable): PlayerInput gives each player its own copy of the actions during
        // its own initialisation, so read them only after every component is set up.
        void Start()
        {
            var a = _input.actions;
            _move = a.FindAction("Move", true);
            _sprint = a.FindAction("Sprint", true);
            _jump = a.FindAction("Jump", true);
            _interact = a.FindAction("Interact", true);
            _drive = a.FindAction("Drive", false);              // gamepad triggers (optional): right = gas, left = brake
            _horn = a.FindAction("Horn", false);                // H / gamepad Y: the horn while driving
        }

        void Update()
        {
            if (_move == null) return;
            if (_stats != null && _stats.Fainted && !Fainting) StartCoroutine(Faint());
            Vector2 m = _move.ReadValue<Vector2>();

            // in a car: the driver steers (Move), uses the triggers or W/S for gas and brake, Jump = handbrake;
            // Interact gets out once the car is slow enough
            if (CurrentVehicle != null)
            {
                if (animator) { animator.SetFloat("Speed", 0f); animator.SetBool("Grounded", true); }
                CurrentSpeed = 0f;
                if (!InputLocked && _interact.WasPressedThisFrame())
                {
                    // E in the air while the helicopter is already landing: cancel the landing, the pilot flies again
                    if (_wantExit && IsDriving && CurrentVehicle.IsAircraft && !CurrentVehicle.Heli.Landed)
                    { _wantExit = false; CurrentVehicle.Heli.CancelAutoLand("Landing cancelled - you have the controls"); }
                    else _wantExit = true;                                                  // E while rolling: brake, then get out
                }
                if (IsDriving && !InputLocked && _horn != null && _horn.WasPressedThisFrame()) CurrentVehicle.Honk();
                if (IsDriving && !InputLocked && CurrentVehicle.Siren != null && SirenTogglePressed())
                {
                    HeroesOfEgypt.UI.GameSettings.SirenSound = !HeroesOfEgypt.UI.GameSettings.SirenSound;
                    HeroesOfEgypt.Story.StoryEvents.Toast(HeroesOfEgypt.UI.GameSettings.SirenSound
                        ? "Siren sound on" : "Siren sound off - the lights keep flashing");
                }
                // the car radio: anyone in the vehicle can change the station
                if (!InputLocked && HeroesOfEgypt.Audio.CarRadio.Instance)
                {
                    int r = RadioStepPressed();
                    if (r != 0) HeroesOfEgypt.Audio.CarRadio.Instance.Step(r);
                }
                if (IsDriving && CurrentVehicle.IsAircraft)
                {
                    // helicopter: stick = forward / turn, Space / right trigger = up, Shift / left trigger = down
                    float pedal = _drive != null ? _drive.ReadValue<float>() : 0f;
                    float climb = Mathf.Abs(pedal) > 0.05f ? pedal : (_jump.IsPressed() ? 1f : 0f) - (_sprint.IsPressed() ? 1f : 0f);
                    var heli = CurrentVehicle.Heli;
                    // the automatic landing gave up (a building in the way): back to the pilot
                    if (_wantExit && !heli.Landed && heli.LandingAborted) _wantExit = false;
                    // climbing (Space / right trigger) also cancels a landing
                    if (_wantExit && !heli.Landed && !InputLocked && climb > 0.5f)
                    { _wantExit = false; heli.CancelAutoLand("Landing cancelled - climbing"); }
                    if (_wantExit)
                    {
                        if (!heli.AutoLanding && !heli.Landed) heli.AutoLand();
                        // while it comes down the pilot can still slide it sideways and forward, away from a wall
                        CurrentVehicle.SetInput(InputLocked ? 0f : m.y * 0.35f, InputLocked ? 0f : m.x * 0.6f, false);
                        CurrentVehicle.SetFlight(-1f);
                    }
                    else { CurrentVehicle.SetInput(InputLocked ? 0f : m.y, InputLocked ? 0f : m.x, false); CurrentVehicle.SetFlight(InputLocked ? 0f : climb); }
                }
                else if (IsDriving)
                {
                    float pedal = _drive != null ? _drive.ReadValue<float>() : 0f;
                    float throttle = Mathf.Abs(pedal) > 0.05f ? pedal : m.y;
                    if (_wantExit) CurrentVehicle.SetInput(0f, 0f, true);
                    else CurrentVehicle.SetInput(InputLocked ? 0f : throttle, InputLocked ? 0f : m.x, !InputLocked && _jump.IsPressed());
                }
                if (_wantExit && CurrentVehicle.IsBoat && CurrentVehicle.ExitPrompt == null)
                {
                    _wantExit = false;                                                       // mid-river: keep steering
                    Story.StoryEvents.Toast("Steer to a dock or the bank to step off");
                }
                if (_wantExit && CurrentVehicle.ExitPrompt != null) { _wantExit = false; ExitVehicle(); }
                return;
            }

            // sitting at an ahwa: rest (energy comes back), Interact / jump / walk to stand up
            if (CurrentSeat != null)
            {
                _stats?.AddEnergy(4f * Time.deltaTime);
                if (animator) { animator.SetFloat("Speed", 0f); animator.SetBool("Grounded", true); }
                CurrentSpeed = 0f;
                if (!InputLocked && (_interact.WasPressedThisFrame() || _jump.WasPressedThisFrame() || m.sqrMagnitude > 0.3f)) StandUp();
                return;
            }
            if (Held)
            {
                _verticalVelocity = 0f; _wasGrounded = true; CurrentSpeed = 0f;
                if (animator) { animator.SetFloat("Speed", 0f); animator.SetBool("Grounded", true); }
                return;
            }
            if (InputLocked) { m = Vector2.zero; }
            bool sprinting = _sprint.IsPressed() && (_stats == null || _stats.CanSprint) && m.sqrMagnitude > 0.01f;
            float target = m.magnitude < 0.6f ? walkSpeed : runSpeed;
            if (sprinting) { target = sprintSpeed; _stats?.SpendSprint(Time.deltaTime); }
            target *= Mathf.Clamp01(m.magnitude);

            Vector3 dir = Vector3.zero;
            if (m.sqrMagnitude > 0.0001f)
            {
                Vector3 fwd = cameraTransform ? Vector3.ProjectOnPlane(cameraTransform.forward, Vector3.up).normalized : Vector3.forward;
                Vector3 right = Vector3.Cross(Vector3.up, fwd);
                dir = (fwd * m.y + right * m.x).normalized;
                float yaw = Mathf.Atan2(dir.x, dir.z) * Mathf.Rad2Deg;
                float smooth = Mathf.SmoothDampAngle(transform.eulerAngles.y, yaw, ref _turnVelocity, turnSmoothTime);
                transform.rotation = Quaternion.Euler(0f, smooth, 0f);
            }

            bool grounded = _cc.isGrounded;
            // a hard landing (off a wall, a bridge, a roof) hurts; jumping and stairs never do
            if (grounded && !_wasGrounded && _verticalVelocity < -HurtFallSpeed) LandHard(-_verticalVelocity);
            _wasGrounded = grounded;
            if (grounded && _verticalVelocity < 0f) _verticalVelocity = -2f;
            if (grounded && !InputLocked && _jump.WasPressedThisFrame()) _verticalVelocity = Mathf.Sqrt(jumpHeight * -2f * gravity);
            _verticalVelocity += gravity * Time.deltaTime;

            Vector3 velocity = dir * target + Vector3.up * _verticalVelocity;
            _cc.Move(velocity * Time.deltaTime);
            CurrentSpeed = target;

            if (!InputLocked && _interact.WasPressedThisFrame()) TryInteract();

            if (animator)
            {
                // legs follow how fast the hero really moves (not the wish): no running on the spot against a wall
                var hv = _cc.velocity; hv.y = 0f;
                _animSpeed = Mathf.Lerp(_animSpeed, Mathf.Min(hv.magnitude, target + 0.5f), 12f * Time.deltaTime);
                animator.SetFloat("Speed", _animSpeed);
                animator.SetBool("Grounded", grounded);
            }

            // remember where we last stood on solid ground (twice a second)
            _safeTimer -= Time.deltaTime;
            if (grounded && _safeTimer <= 0f)
            {
                _safeTimer = 0.5f;
                if (Physics.Raycast(transform.position + Vector3.up * 0.5f, Vector3.down, 1.5f, ~0, QueryTriggerInteraction.Ignore))
                { _lastSafe = transform.position; _hasSafe = true; }
            }
            // safety net: slipped through a gap in the map -> back to the last safe spot (or, after a level start or a bus
            // ride, the spot the hero was put on). Falling again and again from there: the nearest walkable ground.
            if (transform.position.y < -5f)
            {
                _falls = Time.time - _lastFallAt < 6f ? _falls + 1 : 1;
                _lastFallAt = Time.time;
                if (_hasSafe && _falls < 3) Teleport(_lastSafe + Vector3.up * 0.3f);
                else Respawn();
            }
        }

        // ---------- health ----------

        /// <summary>Lose health (a car crash, a fall). At 0 the hero faints.</summary>
        public void Hurt(float amount, string reason)
        {
            if (_stats != null && !Fainting) _stats.Hurt(amount, reason);
        }

        void LandHard(float speed)
        {
            float h = speed * speed / (-2f * gravity);
            float dmg = Mathf.Min(90f, (speed - 12f) * 7f);
            Debug.Log($"[HoE Health] {name} landed hard after a {h:0.0} m fall.");
            var thud = Audio.SoundBank.Get("Foot_Land");
            if (thud) AudioSource.PlayClipAtPoint(thud, transform.position, 1f);
            Hurt(dmg, "fall");
        }

        /// <summary>Out of health: in a story level the level starts again (everyone healed); in the open city a
        /// neighbour helps the hero up and they carry on with some health back.</summary>
        System.Collections.IEnumerator Faint()
        {
            Fainting = true;
            string who = _stats ? _stats.displayName : "The hero";
            string them = _stats != null && _stats.hero == HeroId.Nour ? "her" : "him";
            Debug.Log($"[HoE Health] {name} fainted.");
            Missions.StoryMission level = null;
            foreach (var mi in Missions.MissionManager.Active)
                if (mi is Missions.StoryMission sm && sm.State == Missions.MissionState.Active) level = sm;
            if (level != null)
            {
                level.FailFromOutside($"{who} got hurt and has to rest. Be careful on the road - try again!");
                _stats.SetHealth(100f);
                Fainting = false;
                yield break;
            }
            InputLocked = true;
            if (CurrentVehicle != null) ExitVehicle();
            Story.StoryEvents.Fade(1f, 0.6f);
            yield return new WaitForSeconds(1.5f);
            _stats.SetHealth(60f);
            Story.StoryEvents.Toast($"{who} was hurt - a kind neighbour helped {them} up and gave {them} water. Take care!");
            Story.StoryEvents.Fade(0f, 0.9f);
            yield return new WaitForSeconds(0.5f);
            InputLocked = false;
            Fainting = false;
        }

        void TryInteract()
        {
            foreach (var i in NearbyInteractables())
                if (i.Interact(this)) return;
        }

        static readonly Collider[] Hits = new Collider[64];

        /// <summary>Usable things within reach, nearest first (people before chairs when equally close).</summary>
        List<IInteractable> NearbyInteractables()
        {
            int count = Physics.OverlapSphereNonAlloc(transform.position + Vector3.up * 0.9f, interactRadius, Hits, ~0, QueryTriggerInteraction.Collide);
            var found = new List<(IInteractable i, float d)>();
            // what the objective marker points at wins over a bystander standing just as close ("Talk to Yara" talks to Yara)
            Transform goal = null;
            Missions.Mission hud = null;
            foreach (var m in Missions.MissionManager.Active) if (m && (hud == null || m.HudPriority > hud.HudPriority)) hud = m;
            try { goal = hud ? hud.ObjectiveTarget : null; } catch { goal = null; }
            // "take a seat": any chair will do, so every chair beats the students sitting at the table (pressing E by a
            // chair used to open a chat with the girl next to it instead)
            bool seatGoal = goal != null && goal.GetComponentInParent<Seat>() != null;
            // the person the objective points at (an examiner, a guide): passers-by come second
            var goalPerson = goal != null && !seatGoal ? goal.GetComponentInParent<IInteractable>() as AI.ITalkable : null;
            for (int k = 0; k < count; k++)
            {
                var h = Hits[k];
                var i = h.GetComponentInParent<IInteractable>();
                if (i == null || ReferenceEquals(i, this) || found.Exists(f => ReferenceEquals(f.i, i))) continue;
                var cp = h.ClosestPoint(transform.position);
                float d = Vector3.Distance(transform.position, cp);
                // people are talked to face to face, never through a wall (a chat with someone nobody can see)
                if (i is AI.ITalkable && i is Component tc && tc && WallBetween(tc.transform)) continue;
                if (i is Seat) d += 0.3f;
                // what the hero is facing wins over something equally close behind or beside them
                var to = cp - transform.position; to.y = 0f;
                if (to.sqrMagnitude > 0.01f) d += (1f - Vector3.Dot(transform.forward, to.normalized)) * 0.75f;
                if (seatGoal && i is Seat) d -= 1.5f;
                else if (goal != null && i is Component ic && ic && (ic.transform == goal || ic.transform.IsChildOf(goal) || goal.IsChildOf(ic.transform))) d -= 1.5f;
                else if (goalPerson != null && i is AI.Pedestrian) d += 0.6f;
                found.Add((i, d));
            }
            // ...and can be talked to across a table or a counter (the panel behind its table, a clerk behind a desk),
            // a little further than arm's reach
            if (goalPerson is IInteractable gi && goalPerson is Component gc && gc && !found.Exists(f => ReferenceEquals(f.i, gi)))
            {
                var off = gc.transform.position - transform.position;
                float dy = Mathf.Abs(off.y); off.y = 0f;
                if (off.magnitude < interactRadius + 1.6f && dy < 1.5f && !WallBetween(gc.transform)) found.Add((gi, off.magnitude - 1.5f));
            }
            found.Sort((a, b) => a.d.CompareTo(b.d));
            return found.ConvertAll(f => f.i);
        }

        static readonly RaycastHit[] WallHits = new RaycastHit[8];

        /// <summary>A wall between the hero and that person: blocked at waist AND head height (a counter, a table or a
        /// hanging lantern only blocks one of the two, a wall or a shop front blocks both).</summary>
        bool WallBetween(Transform other) => Blocked(other, 1.0f) && Blocked(other, 1.6f);

        bool Blocked(Transform other, float h)
        {
            var a = transform.position + Vector3.up * h;
            var b = other.position + Vector3.up * h;
            var d = b - a;
            float len = d.magnitude;
            if (len < 0.3f) return false;
            int n = Physics.RaycastNonAlloc(a, d / len, WallHits, len, ~0, QueryTriggerInteraction.Ignore);
            for (int k = 0; k < n; k++)
            {
                var c = WallHits[k].collider;
                if (!c || c.attachedRigidbody || c.transform.IsChildOf(transform) || c.transform.IsChildOf(other) || other.IsChildOf(c.transform)) continue;
                if (c.GetComponentInParent<AI.ITalkable>() != null || c.GetComponentInParent<HeroController>() != null) continue;   // people in between
                if (c is CharacterController) continue;
                return true;
            }
            return false;
        }

        /// <summary>Test aid: everything within reach, nearest first, with what each would say.</summary>
        public string DebugNearby()
        {
            var sb = new System.Text.StringBuilder();
            int raw = Physics.OverlapSphereNonAlloc(transform.position + Vector3.up * 0.9f, interactRadius, Hits, ~0, QueryTriggerInteraction.Collide);
            sb.Append(raw).Append(" colliders: ");
            for (int k = 0; k < raw && k < 8; k++) sb.Append(Hits[k] ? Hits[k].name : "?").Append(", ");
            sb.Append("| ");
            foreach (var i in NearbyInteractables())
            {
                var mb = i as MonoBehaviour;
                sb.Append(mb ? mb.name : i.GetType().Name);
                if (i is IHasPrompt hp) sb.Append('=').Append(string.IsNullOrEmpty(hp.Prompt) ? "-" : hp.Prompt);
                sb.Append("; ");
            }
            return sb.ToString();
        }

        string _prompt; float _promptTimer;

        /// <summary>What pressing Interact would do right now ("Talk to Mona"), for the on-screen hint (refreshed 5x a second).</summary>
        public string NearestPrompt()
        {
            if (InputLocked) return null;
            if (CurrentVehicle != null) return IsDriving ? CurrentVehicle.DriveHint : CurrentVehicle.PassengerHint;
            if (CurrentSeat != null) return "Stand up";
            if (Time.unscaledTime < _promptTimer) return _prompt;
            _promptTimer = Time.unscaledTime + 0.2f;
            _prompt = FindPrompt();
            return _prompt;
        }

        string FindPrompt()
        {
            foreach (var i in NearbyInteractables())
            {
                if (i is IHasPrompt hp && !string.IsNullOrEmpty(hp.Prompt)) return hp.Prompt;
                if (!(i is IHasPrompt)) return "Interact";
            }
            return null;
        }

        public bool SitOn(Seat seat)
        {
            if (CurrentSeat != null || seat == null || !seat.TryOccupy(this)) return false;
            CurrentSeat = seat;
            _cc.enabled = false;
            transform.rotation = Quaternion.LookRotation(seat.Facing);
            float hip = _sitPose ? _sitPose.HipHeight : 0.9f;
            transform.position = seat.SeatPoint - Vector3.up * hip;
            if (_sitPose) _sitPose.sitting = true;
            return true;
        }

        public void StandUp()
        {
            if (CurrentSeat == null) return;
            var stand = CurrentSeat.StandPoint;
            CurrentSeat.Release(this);
            CurrentSeat = null;
            if (_sitPose) _sitPose.sitting = false;
            transform.position = stand;
            _cc.enabled = true;
            _verticalVelocity = 0f;
        }

        // ---------- vehicles ----------

        /// <summary>Called by DrivableCar.Interact: sit in the car (hidden inside it) and hand the camera to the car.</summary>
        public void EnterVehicle(DrivableCar car, bool asDriver, Vector3 seatLocal)
        {
            if (CurrentSeat != null) StandUp();
            _wantExit = false;
            CurrentVehicle = car;
            _cc.enabled = false;
            transform.SetParent(car.transform, true);
            // open boats: the hero sits in the seat for everyone to see; closed cars: hidden inside
            bool seated = car.openTop && car.SeatsAreHips && _sitPose != null;
            transform.localPosition = seated ? seatLocal - Vector3.up * (_sitPose.HipHeight / Mathf.Max(0.01f, car.transform.lossyScale.y)) : seatLocal;
            transform.localRotation = Quaternion.Euler(0f, -car.modelYaw, 0f);
            if (seated) _sitPose.sitting = true; else ShowBody(false);
            var cam = cameraTransform ? cameraTransform.GetComponent<ThirdPersonCamera>() : null;
            if (cam) cam.SetVehicle(car);
            Debug.Log($"[HoE Drive] {name} got in {car.displayName} as {(asDriver ? "driver" : "passenger")}.");
        }

        /// <summary>Get out on this seat's side (or wherever there is room) and take the camera back.</summary>
        public void ExitVehicle()
        {
            var car = CurrentVehicle;
            if (car == null) return;
            bool driver = car.Driver == this;
            car.Leave(this);
            var p = car.ExitPoint(driver);
            CurrentVehicle = null;
            transform.SetParent(null, true);
            var h = car.Heading;
            transform.rotation = Quaternion.LookRotation(new Vector3(h.x, 0f, h.z).sqrMagnitude > 1e-4f ? h : Vector3.forward);
            Teleport(p);
            if (_sitPose != null && CurrentSeat == null) _sitPose.sitting = false;
            ShowBody(true);
            var cam = cameraTransform ? cameraTransform.GetComponent<ThirdPersonCamera>() : null;
            if (cam) cam.SetVehicle(null);
            Debug.Log($"[HoE Drive] {name} got out of {car.displayName} at {p}.");
        }

        void ShowBody(bool show)
        {
            if (_bodyRenderers == null)
            {
                var cam = cameraTransform;
                var list = new List<Renderer>();
                foreach (var r in GetComponentsInChildren<Renderer>(true))
                    if (!cam || !r.transform.IsChildOf(cam)) list.Add(r);
                _bodyRenderers = list.ToArray();
            }
            foreach (var r in _bodyRenderers) if (r) r.enabled = show;
        }

        /// <summary>N on this hero's keyboard or D-pad down on their gamepad: the ambulance siren sound on/off.</summary>
        bool SirenTogglePressed()
        {
            if (_input == null) return false;
            foreach (var d in _input.devices)
            {
                if (d is Keyboard k && k.nKey.wasPressedThisFrame) return true;
                if (d is Gamepad g && g.dpad.down.wasPressedThisFrame) return true;
            }
            return false;
        }

        /// <summary>R / D-pad right on this hero's own devices: next radio station (+1); D-pad left: the previous one (-1).</summary>
        int RadioStepPressed()
        {
            if (_input == null) return 0;
            foreach (var d in _input.devices)
            {
                if (d is Keyboard k && k.rKey.wasPressedThisFrame && !k.ctrlKey.isPressed) return k.shiftKey.isPressed ? -1 : 1;
                if (d is Gamepad g)
                {
                    if (g.dpad.right.wasPressedThisFrame) return 1;
                    if (g.dpad.left.wasPressedThisFrame) return -1;
                }
            }
            return 0;
        }

        public void Teleport(Vector3 pos)
        {
            _cc.enabled = false;
            transform.position = pos;
            _cc.enabled = true;
            _verticalVelocity = 0f;
            _wasGrounded = true;                                                         // a placement is never a fall
            // the spot a hero is put on (a level start, a bus stop, beside a car) is their new "last solid ground": a fall
            // right after it must not carry them back to where they stood before (the Downtown spawn, 49 km from the
            // campus where Orientation Day starts)
            _hasSafe = Physics.Raycast(pos + Vector3.up * 0.5f, Vector3.down, 3f, ~0, QueryTriggerInteraction.Ignore);
            if (_hasSafe) _lastSafe = pos;
            _safeTimer = 0.5f;
        }

        void Respawn()
        {
            // the nearest walkable ground to where the hero last stood (or was put), so a fall never sends them across the map
            var near = _hasSafe ? _lastSafe : transform.position;
            if (UnityEngine.AI.NavMesh.SamplePosition(new Vector3(near.x, Mathf.Max(near.y, 0f), near.z), out var nav, 40f, UnityEngine.AI.NavMesh.AllAreas))
            {
                Teleport(nav.position + Vector3.up * 0.3f);
                return;
            }
            var spawn = HeroJoinManager.Instance ? HeroJoinManager.Instance.GetSpawn(_input.playerIndex) : Vector3.up * 5f;
            Teleport(spawn);
        }
    }

    /// <summary>Anything a hero can press "Interact" on: ful cart, NPC, delivery point, lantern workshop...</summary>
    public interface IInteractable
    {
        bool Interact(HeroController hero);
    }
}
