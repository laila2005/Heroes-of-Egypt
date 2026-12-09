using System;
using UnityEngine;
using UnityEngine.Events;

namespace HeroesOfEgypt.Gameplay
{
    public enum HeroId { Zain, Nour }

    /// <summary>Per-hero stats: who this hero is, their energy (restored by ful &amp; ta'ameya!) and their health
    /// (lost in car crashes and hard falls, back slowly while they stay out of trouble).</summary>
    public class HeroStats : MonoBehaviour
    {
        public HeroId hero = HeroId.Zain;
        public string displayName = "Zain";
        public string displayNameArabic = "زين";
        [Tooltip("e.g. Cybersecurity / Computer Science & AI at SUTech")]
        public string programme = "Cybersecurity, SUTech";

        [Range(0f, 100f)] public float energy = 70f;
        [Tooltip("Energy lost per real second while sprinting.")]
        public float sprintCost = 2f;

        [Header("Health")]
        [Range(0f, 100f)] public float health = 100f;
        [Tooltip("Seconds without getting hurt before health starts coming back.")]
        public float regenDelay = 8f;
        [Tooltip("Health back per second after that.")]
        public float regenRate = 1.5f;

        public UnityEvent<float> onEnergyChanged = new UnityEvent<float>();
        public UnityEvent<float> onHealthChanged = new UnityEvent<float>();
        /// <summary>Any hero got hurt: (who, how much, why: "crash" / "fall").</summary>
        public static event Action<HeroStats, float, string> AnyHurt;

        public bool CanSprint => energy > 5f;
        public bool Fainted => health <= 0f;
        float _lastHurt = -999f;

        public void AddEnergy(float amount)
        {
            energy = Mathf.Clamp(energy + amount, 0f, 100f);
            onEnergyChanged.Invoke(energy);
        }

        public void SpendSprint(float dt) => AddEnergy(-sprintCost * Perks.SprintCostMultiplier * dt);   // Helper rank perk

        public void Hurt(float amount, string reason)
        {
            if (amount <= 0f || health <= 0f) return;
            health = Mathf.Max(0f, health - amount);
            _lastHurt = Time.time;
            Debug.Log($"[HoE Health] {displayName} hurt by a {reason}: -{amount:0} -> {health:0}");
            onHealthChanged.Invoke(health);
            AnyHurt?.Invoke(this, amount, reason);
        }

        /// <summary>Set health outright (a level starting again, waking up after fainting).</summary>
        public void SetHealth(float value)
        {
            health = Mathf.Clamp(value, 0f, 100f);
            _lastHurt = -999f;
            onHealthChanged.Invoke(health);
        }

        void Update()
        {
            if (health > 0f && health < 100f && Time.time - _lastHurt > regenDelay)
            {
                health = Mathf.Min(100f, health + regenRate * Time.deltaTime);
                onHealthChanged.Invoke(health);
            }
        }
    }
}
