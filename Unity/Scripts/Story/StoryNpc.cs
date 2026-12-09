using System;
using System.Collections.Generic;
using HeroesOfEgypt.AI;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.World;
using UnityEngine;
using UnityEngine.AI;

namespace HeroesOfEgypt.Story
{
    /// <summary>
    /// A story character standing (or sitting) in the world: the lantern maker, the witness, Zain's family, the professors.
    /// Heroes press Interact to talk (AI.DialogueUI); missions set the scripted opening line, quick replies and offline answers
    /// per step, or replace Interact with an action ("Give Salma the fanous"). Talking goes through NpcDialogueClient: the game's
    /// dialogue server when it runs, otherwise the best offline answer for what the player said (keywords), then the persona's lines.
    /// Can walk to a point (NavMeshAgent when on the NavMesh, a simple ground-following walk otherwise) and sit on a Seat.
    /// </summary>
    [RequireComponent(typeof(NpcDialogueClient))]
    public class StoryNpc : MonoBehaviour, IInteractable, IHasPrompt, ITalkable
    {
        [Tooltip("Id in StoryPersonas (also used when no persona asset is assigned).")]
        public string npcId = "amm_hassan";
        public string roleLabel = "";
        [TextArea(2, 5)] public string openingLine;
        public string[] quickLines;
        public bool talkable = true;
        public Animator animator;
        [Tooltip("Turn towards heroes standing close by.")]
        public bool lookAtHeroes = true;
        [Tooltip("Sit on this seat when the scene starts (Gedo on the sofa, the bawab on his chair).")]
        public Seat startSeat;
        public float walkSpeed = 1.4f;

        /// <summary>When set, Interact does this instead of opening the conversation (e.g. "Give Salma the fanous").</summary>
        public Func<HeroController, bool> OverrideInteract;
        public string OverridePrompt;

        /// <summary>Times a hero opened a conversation with this character (missions wait for it to go up).</summary>
        public int TalkCount { get; private set; }
        public HeroController LastHero { get; private set; }
        public static event Action<StoryNpc, HeroController> AnyTalked;

        NpcDialogueClient _talk;
        NpcPersona _runtime;
        string[] _defaultLines = new string[0];
        int _lineIndex;
        readonly List<(string[] keys, string reply)> _replies = new List<(string[], string)>();
        readonly List<(string[] keys, string reply)> _personaReplies = new List<(string[], string)>();
        NavMeshAgent _agent;
        SitPose _sit;
        Seat _seat;
        bool _talking, _walking, _awake;
        Vector3 _walkTarget;
        Quaternion _homeRot;

        static readonly int SpeedId = Animator.StringToHash("Speed");
        static readonly int GroundedId = Animator.StringToHash("Grounded");
        static readonly int WaveId = Animator.StringToHash("Wave");

        // ---------- ITalkable ----------
        public NpcDialogueClient Talk { get { Init(); return _talk; } }
        public string DisplayName { get { Init(); return StoryText.Mirror(_talk != null && _talk.persona != null ? _talk.persona.displayName : name); } }
        public string Role => StoryText.Mirror(roleLabel);
        public string OpeningLine => string.IsNullOrEmpty(openingLine) ? null : StoryText.Mirror(openingLine);
        public string[] QuickLines => quickLines != null && quickLines.Length > 0 ? StoryText.Mirror(quickLines) : null;
        public bool IsSitting => _seat != null;
        public bool IsWalking => _walking;
        public Seat CurrentSeat => _seat;

        public string Prompt
        {
            get
            {
                if (!isActiveAndEnabled) return null;
                if (OverrideInteract != null) return OverridePrompt;
                return talkable ? "Talk to " + DisplayName + (string.IsNullOrEmpty(roleLabel) ? "" : $" ({Role})") : null;
            }
        }

        void Awake() => Init();

