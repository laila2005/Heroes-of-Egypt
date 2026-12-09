using System;
using System.Collections;
using System.IO;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using HeroesOfEgypt.UI;
using HeroesOfEgypt.World;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace HeroesOfEgypt.Gameplay
{
    /// <summary>On the photo stands' root: how many landmarks the album has (counted by the scene builder).</summary>
    public class PhotoAlbumBook : MonoBehaviour
    {
        public int total;
        void Awake() => PhotoAlbum.Total = total;
    }
}
