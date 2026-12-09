using System;
using System.Collections.Generic;
using HeroesOfEgypt.Players;
using UnityEngine;

namespace HeroesOfEgypt.UI
{
    /// <summary>
    /// Player settings saved in PlayerPrefs: master volume, graphics quality, fullscreen, look sensitivity, and the
    /// class-demo "presentation mode" that unlocks every chapter in Chapter Select.
    /// </summary>
    public static class GameSettings
    {
        const string KVolume = "HoE_Set_Volume", KQuality = "HoE_Set_Quality", KFullscreen = "HoE_Set_Fullscreen",
                     KLook = "HoE_Set_LookSensitivity", KMusic = "HoE_Set_MusicVolume", KPresentation = "HoE_Set_PresentationMode", KGuidance = "HoE_Set_Guidance",
                     KSiren = "HoE_Set_SirenSound";

        /// <summary>How much the game shows the way: route arrows + marker + tips, the marker only, or nothing.</summary>
        public enum GuidanceMode { Full, Markers, Off }

        public static GuidanceMode Guidance
        {
            get => (GuidanceMode)Mathf.Clamp(PlayerPrefs.GetInt(KGuidance, 0), 0, 2);
            set { PlayerPrefs.SetInt(KGuidance, (int)value); Save(); }
        }

        public static event Action Changed;

        const string KPlayerHero = "HoE_Set_PlayerHero", KHijab = "HoE_Set_HijabColour";

        /// <summary>The hero player 1 plays (picked on the title screen). That hero takes the story's lead role; in co-op
        /// player 2 gets the other one.</summary>
        public static HeroesOfEgypt.Gameplay.HeroId PlayerHero
        {
            get => PlayerPrefs.GetInt(KPlayerHero, 0) == 1 ? HeroesOfEgypt.Gameplay.HeroId.Nour : HeroesOfEgypt.Gameplay.HeroId.Zain;
            set { PlayerPrefs.SetInt(KPlayerHero, value == HeroesOfEgypt.Gameplay.HeroId.Nour ? 1 : 0); Save(); }
        }

        /// <summary>Has the player picked a hero yet (New Game asks once; the menu's Hero page changes it).</summary>
        public static bool HeroChosen => PlayerPrefs.HasKey(KPlayerHero);

        /// <summary>Nour's hijab colour: an index into HeroLook.HijabColours.</summary>
        public static int HijabColour
        {
            get => Mathf.Clamp(PlayerPrefs.GetInt(KHijab, 0), 0, HeroLook.HijabColours.Length - 1);
            set { PlayerPrefs.SetInt(KHijab, Mathf.Clamp(value, 0, HeroLook.HijabColours.Length - 1)); Save(); }
        }

        public static float MasterVolume
        {
            get => PlayerPrefs.GetFloat(KVolume, 0.8f);
            set { PlayerPrefs.SetFloat(KVolume, Mathf.Clamp01(value)); AudioListener.volume = Mathf.Clamp01(value); Save(); }
        }

        /// <summary>Music only (the title theme and the in-game music); the city, engines and footsteps follow Master.</summary>
        public static float MusicVolume
        {
            get => Mathf.Clamp01(PlayerPrefs.GetFloat(KMusic, 0.7f));
            set { PlayerPrefs.SetFloat(KMusic, Mathf.Clamp01(value)); UiAudio.RefreshMusicVolume(); Save(); }
        }

        public static int Quality
        {
            get => Mathf.Clamp(PlayerPrefs.GetInt(KQuality, QualitySettings.GetQualityLevel()), 0, Mathf.Max(0, QualitySettings.names.Length - 1));
            set
            {
                int q = Mathf.Clamp(value, 0, Mathf.Max(0, QualitySettings.names.Length - 1));
                PlayerPrefs.SetInt(KQuality, q);
                if (QualitySettings.GetQualityLevel() != q) QualitySettings.SetQualityLevel(q, true);
                Save();
            }
        }

        public static bool Fullscreen
        {
            get => PlayerPrefs.GetInt(KFullscreen, Screen.fullScreen ? 1 : 0) == 1;
            set
            {
                PlayerPrefs.SetInt(KFullscreen, value ? 1 : 0);
                if (!Application.isEditor && Screen.fullScreen != value)
                {
                    if (value) Screen.SetResolution(Display.main.systemWidth, Display.main.systemHeight, FullScreenMode.FullScreenWindow);
                    else Screen.fullScreenMode = FullScreenMode.Windowed;
                }
                Save();
            }
        }

        /// <summary>Multiplier on each camera's own sensitivity (0.25 .. 3).</summary>
        public static float LookSensitivity
        {
            get => Mathf.Clamp(PlayerPrefs.GetFloat(KLook, 1f), 0.25f, 3f);
            set { PlayerPrefs.SetFloat(KLook, Mathf.Clamp(value, 0.25f, 3f)); ApplyLookSensitivity(); Save(); }
        }

        /// <summary>Class demo: every chapter can be picked in Chapter Select.</summary>
        public static bool PresentationMode
        {
            get => PlayerPrefs.GetInt(KPresentation, 0) == 1;
            set { PlayerPrefs.SetInt(KPresentation, value ? 1 : 0); Save(); }
        }

        /// <summary>The ambulance siren's wail (its lights flash either way). Also N / D-pad down while driving it.</summary>
        public static bool SirenSound
        {
            get => PlayerPrefs.GetInt(KSiren, 1) == 1;
            set { PlayerPrefs.SetInt(KSiren, value ? 1 : 0); Save(); }
        }

        static void Save() { PlayerPrefs.Save(); Changed?.Invoke(); }

        /// <summary>Apply the saved values at startup.</summary>
        public static void ApplyAll()
        {
            AudioListener.volume = MasterVolume;
            if (PlayerPrefs.HasKey(KQuality) && QualitySettings.GetQualityLevel() != Quality) QualitySettings.SetQualityLevel(Quality, true);
            if (!Application.isEditor && PlayerPrefs.HasKey(KFullscreen) && Screen.fullScreen != Fullscreen) Fullscreen = Fullscreen;
            ApplyLookSensitivity();
        }

        static readonly Dictionary<ThirdPersonCamera, float> BaseSensitivity = new Dictionary<ThirdPersonCamera, float>();

        /// <summary>Scale every hero camera's look speed (cameras keep their own base value; called again when heroes join).</summary>
        public static void ApplyLookSensitivity()
        {
            float k = LookSensitivity;
            var dead = new List<ThirdPersonCamera>();
            foreach (var kv in BaseSensitivity) if (!kv.Key) dead.Add(kv.Key);
            foreach (var d in dead) BaseSensitivity.Remove(d);
            foreach (var cam in UnityEngine.Object.FindObjectsByType<ThirdPersonCamera>(FindObjectsSortMode.None))
            {
                if (!BaseSensitivity.TryGetValue(cam, out float b)) BaseSensitivity[cam] = b = cam.sensitivity;
                cam.sensitivity = b * k;
            }
        }
    }
}
