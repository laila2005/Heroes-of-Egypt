using System;
using System.Collections.Generic;
using HeroesOfEgypt.Core;
using HeroesOfEgypt.Story;
using UnityEngine;

namespace HeroesOfEgypt.Gameplay
{
    /// <summary>
    /// The good-deeds loop around the story (فعل الخير): every small help in the street feeds a kindness streak (help
    /// again within 3 minutes and the reputation multiplier climbs, up to x2.5), three "Today's good deeds" goals per
    /// game day (finish all three for a bonus), the hidden-lantern collection, and the perks each hero rank unlocks.
    /// Everything is saved with PlayerPrefs. The HUD (KindnessHud) only reads from here and listens to the events.
    /// </summary>
    public static class Kindness
    {
        // ---------- saving (in memory only while a test runs: HeroReputation.Sandbox) ----------
        static readonly Dictionary<string, int> SandboxPrefs = new Dictionary<string, int>();
        static int Load(string key, int fallback) =>
            HeroReputation.Sandbox && SandboxPrefs.TryGetValue(key, out int v) ? v : PlayerPrefs.GetInt(key, fallback);
        static void Save(string key, int value)
        {
            if (HeroReputation.Sandbox) SandboxPrefs[key] = value;
            else PlayerPrefs.SetInt(key, value);
        }

        internal static int LoadInt(string key, int fallback) => Load(key, fallback);
        internal static void SaveInt(string key, int value) => Save(key, value);

        // ---------- deed kinds (also the daily goal keys) ----------
        public const string Deed = "deed", Groceries = "groceries", LostChild = "child", Directions = "directions",
                            Fruit = "fruit", Dates = "dates", Ambulance = "ambulance", Lantern = "lantern", Photo = "photo";

        public const float StreakWindow = 180f;     // real seconds to the next deed before the streak ends
        public const int MaxStreak = 7;             // x2.5

        /// <summary>A reward to show: amount, reason, multiplier, and the kind (for the sound).</summary>
        public static event Action<int, string, float, string> Rewarded;
        public static event Action<string, string> RankUp;            // new rank, perk text
        public static event Action DailyChanged;

        public static int Streak { get; private set; }
        static float _lastDeedTime = -999f;
        public static float StreakTimeLeft => Streak > 0 ? Mathf.Max(0f, StreakWindow - (Time.time - _lastDeedTime)) : 0f;
        public static float Multiplier => 1f + 0.25f * Mathf.Clamp(Streak - 1, 0, MaxStreak - 1);

        // ---------- rewards ----------

        /// <summary>A good deed is done: counts for the streak and today's goals, pays reputation with the streak
        /// multiplier (and the City Hero perk). Returns the points paid.</summary>
        public static int RegisterDeed(string kind, int basePoints, string reason, string district = null)
        {
            Tick();
            Streak = Mathf.Min(MaxStreak, Streak + 1);
            _lastDeedTime = Time.time;
            float mult = Multiplier * (Perks.BonusDeeds ? 1.25f : 1f);
            if (Teamwork()) { mult *= 1.2f; reason += "  +teamwork"; }
            int pts = Mathf.RoundToInt(basePoints * mult);
            Pay(pts, reason, mult, kind, district);
            Progress(Deed, 1);
            if (kind != Deed) Progress(kind, 1);
            if (Streak >= 3) Progress("streak3", 1);
            return pts;
        }

        /// <summary>Zain and Nour within 15 m of each other (co-op): deeds pay a fifth more.</summary>
        public static bool Teamwork()
        {
            var heroes = StoryHeroes.All();
            if (heroes.Count < 2 || !heroes[0] || !heroes[1]) return false;
            return Vector3.Distance(heroes[0].transform.position, heroes[1].transform.position) < 15f;
        }

        /// <summary>People nearby saw the good deed: they wave, and one of them says something nice.</summary>
        public static void Cheer(Vector3 at, float radius = 16f)
        {
            string speaker = null;
            foreach (var p in UnityEngine.Object.FindObjectsByType<AI.Pedestrian>(FindObjectsSortMode.None))
            {
                if (!p || (p.transform.position - at).sqrMagnitude > radius * radius) continue;
                p.Cheer();
                if (speaker == null)
                {
                    var talk = p.GetComponent<AI.NpcDialogueClient>();
                    speaker = talk && talk.persona != null && !string.IsNullOrEmpty(talk.persona.displayName) ? talk.persona.displayName : "Passer-by";
                }
            }
            if (speaker != null && UnityEngine.Random.value < 0.6f)
            {
                string[] lines = { "Bravo, ya batal!", "God bless you, ya ibni!", "That's the spirit of Cairo!", "Allah ybarek feek!", "See? Good people are still everywhere." };
                StoryEvents.Subtitle(speaker, lines[UnityEngine.Random.Range(0, lines.Length)], 2.5f);
            }
        }

