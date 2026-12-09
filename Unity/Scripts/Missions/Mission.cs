using System;
using HeroesOfEgypt.Gameplay;
using UnityEngine;
using UnityEngine.Events;

namespace HeroesOfEgypt.Missions
{
    public enum MissionState { NotStarted, Active, Completed, Failed }

    /// <summary>
    /// Base class for every mission. A mission is a component in the scene; subclasses add the
    /// gameplay (deliveries, chases, crafting...). Rewards go to Hero Reputation - never for harm.
    /// </summary>
    public abstract class Mission : MonoBehaviour
    {
        [Header("Mission info")]
        public string missionId = "mission";
        public string title = "Mission";
        public string titleArabic = "مهمة";
        [TextArea] public string briefing;
        [TextArea] public string briefingArabic;
        public string district = "Islamic Cairo";
        public int reputationReward = 50;
        public bool startAutomatically;

        public UnityEvent onStarted = new UnityEvent();
        public UnityEvent onCompleted = new UnityEvent();
        public UnityEvent<string> onFailed = new UnityEvent<string>();

        public MissionState State { get; private set; } = MissionState.NotStarted;
        /// <summary>Short objective line for the HUD, e.g. "Deliveries 2/4 - 12 min to Maghrib".</summary>
        public virtual string Objective => title;
        /// <summary>Where the HUD waypoint points (the next delivery, the witness, the workshop door). Null = no marker.</summary>
        public virtual Transform ObjectiveTarget => null;
        /// <summary>When several missions run at once, the HUD shows the one with the highest priority (a call in progress
        /// beats the chapter's background objective).</summary>
        public virtual int HudPriority => 0;

        public static event Action<Mission> AnyStateChanged;

        protected virtual void Start()
        {
            MissionManager.Register(this);
            if (startAutomatically) Begin();
        }

        public void Begin()
        {
            if (State == MissionState.Active) return;
            State = MissionState.Active;
            OnBegin();
            onStarted.Invoke();
            AnyStateChanged?.Invoke(this);
        }

        protected void Complete(int bonus = 0)
        {
            if (State != MissionState.Active) return;
            State = MissionState.Completed;
            OnEnd();
            HeroReputation.Add(reputationReward + bonus, title, district);
            onCompleted.Invoke();
            AnyStateChanged?.Invoke(this);
        }

        protected void Fail(string reason)
        {
            if (State != MissionState.Active) return;
            State = MissionState.Failed;
            OnEnd();
            onFailed.Invoke(HeroesOfEgypt.Story.StoryText.Mirror(reason));
            AnyStateChanged?.Invoke(this);
        }

        /// <summary>Something outside the mission ended it: a hero fainted, the ambulance broke down.</summary>
        public void FailFromOutside(string reason) => Fail(reason);

        /// <summary>Lets the player try again after failing.</summary>
        public void ResetMission()
        {
            OnEnd();
            State = MissionState.NotStarted;
            AnyStateChanged?.Invoke(this);
        }

        protected virtual void OnBegin() { }
        protected virtual void OnEnd() { }
    }
}
