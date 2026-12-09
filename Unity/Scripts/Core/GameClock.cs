using System;
using UnityEngine;
using UnityEngine.Events;

namespace HeroesOfEgypt.Core
{
    /// <summary>
    /// The game's date and time in Cairo. Drives the sun light from the real sun position and raises events
    /// for the city rhythm (Fajr, sunrise, Dhuhr / Gomaa, Maghrib / Iftar, Isha, new day).
    /// One per scene. Other scripts use GameClock.Instance.
    /// </summary>
    [DefaultExecutionOrder(-100)]
    public class GameClock : MonoBehaviour
    {
        public static GameClock Instance { get; private set; }

        [Header("Start date & time (local Cairo time)")]
        [SerializeField] int startYear = 2027;
        [SerializeField, Range(1, 12)] int startMonth = 2;
        [SerializeField, Range(1, 31)] int startDay = 20;
        [SerializeField, Range(0f, 24f)] float startHour = 16.0f;

        [Header("Speed")]
        [Tooltip("Game minutes that pass per real second. 1 = one game hour per real minute.")]
        [SerializeField] float gameMinutesPerSecond = 1f;
        [SerializeField] bool paused;

        [Header("Location (default: between Downtown and Al-Azhar Street)")]
        [SerializeField] double latitude = 30.0480;
        [SerializeField] double longitude = 31.2520;
        [Tooltip("Egypt is UTC+2; with summer time (last Friday of April to last Thursday of October) UTC+3.")]
        [SerializeField] bool useEgyptSummerTime = true;

        [Header("Sun light (optional)")]
        [SerializeField] Light sunLight;
        [SerializeField] Gradient sunColorByElevation;
        [SerializeField] AnimationCurve sunIntensityByElevation = AnimationCurve.EaseInOut(-6f, 0f, 30f, 1.3f);

        [Header("Events")]
        public UnityEvent onNewDay;
        public UnityEvent onFajr;
        public UnityEvent onSunrise;
        public UnityEvent onDhuhr;      // on Fridays this is the Gomaa prayer
        public UnityEvent onMaghrib;    // in Ramadan this is Iftar time
        public UnityEvent onIsha;

        public DateTime Now { get; private set; }
        public float Hour => (float)Now.TimeOfDay.TotalHours;
        public DayOfWeek Day => Now.DayOfWeek;
        public bool IsFriday => Now.DayOfWeek == DayOfWeek.Friday;
        public SolarCalculator.DayTimes Today { get; private set; }
        public float SunElevation { get; private set; }
        public float SunAzimuth { get; private set; }
        public double Latitude => latitude;
        public double Longitude => longitude;
        public float GameMinutesPerSecond { get => gameMinutesPerSecond; set => gameMinutesPerSecond = Mathf.Max(0f, value); }
        public bool Paused { get => paused; set => paused = value; }

        /// <summary>Hours until today's Maghrib (negative once it has passed).</summary>
        public float HoursUntilMaghrib => Today.Maghrib - Hour;

        DateTime lastDate;

        void Awake()
        {
            if (Instance != null && Instance != this) { Destroy(gameObject); return; }
            Instance = this;
            int day = Mathf.Min(startDay, DateTime.DaysInMonth(startYear, startMonth));
            Now = new DateTime(startYear, startMonth, day).AddHours(startHour);
            RecalculateDay();
            lastDate = Now.Date;
            if (sunColorByElevation == null || sunColorByElevation.colorKeys.Length < 2)
                sunColorByElevation = DefaultSunGradient();
            UpdateSun();
        }

        void OnDestroy() { if (Instance == this) Instance = null; }

        void Update()
        {
            if (paused) return;
            float before = Hour;
            Now = Now.AddMinutes(gameMinutesPerSecond * Time.deltaTime);

            if (Now.Date != lastDate)
            {
                lastDate = Now.Date;
                RecalculateDay();
                onNewDay?.Invoke();
                before = 0f;
            }
            float after = Hour;
            Fire(before, after, Today.Fajr, onFajr);
            Fire(before, after, Today.Sunrise, onSunrise);
            Fire(before, after, Today.Dhuhr, onDhuhr);
            Fire(before, after, Today.Maghrib, onMaghrib);
            Fire(before, after, Today.Isha, onIsha);
            UpdateSun();
        }

