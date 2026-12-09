using System;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.World;
using UnityEngine;

namespace HeroesOfEgypt.Story
{
    /// <summary>
    /// Something in a story scene that a hero can use with Interact: the lantern workbench, the door of Zain's building,
    /// the tray of dates, Tant Mona's door. Needs a collider (a trigger is fine) on this object or a child.
    /// Missions listen to <see cref="Used"/> and switch it on/off with <see cref="usable"/>.
    /// </summary>
    public class StoryInteractable : MonoBehaviour, IInteractable, IHasPrompt
    {
        public string prompt = "Use";
        public bool usable = true;

        public event Action<HeroController> Used;
        public int UseCount { get; private set; }
        public HeroController LastHero { get; private set; }

        public string Prompt => usable && isActiveAndEnabled ? prompt : null;

        public bool Interact(HeroController hero)
        {
            if (!usable || !isActiveAndEnabled) return false;
            UseCount++;
            LastHero = hero;
            Used?.Invoke(hero);
            return true;
        }

        public void ResetUses() { UseCount = 0; LastHero = null; }
    }
}
