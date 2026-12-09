using System.Collections;
using System.Collections.Generic;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using UnityEngine;

namespace HeroesOfEgypt.World
{
    /// <summary>
    /// The SUTech bus between the campus on the Cairo-Ismailia road and Downtown (Tahrir / Talaat Harb): press Interact
    /// at the stop (or at the bus) to ride it. The screen fades, both heroes ride together, about an hour of game time
    /// passes, and they step off at the other stop. Realistic travel for a 55 km trip, and the way off campus.
    /// </summary>
    public class BusTravel : MonoBehaviour, IInteractable, IHasPrompt
    {
        public Transform destination;
        public string destinationName = "Downtown";
        public float rideMinutes = 55f;
        static bool _riding;

        public string Prompt => !destination ? null
            : GoalIsHere() ? $"SUTech bus to {destinationName}: after today's goal"
            : $"Take the SUTech bus to {destinationName}  ({rideMinutes:0} min)";

        static readonly List<BusTravel> _stops = new List<BusTravel>();
        void OnEnable() { if (!_stops.Contains(this)) _stops.Add(this); }
        void OnDisable() => _stops.Remove(this);

        /// <summary>A goal farther than this is "at the other end of the desert road" (the campus is ~49 km from Downtown).</summary>
        const float FarTrip = 8000f;
        /// <summary>A goal this close to a stop (or a bus's arrival point) is on that stop's side of the road.</summary>
        const float SameSide = 2500f;

        /// <summary>
        /// The bus to take first when the goal is at the other end of the 50 km desert road (the campus seen from Downtown,
        /// or Downtown from the campus): the nearest stop whose bus arrives near the goal. The gold marker and route lead
        /// there; null when the goal is on this side (or the hero is out on the desert road, nowhere near a stop).
        /// </summary>
        public static BusTravel StopToward(Vector3 from, Vector3 goal)
        {
            if ((goal - from).sqrMagnitude < FarTrip * FarTrip) return null;
            BusTravel best = null; float bd = SameSide * 2f;
            foreach (var b in _stops)
            {
                if (!b || !b.destination || !b.isActiveAndEnabled) continue;
                if (Vector3.Distance(b.destination.position, goal) > SameSide) continue;
                float d = Vector3.Distance(from, b.transform.position);
                if (d < bd) { bd = d; best = b; }
            }
            return best;
        }

        /// <summary>The story level's goal is on this side of the road: the bus would carry the heroes 50 km away from it
        /// (the campus stop is a few steps from where Orientation Day starts).</summary>
        bool GoalIsHere()
        {
            Transform goal = null;
            try
            {
                Missions.Mission best = null;
                foreach (var m in Missions.MissionManager.Active) if (best == null || m.HudPriority > best.HudPriority) best = m;
                if (best is Missions.StoryMission) goal = best.ObjectiveTarget;
            }
            catch { goal = null; }
            return goal && destination && Vector3.Distance(goal.position, transform.position) < SameSide
                   && Vector3.Distance(goal.position, destination.position) > FarTrip;
        }

        public bool Interact(HeroController hero)
        {
            if (!destination || _riding) return false;
            if (GoalIsHere()) { StoryEvents.Toast("Not now: today's goal is right here - follow the gold marker"); return false; }
            StartCoroutine(Ride());
            return true;
        }

        IEnumerator Ride()
        {
            _riding = true;
            UI.UiAudio.Play("Bus_AirBrake", 0.8f);
            UI.UiAudio.Play("Horn_Bus", 0.35f);
            StoryEvents.Fade(1f, 0.6f);
            yield return new WaitForSecondsRealtime(0.7f);
            int i = 0;
            foreach (var h in StoryHeroes.All())
            {
                if (h.CurrentVehicle) h.ExitVehicle();
                if (h.CurrentSeat) h.StandUp();
                var side = destination.right * (i == 0 ? -0.8f : 0.8f);
                h.Teleport(destination.position + side + Vector3.up * 0.1f);
                h.transform.rotation = Quaternion.LookRotation(Vector3.ProjectOnPlane(destination.forward, Vector3.up).normalized);
                i++;
            }
            var clock = Core.GameClock.Instance;
            if (clock) clock.SetHour(clock.Hour + rideMinutes / 60f);
            yield return new WaitForSecondsRealtime(0.4f);
            StoryEvents.Fade(0f, 0.8f);
            StoryEvents.Toast($"SUTech bus: arrived at {destinationName}");
            _riding = false;
        }
    }
}
