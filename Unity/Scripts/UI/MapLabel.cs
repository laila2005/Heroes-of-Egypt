using System.Collections.Generic;
using System.Linq;
using HeroesOfEgypt.Gameplay;
using HeroesOfEgypt.Missions;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using UnityEngine.UI;

namespace HeroesOfEgypt.UI
{
    /// <summary>A place name on the full map (districts, the airport, helipads, the hospital), placed by the scene builder.</summary>
    public class MapLabel : MonoBehaviour
    {
        public enum Kind { District, Airport, Helipad, Hospital, Bus, Photo, Help, Objective, Hero, Place, Boats }
        public string label;
        public Kind kind = Kind.District;
    }
}