        /// <summary>A new landmark in the photo album: +20, today's goal, and a bonus for the whole album.</summary>
        public static void PhotoTaken(string landmark, int count, int total)
        {
            Bonus(20, $"Photo for your album: {landmark} ({count}/{total})", Photo, true);
            Progress(Photo, 1);
            if (total > 0 && count == total) { Bonus(150, "Your Cairo album is complete!", "milestone"); StoryEvents.Toast("Every landmark is in your album!  +150"); }
        }

        /// <summary>A reward that does not build the streak (lanterns, daily bonus); a lantern keeps the streak alive.</summary>
        public static void Bonus(int points, string reason, string kind, bool keepsStreak = false)
        {
            Tick();
            if (keepsStreak && Streak > 0) _lastDeedTime = Time.time;
            Pay(points, reason, 1f, kind, null);
        }

        /// <summary>True while Kindness pays: the plain "+N Hero Reputation" toast stays quiet (KindnessHud shows the
        /// reward with its streak instead).</summary>
        public static bool Paying { get; private set; }

        static void Pay(int pts, string reason, float mult, string kind, string district)
        {
            string before = HeroReputation.Rank;
            Paying = true;
            try { HeroReputation.Add(pts, reason, district); } finally { Paying = false; }
            Rewarded?.Invoke(pts, reason, mult, kind);
            string after = HeroReputation.Rank;
            if (after != before) RankUp?.Invoke(after, Perks.TextFor(after));
        }

        /// <summary>Ends the streak when its time is up (called by the HUD every frame, and before each reward).</summary>
        public static void Tick()
        {
            if (Streak > 0 && Time.time - _lastDeedTime > StreakWindow) Streak = 0;
        }

        // ---------- today's good deeds ----------

        [Serializable]
        public class Goal
        {
            public string key, text;
            public int need;
            public int done;
            public bool Complete => done >= need;
        }

        static readonly (string key, string text, int need, bool ramadanOnly)[] Pool =
        {
            (Deed, "Help 3 people in the street", 3, false),
            (Lantern, "Find 2 hidden lanterns", 2, false),
            (LostChild, "Reunite a lost child with their family", 1, false),
            (Directions, "Show a visitor the way", 1, false),
            (Fruit, "Rescue a fruit seller's spilled fruit", 1, false),
            (Groceries, "Carry someone's shopping home", 1, false),
            (Photo, "Photograph a Cairo landmark", 1, false),
            (Ambulance, "Answer an ambulance call", 1, false),
            ("streak3", "Reach a kindness streak of x1.5", 1, false),
            (Dates, "Hand out dates and water before Maghrib", 1, true),
        };

        static string _dayKey;
        static readonly List<Goal> _today = new List<Goal>();
        static bool _dayBonusPaid;

        public static IReadOnlyList<Goal> Today { get { EnsureDay(); return _today; } }
        public static bool TodayComplete { get { EnsureDay(); return _dayBonusPaid; } }

        static string DayKey()
        {
            var clock = GameClock.Instance;
            return clock ? clock.Now.ToString("yyyyMMdd") : "00000000";
        }

        static void EnsureDay()
        {
            string key = DayKey();
            if (key == _dayKey) return;
            _dayKey = key;
            _today.Clear();
            bool ramadan = Seasons.SeasonManager.Instance && Seasons.SeasonManager.Instance.IsRamadan;
            var pool = new List<(string key, string text, int need, bool ramadanOnly)>();
            foreach (var g in Pool) if (!g.ramadanOnly || ramadan) pool.Add(g);
            var rnd = new System.Random(key.GetHashCode());
            // always one "help people" goal, then two others
            var first = pool.Find(p => p.key == Deed);
            pool.Remove(first);
            var picks = new List<(string key, string text, int need, bool ramadanOnly)> { first };
            while (picks.Count < 3 && pool.Count > 0) { int i = rnd.Next(pool.Count); picks.Add(pool[i]); pool.RemoveAt(i); }
            foreach (var p in picks)
                _today.Add(new Goal { key = p.key, text = p.text, need = p.need, done = Mathf.Min(p.need, Load($"HoE.Daily.{key}.{p.key}", 0)) });
            _dayBonusPaid = Load($"HoE.Daily.{key}.bonus", 0) == 1;
            DailyChanged?.Invoke();
        }