        void Init()
        {
            if (_awake) return;
            _awake = true;
            _talk = GetComponent<NpcDialogueClient>();
            _agent = GetComponent<NavMeshAgent>();
            _sit = GetComponent<SitPose>();
            if (!animator) animator = GetComponentInChildren<Animator>();
            var def = StoryPersonas.Get(npcId);
            if (_talk != null)
            {
                if (_talk.persona == null) _talk.persona = StoryPersonas.Create(npcId);
                if (_talk.persona != null)
                {
                    // a private copy: offline answers are picked per message by swapping its fallback lines
                    _runtime = Instantiate(_talk.persona);
                    _runtime.name = _talk.persona.name;
                    _defaultLines = _runtime.fallbackLines ?? new string[0];
                    _talk.persona = _runtime;
                }
            }
            if (def != null)
            {
                if (string.IsNullOrEmpty(openingLine)) openingLine = def.opening;
                if ((quickLines == null || quickLines.Length == 0) && def.quick != null) quickLines = def.quick;
                if (string.IsNullOrEmpty(roleLabel)) roleLabel = def.role ?? "";
                foreach (var r in def.replies) _personaReplies.Add((Split(r.keys), r.reply));
            }
            // lines after the opening one (the opening is shown by DialogueUI itself)
            if (_defaultLines.Length > 1 && def != null && _defaultLines[0] == def.opening)
            {
                var rest = new string[_defaultLines.Length - 1];
                Array.Copy(_defaultLines, 1, rest, 0, rest.Length);
                _defaultLines = rest;
            }
        }

        void OnEnable() { DialogueUI.PlayerSaid += OnPlayerSaid; }
        void OnDisable() { DialogueUI.PlayerSaid -= OnPlayerSaid; }

        void Start()
        {
            _homeRot = transform.rotation;
            if (animator) animator.SetBool(GroundedId, true);
            if (startSeat != null) SitOn(startSeat);
        }

        // ---------- what the character says ----------

        static string[] Split(string keys) => (keys ?? "").ToLowerInvariant().Split(new[] { '|', ',' }, StringSplitOptions.RemoveEmptyEntries);

        /// <summary>Offline answer for messages containing any of the keywords ("where|went|direction"). Mission answers win over persona answers.</summary>
        public void AddReply(string keys, string reply) { Init(); _replies.Add((Split(keys), reply)); }
        public void ClearReplies() => _replies.Clear();

        /// <summary>Replace the lines used, in order, when nothing matches (e.g. a professor's follow-up questions).</summary>
        public void SetLines(params string[] lines) { Init(); _defaultLines = lines ?? new string[0]; _lineIndex = 0; }

        public void SetContext(string missionContext) { Init(); if (_talk) _talk.missionContext = missionContext; }

        void OnPlayerSaid(ITalkable who, string msg)
        {
            if (!ReferenceEquals(who, this) || _runtime == null) return;
            string reply = BestReply(msg, _replies) ?? BestReply(msg, _personaReplies);
            if (reply == null && _defaultLines.Length > 0)
            {
                reply = _defaultLines[Mathf.Min(_lineIndex, _defaultLines.Length - 1)];
                if (_lineIndex < _defaultLines.Length - 1) _lineIndex++; else _lineIndex = 0;
            }
            // NpcDialogueClient picks fallbackLines[i % length]: with one line it is always this one
            if (reply != null) _runtime.fallbackLines = new[] { reply };
        }

        static string BestReply(string msg, List<(string[] keys, string reply)> list)
        {
            if (string.IsNullOrEmpty(msg)) return null;
            string m = msg.ToLowerInvariant();
            string best = null; int bestScore = 0;
            foreach (var (keys, reply) in list)
            {
                int score = 0;
                foreach (var k in keys) if (k.Length > 0 && m.Contains(k.Trim())) score++;
                if (score > bestScore) { bestScore = score; best = reply; }
            }
            return best;
        }

        /// <summary>A subtitle line from this character (no dialogue panel).</summary>
        public void Say(string line, float seconds = 4f) => StoryEvents.Subtitle(DisplayName, line, seconds);

        // ---------- interaction ----------
        public bool Interact(HeroController hero)
        {
            if (!isActiveAndEnabled || hero == null) return false;
            if (OverrideInteract != null) return OverrideInteract(hero);
            if (!talkable || _talking) return false;
            Init();
            _talking = true;
            StopWalking();
            if (animator && _seat == null) animator.SetTrigger(WaveId);
            TalkCount++;
            LastHero = hero;
            AnyTalked?.Invoke(this, hero);
            DialogueUI.Open(this, hero);
            return true;
        }

        public void FaceWhileTalking(Vector3 heroPos)
        {
            if (_seat != null) return;
            Face(heroPos, 6f);
        }

        public void EndTalk() { _talking = false; }

        void Face(Vector3 p, float speed)
        {
            var d = p - transform.position; d.y = 0f;
            if (d.sqrMagnitude > 0.01f)
                transform.rotation = Quaternion.Slerp(transform.rotation, Quaternion.LookRotation(d), speed * Time.deltaTime);
        }

        public void Wave() { if (animator && _seat == null) animator.SetTrigger(WaveId); }

        // ---------- moving ----------

