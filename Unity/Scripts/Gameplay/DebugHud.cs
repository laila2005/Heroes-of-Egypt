using System.Linq;
using HeroesOfEgypt.Core;
using HeroesOfEgypt.Missions;
using HeroesOfEgypt.Seasons;
using UnityEngine;
using UnityEngine.InputSystem;

namespace HeroesOfEgypt.Gameplay
{
    /// <summary>
    /// Developer overlay: clock, prayer times, season, city rhythm, reputation and missions.
    /// Hidden at start (the real HUD is HeroesOfEgypt.UI.GameHud); F1 shows/hides it.
    /// Keys (keyboard, always active): F1 toggle, F2 skip 1 hour, F3 jump to 30 min before Maghrib,
    /// F4 next season mode, F5 start Iftar Rush, F6 jump to Friday noon.
    /// </summary>
    public class DebugHud : MonoBehaviour
    {
        [Tooltip("Show the overlay when the scene starts (off for the presentation; F1 toggles it).")]
        public bool showOnStart;
        [System.NonSerialized] public bool visible;
        GUIStyle _style;

        void Awake() => visible = showOnStart;

        void Update()
        {
            var kb = Keyboard.current;
            if (kb == null) return;
            var clock = GameClock.Instance;
            if (kb.f1Key.wasPressedThisFrame) visible = !visible;
            if (clock && kb.f2Key.wasPressedThisFrame) clock.Advance(1f);
            if (clock && kb.f3Key.wasPressedThisFrame) clock.SkipTo(clock.Today.Maghrib - 0.5f);
            if (kb.f4Key.wasPressedThisFrame && SeasonManager.Instance)
            {
                var sm = SeasonManager.Instance;
                sm.SetMode((SeasonManager.Mode)(((int)sm.CurrentMode + 1) % 5));
            }
            if (kb.f5Key.wasPressedThisFrame) MissionManager.Start("iftar_rush");
            if (clock && kb.f6Key.wasPressedThisFrame)
            {
                int days = ((int)System.DayOfWeek.Friday - (int)clock.Day + 7) % 7;
                clock.Advance(days * 24f + (12.5f - clock.Hour) + (days == 0 && clock.Hour > 12.5f ? 24f * 7 : 0f));
            }
        }

        void OnGUI()
        {
            if (!visible) return;
            _style ??= new GUIStyle(GUI.skin.box) { alignment = TextAnchor.UpperLeft, fontSize = 13, richText = true };
            var clock = GameClock.Instance;
            var season = SeasonManager.Instance;
            var rhythm = CityRhythm.Instance;
            string text =
                $"<b>Heroes of Egypt - debug</b>  (F1 hide)\n" +
                (clock ? clock.Describe() + "\n" : "no GameClock\n") +
                (season ? $"Season: {season.Current} (mode {season.CurrentMode}), Ramadan day {season.RamadanDay}\n" : "") +
                (rhythm ? $"City: {rhythm.Moment}\n      crowd {rhythm.CrowdDensity:0.00}  traffic {rhythm.TrafficDensity:0.00}  " +
                          $"shops {rhythm.ShopsOpenFraction:P0}  ful carts {(rhythm.FulCartsActive ? "out" : "gone")}" +
                          $"{(rhythm.GomaaPrayerActive ? "  GOMAA PRAYER" : "")}{(rhythm.IftarSilence ? "  IFTAR SILENCE" : "")}\n" : "") +
                $"Reputation: {HeroReputation.Reputation} ({HeroReputation.Rank})\n" +
                string.Join("\n", MissionManager.Missions.Where(m => m).Select(m => $"[{m.State}] {m.Objective}")) +
                "\nF2 +1h   F3 Maghrib-30min   F4 season   F5 Iftar Rush   F6 Friday noon";
            GUI.Box(new Rect(10, Mathf.Max(10f, Screen.height * 0.24f), 760, 190), text, _style);
        }
    }
}