        static void Progress(string kind, int n)
        {
            EnsureDay();
            bool changed = false;
            foreach (var g in _today)
            {
                if (g.key != kind || g.Complete) continue;
                g.done = Mathf.Min(g.need, g.done + n);
                Save($"HoE.Daily.{_dayKey}.{g.key}", g.done);
                changed = true;
                if (g.Complete) StoryEvents.Toast("Today's good deed done: " + g.text);
            }
            if (!changed) return;
            if (!_dayBonusPaid && _today.TrueForAll(g => g.Complete))
            {
                _dayBonusPaid = true;
                Save($"HoE.Daily.{_dayKey}.bonus", 1);
                Pay(75, "All of today's good deeds", 1f, "daily", null);
                StoryEvents.Toast("All of today's good deeds are done!  +75");
            }
            if (!HeroReputation.Sandbox) PlayerPrefs.Save();
            DailyChanged?.Invoke();
        }

        // ---------- hidden lanterns ----------

        public static int LanternsTotal { get; set; }
        public static int LanternsFound
        {
            get { _found ??= Load("HoE.Lanterns.Found", 0); return _found.Value; }
        }
        static int? _found;

        public static bool LanternTaken(string id) => Load("HoE.Lantern." + id, 0) == 1;

        public static void TakeLantern(string id)
        {
            if (LanternTaken(id)) return;
            Save("HoE.Lantern." + id, 1);
            _found = LanternsFound + 1;
            Save("HoE.Lanterns.Found", _found.Value);
            int n = _found.Value;
            Bonus(10, $"Hidden lantern {n}/{LanternsTotal}", Lantern, true);
            Progress(Lantern, 1);
            if (n == 10) { Bonus(50, "10 lanterns found!", "milestone"); StoryEvents.Toast("10 lanterns: the hara's children cheer!  +50"); }
            if (n == 25) { Bonus(100, "25 lanterns found!", "milestone"); StoryEvents.Toast("25 lanterns: half of Cairo is glowing!  +100"); }
            if (LanternsTotal > 0 && n == LanternsTotal) { Bonus(200, "Every hidden lantern found!", "milestone"); StoryEvents.Toast("Every hidden lantern found. Ramadan Kareem!  +200"); }
            if (!HeroReputation.Sandbox) PlayerPrefs.Save();
        }

        /// <summary>After a sandboxed test run: drop what was kept in memory and read the save again.</summary>
        public static void ReloadFromSave() { SandboxPrefs.Clear(); _found = null; _dayKey = null; Streak = 0; }

        /// <summary>For testing / a new game: forget the lanterns and today's progress.</summary>
        public static void ResetProgress()
        {
            _found = 0; Save("HoE.Lanterns.Found", 0);
            _dayKey = null; Streak = 0;
        }
    }

    /// <summary>What each hero rank unlocks (read by HeroStats, LanternHunt and Kindness).</summary>
    public static class Perks
    {
        static int Rep => HeroReputation.Reputation;
        /// <summary>Helper (50): sprinting costs a quarter less energy.</summary>
        public static float SprintCostMultiplier => Rep >= 50 ? 0.75f : 1f;
        /// <summary>Neighbourhood Hero (150): lantern sense, 40 m; Hero of Egypt (900): 100 m.</summary>
        public static float LanternSense => Rep >= 900 ? 100f : Rep >= 150 ? 40f : 0f;
        /// <summary>City Hero (400): good deeds earn a quarter more reputation.</summary>
        public static bool BonusDeeds => Rep >= 400;

        public static string TextFor(string rank)
        {
            if (rank.StartsWith("Helper")) return "Perk: sprinting tires you a quarter less";
            if (rank.StartsWith("Neighbourhood")) return "Perk: lantern sense - the HUD tells you when a hidden lantern is within 40 m";
            if (rank.StartsWith("City")) return "Perk: every good deed earns 25% more reputation";
            if (rank.StartsWith("Hero of Egypt")) return "Perk: lantern sense reaches 100 m";
            return "";
        }
    }
}
