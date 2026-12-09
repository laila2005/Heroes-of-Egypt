using System;
using System.Globalization;
using HeroesOfEgypt.Core;
using UnityEngine;
using UnityEngine.Events;

namespace HeroesOfEgypt.Seasons
{
    public enum Season { Normal, Ramadan, EidAlFitr, EidAlAdha }

    /// <summary>
    /// Decides whether the city is in Ramadan / Eid from the game date (Hijri calendar) or a manual override,
    /// and switches the matching decoration roots on and off.
    /// Note: the Umm al-Qura calendar can differ by a day from Egypt's moon sighting, which is fine for gameplay.
    /// </summary>
    public class SeasonManager : MonoBehaviour
    {
        public enum Mode { FollowDate, ForceNormal, ForceRamadan, ForceEidAlFitr, ForceEidAlAdha }

        public static SeasonManager Instance { get; private set; }

        [Tooltip("The college build is 'Ramadan Nights', so it defaults to always-Ramadan.")]
        [SerializeField] Mode mode = Mode.ForceRamadan;

        [Header("Decoration roots (enabled only in their season)")]
        [SerializeField] GameObject[] ramadanObjects;
        [SerializeField] GameObject[] eidAlFitrObjects;
        [SerializeField] GameObject[] eidAlAdhaObjects;

        [Header("Events")]
        public UnityEvent<Season> onSeasonChanged;

        public Season Current { get; private set; } = Season.Normal;
        public Mode CurrentMode => mode;
        public bool IsRamadan => Current == Season.Ramadan;
        public bool IsEid => Current == Season.EidAlFitr || Current == Season.EidAlAdha;
        /// <summary>Day of Ramadan (1–30), or 0 outside Ramadan.</summary>
        public int RamadanDay { get; private set; }

        static readonly UmAlQuraCalendar Hijri = new UmAlQuraCalendar();

        void Awake()
        {
            if (Instance != null && Instance != this) { Destroy(gameObject); return; }
            Instance = this;
        }

        void OnDestroy() { if (Instance == this) Instance = null; }

        void Start()
        {
            if (GameClock.Instance != null) GameClock.Instance.onNewDay.AddListener(Refresh);
            Refresh();
        }

        public void SetMode(Mode newMode) { mode = newMode; Refresh(); }

        public void Refresh()
        {
            DateTime date = GameClock.Instance != null ? GameClock.Instance.Now : DateTime.Now;
            Season s = mode switch
            {
                Mode.ForceNormal => Season.Normal,
                Mode.ForceRamadan => Season.Ramadan,
                Mode.ForceEidAlFitr => Season.EidAlFitr,
                Mode.ForceEidAlAdha => Season.EidAlAdha,
                _ => FromHijri(date),
            };
            RamadanDay = s == Season.Ramadan ? SafeHijriDay(date) : 0;
            // forced on a date outside Ramadan: on the eve of Ramadan (end of Sha'ban, the night the crescent is announced)
            // it is the first night, otherwise a mid-month day
            if (mode == Mode.ForceRamadan && RamadanDay == 0) RamadanDay = IsShaban(date) ? 1 : 15;

            if (s == Current && Application.isPlaying && Time.frameCount > 1) return;
            Current = s;
            SetActive(ramadanObjects, s == Season.Ramadan);
            SetActive(eidAlFitrObjects, s == Season.EidAlFitr);
            SetActive(eidAlAdhaObjects, s == Season.EidAlAdha);
            onSeasonChanged?.Invoke(s);
        }

        static Season FromHijri(DateTime date)
        {
            try
            {
                int month = Hijri.GetMonth(date);
                int day = Hijri.GetDayOfMonth(date);
                if (month == 9) return Season.Ramadan;
                if (month == 10 && day <= 3) return Season.EidAlFitr;
                if (month == 12 && day >= 10 && day <= 13) return Season.EidAlAdha;
            }
            catch (ArgumentOutOfRangeException) { /* outside the calendar's supported range */ }
            return Season.Normal;
        }

        static int SafeHijriDay(DateTime date)
        {
            try { return Hijri.GetMonth(date) == 9 ? Hijri.GetDayOfMonth(date) : 0; }
            catch (ArgumentOutOfRangeException) { return 0; }
        }

        static bool IsShaban(DateTime date)
        {
            try { return Hijri.GetMonth(date) == 8; }
            catch (ArgumentOutOfRangeException) { return false; }
        }

        static void SetActive(GameObject[] objs, bool on)
        {
            if (objs == null) return;
            foreach (var o in objs) if (o != null) o.SetActive(on);
        }
    }
}