        static void Fire(float before, float after, float at, UnityEvent evt)
        {
            if (!float.IsNaN(at) && before < at && after >= at) evt?.Invoke();
        }

        /// <summary>Jump to a date/time (e.g. from a debug menu or a mission).</summary>
        public void SetDateTime(DateTime localTime)
        {
            Now = localTime;
            lastDate = Now.Date;
            RecalculateDay();
            UpdateSun();
        }

        public void SetHour(float hour) => SetDateTime(Now.Date.AddHours(Mathf.Repeat(hour, 24f)));

        /// <summary>Move time forward by some hours (days roll over normally).</summary>
        public void Advance(float hours) => SetDateTime(Now.AddHours(Mathf.Max(0f, hours)));

        /// <summary>Jump forward to a time of day: today if it's still ahead, otherwise tomorrow.</summary>
        public void SkipTo(float hour)
        {
            hour = Mathf.Repeat(hour, 24f);
            DateTime target = Now.Date.AddHours(hour);
            if (target <= Now) target = target.AddDays(1);
            SetDateTime(target);
        }

        /// <summary>Clock + today's prayer times, for debug overlays.</summary>
        public string Describe()
        {
            var t = Today;
            return $"{ClockText}  (UTC+{UtcOffsetFor(Now):0})  sun {SunElevation:0}°\n" +
                   $"Fajr {SolarCalculator.ToClock(t.Fajr)}  Sunrise {SolarCalculator.ToClock(t.Sunrise)}  " +
                   $"Dhuhr {SolarCalculator.ToClock(t.Dhuhr)}  Asr {SolarCalculator.ToClock(t.Asr)}  " +
                   $"Maghrib {SolarCalculator.ToClock(t.Maghrib)}  Isha {SolarCalculator.ToClock(t.Isha)}";
        }

        public double UtcOffsetFor(DateTime date)
        {
            if (!useEgyptSummerTime) return 2.0;
            DateTime start = LastWeekday(date.Year, 4, DayOfWeek.Friday);    // last Friday of April
            DateTime end = LastWeekday(date.Year, 10, DayOfWeek.Thursday);   // last Thursday of October
            return date.Date >= start && date.Date <= end ? 3.0 : 2.0;
        }

        static DateTime LastWeekday(int year, int month, DayOfWeek dow)
        {
            var d = new DateTime(year, month, DateTime.DaysInMonth(year, month));
            while (d.DayOfWeek != dow) d = d.AddDays(-1);
            return d;
        }

        void RecalculateDay() => Today = SolarCalculator.GetDayTimes(Now.Date, latitude, longitude, UtcOffsetFor(Now));

        void UpdateSun()
        {
            SolarCalculator.GetSunPosition(Now, latitude, longitude, UtcOffsetFor(Now), out float el, out float az);
            SunElevation = el; SunAzimuth = az;
            if (sunLight == null) return;
            // Unity: +Z = north, +X = east. Light points from the sun toward the ground.
            sunLight.transform.rotation = Quaternion.Euler(el, az + 180f, 0f);
            sunLight.intensity = Mathf.Max(0f, sunIntensityByElevation.Evaluate(el));
            sunLight.color = sunColorByElevation.Evaluate(Mathf.InverseLerp(-6f, 45f, el));
            sunLight.enabled = el > -6f;
        }

        static Gradient DefaultSunGradient()
        {
            var g = new Gradient();
            g.SetKeys(
                new[]
                {
                    new GradientColorKey(new Color(0.55f, 0.35f, 0.45f), 0f),   // dusk
                    new GradientColorKey(new Color(1.00f, 0.55f, 0.25f), 0.15f), // golden hour
                    new GradientColorKey(new Color(1.00f, 0.85f, 0.65f), 0.35f),
                    new GradientColorKey(new Color(1.00f, 0.97f, 0.90f), 1f),   // midday
                },
                new[] { new GradientAlphaKey(1f, 0f), new GradientAlphaKey(1f, 1f) });
            return g;
        }

        public string ClockText => Now.ToString("ddd dd MMM yyyy  HH:mm");
    }
}
