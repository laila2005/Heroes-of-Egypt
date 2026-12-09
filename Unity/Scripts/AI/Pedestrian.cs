using HeroesOfEgypt.Players;
using HeroesOfEgypt.World;
using UnityEngine;
using UnityEngine.AI;

namespace HeroesOfEgypt.AI
{
    /// <summary>
    /// A person in the street. Walks between random spots around their neighbourhood on the NavMesh, stops to look
    /// around, sometimes sits at an ahwa for a while, waves at heroes who come close, and stops to talk when a hero
    /// presses Interact (see DialogueUI). Talking goes through NpcDialogueClient: the game's dialogue server
    /// (Claude) when it is running, the persona's fallback lines when it is not.
    /// </summary>
    [RequireComponent(typeof(NavMeshAgent))]
    public class Pedestrian : MonoBehaviour, IInteractable, IHasPrompt, ITalkable
    {
        public Animator animator;
        public float roamRadius = 60f;
        public Vector3 home;
        [Range(0f, 1f)] public float sitChance = 0.3f;
        [Tooltip("Animator 'Speed' value that plays the walk clip (the hero blend tree uses 2.2).")]
        public float walkAnimSpeed = 2.2f;

        public NpcDialogueClient Talk { get; private set; }
        public string DisplayName => Talk && Talk.persona ? Talk.persona.displayName : name;
        public string Role { get; set; } = "";
        public string OpeningLine => null;
        public string[] QuickLines => null;

        enum State { Walking, Waiting, GoingToSeat, Sitting, Talking }
        State _state, _beforeTalk;
        NavMeshAgent _agent;
        SitPose _sit;
        Seat _seat;
        float _timer, _waveCooldown, _dodgeCheck;
        bool _homeSet;

        static readonly int SpeedId = Animator.StringToHash("Speed");
        static readonly int GroundedId = Animator.StringToHash("Grounded");
        static readonly int WaveId = Animator.StringToHash("Wave");

        static int _noControllerWarnings;

        void Awake()
        {
            _agent = GetComponent<NavMeshAgent>();
            _sit = GetComponent<SitPose>();
            Talk = GetComponent<NpcDialogueClient>();
            if (!animator) animator = GetComponentInChildren<Animator>();
        }

        /// <summary>NavMesh area of the roads (set by the scene builder): people cross streets but prefer pavements.</summary>
        public const int RoadArea = 3;
        static NavMeshPath _scratchPath;                       // created on first use (Unity forbids it in field initializers)

        bool Reachable(Vector3 p)
        {
            if (_scratchPath == null) _scratchPath = new NavMeshPath();
            return NavMesh.CalculatePath(transform.position, p, new NavMeshQueryFilter { agentTypeID = 0, areaMask = NavMesh.AllAreas }, _scratchPath) && _scratchPath.status == NavMeshPathStatus.PathComplete;
        }

        void Start()
        {
            _agent.SetAreaCost(RoadArea, 8f);
            if (!_homeSet) home = transform.position;
            _agent.speed *= Random.Range(0.85f, 1.15f);
            _agent.avoidancePriority = Random.Range(30, 70);
            _waveCooldown = Random.Range(0f, 10f);
            if (animator && animator.runtimeAnimatorController == null)
            {
                // a body without a controller: every SetFloat would log a warning each frame (and cost FPS)
                if (_noControllerWarnings++ < 3) Debug.LogWarning($"[Crowd] {name}: its Animator has no controller, so it walks without animation.", this);
                animator = null;
            }
            if (animator) animator.SetBool(GroundedId, true);
            _state = State.Waiting;
            _timer = Random.Range(0f, 4f);
        }

        public void SetHome(Vector3 centre, float radius) { home = centre; roamRadius = radius; _homeSet = true; }

        /// <summary>Saw a good deed: a wave.</summary>
        public void Cheer()
        {
            if (!animator) return;
            animator.SetTrigger(WaveId);
            _waveCooldown = Mathf.Max(_waveCooldown, 6f);
        }

