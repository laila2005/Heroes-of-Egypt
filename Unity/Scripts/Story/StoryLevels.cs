using System;
using UnityEngine;

namespace HeroesOfEgypt.Story
{
    /// <summary>
    /// The story as 11 levels of rising difficulty (GAME_PLAN section 4, "Mission levels"). The order lives here, NOT in the
    /// StoryChapter numbers: those are saved in players' PlayerPrefs, so new chapters are added at the end of the enum and
    /// slotted into the order. Also keeps each level's stars (1-3) and best time, and how far the player has got.
    /// </summary>
    public static class StoryLevels
    {
        public static readonly StoryChapter[] Order =
        {
            StoryChapter.Orientation,       // 1  tutorial
            StoryChapter.DecorateHara,      // 2  co-op ladders, gusts of wind
            StoryChapter.IftarRush,         // 3  a timer, roadworks
            StoryChapter.Pickpocket,        // 4  a chase through the crowd
            StoryChapter.LanternWorkshop,   // 5  precision crafting
            StoryChapter.AmbulanceShift,    // 6  driving in the rain against the clock
            StoryChapter.FamilyIftar,       // 7  many jobs before the Adhan
            StoryChapter.KhamaseenRescue,   // 8  a sandstorm on the desert road at night
            StoryChapter.AirAmbulance,      // 9  flying, wind, a precise landing
            StoryChapter.NileSuhoor,        // 10 a jet car on the Nile: deliveries alongside moving feluccas before Fajr
            StoryChapter.EidEve,            // 11 the finale: a lost child, clues, a drive across Cairo and back
            // (Graduation, the old finale, is still in the code and the campus scene but no longer in the story)
        };

        public static event Action<StoryChapter, int, float, bool> LevelCompleted;   // level, stars, seconds, new best?

        public static int Index(StoryChapter c)
        {
            int i = Array.IndexOf(Order, c);
            return i >= 0 ? i : Order.Length;                       // Credits (and anything unknown) after the last level
        }

        public static int Number(StoryChapter c) => Index(c) + 1;
        public static bool IsLevel(StoryChapter c) => Array.IndexOf(Order, c) >= 0;

        /// <summary>The level after this one (skipping levels this scene does not have yet), or Credits.</summary>
        public static StoryChapter Next(StoryChapter c, Func<StoryChapter, bool> available = null)
        {
            for (int i = Index(c) + 1; i < Order.Length; i++)
                if (available == null || available(Order[i])) return Order[i];
            return StoryChapter.Credits;
        }

        public static StoryChapter Previous(StoryChapter c, Func<StoryChapter, bool> available = null)
        {
            for (int i = Mathf.Min(Index(c), Order.Length) - 1; i >= 0; i--)
                if (available == null || available(Order[i])) return Order[i];
            return Order[0];
        }

        // ---------- how far the player got (a level index; the old chapter-number save is converted once) ----------

        const string ReachedKey = "HoE_LevelReached", OldReachedKey = "HoE_StoryReached";

        public static int ReachedIndex
        {
            get
            {
                if (!PlayerPrefs.HasKey(ReachedKey) && PlayerPrefs.HasKey(OldReachedKey))
                {
                    var old = (StoryChapter)PlayerPrefs.GetInt(OldReachedKey, 0);
                    // everything up to the old chapter counts as reached (the new levels in between unlock with it)
                    PlayerPrefs.SetInt(ReachedKey, Mathf.Min(Index(old), Order.Length - 1));
                }
                return Mathf.Clamp(PlayerPrefs.GetInt(ReachedKey, 0), 0, Order.Length - 1);
            }
            set { PlayerPrefs.SetInt(ReachedKey, Mathf.Clamp(value, 0, Order.Length - 1)); PlayerPrefs.Save(); }
        }

        public static void ResetReached() { PlayerPrefs.DeleteKey(ReachedKey); PlayerPrefs.DeleteKey(OldReachedKey); }

        // ---------- stars and best times ----------

