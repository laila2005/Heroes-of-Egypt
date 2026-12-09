using System;
using System.Collections.Generic;
using UnityEngine;

namespace HeroesOfEgypt.Gameplay
{
    /// <summary>
    /// Hero Reputation (سمعة البطل) for the team, plus City Trust per district.
    /// Replaces the classic "wanted level": good deeds raise it, reckless driving lowers it.
    /// Saved with PlayerPrefs so it survives between play sessions.
    /// </summary>
    public static class HeroReputation
    {
        const string Key = "HoE.Reputation";
        const string TrustKey = "HoE.Trust.";

        static int? _reputation;
        static readonly Dictionary<string, int> Trust = new Dictionary<string, int>();

        public static event Action<int, string> Changed;   // (new total, reason)

        /// <summary>Automated tests (CaptureBridge) set this: rewards still count during the run but nothing is saved,
        /// so a test never changes the player's own reputation, lanterns or daily goals.</summary>
        public static bool Sandbox;

        public static int Reputation
        {
            get { _reputation ??= PlayerPrefs.GetInt(Key, 0); return _reputation.Value; }
        }

        /// <summary>Hero rank names shown in the HUD.</summary>
        public static string Rank => Reputation switch
        {
            < 50 => "Volunteer / متطوع",
            < 150 => "Helper / مساعد",
            < 400 => "Neighbourhood Hero / بطل الحي",
            < 900 => "City Hero / بطل المدينة",
            _ => "Hero of Egypt / بطل مصر",
        };

        public static void Add(int points, string reason, string district = null)
        {
            _reputation = Mathf.Max(0, Reputation + points);
            if (!Sandbox) PlayerPrefs.SetInt(Key, _reputation.Value);
            if (!string.IsNullOrEmpty(district)) AddTrust(district, points);
            if (!Sandbox) PlayerPrefs.Save();
            Changed?.Invoke(_reputation.Value, reason);
        }

        public static int GetTrust(string district)
        {
            if (!Trust.TryGetValue(district, out int v)) Trust[district] = v = PlayerPrefs.GetInt(TrustKey + district, 0);
            return v;
        }

        static void AddTrust(string district, int points)
        {
            int v = Mathf.Clamp(GetTrust(district) + points, -100, 1000);
            Trust[district] = v;
            if (!Sandbox) PlayerPrefs.SetInt(TrustKey + district, v);
        }

        /// <summary>Forget the in-memory values (after a sandboxed test run) and read the save again.</summary>
        public static void ReloadFromSave() { _reputation = null; Trust.Clear(); }

        public static void ResetAll()
        {
            _reputation = 0; Trust.Clear();
            PlayerPrefs.DeleteKey(Key);
            Changed?.Invoke(0, "reset");
        }
    }
}
