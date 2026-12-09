using System;
using UnityEngine;
using UnityEngine.AI;

namespace HeroesOfEgypt.Story
{
    /// <summary>
    /// The pickpocket at Al-Hussein. Runs off after the snatch, hides in Khan el-Khalili, and flees on the NavMesh when a
    /// hero comes close. He gets tired; when a hero stays right next to him (about 2 m) for about 1.5 s he is cornered and
    /// gives up. Nobody touches him: the Tourist Police officer makes the arrest and he walks away with the officer.
    /// Without a NavMesh he simply stays at his hiding spot, so the mission can still be finished.
    /// </summary>
    [RequireComponent(typeof(NavMeshAgent))]
    public class StoryThief : MonoBehaviour
    {
        public enum State { Waiting, Running, Hiding, Fleeing, Cornered, Escorted }

        public Animator animator;
        public float runSpeed = 5.4f;
        public float tiredSpeed = 3.6f;
        [Tooltip("Seconds of fleeing until he is at his slowest.")]
        public float tireSeconds = 35f;
        public float noticeDistance = 13f;
        public float cornerDistance = 2.2f;
        public float cornerSeconds = 1.5f;
        [Tooltip("Never runs further than this from where the chase started (keeps him inside the baked NavMesh).")]
        public float leash = 140f;

        public State Current { get; private set; } = State.Waiting;
        /// <summary>0..1, how close he is to giving up (for the HUD objective text).</summary>
        public float CornerProgress => Mathf.Clamp01(_corner / Mathf.Max(0.1f, cornerSeconds));
        public event Action Cornered;

        NavMeshAgent _agent;
        Vector3 _hideout, _chaseCentre, _home;
        Quaternion _homeRot;
        float _fleeTime, _corner, _replan;
        Transform _escort;
        static readonly int SpeedId = Animator.StringToHash("Speed");
        static readonly int GroundedId = Animator.StringToHash("Grounded");

        bool OnNav => _agent != null && _agent.enabled && _agent.isOnNavMesh;

        void Awake()
        {
            _agent = GetComponent<NavMeshAgent>();
            if (!animator) animator = GetComponentInChildren<Animator>();
            _home = transform.position; _homeRot = transform.rotation;
        }

        void Start() { if (animator) animator.SetBool(GroundedId, true); }

        /// <summary>Back to the start (mission restart).</summary>
        public void ResetThief()
        {
            gameObject.SetActive(true);
            Current = State.Waiting; _corner = 0f; _fleeTime = 0f; _escort = null;
            if (OnNav) { _agent.Warp(_home); _agent.isStopped = true; }
            transform.SetPositionAndRotation(_home, _homeRot);
        }

        /// <summary>The snatch: run to the hiding spot.</summary>
        public void RunTo(Vector3 hideout)
        {
            _hideout = hideout;
            _chaseCentre = transform.position;
            Current = State.Running;
            if (OnNav)
            {
                _agent.speed = runSpeed; _agent.isStopped = false;
                if (NavMesh.SamplePosition(hideout, out var hit, 12f, NavMesh.AllAreas)) { _hideout = hit.position; _agent.SetDestination(hit.position); }
            }
            else transform.position = hideout;      // no NavMesh: he is simply at his hiding place
        }

        public void FollowEscort(Transform officer)
        {
            _escort = officer;
            Current = State.Escorted;
            if (OnNav) { _agent.isStopped = false; _agent.speed = 1.6f; }
        }

        void Update()
        {
            var hero = StoryHeroes.Nearest(transform.position, out float dist);
            switch (Current)
            {
                case State.Running:
                    if (hero != null && dist < noticeDistance * 0.6f) StartFleeing();
                    else if (!OnNav || (!_agent.pathPending && _agent.remainingDistance < 1.2f)) { Current = State.Hiding; if (OnNav) _agent.isStopped = true; }
                    break;
                case State.Hiding:
                    if (hero != null && dist < noticeDistance) StartFleeing();
                    break;
                case State.Fleeing:
                    _fleeTime += Time.deltaTime;
                    if (OnNav)
                    {
                        _agent.speed = Mathf.Lerp(runSpeed, tiredSpeed, _fleeTime / Mathf.Max(1f, tireSeconds));
                        _replan -= Time.deltaTime;
                        if (_replan <= 0f || (!_agent.pathPending && _agent.remainingDistance < 1.5f)) { _replan = 0.6f; PickFleePoint(); }
                    }
                    // cornered: a hero stays right next to him
                    if (hero != null && dist <= cornerDistance) _corner += Time.deltaTime;
                    else _corner = Mathf.Max(0f, _corner - Time.deltaTime * 0.5f);
                    if (_corner >= cornerSeconds) GiveUp();
                    break;
                case State.Cornered:
                    if (hero != null) Face(hero.transform.position);
                    break;
                case State.Escorted:
                    if (_escort != null)
                    {
                        var behind = _escort.position - _escort.forward * 1.1f + _escort.right * 0.4f;
                        if (OnNav) _agent.SetDestination(behind);
                        else transform.position = Vector3.Lerp(transform.position, behind, 2f * Time.deltaTime);
                        if (StoryHeroes.Flat(transform.position, behind) < 0.4f) Face(_escort.position + _escort.forward * 3f);
                    }
                    break;
            }
            if (animator)
            {
                float v = OnNav ? _agent.velocity.magnitude : 0f;
                animator.SetFloat(SpeedId, v < 0.1f ? 0f : v < 2.2f ? 2.2f : v, 0.1f, Time.deltaTime);
            }
        }

        void StartFleeing()
        {
            Current = State.Fleeing;
            _chaseCentre = transform.position;
            _fleeTime = 0f; _corner = 0f; _replan = 0f;
            if (OnNav) _agent.isStopped = false;
        }

        void GiveUp()
        {
            Current = State.Cornered;
            if (OnNav) { _agent.isStopped = true; _agent.ResetPath(); }
            Cornered?.Invoke();
        }

        /// <summary>The reachable spot 10-14 m away that is furthest from the heroes and still near the chase area.</summary>
        void PickFleePoint()
        {
            var heroes = StoryHeroes.All();
            if (heroes.Count == 0) return;
            Vector3 best = transform.position; float bestScore = float.MinValue;
            for (int k = 0; k < 12; k++)
            {
                float a = k * Mathf.PI * 2f / 12f + UnityEngine.Random.Range(-0.2f, 0.2f);
                var c = transform.position + new Vector3(Mathf.Cos(a), 0f, Mathf.Sin(a)) * UnityEngine.Random.Range(10f, 14f);
                if (!NavMesh.SamplePosition(c, out var hit, 3f, NavMesh.AllAreas)) continue;
                if (StoryHeroes.Flat(hit.position, _chaseCentre) > leash) continue;
                float minD = float.MaxValue;
                foreach (var h in heroes) minD = Mathf.Min(minD, StoryHeroes.Flat(h.transform.position, hit.position));
                float score = minD + UnityEngine.Random.Range(0f, 2f);
                if (score > bestScore) { bestScore = score; best = hit.position; }
            }
            _agent.SetDestination(best);
        }

        void Face(Vector3 p)
        {
            var d = p - transform.position; d.y = 0f;
            if (d.sqrMagnitude > 0.01f) transform.rotation = Quaternion.Slerp(transform.rotation, Quaternion.LookRotation(d), 5f * Time.deltaTime);
        }
    }
}