        static string StarsKey(StoryChapter c) => $"HoE_Level_{(int)c}_Stars";
        static string BestKey(StoryChapter c) => $"HoE_Level_{(int)c}_Best";

        public static int Stars(StoryChapter c) => PlayerPrefs.GetInt(StarsKey(c), 0);
        public static float Best(StoryChapter c) => PlayerPrefs.GetFloat(BestKey(c), 0f);

        public static int TotalStars
        {
            get { int n = 0; foreach (var c in Order) n += Stars(c); return n; }
        }

        /// <summary>A level was finished: keep the best stars and time, tell the HUD (the level card).</summary>
        public static void Record(StoryChapter c, int stars, float seconds)
        {
            stars = Mathf.Clamp(stars, 1, 3);
            bool newBest = false;
            bool sandbox = Gameplay.HeroReputation.Sandbox;
            if (stars > Stars(c)) { if (!sandbox) PlayerPrefs.SetInt(StarsKey(c), stars); newBest = true; }
            float best = Best(c);
            if (best <= 0f || seconds < best) { if (!sandbox) PlayerPrefs.SetFloat(BestKey(c), seconds); newBest |= best > 0f; }
            if (!sandbox) PlayerPrefs.Save();
            LevelCompleted?.Invoke(c, stars, seconds, newBest);
        }

        public static string Clock(float seconds) => seconds <= 0f ? "--:--" : $"{(int)seconds / 60}:{(int)seconds % 60:00}";

        /// <summary>
        /// Each level's star times in seconds (x = 2 stars, y = 3 stars), used when its mission leaves twoStarSeconds and
        /// threeStarSeconds at 0 (a scene built before the times were set). Generous for 2 stars, a real challenge for 3.
        /// Levels with their own measure (Iftar Rush: hot meals and time to spare; Pickpocket: the chase; Lantern Workshop:
        /// misses; Family Iftar: the table ready) use these only if that measure is missing. (0, 0) = finishing gives 3 stars.
        /// </summary>
        public static Vector2 DefaultStarSeconds(StoryChapter c) => c switch
        {
            StoryChapter.Orientation => new Vector2(300f, 180f),
            StoryChapter.DecorateHara => new Vector2(300f, 170f),
            StoryChapter.IftarRush => new Vector2(480f, 330f),
            StoryChapter.Pickpocket => new Vector2(480f, 300f),
            StoryChapter.LanternWorkshop => new Vector2(360f, 240f),
            StoryChapter.AmbulanceShift => new Vector2(660f, 480f),
            StoryChapter.FamilyIftar => new Vector2(600f, 450f),
            StoryChapter.KhamaseenRescue => new Vector2(420f, 330f),            // 4 km in fog with camels, gusts and a stop to help: 3 stars for a clean run
            StoryChapter.AirAmbulance => new Vector2(480f, 300f),
            StoryChapter.NileSuhoor => new Vector2(420f, 300f),
            StoryChapter.EidEve => new Vector2(1260f, 900f),               // two drives across Cairo and the search between them
            _ => Vector2.zero,                                      // Graduation: presenting the project earns all 3
        };

        // ---------- which levels the world scene has (written by the StoryDirector, read by the menus) ----------

        const string BuiltKey = "HoE_LevelsBuilt";

        /// <summary>The StoryDirector notes which levels its scene has a setup for (a level still being built is skipped).</summary>
        public static void RememberBuilt(Func<StoryChapter, bool> has)
        {
            if (has == null) return;
            int mask = 0;
            foreach (var c in Order) if (has(c)) mask |= 1 << (int)c;
            if (PlayerPrefs.GetInt(BuiltKey, -1) == mask) return;
            PlayerPrefs.SetInt(BuiltKey, mask);
            PlayerPrefs.Save();
        }

        /// <summary>False only for a level the world scene was last seen without (true while unknown).</summary>
        public static bool IsBuilt(StoryChapter c)
        {
            int mask = PlayerPrefs.GetInt(BuiltKey, -1);
            return mask == -1 || (mask & (1 << (int)c)) != 0;
        }
    }
}