        /// <summary>Teleport (standing up first) and face a yaw in degrees.</summary>
        public void Warp(Vector3 pos, float yaw)
        {
            StandUp();
            StopWalking();
            if (_agent != null && _agent.enabled && _agent.isOnNavMesh) _agent.Warp(pos);
            transform.SetPositionAndRotation(pos, Quaternion.Euler(0f, yaw, 0f));
            _homeRot = transform.rotation;
        }

        public void Warp(Transform spot) { if (spot) Warp(spot.position, spot.eulerAngles.y); }

        public void WalkTo(Vector3 target, float speed = -1f)
        {
            StandUp();
            _walkTarget = target;
            _walking = true;
            float s = speed > 0f ? speed : walkSpeed;
            if (_agent != null && _agent.enabled && _agent.isOnNavMesh)
            {
                _agent.speed = s;
                _agent.isStopped = false;
                if (NavMesh.SamplePosition(target, out var hit, 4f, NavMesh.AllAreas)) _agent.SetDestination(hit.position);
                else _agent.SetDestination(target);
            }
            else walkSpeed = s;
        }

        public void StopWalking()
        {
            _walking = false;
            if (_agent != null && _agent.enabled && _agent.isOnNavMesh) _agent.isStopped = true;
        }

        public bool Arrived(float within = 0.6f) => !_walking || StoryHeroes.Flat(transform.position, _walkTarget) <= within;

        public bool SitOn(Seat seat)
        {
            if (seat == null) return false;
            if (_seat == seat) return true;
            StandUp();
            if (!seat.TryOccupy(this)) return false;
            StopWalking();
            _seat = seat;
            if (_agent != null) _agent.enabled = false;
            transform.rotation = Quaternion.LookRotation(seat.Facing);
            float hip = _sit ? _sit.HipHeight : 0.9f;
            transform.position = seat.SeatPoint - Vector3.up * hip;
            if (_sit) _sit.sitting = true;
            return true;
        }

        public void StandUp()
        {
            if (_seat == null) return;
            var stand = _seat.StandPoint;
            _seat.Release(this);
            _seat = null;
            if (_sit) _sit.sitting = false;
            transform.position = stand;
            if (_agent != null)
            {
                _agent.enabled = true;
                if (_agent.isOnNavMesh) _agent.Warp(stand);
            }
        }

        void Update()
        {
            float speed = 0f;
            if (_walking)
            {
                if (_agent != null && _agent.enabled && _agent.isOnNavMesh)
                {
                    speed = _agent.velocity.magnitude;
                    if (!_agent.pathPending && _agent.remainingDistance <= _agent.stoppingDistance + 0.2f) _walking = false;
                }
                else
                {
                    // simple walk without a NavMesh (inside the flat, on the campus plaza): straight line, feet on the ground
                    var to = _walkTarget - transform.position; to.y = 0f;
                    float d = to.magnitude;
                    if (d < 0.25f) _walking = false;
                    else
                    {
                        var step = to / d * Mathf.Min(d, walkSpeed * Time.deltaTime);
                        var p = transform.position + step;
                        if (Physics.Raycast(p + Vector3.up * 1.2f, Vector3.down, out var g, 3f, ~0, QueryTriggerInteraction.Ignore)
                            && !g.collider.transform.IsChildOf(transform)) p.y = g.point.y;
                        transform.position = p;
                        transform.rotation = Quaternion.Slerp(transform.rotation, Quaternion.LookRotation(to), 8f * Time.deltaTime);
                        speed = walkSpeed;
                    }
                }
            }
            else if (!_talking && _seat == null && lookAtHeroes)
            {
                var h = StoryHeroes.Nearest(transform.position, out float dist);
                if (h != null && dist < 4f) Face(h.transform.position, 2.5f);
                else transform.rotation = Quaternion.Slerp(transform.rotation, _homeRot, 1.5f * Time.deltaTime);
            }

            if (animator)
            {
                // the locomotion blend tree: 0 idle, 2.2 walk, 4.5+ run
                float anim = speed < 0.1f ? 0f : speed < 2.2f ? 2.2f : speed;
                animator.SetFloat(SpeedId, anim, 0.12f, Time.deltaTime);
            }
        }

        /// <summary>Remember the current facing as the one to return to when heroes walk away.</summary>
        public void SetHomeFacing() => _homeRot = transform.rotation;

        /// <summary>A bone of the character model by name, e.g. "Hand.R" (null if not found).</summary>
        public Transform FindBone(params string[] names)
        {
            foreach (var t in GetComponentsInChildren<Transform>(true))
                foreach (var n in names)
                    if (string.Equals(t.name, n, StringComparison.OrdinalIgnoreCase)) return t;
            return null;
        }
    }
}
