using System;
using System.Globalization;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace HeroesOfEgypt.Story
{
    /// <summary>The college-build story, in order (GAME_PLAN section 0). Prologue and finale at SUTech, the rest in Ramadan Cairo.</summary>
    public enum StoryChapter
    {
        Orientation = 0,      // SUTech, the tutorial: Zain and Nour put in the same team
        DecorateHara = 1,     // eve of Ramadan: help the kids decorate their alley in Islamic Cairo
        IftarRush = 2,        // 1 Ramadan: hot meals to families along Al-Azhar Street before Maghrib
        Pickpocket = 3,       // night of 1 Ramadan: a pickpocket in the Al-Hussein crowd, the police make the arrest
        LanternWorkshop = 4,  // night of 1 Ramadan: make a fanous in Taht el-Rab' by Bab Zuweila
        FamilyIftar = 5,      // 2 Ramadan: the family Iftar table at Zain's home in Downtown
        Graduation = 6,       // finale at SUTech: the project presentation to AI professors
        Credits = 7,
        // added later (the numbers above are saved in players' PlayerPrefs, so new chapters go at the end;
        // the play order is StoryLevels.Order)
        AmbulanceShift = 8,   // level 6: three ambulance calls in the rain before the shift ends
        KhamaseenRescue = 9,  // level 8: a sandstorm on the Cairo-Ismailia road at night
        AirAmbulance = 10,    // level 9: fly the air ambulance to a building site and back
        NileSuhoor = 11,      // level 10: suhoor to the feluccas on the Nile by jet car before Fajr
        EidEve = 12,          // level 11, the finale: little Yassin lost on Eid Eve, found on the Corniche
    }

    public static class GameScenes
    {
        public const string MainMenu = "MainMenu";
        public const string Campus = "SUTech_Campus";
        public const string Ramadan = "RamadanNights_Test";

        /// <summary>One open world: SUTech stands at its real place on the Cairo-Ismailia Desert Road in the same map as
        /// Downtown and Islamic Cairo, so every chapter plays in the Ramadan/Cairo scene (Campus is the old standalone scene).</summary>
        public static string For(StoryChapter c) => c == StoryChapter.Credits ? MainMenu : Ramadan;

        /// <summary>Name of the campus root object in the world scene (placed by the scene builder at 30.2332 N, 31.7061 E).</summary>
        public const string CampusRoot = "SUTech_Campus";
    }

    /// <summary>
    /// Which chapter the player is on (saved in PlayerPrefs), chapter titles with their real places and dates,
    /// and loading the right scene. The main menu's New Game / Continue / Chapter Select all go through here.
    /// </summary>
    public static class StoryProgress
    {
        const string Key = "HoE_StoryChapter", ReachedKey = "HoE_StoryReached";

        public static event Action<StoryChapter> ChapterChanged;

        public static StoryChapter Current
        {
            get => (StoryChapter)PlayerPrefs.GetInt(Key, 0);
            set
            {
                PlayerPrefs.SetInt(Key, (int)value);
                if (StoryLevels.IsLevel(value) && StoryLevels.Index(value) > StoryLevels.ReachedIndex) StoryLevels.ReachedIndex = StoryLevels.Index(value);
                PlayerPrefs.Save();
                ChapterChanged?.Invoke(value);
            }
        }

        /// <summary>Furthest level unlocked (for Chapter Select), in play order.</summary>
        public static StoryChapter Reached => StoryLevels.Order[StoryLevels.ReachedIndex];
        public static bool HasSave => PlayerPrefs.HasKey(Key);

        public static void NewGame()
        {
            PlayerPrefs.DeleteKey(Key); PlayerPrefs.DeleteKey(ReachedKey); StoryLevels.ResetReached();
            Play(StoryChapter.Orientation);
        }

        /// <summary>Start (or restart) a chapter, loading its scene if needed.</summary>
        public static void Play(StoryChapter c)
        {
            Current = c;
            string scene = GameScenes.For(c);
            if (SceneManager.GetActiveScene().name != scene) SceneManager.LoadScene(scene);
        }

        /// <summary>Mark a chapter done and move to the next one (loads the next scene if it is elsewhere).</summary>
        public static void CompleteAndAdvance(StoryChapter done)
        {
            Play(StoryLevels.Next(done));
        }

        // ---------- titles, with real places and real dates ----------
        static readonly UmAlQuraCalendar Hijri = new UmAlQuraCalendar();
        const int RamadanYear = 1448;    // Ramadan 1448 AH falls in February-March 2027

        /// <summary>Gregorian date of a day of Ramadan 1448 (Umm al-Qura; Egypt's moon sighting may differ by a day).</summary>
        public static DateTime RamadanDate(int day) => Hijri.ToDateTime(RamadanYear, 9, Mathf.Clamp(day, 1, 29), 0, 0, 0, 0);

        public static string Title(StoryChapter c) => c switch
        {
            StoryChapter.Orientation => "Orientation Day",
            StoryChapter.DecorateHara => "Decorate the Hara",
            StoryChapter.IftarRush => "Iftar Rush",
            StoryChapter.Pickpocket => "Pickpocket in the Crowd",
            StoryChapter.LanternWorkshop => "The Lantern Workshop",
            StoryChapter.FamilyIftar => "The Family Iftar Table",
            StoryChapter.Graduation => "The Graduation Project",
            StoryChapter.AmbulanceShift => "Ambulance Shift",
            StoryChapter.KhamaseenRescue => "Khamaseen Rescue",
            StoryChapter.AirAmbulance => "Air Ambulance",
            StoryChapter.NileSuhoor => "Suhoor on the Nile",
            StoryChapter.EidEve => "Eid Eve",
            _ => "Credits",
        };

        public static string TitleArabic(StoryChapter c) => c switch
        {
            StoryChapter.Orientation => "يوم التعارف",
            StoryChapter.DecorateHara => "زينة الحارة",
            StoryChapter.IftarRush => "سباق الإفطار",
            StoryChapter.Pickpocket => "حرامي في الزحمة",
            StoryChapter.LanternWorkshop => "ورشة الفوانيس",
            StoryChapter.FamilyIftar => "سفرة الإفطار",
            StoryChapter.Graduation => "مشروع التخرج",
            StoryChapter.AmbulanceShift => "وردية الإسعاف",
            StoryChapter.KhamaseenRescue => "إنقاذ في الخماسين",
            StoryChapter.AirAmbulance => "الإسعاف الطائر",
            StoryChapter.NileSuhoor => "سحور على النيل",
            StoryChapter.EidEve => "ليلة العيد",
            _ => "",
        };

        /// <summary>Place and date line for the chapter card, e.g. "Al-Hussein, Islamic Cairo - Sunday 7 February 2027".</summary>
        public static string Subtitle(StoryChapter c) => StoryText.Mirror(SubtitleAsWritten(c));

        static string SubtitleAsWritten(StoryChapter c)
        {
            string D(DateTime d) => d.ToString("dddd d MMMM yyyy", CultureInfo.InvariantCulture);
            return c switch
            {
                StoryChapter.Orientation => "SUTech, Cairo-Ismailia Road - " + D(new DateTime(2026, 10, 4)),
                StoryChapter.DecorateHara => "El-Moez Street, Islamic Cairo - eve of Ramadan, " + D(RamadanDate(1).AddDays(-1)),
                StoryChapter.IftarRush => "Al-Azhar Street - 1 Ramadan, " + D(RamadanDate(1)),
                StoryChapter.Pickpocket => "Al-Hussein Square - night of 1 Ramadan, " + D(RamadanDate(1)),
                StoryChapter.LanternWorkshop => "Taht el-Rab', Bab Zuweila - night of 1 Ramadan, " + D(RamadanDate(1)),
                StoryChapter.FamilyIftar => "Zain's home, Downtown Cairo - 2 Ramadan, " + D(RamadanDate(2)),
                StoryChapter.Graduation => "SUTech - presentation day",
                StoryChapter.AmbulanceShift => "Downtown Cairo, rush hour in the rain - 2 Ramadan, " + D(RamadanDate(2)),
                StoryChapter.KhamaseenRescue => "Cairo-Ismailia Desert Road, a sandstorm at night - 3 Ramadan, " + D(RamadanDate(3)),
                StoryChapter.AirAmbulance => "Al-Hussein University Hospital helipad - 4 Ramadan, " + D(RamadanDate(4)),
                StoryChapter.NileSuhoor => "The Corniche by Qasr el-Nil Bridge, before Fajr - 25 Ramadan, " + D(RamadanDate(25)),
                StoryChapter.EidEve => "El-Ghouriya and Al-Hussein, the last night of Ramadan - " + D(RamadanDate(29)),
                _ => "",
            };
        }
    }

    /// <summary>
    /// Story -> UI messages. Missions and the StoryDirector call these; the HUD listens and draws them.
    /// Nothing breaks if no HUD is listening.
    /// </summary>
    public static class StoryEvents
    {
        public static event Action<string, string> ChapterCardRequested;      // title, subtitle
        public static event Action<string> ToastRequested;                    // short notice: "Reputation +50"
        public static event Action<string, string, float> SubtitleRequested;  // speaker, line, seconds on screen
        public static event Action<float, float> FadeRequested;               // target alpha (0 clear .. 1 black), seconds

        public static void ChapterCard(string title, string subtitle) => ChapterCardRequested?.Invoke(StoryText.Mirror(title), StoryText.Mirror(subtitle));
        public static void Toast(string text) => ToastRequested?.Invoke(StoryText.Mirror(text));
        public static void Subtitle(string speaker, string line, float seconds = 4f) => SubtitleRequested?.Invoke(StoryText.Mirror(speaker), StoryText.Mirror(line), seconds);
        public static void Fade(float alpha, float seconds = 0.6f) => FadeRequested?.Invoke(alpha, seconds);
    }
}
