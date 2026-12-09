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
    /// <summary>A gold camera stand near a landmark (Interact = take a photo of it). A little camera turns on top.</summary>
    public class PhotoSpot : MonoBehaviour, IInteractable, IHasPrompt
    {
        public string id;
        public string landmarkName;
        [TextArea] public string fact;
        public Vector3 subjectPoint;
        public float subjectHeight = 12f;
        public Transform spinner;

        public Vector3 Subject => subjectPoint;

        void Update()
        {
            if (spinner) spinner.Rotate(0f, 50f * Time.deltaTime, 0f, Space.World);
        }

        public string Prompt => PhotoAlbum.Has(id) ? $"Take another photo of the {landmarkName}" : $"Take a photo of the {landmarkName}  (new for your album)";

        public bool Interact(HeroController hero) => !hero.CurrentVehicle && PhotoAlbum.Snap(this, hero);
    }
}