        void Update()
        {
            if (!_agent.isOnNavMesh && _state != State.Sitting) return;
            _waveCooldown -= Time.deltaTime;
            switch (_state)
            {
                case State.Walking:
                    if (!_agent.pathPending && _agent.remainingDistance <= _agent.stoppingDistance + 0.15f)
                    { _state = State.Waiting; _timer = Random.Range(2f, 8f); }
                    break;
                case State.Waiting:
                    _timer -= Time.deltaTime;
                    if (_timer <= 0f)
                    {
                        if (Random.value < sitChance && TryGoSit()) break;
                        WalkSomewhere();
                    }
                    break;
                case State.GoingToSeat:
                    _timer -= Time.deltaTime;
                    if (_seat == null || (!_seat.Free && _seat.Occupant != this) || _timer <= 0f
                        || (!_agent.pathPending && _agent.pathStatus != NavMeshPathStatus.PathComplete))
                    { _seat?.Release(this); _seat = null; WalkSomewhere(); break; }       // can't reach it: give the chair back
                    if (!_agent.pathPending && _agent.remainingDistance <= 0.6f
                        && Vector3.Distance(transform.position, _seat.StandPoint) < 1.3f) SitDown();
                    break;
                case State.Sitting:
                    _timer -= Time.deltaTime;
                    if (_timer <= 0f) { StandUp(); WalkSomewhere(); }
                    break;
                case State.Talking:
                    break;
            }
            if (_state != State.Talking && _state != State.Sitting) { WaveAtHeroes(); DodgeCars(); }

            if (animator)
            {
                float v = _state == State.Sitting || _state == State.Talking ? 0f : _agent.velocity.magnitude;
                animator.SetFloat(SpeedId, v / Mathf.Max(0.1f, _agent.speed) * walkAnimSpeed, 0.15f, Time.deltaTime);
            }
        }

        void WalkSomewhere()
        {
            for (int i = 0; i < 8; i++)
            {
                var p = home + Random.insideUnitSphere * roamRadius;
                p.y = home.y;
                // pavements and squares, not the carriageway; and only places really reachable on foot
                if (NavMesh.SamplePosition(p, out var hit, 4f, ~(1 << RoadArea)) && Reachable(hit.position))
                {
                    _agent.isStopped = false;
                    if (_agent.SetDestination(hit.position)) { _state = State.Walking; return; }
                }
            }
            _state = State.Waiting; _timer = 2f;
        }

        bool TryGoSit()
        {
            Seat best = null; float bestD = 45f;
            foreach (var s in FindObjectsByType<Seat>(FindObjectsSortMode.None))
            {
                if (!s.Free) continue;
                float d = Vector3.Distance(s.transform.position, transform.position);
                if (d < bestD) { bestD = d; best = s; }
            }
            if (best == null || !best.TryOccupy(this)) return false;
            if (!NavMesh.SamplePosition(best.StandPoint, out var hit, 2f, NavMesh.AllAreas)) { best.Release(this); return false; }
            _seat = best;
            _agent.isStopped = false;
            _agent.SetDestination(hit.position);
            _state = State.GoingToSeat;
            _timer = 25f;
            return true;
        }

        void SitDown()
        {
            _agent.isStopped = true;
            _agent.updatePosition = false; _agent.updateRotation = false;
            transform.rotation = Quaternion.LookRotation(_seat.Facing);
            float hip = _sit ? _sit.HipHeight : 0.9f;
            transform.position = _seat.SeatPoint - Vector3.up * hip;
            if (_sit) _sit.sitting = true;
            _state = State.Sitting;
            _timer = Random.Range(25f, 90f);                    // tea and a game of tawla
        }

