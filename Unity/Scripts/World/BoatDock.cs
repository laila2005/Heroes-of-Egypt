using System.Collections.Generic;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using UnityEngine;

namespace HeroesOfEgypt.World
{
    /// <summary>A place where boats can be left and boarded (the rental pontoon on the Corniche).</summary>
    public class BoatDock : MonoBehaviour
    {
        public float radius = 18f;
        public Transform step;                 // where a hero stands after stepping off
        void OnEnable() { if (!Boat.Docks.Contains(this)) Boat.Docks.Add(this); }
        void OnDisable() => Boat.Docks.Remove(this);
    }
}
