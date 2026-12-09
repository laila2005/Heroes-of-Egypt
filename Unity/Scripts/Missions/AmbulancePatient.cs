using HeroesOfEgypt.Players;
using UnityEngine;

namespace HeroesOfEgypt.Missions
{
    /// <summary>The person on the kerb waiting for the ambulance (Interact = help them aboard).</summary>
    public class AmbulancePatient : MonoBehaviour, IInteractable, World.IHasPrompt
    {
        public AmbulanceCallMission mission;
        public bool Interact(HeroController hero) => mission && mission.HelpAboard(hero);
        public string Prompt => mission ? mission.HelpPrompt : null;
    }
}