        void StandUp()
        {
            if (_sit) _sit.sitting = false;
            var stand = _seat ? _seat.StandPoint : transform.position;
            _seat?.Release(this);
            _seat = null;
            if (NavMesh.SamplePosition(stand, out var hit, 3f, NavMesh.AllAreas)) stand = hit.position;
            _agent.Warp(stand);
            _agent.updatePosition = true; _agent.updateRotation = true;
            _agent.isStopped = false;
        }

        /// <summary>Step out of the way of a car a hero is driving towards us (people look up and move aside).</summary>
        void DodgeCars()
        {
            _dodgeCheck -= Time.deltaTime;
            if (_dodgeCheck > 0f || DrivableCar.Active.Count == 0 || !_agent.isOnNavMesh) return;
            _dodgeCheck = 0.2f;
            foreach (var car in DrivableCar.Active)
            {
                if (car == null || Mathf.Abs(car.Speed) < 1.5f) continue;
                var h = car.Heading * Mathf.Sign(car.Speed);
                var to = transform.position - car.transform.position; to.y = 0f;
                float ahead = Vector3.Dot(to, h);
                if (ahead < 0f || ahead > 6f + Mathf.Abs(car.Speed) * 1.3f) continue;
                var side = Vector3.Cross(Vector3.up, h);
                float lateral = Vector3.Dot(to, side);
                if (Mathf.Abs(lateral) > 2.8f) continue;
                var aside = transform.position + side * (lateral >= 0f ? 1f : -1f) * (3.5f - Mathf.Abs(lateral));
                if (!NavMesh.SamplePosition(aside, out var hit, 2.5f, NavMesh.AllAreas)) continue;
                if (_state == State.GoingToSeat) { _seat?.Release(this); _seat = null; }
                _agent.isStopped = false;
                _agent.SetDestination(hit.position);
                _state = State.Walking;
                if (animator && _waveCooldown <= 0f) { animator.SetTrigger(WaveId); _waveCooldown = 8f; }   // a wave: "careful!"
                return;
            }
        }

        void WaveAtHeroes()
        {
            if (_waveCooldown > 0f || !animator || HeroJoinManager.Instance == null) return;
            foreach (var p in HeroJoinManager.Instance.Players)
            {
                if (p == null) continue;
                float d = Vector3.Distance(p.transform.position, transform.position);
                if (d < 4f && Random.value < 0.5f) { animator.SetTrigger(WaveId); _waveCooldown = 25f; return; }
            }
            _waveCooldown = 1.5f;
        }

        // ---------- talking ----------
        public bool Interact(HeroController hero)
        {
            if (_state == State.Talking) return false;
            if (_state == State.GoingToSeat) { _seat?.Release(this); _seat = null; _state = State.Waiting; }
            _beforeTalk = _state;
            _state = State.Talking;
            if (_agent.isOnNavMesh && _agent.updatePosition) _agent.isStopped = true;
            if (animator && _beforeTalk != State.Sitting) animator.SetTrigger(WaveId);
            DialogueUI.Open(this, hero);
            return true;
        }

        /// <summary>Called by DialogueUI every frame while talking.</summary>
        public void FaceWhileTalking(Vector3 heroPos)
        {
            if (_beforeTalk == State.Sitting) return;              // stays seated, keeps facing the table
            var d = heroPos - transform.position; d.y = 0f;
            if (d.sqrMagnitude > 0.01f)
                transform.rotation = Quaternion.Slerp(transform.rotation, Quaternion.LookRotation(d), 6f * Time.deltaTime);
        }

        public void EndTalk()
        {
            if (_state != State.Talking) return;
            if (_beforeTalk == State.Sitting) { _state = State.Sitting; return; }
            if (_agent.isOnNavMesh) _agent.isStopped = false;
            _state = State.Waiting; _timer = Random.Range(1f, 3f);
        }

        public string Prompt => "Talk to " + DisplayName + (string.IsNullOrEmpty(Role) ? "" : $" ({Role})");
    }
}
