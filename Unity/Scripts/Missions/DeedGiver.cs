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
    /// <summary>The person asking for help (Interact = help them).</summary>
    public class DeedGiver : MonoBehaviour, IInteractable, IHasPrompt
    {
        public StreetDeedsMission mission;
        public bool Interact(HeroController hero) => mission && mission.Accept(hero);
        public string Prompt => mission ? mission.OfferPrompt : null;
    }
}
