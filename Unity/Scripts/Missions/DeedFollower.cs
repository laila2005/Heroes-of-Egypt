using System;
using System.Collections.Generic;
using HeroesOfEgypt.Gameplay;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using HeroesOfEgypt.UI;
using HeroesOfEgypt.World;
using UnityEngine;
using UnityEngine.AI;
using Random = UnityEngine.Random;

namespace HeroesOfEgypt.Missions
{
    /// <summary>Walks after a hero on the NavMesh (a lost child holding on, a visitor being shown the way): strolls when
    /// close, hurries when left behind, waits while the hero is in a car.</summary>
    public class DeedFollower : MonoBehaviour
    {
        public Transform leader;
        public HeroController hero;
        public float walkSpeed = 1.6f, runSpeed = 4f, gap = 1.6f, animScale = 1f;
        NavMeshAgent _agent;
        Animator _anim;
        float _repath;
        static readonly int SpeedId = Animator.StringToHash("Speed");

        void Awake()
        {
            _agent = GetComponent<NavMeshAgent>();
            _anim = GetComponentInChildren<Animator>();
            if (_anim && !_anim.runtimeAnimatorController) _anim = null;
        }

        void Update()
        {
            if (!_agent || !_agent.enabled || !_agent.isOnNavMesh) return;
            bool wait = !leader || (hero && hero.CurrentVehicle && leader == hero.transform);
            if (!wait)
            {
                var to = leader.position - transform.position; to.y = 0f;
                float d = to.magnitude;
                _repath -= Time.deltaTime;
                if (_repath <= 0f)
                {
                    _repath = 0.25f;
                    if (d > gap) _agent.SetDestination(leader.position - to.normalized * gap * 0.7f);
                    else if (_agent.hasPath) _agent.ResetPath();
                }
                _agent.speed = d > 6f ? runSpeed : walkSpeed;
                if (d <= gap && to.sqrMagnitude > 0.01f)
                    transform.rotation = Quaternion.Slerp(transform.rotation, Quaternion.LookRotation(to), Time.deltaTime * 5f);
            }
            else if (_agent.hasPath) _agent.ResetPath();
            if (_anim) _anim.SetFloat(SpeedId, _agent.velocity.magnitude / Mathf.Max(0.3f, animScale), 0.1f, Time.deltaTime);
        }
    }
}
